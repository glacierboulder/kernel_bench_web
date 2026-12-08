"""Reconcile finite cylinder and box Section checks with their locked formal receipts."""

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v39"
CASES = "evaluation/cases/version-regressions"
SUPPORT = [f"{CASES}/2/case-evidence.hxx", f"{CASES}/7/straight-section.hxx"]
SPECS = {
    "23178": {
        "source": "occt70-23178-b-fe4fc02d7b90",
        "case_paths": [f"{CASES}/7/m23178-finite-cylinder-section.cxx", *SUPPORT],
        "specialist": "finite-cylinder-section",
        "verdicts": {
            "native-separated": "pass", "native-intersecting": "pass", "analytic-intersecting": "pass",
            "false-intersection": "unexpected_intersection", "missing-branch": "incomplete_coverage",
            "truncated": "incomplete_coverage",
        },
    },
    "27032": {
        "source": "occt70-27032-b-7d835040071b",
        "case_paths": [f"{CASES}/7/m27032-box-section.cxx", *SUPPORT],
        "specialist": "box-section",
        "verdicts": {
            "native": "pass", "analytic": "pass", "subdivided": "pass", "shifted": "wrong_support",
            "interior-gap": "incomplete_coverage", "missing-end": "incomplete_coverage", "unjoined": "disconnected",
        },
    },
}

_previous_spec = importlib.util.spec_from_file_location("coverage_v39", PREVIOUS / "verify_coverage.py")
previous = importlib.util.module_from_spec(_previous_spec)
_previous_spec.loader.exec_module(previous)
framework, inventory = previous.framework, previous.inventory
require, close = previous.require, previous.close


def coordinates(text):
    return tuple(map(float, text.split(",")))


def measures(trace, *, edges_to_expect=True):
    match = re.search(r"^section faces=(\d+) edges=(\d+) vertices=(\d+) length=(\S+)$", trace, re.M)
    require(match is not None, "section topology and length not recorded")
    faces, num_edges, vertices = map(int, match.groups()[:3])
    edges = [(coordinates(a), coordinates(b)) for a, b in re.findall(r"^edge (\S+) (\S+)$", trace, re.M)]
    require(faces == 0 and (not edges_to_expect or len(edges) == num_edges), "unexpected Section topology")
    return {"edges": num_edges, "vertices": vertices, "length": float(match[4]), "endpoints": edges}


def check_spans(observed, expected):
    """Use full parameter intervals of straight segments, in either orientation."""
    intervals = [[] for _ in expected]
    for points in observed["endpoints"]:
        for i, (a, b) in enumerate(expected):
            axis, = [axis for axis in range(3) if abs(a[axis] - b[axis]) > 1e-7]
            if all(close(point[k], a[k]) for point in points for k in range(3) if k != axis):
                low, high = sorted(point[axis] for point in points)
                if high - low > 1e-7:
                    intervals[i].append((low, high))
                    break
        else:
            raise ValueError(f"segment has no analytic support: {points}")
    for (a, b), coverage in zip(expected, intervals):
        axis, = [axis for axis in range(3) if abs(a[axis] - b[axis]) > 1e-7]
        left, right = sorted((a[axis], b[axis]))
        for low, high in sorted(coverage):
            require(close(low, left), f"gap or overlap at {left}: {coverage}")
            left = high
        require(close(left, right), f"incorrect end of coverage: {left} vs {right}")


def check_fault(observed, *, vertices, length, endpoints):
    require(observed["vertices"] == vertices and close(observed["length"], length), "wrong negative-control shape")
    remaining = list(observed["endpoints"])
    for a, b in endpoints:
        found = next((i for i, (c, d) in enumerate(remaining) if
                      (math.dist(a, c) <= 1e-7 and math.dist(b, d) <= 1e-7) or
                      (math.dist(a, d) <= 1e-7 and math.dist(b, c) <= 1e-7)), None)
        require(found is not None, f"missing negative-control segment {a}, {b}")
        remaining.pop(found)
    require(not remaining, "additional segments in the negative control")


