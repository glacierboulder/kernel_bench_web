"""Validate ordinary analytic controls and carry forward the two coverage ledgers."""
import argparse
import hashlib
import importlib.util
import json
from fractions import Fraction
from math import isqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v41"
prior_spec = importlib.util.spec_from_file_location("prior_section_drafts", PREVIOUS / "verify_drafts.py")
prior = importlib.util.module_from_spec(prior_spec)
prior_spec.loader.exec_module(prior)
read, record, require = prior.read, prior.record, prior.require


def uv_residual_squared(uv, radial, height, radius, z):
    # For the modeled constant latitudes and unit rates, the longitude
    # difference and the resulting 3-D error are constant along the whole arc.
    require(uv["u_rate"] == 1, "reference assumes equal angular rates")
    phase = Fraction(uv["u_phase_turns"]) % 1
    cos_by_phase = {Fraction(0): 1, Fraction(1, 4): 0}
    require(phase in cos_by_phase, "control phase lacks an exact cosine reference")
    return radial**2 + radius**2 - 2 * radial * radius * cos_by_phase[phase] + (height - z)**2


def check_circle(candidate):
    sphere, cylinder = candidate["sphere"], candidate["cylinder"]
    require(sphere["center"] == cylinder["origin"] == [0, 0, 0] and cylinder["axis"] == [0, 0, 1],
            "analytic reference requires a vertical axis through the origin")
    require(candidate["angular_basis"] == {"u_zero": [1, 0, 0], "positive_quarter_turn": [0, 1, 0]},
            "analytic reference assumes a common angular basis")
    sphere_radius, radius = sphere["radius"], cylinder["radius"]
    require(0 < radius < sphere_radius, "sphere-cylinder intersection is degenerate")
    square = sphere_radius**2 - radius**2
    z = isqrt(square)
    require(z > 0 and z*z == square, "expected a regular latitude with exact rational coordinates")
    low, high = map(Fraction, cylinder["z"])
    require(low < z < high and not low <= -z <= high, "finite cylinder must select one complete circle")
    center = [0, 0, z]
    results = {}
    for role, spec in candidate["controls"].items():
        shape = candidate["regular_output"] | spec["replace"]
        start, end = map(Fraction, shape["angle_turns"])
        coverage = end - start
        require(0 < coverage <= 1, f"{role}: invalid angle range")
        sphere_uv, cylinder_uv = shape["sphere_uv"], shape["cylinder_uv"]
        sin_v, cos_v = Fraction(sphere_uv["sin_v"]), Fraction(sphere_uv["cos_v"])
        require(cos_v > 0 and sin_v**2 + cos_v**2 == 1, f"{role}: invalid spherical UV")
        spatial_pass = (shape["center"] == center and shape["normal"] == [0, 0, 1] and shape["radius"] == radius)
        uv_errors = None
        if not spatial_pass:
            verdict = "wrong_circle_position"
        else:
            sphere_error = uv_residual_squared(sphere_uv, sphere_radius*cos_v, sphere_radius*sin_v, radius, z)
            cylinder_error = uv_residual_squared(cylinder_uv, radius, Fraction(cylinder_uv["v"]), radius, z)
            uv_errors = {"sphere": str(sphere_error), "cylinder": str(cylinder_error)}
            if coverage != 1:
                verdict = "incomplete_circle"
            elif sphere_error != 0:
                verdict = "wrong_sphere_uv"
            elif cylinder_error != 0:
                verdict = "wrong_cylinder_uv"
            else:
                verdict = "pass"
        require(verdict == spec["expected"], f"{role}: {verdict} differs from expected {spec['expected']}")
        results[role] = {"verdict": verdict, "center": shape["center"], "radius": shape["radius"],
                         "covered_turns": str(coverage), "uv_squared_error": uv_errors}
    return {"center": center, "radius": radius, "length": "6*pi",
            "sphere_latitude_sin_cos": [str(Fraction(z, sphere_radius)), str(Fraction(radius, sphere_radius))],
            "meridian_radius": radius, "controls": results}


