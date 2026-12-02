"""Verify the face partition and finite-section controls with their formal receipts."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v38"
CASES = "evaluation/cases/version-regressions"
SUPPORT = f"{CASES}/2/case-evidence.hxx"
SPECS = {
    "28486": {
        "source": "occt71-28486-b-e99816df7f28",
        "case_paths": [f"{CASES}/6/m28486-face-partitions.cxx", SUPPORT],
        "specialist": "face-partitions",
        "verdicts": {"native": "pass", "healthy": "pass", "wrong-region": "wrong_face_partition",
                     "moved-edge": "wrong_free_edge_location", "shortened-edge": "wrong_free_edge_span",
                     "missing-edge": "wrong_free_edge_count"},
    },
    "30354": {
        "source": "occt73-30354-b-dc57476a0e47",
        "case_paths": [f"{CASES}/6/m30354-finite-section.cxx", SUPPORT],
        "specialist": "finite-section",
        "verdicts": {"native": "pass", "healthy": "pass", "subdivided": "pass", "shifted": "wrong_support",
                     "omitted-end": "incomplete_coverage", "shifted-window": "outside_trim",
                     "unjoined": "open_topology"},
    },
}

_previous_spec = importlib.util.spec_from_file_location("coverage_v38", PREVIOUS / "verify_coverage.py")
previous = importlib.util.module_from_spec(_previous_spec)
_previous_spec.loader.exec_module(previous)
framework, inventory = previous.framework, previous.previous
require, close = previous.require, previous.close


def partition_metrics(output, traces):
    gap = re.search(r"^z_clearance_after_edge_tolerance=(\S+)$", output, re.M)
    expected_gap = 30 - 8*math.sin(math.radians(10)) - 10*math.sin(math.radians(20)) - 1.5
    require(gap is not None and close(float(gap.group(1)), expected_gap) and expected_gap > 0,
            "detached edge clearance differs from analytic reference")
    measurements = {"z_clearance_after_edge_tolerance": float(gap.group(1))}
    for role, trace in traces.items():
        stats = re.search(r"^partition faces=(\d+) area=(\S+) region_mask=(\d+) free_edges=(\d+)$", trace, re.M)
        require(stats is not None, f"{role}: partition measurements absent")
        faces, area, mask, edges = (cast(value) for cast, value in zip((int,float,int,int),stats.groups()))
        require(faces == 4 and close(area, 800) and mask == (7 if role == "wrong-region" else 15)
                and edges == (0 if role == "missing-edge" else 1), f"{role}: geometric control did not form")
        metrics = {"faces": faces, "area": area, "region_mask": mask, "free_edges": edges}
        length = re.search(r"^free_edge interval=(\S+),(\S+) support_error=(\S+) length=(\S+)$", trace, re.M)
        if role not in {"wrong-region", "missing-edge"}:
            require(length is not None, f"{role}: free edge measurement absent")
            actual = list(map(float,length.groups()))
            shift = 2*math.sin(math.radians(10))
            expected = {
                "native": [-8,8,0,16], "healthy": [-8,8,0,16],
                "moved-edge": [-8+shift,8+shift,2*math.cos(math.radians(10)),16],
                "shortened-edge": [-8,6,0,14],
            }[role]
            require(all(close(a,b) for a,b in zip(actual,expected)), f"{role}: free edge contrast did not form")
            metrics["free_edge"] = {"interval": actual[:2], "support_error": actual[2], "length": actual[3]}
        measurements[role] = metrics
    return measurements


def finite_section_metrics(traces):
    targets = {
        "native": (1,2,4,[(-2,2,0)]), "healthy": (1,2,4,[(-2,2,0)]),
        "subdivided": (2,3,4,[(-2,0,0),(0,2,0)]), "shifted": (1,2,4,[(-2,2,.25)]),
        "omitted-end": (1,2,3.75,[(-2,1.75,0)]), "shifted-window": (1,2,4,[(-1.75,2.25,0)]),
        "unjoined": (2,4,4,[(-2,0,0),(0,2,0)]),
    }
    results = {}
    for role, (ne,nv,size,expected) in targets.items():
        trace = traces[role]
        stats = re.search(r"^section edges=(\d+) vertices=(\d+) length=(\S+)$",trace,re.M)
        require(stats is not None, f"{role}: section measurements absent")
        edges, vertices, length = map(float,stats.groups())
        spans = sorted(tuple(map(float,r)) for r in re.findall(r"^trim=(\S+),(\S+) support_error=(\S+)$",trace,re.M))
        require((edges,vertices)==(ne,nv) and close(length,size) and len(spans)==len(expected)
                and all(all(close(a,b) for a,b in zip(obs,want)) for obs,want in zip(spans,expected)),
                f"{role}: incorrect finite-section contrast")
        results[role] = {"edges": int(edges), "vertices": int(vertices), "length": length,
                         "intervals": [list(s) for s in spans]}
    return results


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    output = result["result"]["output_tail"]
    verdicts, traces = framework.parse_trace(output, spec)
    return verdicts, partition_metrics(output, traces) if issue == "28486" else finite_section_metrics(traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = framework.build_ledger(previous_path=PREVIOUS / "ledger.json", specs=SPECS,
                                   evidence_root=HERE, measure=verify_geometry)
    environment = HERE / "receipts/environment.txt"
    if environment.is_file():
        content = environment.read_text()
        require("supervisor_arch=aarch64" in content and "runtime_arch=x86_64" in content
                and "13.3.0" in content and "Tcl=8.6" in content and "bubblewrap" in content,
                "calibration environment does not match the local locked toolchain")
        ledger["calibration_environment"] = framework.record(environment)
    frozen_items = HERE / "registered-items.json"
    scope = {inventory.registration_key(r) for r in inventory.read(frozen_items)["rows"]} if frozen_items.exists() else None
    items = inventory.registered_inventory(ledger, scope=scope)
    serialized = json.dumps(items, indent=2, ensure_ascii=False) + "\n"
    ledger["registered_items"] = {
        "path": frozen_items.relative_to(REPO).as_posix(),
        "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
        "registered": items["registered"], "counts": items["counts"],
    }
    for name, text in {"registered-items.json": serialized,
                       "ledger.json": json.dumps(ledger, indent=2, ensure_ascii=False) + "\n"}.items():
        destination = HERE / name
        if args.write:
            destination.write_text(text, encoding="utf-8")
        else:
            require(destination.read_bytes() == text.encode("utf-8"), f"{name} differs from bound evidence")
    print(ledger["counts"])
    print("Registered regression items:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
