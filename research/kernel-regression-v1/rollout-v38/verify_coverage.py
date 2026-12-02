"""Reconcile formal box intersection and edge-face root calibration receipts."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v37"
CASES = "evaluation/cases/version-regressions"
SUPPORT = f"{CASES}/2/case-evidence.hxx"
SPECS = {
    "29843": {
        "source": "occt74-29843-b-d7992a77f6fd",
        "case_paths": [f"{CASES}/5/m29843-box-overlap.cxx", SUPPORT],
        "specialist": "box-overlap",
        "verdicts": {"native-common": "pass", "healthy-common": "pass",
                     "shifted-common": "wrong_common_location", "wrong-common-bounds": "wrong_common_boundary",
                     "native-section": "pass", "healthy-section": "pass", "shifted-section": "wrong_section_support",
                     "truncated-section": "incomplete_section_coverage",
                     "duplicate-branch": "duplicate_section_coverage", "unjoined-section": "open_section_topology"},
    },
    "31655": {
        "source": "occt74-31655-b-210914d5626d",
        "case_paths": [f"{CASES}/5/m31655-edge-face-roots.cxx", SUPPORT],
        "specialist": "edge-face-roots",
        "verdicts": {"native": "pass", "healthy": "pass", "missing-root": "missing_root",
                     "duplicate-root": "duplicate_root", "shifted-roots": "wrong_point_position",
                     "off-plane": "wrong_point_position"},
    },
}

_previous_spec = importlib.util.spec_from_file_location("coverage_v37", PREVIOUS / "verify_coverage.py")
previous = importlib.util.module_from_spec(_previous_spec)
_previous_spec.loader.exec_module(previous)
framework = previous.framework
require, close = previous.require, previous.close


def box_metrics(traces):
    measurements = {}
    solid_centres = {
        "native-common": (4.5, 3, 2.5),
        "healthy-common": (4.5, 3, 2.5),
        "shifted-common": (5, 3, 2.5),
        "wrong-common-bounds": (4.5, 3, 2.5),
    }
    for role, location in solid_centres.items():
        match = re.search(r"^common solids=(\d+) volume=(\S+) centre=(\S+),(\S+),(\S+)$", traces[role], re.M)
        require(match is not None, f"{role}: missing common properties")
        solids, volume, *centre = map(float, match.groups())
        require(solids == 1 and close(volume, 36) and all(close(a, b) for a, b in zip(centre, location)),
                f"{role}: Common control geometry did not form")
        measurements[role] = {"solids": 1, "volume": volume, "centre": centre}
    targets = {
        "native-section": (6, 6, 20), "healthy-section": (6, 6, 20), "shifted-section": (6, 6, 20),
        "truncated-section": (6, 7, 19), "duplicate-branch": (6, 6, 20), "unjoined-section": (6, 12, 20),
    }
    intervals = [(3, 6), (3, 6), (1, 5), (1, 5), (1, 4), (1, 4)]
    for role, (ne, nv, length) in targets.items():
        trace = traces[role]
        match = re.search(r"^section edges=(\d+) vertices=(\d+) length=(\S+)$", trace, re.M)
        require(match is not None, f"{role}: missing section measurements")
        edges, vertices, distance = map(float, match.groups())
        require((edges, vertices) == (ne, nv) and close(distance, length), f"{role}: wrong control topology or length")
        checked = [(int(k), float(a), float(b)) for k, a, b in re.findall(
            r"^branch (\d+) interval=(\S+),(\S+)$", trace, re.M)]
        if role in {"native-section", "healthy-section", "unjoined-section"}:
            require(sorted(k for k, _, _ in checked) == list(range(6)) and
                    all(close(a, intervals[k][0]) and close(b, intervals[k][1]) for k, a, b in checked),
                    f"{role}: incomplete coverage evidence")
        elif role == "truncated-section":
            require(any(k == 0 and close(a, 4) and close(b, 6) for k, a, b in checked),
                    "truncated branch did not form")
        elif role == "duplicate-branch":
            listed = [k for k, _, _ in checked]
            require(listed.count(0) == 2 and 1 not in listed, "missing/duplicated branch contrast did not form")
        measurements[role] = {"edges": int(edges), "vertices": int(vertices), "length": distance,
                              "checked_intervals": checked}
    return measurements


def root_metrics(output, traces):
    roots = re.search(r"^analytic_roots=(\S+),(\S+)$", output, re.M)
    root = math.sqrt(5)
    require(roots is not None and all(close(a, b) for a, b in zip(map(float, roots.groups()), (-root, root)))
            and "ef_records=2 new_point_records=2" in output, "unverified edge-face records")
    a, b = (-root, 0, 0), (root, 0, 0)
    expected = {"native": [a, b], "healthy": [a, b], "missing-root": [b], "duplicate-root": [b, b],
                "shifted-roots": [(-root+.125, 0, 0), (root+.125, 0, 0)],
                "off-plane": [a, (root, 0, .125)]}
    measurements = {"analytic_roots": [list(a), list(b)], "actual_ef_records": 2}
    for role, targets in expected.items():
        trace = traces[role]
        matches = re.findall(r"^root x=(\S+) y=(\S+) z=(\S+) parabola_residual=(\S+)$", trace, re.M)
        coords = sorted([float(x), float(y), float(z)] for x, y, z, _ in matches)
        require(len(coords) == len(targets) and f"root_vertices={len(targets)}\n" in trace and all(
            all(close(x, y) for x, y in zip(p, q)) for p, q in zip(coords, targets)),
            f"{role}: root control did not form as intended")
        measurements[role] = {"vertices": coords,
                              "max_abs_curve_residual": max(abs(float(r)) for _, _, _, r in matches)}
    return measurements


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    output = result["result"]["output_tail"]
    verdicts, traces = framework.parse_trace(output, spec)
    return verdicts, box_metrics(traces) if issue == "29843" else root_metrics(output, traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = framework.build_ledger(previous_path=PREVIOUS / "ledger.json", specs=SPECS,
                                   evidence_root=HERE, measure=verify_geometry)
    frozen_items = HERE / "registered-items.json"
    scope = {previous.registration_key(r) for r in previous.read(frozen_items)["rows"]} if frozen_items.exists() else None
    items = previous.registered_inventory(ledger, scope=scope)
    item_text = json.dumps(items, indent=2, ensure_ascii=False) + "\n"
    ledger["registered_items"] = {
        "path": (HERE / "registered-items.json").relative_to(REPO).as_posix(),
        "sha256": hashlib.sha256(item_text.encode("utf-8")).hexdigest(),
        "registered": items["registered"], "counts": items["counts"],
    }
    for name, content in {
        "registered-items.json": item_text,
        "ledger.json": json.dumps(ledger, indent=2, ensure_ascii=False) + "\n",
    }.items():
        destination = HERE / name
        if args.write:
            destination.write_text(content, encoding="utf-8")
        else:
            require(destination.read_bytes() == content.encode("utf-8"), f"{name} differs from bound evidence")
    print(ledger["counts"])
    print("Registered regression items:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