def check_segment(candidate):
    xy, xz = candidate["xy_face"], candidate["xz_face"]
    y, z = xz["y"], xy["z"]
    require(xy["y"][0] < y < xy["y"][1] and xz["z"][0] < z < xz["z"][1],
            "planes must meet in the interior of each transverse interval")
    low, high = max(xy["x"][0], xz["x"][0]), min(xy["x"][1], xz["x"][1])
    require(low < high, "finite section is empty")
    results = {}
    for role, spec in candidate["controls"].items():
        points = {v: (Fraction(x), Fraction(py)-y, Fraction(pz)-z)
                  for v, (x, py, pz) in spec["points"].items()}
        segments = []
        for a, b in spec["edges"]:
            first, last = points[a], points[b]
            require(first[0] != last[0] and first[1:] == last[1:], f"{role}: expected an ordinary straight X edge")
            segments.append((first, last, a, b) if first[0] < last[0] else (last, first, b, a))
        length, verdict = prior.measure(low, high, segments)
        require(verdict == spec["expected"], f"{role}: {verdict} differs from expected {spec['expected']}")
        results[role] = {"verdict": verdict, "length": str(length),
                         "x_intervals": [[str(a[0]), str(b[0])] for a, b, _, _ in sorted(segments)]}
    return {"endpoints": [[low, y, z], [high, y, z]], "length": high-low, "controls": results}


def reconcile():
    plan_path, preflight_path = HERE / "candidate-controls.json", HERE / "build-preflight.json"
    plan, preflight = read(plan_path), read(preflight_path)
    ledger_path, items_path = PREVIOUS / "ledger.json", PREVIOUS / "registered-items.json"
    ledger, items = read(ledger_path), read(items_path)
    lock_path = REPO / "benchmarks/occt/sources.lock.json"
    require(record(lock_path) == ledger["source_lock"], "source-lock drift")
    locks = {src["source_id"]: src for src in read(lock_path)["sources"]}
    by_source = {row["source_id"]: row for row in ledger["rows"]}
    require(set(locks) == set(by_source) and len(ledger["rows"]) == len(locks) == 55, "source inventory drift")
    require(preflight["local"]["matching_builds"] == preflight["ws01"]["matching_cmake_caches"]
            == preflight["ws01"]["matching_source_receipts"] == 0, "review the matching build before adding a blocker")
    require({spec["source_id"] for spec in plan["candidates"].values()} == set(preflight["locked_identities"]),
            "unexpected preflight scope")
    registered = {(row["source_id"], row["suite"], row["checkpoint"]): row for row in items["rows"]}
    evidence = {"protocol": "analytic_controls_only", "results": {}}
    checks = {"27431": check_circle, "28492": check_segment}
    for issue, spec in plan["candidates"].items():
        source = spec["source_id"]
        row, locked = by_source[source], locks[source]
        require(all(row[key] == locked[key] for key in ("commit", "materialized_tree_sha256", "toolchain")),
                f"M{issue}: lock or toolchain mismatch")
        require(row["specialist"] == row["common_six"] == "NOT_RUN" and "latest_attempt" not in row,
                f"M{issue}: unexpected prior status")
        original = registered[source, spec["registered_suite"], spec["registered_checkpoint"]]
        require(original["status"] == "NOT_RUN", f"M{issue}: original registered status drift")
        evidence["results"][issue] = checks[issue](spec)
        row["latest_attempt"] = {
            "status": "BLOCKED", "reason": "no_verified_existing_locked_build",
            "specialist": "NOT_RUN", "same_build_common_six": "NOT_RUN",
            "candidate_suite": spec["proposed_suite"], "registered": False,
            "preflight": record(preflight_path), "candidate_controls": record(plan_path),
        }
        items["blocked_proposals"].append({
            "source_id": source, "candidate_suite": spec["proposed_suite"], "status": "BLOCKED",
            "registered": False, "related_registered_item": {
                key: original[key] for key in ("suite", "checkpoint", "status")
            }, "evidence": record(preflight_path),
        })
    ledger["previous"] = record(ledger_path)
    items["previous"] = record(items_path)
    blocked = sum(row.get("latest_attempt", {}).get("status") == "BLOCKED" for row in ledger["rows"])
    require(blocked == len(items["blocked_proposals"]), "inconsistent blocked-item count")
    ledger["counts"]["blocked_not_run"] = blocked
    return evidence, items, ledger


def serialize(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    evidence, items, ledger = reconcile()
    item_path = HERE / "registered-items.json"
    item_bytes = serialize(items)
    ledger["registered_items"] = {"path": item_path.relative_to(REPO).as_posix(),
                                 "sha256": hashlib.sha256(item_bytes).hexdigest(),
                                 "registered": items["registered"], "counts": items["counts"]}
    for path, content in ((item_path, item_bytes), (HERE / "ledger.json", serialize(ledger)),
                          (HERE / "analytic-checks.json", serialize(evidence))):
        if args.write:
            path.write_bytes(content)
        else:
            require(path.read_bytes() == content, f"{path.name} differs from local evidence")
    for issue, result in evidence["results"].items():
        print(f"M{issue} analytic: " + ", ".join(f"{role}={data['verdict']}" for role, data in result["controls"].items()))
    print("Locked versions:", ledger["counts"])
    print("Registered checks:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
