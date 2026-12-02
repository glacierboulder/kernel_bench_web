"""Check analytic Section drafts and reconcile the blocked rollout with v40."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v40"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def record(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reference(candidate):
    spans = []
    for xy in candidate["xy_rectangles"]:
        for xz in candidate["xz_rectangles"]:
            if xy["y"][0] <= 0 <= xy["y"][1] and xz["z"][0] <= 0 <= xz["z"][1]:
                low, high = max(xy["x"][0], xz["x"][0]), min(xy["x"][1], xz["x"][1])
                if low < high:
                    spans.append((low, high))
    require(spans, "no regular intersection")
    ordered = sorted(spans)
    low, high = ordered[0]
    for start, end in ordered[1:]:
        require(start <= high, "disconnected analytic reference")
        high = max(high, end)
    return low, high, ordered


def measure(low, high, segments):
    length = sum(abs(a[0] - b[0]) for a, b, _, _ in segments)
    supports = [point[1:] == (0, 0) for a, b, _, _ in segments for point in (a, b)]
    if not all(supports):
        return length, "wrong_support"
    cursor = low
    last = None
    for first, second, v1, v2 in sorted(segments):
        if first[0] < low or second[0] > high:
            return length, "outside_trim"
        if first[0] != cursor:
            return length, "incomplete_coverage" if first[0] > cursor else "overlapping_coverage"
        if last is not None and v1 != last:
            return length, "disconnected"
        cursor, last = second[0], v2
    return length, "pass" if cursor == high else "incomplete_coverage"


def verify_candidate(issue, candidate):
    low, high, spans = reference(candidate)
    require((low, high) == (-1, 2), f"M{issue}: unexpected reference range")
    if issue == "30092":
        left, right = candidate["xy_rectangles"]
        require(spans == [(-1, 0), (0, 2)] and share_origin_vertex(left, right),
                "M30092: input rectangles do not share just the declared origin vertex")
    cases = {}
    for name, case in candidate["outputs"].items():
        points = {vertex: tuple(Fraction(value) for value in p) for vertex, p in case["points"].items()}
        segments = []
        for v1, v2 in case["edges"]:
            a, b = points[v1], points[v2]
            require(len(a) == len(b) == 3 and a[1:] == b[1:] and a[0] != b[0], f"{name}: unusable fixture")
            segments.append((a, b, v1, v2) if a[0] < b[0] else (b, a, v2, v1))
        length, verdict = measure(low, high, segments)
        require(verdict == case["expected"], f"M{issue} {name}: {verdict} != {case['expected']}")
        cases[name] = {"verdict": verdict, "length": str(length), "edge_lengths": sorted(
            str(b[0] - a[0]) for a, b, _, _ in segments)}
    if issue == "28690":
        require(all("1/100" in cases[name]["edge_lengths"] for name in
                    ("short-valid-division", "extra-off-support-edge")), "short controls differ in length")
    else:
        require(cases["whole"]["length"] == cases["equal-length-shift"]["length"],
                "wrong-support control should preserve length")
        require(cases["shortened-end"]["length"] == "11/4", "wrong shortened length")
    return {"endpoints": [[low, 0, 0], [high, 0, 0]], "operand_intervals": spans, "length": high-low, "outputs": cases}


def share_origin_vertex(left, right):
    return left["shared_vertex"] == right["shared_vertex"] and all(
        max(left[axis][0], right[axis][0]) == min(left[axis][1], right[axis][1]) == 0
        for axis in ("x", "y")
    )


def reconcile():
    plan_path = HERE / "candidate-controls.json"
    preflight_path = HERE / "build-preflight.json"
    previous_ledger = PREVIOUS / "ledger.json"
    previous_items = PREVIOUS / "registered-items.json"
    plan = read(plan_path)
    preflight = read(preflight_path)
    ledger = read(previous_ledger)
    items = read(previous_items)
    lock_path = REPO / "benchmarks/occt/sources.lock.json"
    require(record(lock_path) == ledger["source_lock"], "source-lock drift")
    locks = {source["source_id"]: source for source in read(lock_path)["sources"]}
    by_source = {row["source_id"]: row for row in ledger["rows"]}
    require(set(by_source) == set(locks) and len(by_source) == len(ledger["rows"]) == 55,
            "locked-source inventory drift")
    require({candidate["source_id"] for candidate in plan["candidates"].values()} == set(preflight["locked_identities"]),
            "preflight does not cover all candidate identities")
    require(preflight["local"]["matching_builds"] == preflight["ws01"]["matching_builds"] == 0,
            "reconcile an eligible build before declaring a blockage")
    registered = {(row["source_id"], row["suite"], row["checkpoint"]): row for row in items["rows"]}
    proposed = []
    evidence = {}
    for issue, candidate in plan["candidates"].items():
        source = candidate["source_id"]
        row, locked = by_source[source], locks[source]
        require(all(row[key] == locked[key] for key in ("commit", "materialized_tree_sha256", "toolchain")),
                f"M{issue}: changed lock or toolchain")
        require(row["specialist"] == row["common_six"] == "NOT_RUN", f"M{issue}: unexpected previous qualification")
        existing = registered[source, candidate["registered_suite"], candidate["registered_checkpoint"]]
        require(existing["status"] == "NOT_RUN", f"M{issue}: original status changed")
        evidence[issue] = verify_candidate(issue, candidate)
        record_attempt = {"status": "BLOCKED", "reason": "no_verified_existing_locked_build",
                          "specialist": "NOT_RUN", "same_build_common_six": "NOT_RUN",
                          "candidate_suite": candidate["proposed_suite"], "registered": False,
                          "preflight": record(preflight_path), "candidate_controls": record(plan_path)}
        row["latest_attempt"] = record_attempt
        proposed.append({"source_id": source, "candidate_suite": candidate["proposed_suite"],
                         "status": "BLOCKED", "registered": False,
                         "related_registered_item": {"suite": existing["suite"], "checkpoint": existing["checkpoint"],
                                                     "status": existing["status"]},
                         "evidence": record(preflight_path)})
    require(len(registered) == items["registered"] and dict(Counter(row["status"] for row in items["rows"])) == items["counts"],
            "registered-item count mismatch")
    items["blocked_proposals"] = proposed
    items["previous"] = record(previous_items)
    ledger["previous"] = record(previous_ledger)
    ledger["counts"]["blocked_not_run"] = len(proposed)
    return evidence, items, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    evidence, items, ledger = reconcile()

    def serialize(data):
        return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    item_bytes = serialize(items)
    item_path = HERE / "registered-items.json"
    ledger["registered_items"] = {
        "path": item_path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(item_bytes).hexdigest(),
        "registered": items["registered"], "counts": items["counts"],
    }
    for path, content in ((item_path, item_bytes), (HERE / "ledger.json", serialize(ledger)),
                          (HERE / "analytic-checks.json", serialize(evidence))):
        if args.write:
            path.write_bytes(content)
        else:
            require(path.read_bytes() == content, f"{path.name} differs from local evidence")
    for issue, result in evidence.items():
        print(f"M{issue} analytic draft: " + ", ".join(f"{role}={test['verdict']}" for role, test in result["outputs"].items()))
    print(ledger["counts"])
    print("Registered:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
