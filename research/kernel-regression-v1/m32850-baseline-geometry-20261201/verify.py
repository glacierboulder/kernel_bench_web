"""Recompute the base-only M32850 diagnostic from the captured files."""

import hashlib
import json
import math
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
GROUP = HERE.parent / "m32850-group-replay-20261201"
ANALYTIC = HERE.parent / "m32850-coverage-20261201"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return {"path": str(path.relative_to(REPO)), "sha256": sha(path)}


def main():
    plan = read(HERE / "plan.json")
    receipts = HERE / "receipts"
    transfers = read(HERE / "receipt-transport.json")
    for name, digest in transfers["sha256"].items():
        assert sha(receipts / name) == digest, name
    formal_baseline = GROUP / "receipts/baseline/formal-result.json"
    formal_reference = GROUP / "receipts/reference/formal-result.json"
    assert sha(formal_baseline) == plan["original_sha256"]["baseline/formal-result.json"]
    assert sha(formal_reference) == plan["reference_formal_receipt_sha256"]

    preflight = read(receipts / "preflight.json")
    assert preflight["build"] == read(GROUP / "receipts/preflight.json")["roles"]["baseline"]
    assert preflight["case_sha256"] == plan["case_sha256"]
    assert preflight["observer_sha256"] == plan["fixed_observer_sha256"]
    assert preflight["expected_input_brep_sha256"] == plan["input_brep_sha256"]
    assert preflight["formal_runs_requested"] == 0
    assert sha(receipts / "generate.tcl") == preflight["input_generator_sha256"]
    assert (receipts / "intersect.tcl").read_text().count("bopcurves f2 f1") == 1
    assert (receipts / "diagnose.tcl").read_text().splitlines() == [
        "source /inputs/generate.tcl", "source /inputs/observe.tcl", "source /inputs/intersect.tcl"]
    for name, digest in plan["input_brep_sha256"].items():
        assert sha(receipts / name) == sha(receipts / ("generated-" + name)) == digest
    assert "before intersection" in (receipts / "input-qualified.txt").read_text()
    previous_libs = GROUP / "receipts/baseline/formal-libraries.json"
    assert sha(previous_libs) == plan["original_sha256"]["baseline/formal-libraries.json"]
    diagnostic_libs = read(receipts / "diagnostic-libraries.json")
    assert sha(receipts / diagnostic_libs["trace"]) == diagnostic_libs["trace_sha256"]
    assert diagnostic_libs["libraries"] == read(previous_libs)["libraries"]
    assert len(diagnostic_libs["libraries"]) == preflight["previous_loaded_library_count_verified"]
    reader_libs = read(receipts / "reader-libraries.json")
    assert sha(receipts / reader_libs["trace"]) == reader_libs["trace_sha256"]
    matching = diagnostic_libs["libraries"]
    assert all(matching[name] == digest for name, digest in reader_libs["libraries"].items()
               if name.startswith("/workspace/build/") and name in matching)
    measured = read(receipts / "result.json")
    assert measured["diagnostic_intersection_calls"] == plan["diagnostic_intersection_calls_allowed"] == 1
    assert measured["new_formal_scoring_calls"] == measured["new_reference_calls"] == 0
    assert measured["source_tree_sha256"] == preflight["build"]["tree_sha256"]

    geometry = runpy.run_path(str(ANALYTIC / "verify_coverage.py"))
    faces, details = geometry["read_measurements"](receipts / "geometry.txt")
    independent_faces, _ = geometry["read_measurements"](ANALYTIC / "archived/reference/geometry.txt")
    assert independent_faces == faces
    expected, radius, _, _ = geometry["analytic_domain"](independent_faces)
    curves = [geometry["draw_arc"](receipts / (name + ".draw"), item) for name, item in details.items()]
    assert len(curves) == measured["curve_count"] == 3
    branches = geometry["assess"](curves, expected, radius)
    failed = {name: branch["status"] for name, branch in branches.items() if branch["status"] != "PASS"}
    assert failed == {"same_negative_x": "MISSING"}
    old_reference = read(GROUP / "result-summary.json")["roles"]["reference"]
    assert old_reference["branches"]["same_negative_x"]["matches"][0]["draw_curve"] == "c_4"
    missing = expected["same_negative_x"]
    witness = geometry["point"](missing.center, missing.sine, missing.cosine, missing.domain[0] / 2)
    max_bound = max(row["matches"][0]["continuous_bidirectional_distance_bound"]
                    for row in branches.values() if row["status"] == "PASS")
    lower_bound = math.sqrt(2)*abs(witness[0] - missing.center[0]) - max_bound - geometry["ROUNDING"]
    assert lower_bound > geometry["POSITION_LIMIT"]
    result = {
        "suite": "NG-05T-v1-checks@1", "checkpoint": "mantis-32850-regression",
        "baseline_geometry_status": "BASELINE_GEOMETRY_FAILED",
        "diagnostic_scope": "one unscored baseline call with two prequalified generated faces",
        "source_tree_sha256": measured["source_tree_sha256"], "position_limit": geometry["POSITION_LIMIT"],
        "reported_tolerance": measured["reported_tolerance"], "branches": branches,
        "missed_reference_branch": "same_negative_x", "existing_reference_curve": "c_4",
        "missing_witness_point": witness, "minimum_distance_to_baseline_curves_lower_bound": lower_bound,
        "actual_formal_baseline_library_hashes_matched": len(matching),
        "formal_baseline": pin(formal_baseline), "formal_reference": pin(formal_reference),
        "geometry_receipt": pin(receipts / "geometry.txt"), "libraries_receipt": pin(receipts / "diagnostic-libraries.json"),
        "receipt_transport": pin(HERE / "receipt-transport.json"), "formal_score_updated": False,
        "new_formal_scoring_calls": 0, "new_reference_calls": 0, "new_model_calls": 0,
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
