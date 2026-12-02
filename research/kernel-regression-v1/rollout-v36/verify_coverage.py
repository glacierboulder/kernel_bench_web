"""Check retained annular material and planar section loops using formal receipts."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "rollout-v35"
CASE_PREFIX = "evaluation/cases/version-regressions"
SUPPORT = f"{CASE_PREFIX}/2/case-evidence.hxx"
SPECS = {
    "24905": {
        "source": "occt73-24905-b-5ada54fb790c",
        "case_paths": [f"{CASE_PREFIX}/3/m24905-annular-material.cxx", SUPPORT],
        "specialist": "annular-material",
        "verdicts": {"cutter": "pass", "native": "pass", "healthy": "pass", "section": "pass",
                     "eccentric-bore": "wrong_wall_axis", "axial-shift": "wrong_wall_span",
                     "filled-bore": "wrong_inventory"},
    },
    "32701": {
        "source": "occt77-32701-b-5614b1369a23",
        "case_paths": [f"{CASE_PREFIX}/3/m32701-section-loop.cxx", SUPPORT],
        "specialist": "section-loop",
        "verdicts": {"native": "pass", "healthy": "pass", "subdivided": "pass", "shifted-plane": "wrong_plane",
                     "gap": "coverage_gap", "unjoined": "open_topology"},
    },
}

_previous_spec = importlib.util.spec_from_file_location("coverage_v35", PREVIOUS / "verify_coverage.py")
previous = importlib.util.module_from_spec(_previous_spec)
_previous_spec.loader.exec_module(previous)
require = previous.require


def tube_metrics(output, traces):
    clearance = re.search(r"^analytic_cutter_x_lower=(\S+) gap=(\S+)$", output, re.M)
    require(clearance is not None, "missing analytic separation for cutter")
    lo, gap = map(float, clearance.groups())
    bound = re.search(r"^brep_cutter_x_lower=(\S+) upper=(\S+)$", traces["cutter"], re.M)
    require(bound is not None and abs(lo - 400) <= 1e-6 and abs(gap - 325) <= 1e-6,
            "wrong registered cutter clearance")
    box_xmin, box_xmax = map(float, bound.groups())
    require(75 < box_xmin <= lo + 1e-6 and box_xmax >= 500 - 1e-6, "cutter BREP contradicts its analytic bounds")
    require("section edges=0 vertices=0 faces=0" in traces["section"], "Cut produced geometrically separated Section")
    expected = math.pi * (75**2 - 65**2) * 1000
    measurements = {"cutter": {"analytic_gap": gap, "brep_x_range": [box_xmin, box_xmax]},
                    "section": {"edges": 0, "vertices": 0, "faces": 0}}
    for role in ("native", "healthy", "eccentric-bore", "axial-shift", "filled-bore"):
        trace = traces[role]
        matched = re.search(r"^tube solids=(\d+) faces=(\d+) volume=(\S+)$", trace, re.M)
        require(matched is not None, f"{role}: no reloaded solid measurement")
        solids, faces, volume = matched.groups()
        filled = role == "filled-bore"
        target = math.pi * 75**2 * 1000 if filled else expected
        require(solids == "1" and faces == ("3" if filled else "4") and abs(float(volume) - target) <= 50,
                f"{role}: incorrect volume or topology of control")
        measurements[role] = {"solids": int(solids), "faces": int(faces), "volume": float(volume)}
        if role in ("native", "healthy"):
            spans = re.findall(r"^wall_span=(\S+),(\S+)$", trace, re.M)
            require(len(spans) == 2 and all(abs(float(a) + 1000) <= 1e-6 and abs(float(b)) <= 1e-6
                                           for a, b in spans) and "material_witnesses=pass" in trace,
                    f"{role}: unverified annular extent or material witnesses")
        elif role == "eccentric-bore":
            axes = re.findall(r"^wall radius=(\S+) x=(\S+) z=(\S+)$", trace, re.M)
            require(any(abs(float(r) - 65) <= 1e-6 and abs(float(x) - 2) <= 1e-6 and abs(float(z)) <= 1e-6
                        for r, x, z in axes), "eccentric control did not move the inner bore")
        elif role == "axial-shift":
            shifted = re.findall(r"^wall_span=(\S+),(\S+)$", trace, re.M)
            require(any(abs(float(a) + 975) <= 1e-6 and abs(float(b) - 25) <= 1e-6 for a, b in shifted),
                    "axial control did not move the tube")
    return measurements


def section_metrics(traces):
    targets = {"healthy": (4, 4, 40, 0), "subdivided": (5, 5, 40, 0),
               "shifted-plane": (4, 4, 40, 1), "gap": (4, 5, 39, 0), "unjoined": (4, 8, 40, 0)}
    measurements = {}
    for role, trace in traces.items():
        match = re.search(r"^section edges=(\d+) vertices=(\d+) length=(\S+) z_error=(\S+)$", trace, re.M)
        require(match is not None, f"{role}: missing reloaded section measurement")
        edges, vertices, length, z_error = (cast(value) for cast, value in zip((int, int, float, float), match.groups()))
        if role == "native":
            require(edges >= 4 and vertices == edges and abs(length - 40) <= 1e-6 and z_error <= 1e-6,
                    "native section dimensions differ")
        else:
            ne, nv, want_length, want_z = targets[role]
            require(edges == ne and vertices == nv and abs(length - want_length) <= 1e-6
                    and abs(z_error - want_z) <= 1e-6, f"{role}: synthetic section not as intended")
        measurements[role] = {"edges": edges, "vertices": vertices, "length": length, "z_error": z_error}
    return measurements


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    output = result["result"]["output_tail"]
    verdicts, traces = previous.parse_trace(output, spec)
    return verdicts, tube_metrics(output, traces) if issue == "24905" else section_metrics(traces)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = previous.build_ledger(previous_path=PREVIOUS / "ledger.json", specs=SPECS, evidence_root=HERE,
                                   measure=verify_geometry)
    destination = HERE / "ledger.json"
    if args.write:
        destination.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n")
    else:
        require(ledger == previous.read(destination), "v36 ledger differs from the bound evidence")
    print(ledger["counts"])