def cylinder_metrics(output, traces):
    bounds = {"first": (0, (0, 4)), "separated": (2, (7, 10)), "intersecting": (2, (1, 6))}
    inputs = {}
    for name, origin, axis, radius, uv, tolerance in re.findall(
        r"^cylinder (\S+) origin=(\S+) axis=(\S+) radius=(\S+) uv=(\S+) tolerance=(\S+)$", output, re.M
    ):
        x, (low, high) = bounds[name]
        position = coordinates(origin)
        direction = coordinates(axis)
        limits = coordinates(uv)
        require(position == (x, 0, 0) and direction == (0, 0, 1) and close(float(radius), 2)
                and all(close(a, b) for a, b in zip(limits, (0, math.tau, low, high))),
                f"{name}: wrong finite input cylinder")
        inputs[name] = {"origin": position, "axis": direction, "radius": float(radius), "uv": limits,
                        "face_tolerance": float(tolerance)}
    require(inputs.keys() == bounds.keys(), "missing finite input cylinder")
    a, b, c = (inputs[name] for name in ("first", "separated", "intersecting"))
    gap = b["uv"][2] - a["uv"][3]
    require(close(gap, 3) and gap > a["face_tolerance"] + b["face_tolerance"], "separation is unverified")
    low, high = max(a["uv"][2], c["uv"][2]), min(a["uv"][3], c["uv"][3])
    midpoint = (a["origin"][0] + c["origin"][0]) / 2
    radius = a["radius"]
    y = math.sqrt(radius**2 - midpoint**2)
    expected = [((midpoint, branch, low), (midpoint, branch, high)) for branch in (-y, y)]
    results = {role: measures(trace, edges_to_expect=role != "false-intersection") for role, trace in traces.items()}
    empty = results["native-separated"]
    require(empty["edges"] == empty["vertices"] == 0 and close(empty["length"], 0), "separated Section is nonempty")
    ghost = results["false-intersection"]
    require(ghost["edges"] == 1 and ghost["vertices"] == 2 and close(ghost["length"], 3),
            "false intersection is not present in the recorded geometry")
    for role in ("native-intersecting", "analytic-intersecting"):
        check_spans(results[role], expected)
        require(close(results[role]["length"], 6), f"{role}: unverified total section length")
    check_fault(results["missing-branch"], vertices=2, length=3, endpoints=expected[:1])
    shortened = [expected[0], (expected[1][0], (midpoint, y, 3.75))]
    check_fault(results["truncated"], vertices=4, length=5.75, endpoints=shortened)
    return {"inputs": inputs, "minimum_gap": gap, "analytic_spans": expected, "roles": results}


def box_metrics(output, traces):
    boxes = {name: (coordinates(low), coordinates(high)) for name, low, high in re.findall(
        r"^box (\S+) vertices=8 low=(\S+) high=(\S+)$", output, re.M)}
    require(boxes == {"first": ((0, -3, -3), (4, 3, 3)), "second": ((2, -1, -2), (6, 2, 1))},
            "the measured operand boxes do not match the analytic construction")
    a, b = boxes["first"], boxes["second"]
    require(a[0][0] < b[0][0] < a[1][0] < b[1][0] and all(
        a[0][i] < b[0][i] < b[1][i] < a[1][i] for i in (1, 2)), "unable to derive one rectangular intersection")
    x = a[1][0]
    y0, y1 = b[0][1], b[1][1]
    z0, z1 = b[0][2], b[1][2]
    p, q, r, s = (x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)
    expected = [(p, q), (q, r), (r, s), (s, p)]
    results = {role: measures(trace) for role, trace in traces.items()}
    for role in ("native", "analytic", "subdivided"):
        check_spans(results[role], expected)
        require(close(results[role]["length"], 12), f"{role}: unverified total section length")
    require(results["subdivided"]["edges"] == results["subdivided"]["vertices"] == 5, "missing joined subdivision")
    shift = [((x + 0.25, a[1], a[2]), (x + 0.25, b[1], b[2])) for a, b in expected]
    check_fault(results["shifted"], vertices=4, length=12, endpoints=shift)
    gap = [(p, (x, 0, z0)), ((x, 1, z0), q), *expected[1:]]
    check_fault(results["interior-gap"], vertices=6, length=11, endpoints=gap)
    missing = [(p, (x, 1.75, z0)), *expected[1:]]
    check_fault(results["missing-end"], vertices=5, length=11.75, endpoints=missing)
    mid = (x, 0.5, z0)
    check_fault(results["unjoined"], vertices=6, length=12, endpoints=[(p, mid), (mid, q), *expected[1:]])
    return {"inputs": boxes, "analytic_spans": expected, "roles": results}


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    output = result["result"]["output_tail"]
    verdicts, traces = framework.parse_trace(output, spec)
    return verdicts, (cylinder_metrics if issue == "23178" else box_metrics)(output, traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = framework.build_ledger(previous_path=PREVIOUS / "ledger.json", specs=SPECS,
                                   evidence_root=HERE, measure=verify_geometry)
    environment = HERE / "receipts/environment.txt"
    if environment.is_file():
        content = environment.read_text()
        require(all(marker in content for marker in ("supervisor_arch=aarch64", "runtime_arch=x86_64",
                                                     "13.3.0", "Tcl=8.6", "bubblewrap")),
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
