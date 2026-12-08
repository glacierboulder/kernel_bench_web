"""Validate the independent synthetic offset section as exact line intervals."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks" / "occt"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def record(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reference(box, plane):
    z = Fraction(plane["base_z"]) + Fraction(plane["offset"])
    xmin, xmax = box["x"]
    ymin, ymax = box["y"]
    margin_z = min(z - box["z"][0], box["z"][1] - z)
    margin_xy = min(box[axis][0] - plane[axis][0] for axis in ("x", "y"))
    margin_xy = min(margin_xy, *(plane[axis][1] - box[axis][1] for axis in ("x", "y")))
    require(z != plane["base_z"] and margin_z > 0 and margin_xy > 0 and xmax > xmin and ymax > ymin,
            "control must cut the body interior with a finite plane extending beyond it")
    return {
        "z": z,
        "corners": ((xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)),
        "spans": {
            "y_min": (0, ymin, xmin, xmax),
            "x_max": (1, xmax, ymin, ymax),
            "y_max": (0, ymax, xmin, xmax),
            "x_min": (1, xmin, ymin, ymax),
        },
        "min_cap_clearance": margin_z,
        "min_plane_margin": margin_xy,
        "perimeter": 2 * (xmax - xmin + ymax - ymin),
        "enclosed_area": (xmax - xmin) * (ymax - ymin),
    }


def examine(raw, fixture, target):
    shift = tuple(map(Fraction, fixture.get("translation", (0, 0, 0))))
    vertices = {key: tuple(Fraction(x) + d for x, d in zip(coords, shift))
                for key, coords in (raw["vertices"] | fixture.get("add_vertices", {})).items()}
    edges = fixture.get("edges", raw["edges"])
    pieces_by_side = {edge: [] for edge in target["spans"]}
    total = Fraction(0)
    off_plane = off_support = False
    for u, v in edges:
        a, b = vertices[u], vertices[v]
        require(a[2] == b[2] and sum(a[k] == b[k] for k in (0, 1)) == 1, "expected finite axis-aligned edge")
        total += abs(a[0]-b[0]) + abs(a[1]-b[1])
        if a[2] != target["z"]:
            off_plane = True
            continue
        for side, (axis, fixed, _, _) in target["spans"].items():
            if a[1-axis] == b[1-axis] == fixed:
                segment = (a[axis], b[axis], u, v) if a[axis] < b[axis] else (b[axis], a[axis], v, u)
                pieces_by_side[side].append(segment)
                break
        else:
            off_support = True

    intervals = {side: [[str(lo), str(hi)] for lo, hi, _, _ in sorted(segments)]
                 for side, segments in pieces_by_side.items()}
    evidence = {"length": str(total), "edge_count": len(edges), "support_intervals": intervals}
    if off_plane:
        return "wrong_plane", evidence
    if off_support:
        return "wrong_support", evidence

    end_vertices = {p: set() for p in target["corners"]}
    for side, (axis, fixed, low, high) in target["spans"].items():
        segments = sorted(pieces_by_side[side])
        cursor, prior_end = low, None
        for a, b, u, v in segments:
            if a < low or b > high:
                return "outside_trim", evidence
            if a != cursor:
                return ("incomplete_coverage" if a > cursor else "overlapping_coverage"), evidence
            if prior_end is not None and u != prior_end:
                return "disconnected", evidence
            cursor, prior_end = b, v
        if cursor != high:
            return "incomplete_coverage", evidence
        for coordinate, vertex in ((low, segments[0][2]), (high, segments[-1][3])):
            corner = (coordinate, fixed) if axis == 0 else (fixed, coordinate)
            end_vertices[corner].add(vertex)
    return ("pass" if all(len(ids) == 1 for ids in end_vertices.values()) else "disconnected"), evidence


def run_audit():
    plan_path = HERE / "offset-section-controls.json"
    preflight_path = HERE / "build-preflight.json"
    plan, preflight = load(plan_path), load(preflight_path)
    lock, = [x for x in load(BUNDLE / "sources.lock.json")["sources"] if x["source_id"] == plan["source_id"]]
    require(all(lock[key] == preflight[key] for key in ("source_id", "toolchain"))
            and lock["commit"] == preflight["source_commit"]
            and lock["materialized_tree_sha256"] == preflight["source_tree_sha256"], "source identity changed")
    catalog = load(BUNDLE / "catalog.json")
    entries = [x for x in catalog["evaluation_suites"] if "28366" in x["id"]]
    v2, = [x for x in entries if x["id"] == "occt-28366-suite" and x["version"] == "2"]
    suite_path = BUNDLE / v2["path"]
    suite = load(suite_path)
    require(suite["source_ids"] == [lock["source_id"]] and len(suite["checkpoints"]) == 6
            and any(c["id"] == "offset_section" for c in suite["checkpoints"]), "v2 identity or scope changed")
    require(preflight["formal_executions"] == 0 and preflight["formal_receipt"] is None,
            "analytic record cannot claim execution")
    ledger_path = HERE.parent / "rollout-v42/ledger.json"
    items_path = HERE.parent / "rollout-v42/registered-items.json"
    items = load(items_path)
    old_status, = [item["status"] for item in items["rows"]
                   if item["suite"] == "occt-28366-suite@2" and item["checkpoint"] == "offset_section"]
    target = reference(plan["box"], plan["plane"])
    results = {}
    for name, fixture in plan["controls"].items():
        verdict, measured = examine(plan["base_output"], fixture, target)
        require(verdict == fixture["expected"] and Fraction(measured["length"]) == fixture["length"],
                f"{name}: unexpected geometric result or length")
        results[name] = {"verdict": verdict, **measured}
    return {
        "scope": "ANALYTIC_ONLY",
        "reference": {**target, "z": str(target["z"]), "min_cap_clearance": str(target["min_cap_clearance"]),
                      "min_plane_margin": str(target["min_plane_margin"])},
        "controls": results,
        "old_v2": {"status": old_status, "suite": record(suite_path)},
        "evidence": {"draft": record(plan_path), "preflight": record(preflight_path),
                     "versions": record(ledger_path), "registered_items": record(items_path)},
        "counts": {"versions": load(ledger_path)["counts"], "registered": items["registered"], "items": items["counts"]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    result = run_audit()
    destination = HERE / "analytic-results.json"
    data = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    if parser.parse_args().write:
        destination.write_bytes(data)
    else:
        require(destination.read_bytes() == data, "analytic results differ from frozen inputs")
    for name, item in result["controls"].items():
        print(name, item["verdict"], "length=" + item["length"])
    print(result["counts"])


if __name__ == "__main__":
    main()
