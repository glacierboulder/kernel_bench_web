"""Reconcile the live source inventory with frozen and new calibration evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks/occt"
FROZEN = HERE.parent / "rollout-v33/ledger.json"
BUILD_HELPER = BUNDLE / "evaluation/cases/occt-single-v4-runtime-o0/run_eval.py"
CASES = "evaluation/cases/version-regressions/1"
SELECTORS = {
    "27469": ("occt75-27469-b-a966542b8ac7", "wrong_position"),
    "29322": ("occt72-29322-b-c5b89fa358ab", "duplicate_branch"),
}

sys.path.insert(0, str(REPO))
from backend.catalog import validate_bundle
from backend.checkpoints import get_suite


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def record(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": sha(path)}


def read_hashes(path):
    hashes = {}
    for line in path.read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        key = Path(filename).name
        require(key not in hashes, f"duplicate hash entry {key}")
        hashes[key] = digest
    return hashes


def verify_core(evidence, formal, lock):
    core = evidence / "core"
    result = core / "common-six.json"
    if not result.exists():
        return {"status": "NOT_RUN"}
    data = read(result)
    require(data["source_id"] == lock["source_id"]
            and data["baseline_commit"] == lock["commit"]
            and data["baseline_tree_sha256"] == lock["materialized_tree_sha256"]
            and data["toolchain"] == lock["toolchain"], "common checks used the wrong source identity")
    inputs = {name: sha(HERE.parent / name) for name in ("probe.cxx", "replay.py")}
    require(data["files_sha256"] == inputs, "wrong common-check implementation")
    if data["status"] != "PASS":
        return {"status": "INCONCLUSIVE" if data["status"] == "INCONCLUSIVE" else "CALIBRATION_FAILED",
                "receipt": record(result)}
    names = {"box-common", "disjoint", "cut-fuse", "plane-sphere", "hole-classification", "brep-roundtrip"}
    require(set(data["cases"]) == names and all(
        c["geometry"]["status"] == "PASS" and c["wrong_shape"]["status"] == "FAIL"
        and c["expected_fault_rejected"] is True for c in data["cases"].values()),
        "unverified common positive or negative contrast")
    copied = read_hashes(core / "copied-build-sha256.txt")
    complete = {"CMakeCache.txt"} | {name for name in copied if name.startswith("libTK") and name.endswith(".so")}
    build_records = (formal / "locked-build-sha256.txt").read_text().splitlines()
    final = {Path(line.split(maxsplit=1)[1]).name: line.split(maxsplit=1)[0]
             for line in build_records if re.match(r"^[0-9a-f]{64} ", line)}
    require(len(copied) >= 11 and complete == copied.keys() and copied.items() <= final.items(),
            "common checks did not use the same locked build as the formal suite")
    linked = {name.split(".so", 1)[0] + ".so": digest for name, digest in data["kernel_libraries_sha256"].items()}
    require(len(linked) == len(data["kernel_libraries_sha256"]) and linked.items() <= copied.items()
            and {"libTKBO.so", "libTKernel.so"} <= linked.keys(), "common checks linked other libraries")
    require(data["compiler"].startswith("g++ (") and "13.3." in data["compiler"], "common compiler mismatch")
    return {"status": "CALIBRATED", "receipt": record(result),
            "copied_build": record(core / "copied-build-sha256.txt")}

def verify_attempt(issue, lock, expected_rejection):
    evidence = HERE / "receipts" / f"m{issue}"
    if not evidence.exists():
        return {"qualification": "NOT_RUN"}
    source = read(evidence / "verified-source.json")
    require(source["verification_status"] == "verified_git" and source["source_id"] == lock["source_id"]
            and source["commit"] == lock["commit"]
            and source["tree_sha256"] == lock["materialized_tree_sha256"], f"M{issue} source identity")
    formal = evidence / "formal"
    if not formal.exists():
        return {"qualification": "SOURCE_VERIFIED", "source": record(evidence / "verified-source.json")}
    manifest = read(formal / "manifest.json")
    for name, digest in manifest["receipts"].items():
        require((formal / name).parent == formal and sha(formal / name) == digest, f"M{issue} receipt {name}")
    require(manifest["case_hashes"] == {
        CASES + "/bounded-edges.cxx": sha(BUNDLE / CASES / "bounded-edges.cxx"),
        CASES + f"/bounded-edges-{issue}.txt": sha(BUNDLE / CASES / f"bounded-edges-{issue}.txt"),
    }, f"M{issue} frozen fixture identity")
    cli, driver, snap = (read(formal / name) for name in ("cli.json", "driver.json", "snapshot.json"))
    receipt = cli["reevaluation"]
    suite = f"occt-{issue}-bounded-edges-version-regression"
    selected = get_suite(BUNDLE, suite, "1")
    frozen_suite = read(formal / "suite.json")
    for field in ("id", "version", "source_ids", "group_ids", "checkpoints"):
        require(selected[field] == frozen_suite[field], f"M{issue} live suite differs from the formal receipt")
    require(receipt["source_id"] == lock["source_id"] and receipt["source_commit"] == lock["commit"]
            and receipt["source_tree_sha256"] == lock["materialized_tree_sha256"]
            and snap["toolchain_id"] == lock["toolchain"] and receipt["suite_id"] == suite
            and receipt["suite_version"] == "1" and receipt["model_called"] is False
            and receipt["snapshot_sha256"] == snap["snapshot_sha256"]
            and manifest["patch"] == receipt["patch_sha256"] == sha(HERE.parent / "rollout-v21/neutral.diff")
            and manifest["build_helper"] == sha(BUILD_HELPER), f"M{issue} formal entry identity")
    attempt = {"source": record(evidence / "verified-source.json"), "formal": record(formal / "manifest.json"),
               "suite": suite + "@1", "elapsed_seconds": driver["elapsed_seconds"]}
    if cli["returncode"] != 0 or not driver["passed"]:
        phase = driver.get("failure_stage") or "checkpoint"
        return attempt | {"qualification": "INCONCLUSIVE" if phase != "checkpoint" else "CALIBRATION_FAILED",
                          "phase": phase, "error": driver.get("error")}
    checkpoint, = driver["checkpoints"]
    require(checkpoint["id"] == f"{issue}-bounded-edges" and checkpoint["status"] == "passed",
            f"M{issue} checkpoint identity")
    output = checkpoint["result"]["result"]["output_tail"]
    verdicts = dict(re.findall(r"^verdict (\S+) (\S+)$", output, flags=re.MULTILINE))
    require(verdicts == {"native": "pass", "healthy": "pass", "wrong": expected_rejection,
                         "truncated": "incomplete_interval"}, f"M{issue} positive and negative controls")
    expected_artifacts = {f"M{issue}-{role}.brep" for role in verdicts} | {
        "locked-build-commands.txt", "locked-build-sha256.txt",
    }
    hashes = read_hashes(formal / "run-artifact-sha256.txt")
    require(hashes.keys() == expected_artifacts, f"M{issue} artifact inventory")
    for name, checksum in hashes.items():
        require(sha(formal / name) == checksum, f"M{issue} invalid artifact {name}")
    require(len({hashes[f"M{issue}-{role}.brep"] for role in verdicts}) == 4, f"M{issue} controls were identical")
    build = (formal / "locked-build-sha256.txt").read_text()
    require(build.startswith("13.3.") and "CMAKE_CXX_FLAGS_RELEASE:STRING=-O0 -DNDEBUG" in build,
            f"M{issue} locked GCC build")
    return attempt | {"qualification": "CALIBRATED", "verdicts": verdicts,
                      "artifact_hashes": record(formal / "run-artifact-sha256.txt"),
                      "common": verify_core(evidence, formal, lock)}


def archived_reference(group, lock, suites):
    issue = group["group"].removeprefix("occt-").removesuffix("-single")
    provenance = BUNDLE / "evaluation/provenance" / f"occt{issue}"
    path = provenance / "round-offline.json"
    if not issue.isdecimal() or not path.exists():
        return None
    receipt = read(path)
    default = group["default_suite"]
    require(receipt["source_id"] == lock["source_id"] and receipt["source_commit"] == lock["commit"]
            and receipt["source_tree_sha256"] == lock["materialized_tree_sha256"]
            and receipt["suite"] == default and receipt["model_called"] is False
            and receipt["patch_sha256"] == sha(provenance / "reference.patch"),
            f"M{issue} archived reference identity")
    checkpoints = {check["id"] for check in suites[default["id"], default["version"]]["checkpoints"]
                   if check["category"] == "regression"}
    observed = {check["id"]: check["status"] for check in receipt["checkpoints"]
                if check["category"] == "regression"}
    require(checkpoints == observed.keys(), f"M{issue} archived reference checkpoint inventory")
    return {"receipt": record(path), "patch": record(provenance / "reference.patch"), "regressions": observed}


def build_ledger():
    bundle = validate_bundle(BUNDLE)
    previous = {row["source_id"]: row for row in read(FROZEN)["rows"]}
    live = {row["source_id"]: row for row in read(BUNDLE / "sources.lock.json")["sources"]}
    require(previous.keys() <= live.keys(), "the catalog lost a previously covered source identity")
    selected = {identity: (issue, reason) for issue, (identity, reason) in SELECTORS.items()}
    rows = []
    for identity, lock in live.items():
        groups = [{"group": group["id"], "default_suite": group["evaluation_suite"]}
                  for group in bundle["groups"].values() if group["source_id"] == identity]
        result = {key: lock[key] for key in ("source_id", "commit", "materialized_tree_sha256", "toolchain")}
        result["groups"] = groups
        if identity in previous:
            old = previous[identity]
            require(all(old[k] == v for k, v in result.items() if k != "groups"), f"historical lock drift: {identity}")
            require(old["status"] == "CALIBRATED", f"historical record incomplete: {identity}")
            result.update(common_six="CALIBRATED", specialist="CALIBRATED", evidence="rollout-v33")
        else:
            qualification = (verify_attempt(selected[identity][0], lock, selected[identity][1])
                             if identity in selected else {"qualification": "NOT_RUN"})
            result.update(common_six=qualification.get("common", {}).get("status", "NOT_RUN"),
                          specialist=qualification["qualification"], evidence=qualification)
            result["archived_reference_results"] = [archive for group in groups
                if (archive := archived_reference(group, lock, bundle["suites"])) is not None]
        rows.append(result)
    counts = Counter(row["specialist"] for row in rows)
    return {"schema_version": 1, "previous": record(FROZEN), "source_lock": record(BUNDLE / "sources.lock.json"),
            "counts": {"source_identities": len(rows), "specialist_calibrated": counts["CALIBRATED"],
                       "common_and_specialist": sum(row["common_six"] == row["specialist"] == "CALIBRATED"
                                                    for row in rows),
                       "specialist_states": dict(counts),
                       "new_identities_with_archived_reference": sum(bool(row.get("archived_reference_results"))
                                                                    for row in rows)}, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = build_ledger()
    destination = HERE / "ledger.json"
    if args.write:
        destination.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n")
    else:
        require(ledger == read(destination), "v34 ledger differs from the source inventory or receipts")
    print(ledger["counts"])
