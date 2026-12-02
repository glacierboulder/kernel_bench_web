"""Verify the two bounded geometry contracts and extend the frozen v34 coverage ledger."""
import argparse
from collections import Counter
import importlib.util
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks/occt"
PREVIOUS = HERE.parent / "rollout-v34"
CASE_FOLDER = "evaluation/cases/version-regressions/2"
SPECS = {
    "32578": {
        "source": "occt76-32578-b-3e9cb8064479",
        "case": "m32578-partition.cxx",
        "specialist": "partition-location", "freetype": True,
        "verdicts": {"native": "pass", "healthy": "pass", "wrong-cut": "wrong_partition_position",
                     "shifted": "wrong_plane"},
    },
    "29400": {
        "source": "occt72-29400-b-8197951d7e2f",
        "case": "m29400-edge-graph.cxx",
        "specialist": "edge-graph",
        "verdicts": {"native": "pass", "healthy": "pass", "unsplit": "interior_crossing",
                     "duplicate-centre": "unshared_intersection", "extra-vertex": "unexpected_vertex",
                     "overlap": "overlapping_segments"},
    },
}

_previous_spec = importlib.util.spec_from_file_location("coverage_v34", PREVIOUS / "verify_coverage.py")
prior = importlib.util.module_from_spec(_previous_spec)
_previous_spec.loader.exec_module(prior)
from backend.catalog import validate_bundle
from backend.checkpoints import get_suite

read, sha, require, record = prior.read, prior.sha, prior.require, prior.record


def parse_trace(output, spec):
    sections = re.findall(r"^role (\S+)\n(.*?)^verdict \1 (\S+)$", output, re.MULTILINE | re.DOTALL)
    verdicts = {role: verdict for role, _, verdict in sections}
    require(verdicts == spec["verdicts"] and len(sections) == len(verdicts)
            and output.rstrip().endswith("TEST_DONE"), "wrong geometry control verdicts")
    return verdicts, {role: body for role, body, _ in sections}


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    verdicts, traces = parse_trace(result["result"]["output_tail"], spec)
    measurements = {}
    if issue == "32578":
        for role, trace in traces.items():
            require("topology faces=2 edges=7 vertices=6" in trace, f"{role}: control changed topology")
            total = float(re.search(r"^total_area=(\S+)$", trace, re.M).group(1))
            areas = [float(n) for n in re.findall(r"^face \d+ area=(\S+)$", trace, re.M)]
            require(math.isclose(total, 100, rel_tol=0, abs_tol=1e-6), f"{role}: control changed total area")
            if role in {"native", "healthy"}:
                require(len(areas) == 2 and all(math.isclose(n, target, rel_tol=0, abs_tol=1e-6)
                            for n, target in zip(sorted(areas), (40, 60))), f"{role}: wrong partition areas")
            measurements[role] = {"total_area": total, "observed_face_areas": areas}
    else:
        expected = {"native": (4, 5, 4), "healthy": (4, 5, 4), "unsplit": (2, 4, 4),
                    "duplicate-centre": (4, 6, 4), "extra-vertex": (5, 6, 4), "overlap": (5, 7, 4.5)}
        for role, trace in traces.items():
            edges, vertices, length = re.search(r"^geometry edges=(\d+) vertices=(\d+) length=(\S+)$",
                                               trace, re.M).groups()
            got = (int(edges), int(vertices), float(length))
            require(got[:2] == expected[role][:2] and math.isclose(got[2], expected[role][2], rel_tol=0, abs_tol=1e-7),
                    f"{role}: synthetic control did not form as intended")
            measurements[role] = {"edges": got[0], "vertices": got[1], "length": got[2]}
    return verdicts, measurements


