"""Check the saved finite line against the independent two-plane intersection."""

import hashlib
import json
import math
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ARCHIVE = HERE.parent / "rollout-v62/receipts"
OFFLINE = HERE.parent / "m25102-section-offline-20261201"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": sha(path)}


def endpoint_error(left, right):
    return min(max(math.dist(a, b) for a, b in zip(left, direction))
               for direction in (right, right[::-1]))


def check_segment(value, expected, limit):
    assert value["curve_type"] == "Line"
    start, end = value["parameter_range"]
    assert math.isfinite(start) and math.isfinite(end) and start < end
    origin, direction = value["support_origin"], value["support_direction"]
    assert abs(math.hypot(*direction) - 1) <= limit
    endpoints = value["curve_endpoints"]
    vertices = value["topological_vertices"]
    technical = [[a + t*b for a, b in zip(origin, direction)] for t in (start, end)]
    affine_fit = max(math.dist(a, b) for a, b in zip(endpoints, technical))
    support_error = max(math.hypot(p[1], p[2]) for p in endpoints)
    vertices_error = endpoint_error(vertices, endpoints)
    # The affine bijection between the two closed line segments has a
    # convex distance function, bounded by its larger endpoint distance.
    distance_bound = endpoint_error(endpoints, expected)
    x_domain = sorted(p[0] for p in endpoints)
    valid = (value["valid"] and value["edge_count"] == 1 and value["vertex_count"] == 2
             and max(affine_fit, support_error, vertices_error, distance_bound) <= limit)
    return {"status": "PASS" if valid else "FAIL", "measured_x_interval": x_domain,
            "affine_endpoint_fit_error": affine_fit, "max_support_error": support_error,
            "max_curve_endpoint_error": distance_bound, "max_vertex_to_curve_endpoint_error": vertices_error,
            "continuous_bidirectional_distance_upper_bound": distance_bound}


def main():
    records = HERE / "receipts"
    transport = read(HERE / "receipt-transport.json")
    for name, digest in transport["sha256"].items():
        assert sha(records / name) == digest, name
    plan = read(HERE / "plan.json")
    preflight = read(records / "preflight.json")
    assert preflight["plan_sha256"] == sha(HERE / "plan.json")
    assert sha(ARCHIVE / "25102-receipt.json") == preflight["original_receipt_sha256"] == plan["archive_receipt_sha256"]
    assert sha(ARCHIVE / "build.json") == plan["archive_build_sha256"]
    build = read(ARCHIVE / "build.json")
    assert preflight["source"] == plan["source_lock"] == build["source"]
    assert preflight["source_tree_sha256"] == build["source_tree_sha256"]
    assert preflight["binary_count"] == len(build["binaries_sha256"]) == 24
    scope = read(OFFLINE / "result-summary.json")
    original = REPO / scope["frozen_case_geometry"]["path"]
    assert sha(original) == plan["case_sha256"] == scope["frozen_case_geometry"]["sha256"]
    assert runpy.run_path(str(HERE / "capture.py"))["generated_program"](original) == (records / "capture.tcl").read_text()
    assert read(records / "capture-started.json") == {"formal_scoring":False,"section_calls_requested":1}
    assert all(item["section_calls"] == 0 for item in read(records / "preparation-attempts.json"))
    assert read(records / "draw-process.json")["stdout"].splitlines().count("CAPTURED_SECTION") == 1
    for role in ("draw", "reader"):
        evidence = read(records / (role + "-libraries.json"))
        assert sha(records / evidence["trace"]) == evidence["trace_sha256"]
        tk = {Path(name).name.split(".so")[0]: digest for name, digest in evidence["libraries"].items()
              if name.startswith("/workspace/build/lin64/clang/lib/")}
        assert tk and all(build["binaries_sha256"]["lin64/clang/lib/"+name+".so"] == digest
                          for name, digest in tk.items())
    geometry = read(records / "geometry.json")
    expected = scope["independent_expected_intersection"]["endpoint_coordinates"]
    limit = plan["diagnostic_distance_limit"]
    actual = check_segment(geometry, expected, limit)
    assert actual["status"] == "PASS"
    wrong = scope["analytic_controls"]["equal_length_wrong_direction"]
    negative = check_segment({**geometry, "support_origin":[0,0,0], "support_direction":[0,1,0],
                              "parameter_range":[-5,5], "curve_endpoints":wrong["endpoints"],
                              "topological_vertices":wrong["endpoints"]}, expected, limit)
    assert negative["status"] == "FAIL"
    result = {"source_id": scope["source_id"], "suite": scope["suite"], "checkpoint": scope["checkpoint"],
              "diagnostic_status":"PASS", "section_calls":1, "formal_scoring_calls":0,
              "original_score":scope["formal_replay"], "diagnostic_distance_limit":limit,
              "geometry":geometry, "independent_checks":actual,
              "analytic_wrong_direction_control":negative, "negative_sent_to_kernel":False,
              "saved_brep":pin(records / "result.brep"),"receipt_transport":pin(HERE / "receipt-transport.json")}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
