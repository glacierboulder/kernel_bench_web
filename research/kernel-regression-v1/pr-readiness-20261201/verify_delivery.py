"""Verify the regression review against the pinned target tree."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
AUDIT = HERE.parent
BENCHMARK = REPO / "benchmarks/occt"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def refs(node):
    if isinstance(node, list):
        for value in node:
            yield from refs(value)
    if isinstance(node, dict):
        if isinstance(node.get("path"), str) and isinstance(node.get("sha256"), str):
            yield node["path"], node["sha256"]
        for value in node.values():
            yield from refs(value)


def primary_evidence(staged, audited_lock):
    calibration = AUDIT / "remaining-controls-20261201"
    replay = AUDIT / "frozen-patch-reevaluation-20261201"
    portable = read(HERE / "frozen-score-index.json")["original_to_portable"]
    reports = [calibration / name for name in (
        "ledger.json", "registered-items.json", "result-summary.json", "pending-by-reason.json")]
    reports.extend([replay / "result-summary.json", HERE / "judge-readiness.json", HERE / "frozen-score-index.json"])
    original_lock = read(REPO / audited_lock["path"])
    current_lock = read(REPO / audited_lock["registered_path"])
    current_sources = {item["source_id"]: item for item in current_lock["sources"]}
    assert len(original_lock["sources"]) == 55
    assert all(current_sources[item["source_id"]] == item for item in original_lock["sources"])
    checked = set()
    for report in reports:
        for name, digest in refs(read(report)):
            name = portable[name]["path"] if Path(name).is_absolute() else name
            if name == audited_lock["registered_path"] and digest == audited_lock["sha256"]:
                name = audited_lock["path"]
            target = REPO / name
            assert name in staged and target.is_file(), name
            assert sha(target.read_bytes()) == digest, name
            checked.add(name)
    for folder in (calibration, replay):
        proof = read(folder / "receipt-transport.json")["sha256"]
        for name, digest in proof.items():
            target = folder / ("receipts" if folder == calibration else "") / name
            assert target.relative_to(REPO).as_posix() in staged
            assert sha(target.read_bytes()) == digest, name
            checked.add(target.relative_to(REPO).as_posix())
    ledger, checks = read(calibration / "ledger.json"), read(calibration / "registered-items.json")
    assert len({row["source_id"] for row in ledger["rows"]}) == len(ledger["rows"]) == 55
    assert all(row["common_six"] == row["specialist"] == "CALIBRATED" for row in ledger["rows"])
    assert len(checks["rows"]) == checks["registered"] == 175
    assert Counter(row["status"] for row in checks["rows"]) == checks["counts"]
    return len(checked)


def catalog_and_routes(target_tree):
    sys.path.insert(0, str(REPO))
    from backend.catalog import public_task, validate_bundle
    from backend.checkpoints import get_suite
    from backend.reevaluate import _select_group

    catalog_path = "benchmarks/occt/catalog.json"
    current = read(REPO / catalog_path)
    prior = json.loads(git("show", f"{target_tree}:{catalog_path}"))
    assert current["issues"] == prior["issues"] and current["groups"] == prior["groups"]
    old_suites = {(row["id"], row["version"]): row for row in prior["evaluation_suites"]}
    suites = {(row["id"], row["version"]): row for row in current["evaluation_suites"]}
    assert old_suites.items() <= suites.items()
    immutable = {row["path"] for row in prior["issues"] + prior["groups"] + prior["evaluation_suites"]}
    immutable.add("sources.lock.json")
    bundle = validate_bundle(BENCHMARK)
    defaults = set()
    for group in bundle["groups"].values():
        default = group["evaluation_suite"]
        assert public_task(bundle, group)["evaluation_suite"] == default
        key = default["id"], default["version"]
        defaults.add(key)
        suite = bundle["suites"][key]
        immutable.update(suite.get("support_files", []))
        for entry in suite["checkpoints"]:
            immutable.add(entry["case"])
            immutable.update(entry.get("runner_options", {}).get("inputs", []))
    for path in immutable:
        assert (BENCHMARK / path).read_bytes() == git("show", f"{target_tree}:benchmarks/occt/{path}"), path
    added = suites.keys() - old_suites.keys()
    assert len(added) == 27
    for name, version in added:
        suite = get_suite(BENCHMARK, name, version)
        source, = suite["source_ids"]
        assert (name, version) not in defaults
        group = _select_group(bundle, suite, source, None)
        assert group["source_id"] == source and group["id"] in suite["group_ids"]
        wrong = next(key for key in bundle["sources"] if key != source)
        try:
            _select_group(bundle, suite, wrong, None)
        except ValueError as error:
            assert "incompatible" in str(error), str(error)
        else:
            raise AssertionError(f"{name} accepted an incompatible source")
    return len(bundle["groups"]), len(immutable), len(added)


def main():
    staged = set(git("ls-files", "-z").decode().split("\0"))
    delivery = read(HERE / "delivery-files.json")
    manifest = delivery["file_hashes"]
    for name, digest in manifest.items():
        assert name in staged and sha((REPO / name).read_bytes()) == digest, name
    checked = primary_evidence(staged, delivery["audited_source_lock"])
    groups, materials, routes = catalog_and_routes(delivery["target_main"]["tree"])
    print(f"Delivery files: {len(manifest)}; direct evidence hashes: {checked}")
    print(f"Default groups: {groups}; unchanged registered assets: {materials}")
    print(f"Added opt-in routes accepted: {routes}; incompatible source selections rejected: {routes}")


if __name__ == "__main__":
    main()
