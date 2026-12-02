"""Bind the new group receipts to their inputs, library traces, and four-branch audit."""

import hashlib
import json
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
EARLIER = HERE.parent / "m32850-coverage-20261201"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {"path": str(path.relative_to(REPO)), "sha256": sha(path)}


def main():
    projection = read(HERE / "projection.json")
    archived = read(EARLIER / "input-manifest.json")
    bundle = HERE / "receipts"
    transfer = read(HERE / "receipt-transport.json")
    for name, digest in transfer["sha256"].items():
        assert sha(bundle / name) == digest, name
    preflight = read(bundle / "preflight.json")
    assert preflight["projection_sha256"] == sha(HERE / "projection.json")
    corrected = read(HERE / "reference-observer-check.json")
    variant = {name: digest for digest, name in (
        line.split() for line in (bundle / "observer-variant.txt").read_text().splitlines())}
    assert variant == {"projection.json": sha(HERE / "projection.json"), "preflight.json": sha(bundle / "preflight.json"),
                       "inputs/observe.tcl": sha(HERE / "inputs/observe-reference.tcl")}
    assert variant["inputs/observe.tcl"] == corrected["corrected_observer_sha256"]
    case = REPO / projection["selected_case"]["path"]
    assert sha(case) == projection["selected_case"]["sha256"] == archived["case"]["sha256"]
    analytic = runpy.run_path(str(EARLIER / "verify_coverage.py"))
    old_reference, _ = analytic["read_measurements"](EARLIER / "archived/reference/geometry.txt")
    expected, radius, _, _ = analytic["analytic_domain"](old_reference)
    roles = {}
    for role in ("baseline", "reference"):
        folder = bundle / role
        execution = read(folder / "formal-result.json")
        launch = read(folder / "formal-started.json")
        libraries = read(folder / "formal-libraries.json")
        assert launch["preflight_sha256"] == sha(bundle / "preflight.json")
        assert launch["case_sha256"] == execution["result"]["case_sha256"] == sha(case)
        assert execution["result"]["adapter_sha256"] == projection["official_adapter"]["sha256"]
        assert execution["suite"] == projection["suite"]
        assert execution["id"] == projection["checkpoint"]
        assert preflight["roles"][role]["tree_sha256"] == archived["roles"][role]["locked_tree_sha256"]
        assert sha(folder / libraries["trace"]) == libraries["trace_sha256"]
        raw = execution["result"]["raw_result"]
        assert not raw["timed_out"] and not raw["infrastructure_tcl_error"] and not raw["occt_error_detected"]
        common = {"formal_status_unchanged": execution["status"], "formal_executions": 1,
                  "assertions_passed": raw["assertions"] - raw["failed_assertions"],
                  "assertions_total": raw["assertions"], "observed_source_tree": preflight["roles"][role]["tree_sha256"],
                  "formal_receipt": pin(folder / "formal-result.json"),
                  "loaded_libraries": pin(folder / "formal-libraries.json")}
        if role == "baseline":
            assert not execution["passed"] and raw["failed_assertions"] == 1 and raw["expected_oracle_error"]
            assert "reversed operand order retains four branches" in raw["stderr_tail"]
            curve_ids = re.findall(r"label=\{(c_\d+) positive finite length\}", raw["stdout_tail"])
            assert curve_ids == ["c_1", "c_2", "c_3"]
            error = folder / "observation-error.txt"
            assert "f1 is not a Draw variable" in error.read_text()
            assert not list(folder.glob("*.draw")) and not (folder / "geometry.txt").exists()
            roles[role] = {**common, "status": "BASELINE_GEOMETRY_FAILED_BY_REGISTERED_COUNT",
                           "curve_lengths_reported": len(curve_ids), "independent_geometry_status": "INCONCLUSIVE",
                           "capture_failure": pin(error)}
            continue

        result = read(folder / "result.json")
        reader = read(folder / "reader-libraries.json")
        assert result["formal_executions"] == 1
        assert result["observed_source_tree"] == preflight["roles"][role]["tree_sha256"]
        for name, digest in result["sha256"].items():
            assert sha(folder / name) == digest, name
        assert sha(folder / reader["trace"]) == reader["trace_sha256"]
        assert all(libraries["libraries"][name] == digest for name, digest in reader["libraries"].items()
                   if name.startswith("/workspace/build/") and name in libraries["libraries"])

        faces, measured = analytic["read_measurements"](folder / "geometry.txt")
        assert faces == old_reference, "captured cylinders differ from the independently qualified inputs"
        curves = [analytic["draw_arc"](folder / (name + ".draw"), curve) for name, curve in measured.items()]
        assert len(curves) == result["curve_count"]
        checks = analytic["assess"](curves, expected, radius)
        failures = {branch: check["status"] for branch, check in checks.items() if check["status"] != "PASS"}
        assert not failures and execution["passed"] and raw["assertions"] == 7
        roles[role] = {
            **common, "status": "PASS", "independent_geometry_status": "PASS",
            "observed_curve_count": len(curves),
            "reported_tolerance": result["reported_tolerance"], "branches": checks,
            "archived_input_brep_bytes_match": {name: sha(folder / name) == archived["roles"][role]["files"][name]["sha256"]
                                                for name in ("f1.brep", "f2.brep")},
            "geometry_measurements": pin(folder / "geometry.txt"),
        }
    payload = {
        "source_id": projection["source_lock"]["source_id"], "suite": projection["suite"],
        "checkpoint": projection["checkpoint"], "position_limit": analytic["POSITION_LIMIT"],
        "excluded_checkpoint_ids": projection["excluded_checkpoint_ids"],
        "input": projection["generated_input"], "roles": roles,
        "registered_scores_unchanged": True, "model_calls": 0,
        "transport": pin(HERE / "receipt-transport.json"),
        "locked_builds": pin(bundle / "preflight.json"),
    }
    print(json.dumps(payload, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