def verify_attempt(issue, spec, locks, *, evidence_root=HERE, measure=verify_geometry):
    evidence = evidence_root / "receipts" / f"m{issue}"
    source_path = evidence / "verified-source.json"
    if not source_path.exists():
        return {"qualification": "NOT_RUN", "common": {"status": "NOT_RUN"}}
    lock = locks[spec["source"]]
    source = read(source_path)
    require(source["verification_status"] == "verified_git" and source["source_id"] == lock["source_id"]
            and source["commit"] == lock["commit"]
            and source["tree_sha256"] == lock["materialized_tree_sha256"], f"M{issue} wrong source")
    attempt = {"qualification": "SOURCE_VERIFIED", "source": record(source_path), "common": {"status": "NOT_RUN"}}
    formal = evidence / "formal"
    if not formal.exists():
        return attempt
    manifests = formal / "manifest.json"
    manifest = read(manifests)
    for name, digest in manifest["receipts"].items():
        require((formal / name).parent == formal and sha(formal / name) == digest, f"M{issue} receipt {name}")
    case_paths = spec.get("case_paths") or [f"{CASE_FOLDER}/{spec['case']}", f"{CASE_FOLDER}/case-evidence.hxx"]
    require(manifest["case_hashes"] == {name: sha(BUNDLE / name) for name in case_paths},
            f"M{issue} frozen case or support differs")
    cli, driver, snap = (read(formal / name) for name in ("cli.json", "driver.json", "snapshot.json"))
    receipt = cli["reevaluation"]
    suite_id = f"occt-{issue}-{spec['specialist']}-version-regression"
    suite = get_suite(BUNDLE, suite_id, "1")
    frozen = read(formal / "suite.json")
    for field in ("id", "version", "source_ids", "group_ids", "checkpoints", "support_files"):
        require(suite[field] == frozen[field], f"M{issue} registered suite differs from the formal receipt")
    require(receipt["source_id"] == suite["source_ids"][0] == lock["source_id"]
            and receipt["source_commit"] == lock["commit"]
            and receipt["source_tree_sha256"] == lock["materialized_tree_sha256"]
            and snap["toolchain_id"] == lock["toolchain"] and receipt["suite_id"] == suite_id
            and receipt["suite_version"] == "1" and receipt["model_called"] is False
            and receipt["snapshot_sha256"] == snap["snapshot_sha256"]
            and manifest["patch"] == receipt["patch_sha256"] == sha(HERE.parent / "rollout-v21/neutral.diff")
            and manifest["build_helper"] == sha(prior.BUILD_HELPER), f"M{issue} mismatched formal entry")
    attempt.update(formal=record(manifests), suite=suite_id + "@1", elapsed_seconds=driver["elapsed_seconds"])
    if cli["returncode"] != 0 or not driver["passed"]:
        phase = driver.get("failure_stage") or "checkpoint"
        return attempt | {"qualification": "INCONCLUSIVE" if phase != "checkpoint" else "CALIBRATION_FAILED",
                          "phase": phase, "error": driver.get("error")}
    checkpoint, = driver["checkpoints"]
    require(checkpoint["status"] == "passed" and checkpoint["id"] == f"{issue}-{spec['specialist']}",
            f"M{issue} unrelated checkpoint")
    verdicts, measurements = measure(checkpoint, issue, spec)
    artifact_path = formal / "run-artifact-sha256.txt"
    artifacts = prior.read_hashes(artifact_path)
    shape_names = {role: f"M{issue}-{role}.brep" for role in verdicts}
    require(artifacts.keys() == set(shape_names.values()) | {"locked-build-commands.txt", "locked-build-sha256.txt"},
            f"M{issue} wrong artifact inventory")
    for name, expected in artifacts.items():
        require(sha(formal / name) == expected, f"M{issue} invalid artifact {name}")
    positive = {artifacts[shape_names[role]] for role, verdict in verdicts.items() if verdict == "pass"}
    rejected = [artifacts[shape_names[role]] for role, verdict in verdicts.items() if verdict != "pass"]
    require(len(set(rejected)) == len(rejected) and positive.isdisjoint(rejected),
            f"M{issue} duplicate error artifacts")
    build = (formal / "locked-build-sha256.txt").read_text()
    require(build.startswith("13.3.") and "CMAKE_CXX_FLAGS_RELEASE:STRING=-O0 -DNDEBUG" in build,
            f"M{issue} wrong locked build")
    if spec.get("freetype"):
        require("USE_FREETYPE:BOOL=ON" in build
                and "-DUSE_FREETYPE=ON" in (formal / "locked-build-commands.txt").read_text(),
                "M32578 registered FreeType wrapper was not applied")
    return attempt | {"qualification": "CALIBRATED", "verdicts": verdicts, "geometry": measurements,
                      "artifact_hashes": record(artifact_path), "common": prior.verify_core(evidence, formal, lock)}


def build_ledger(*, previous_path=PREVIOUS / "ledger.json", specs=SPECS,
                 evidence_root=HERE, measure=verify_geometry):
    bundle = validate_bundle(BUNDLE)
    locks = {row["source_id"]: row for row in read(BUNDLE / "sources.lock.json")["sources"]}
    previous = read(previous_path)
    rows = previous["rows"]
    require({row["source_id"] for row in rows} == locks.keys() and len(rows) == len(locks),
            "locked inventory differs from the previous batch")
    selected = {spec["source"]: (issue, spec) for issue, spec in specs.items()}
    for row in rows:
        identity = row["source_id"]
        require(all(row[k] == locks[identity][k] for k in ("commit", "materialized_tree_sha256", "toolchain")),
                f"lock drift: {identity}")
        if identity not in selected:
            continue
        require(row["common_six"] == row["specialist"] == "NOT_RUN", f"{identity} was previously calibrated")
        issue, spec = selected[identity]
        attempt = verify_attempt(issue, spec, locks, evidence_root=evidence_root, measure=measure)
        row.update(common_six=attempt["common"]["status"], specialist=attempt["qualification"], evidence=attempt)
    counts = Counter(row["specialist"] for row in rows)
    return {"schema_version": 1, "previous": record(previous_path), "source_lock": previous["source_lock"],
            "counts": {"source_identities": len(rows), "specialist_calibrated": counts["CALIBRATED"],
                       "common_and_specialist": sum(r["common_six"] == r["specialist"] == "CALIBRATED" for r in rows),
                       "specialist_states": dict(counts),
                       "new_identities_with_archived_reference": previous["counts"]["new_identities_with_archived_reference"]},
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = build_ledger()
    destination = HERE / "ledger.json"
    if args.write:
        destination.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n")
    else:
        require(ledger == read(destination), "v35 ledger differs from its bound evidence")
    print(ledger["counts"])
