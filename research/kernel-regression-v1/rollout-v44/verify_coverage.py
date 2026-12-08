"""Verify the M27431 checkpoint receipts and carry forward the coverage ledgers."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks/occt"
PREVIOUS = HERE.parent / "rollout-v42"
RECEIPTS = HERE / "receipts/output"
SOURCE = "occt70-27431-b-416022a12ff2"
SUITE = "occt-27431-circle-uv-version-regression"
CHECKPOINT = "27431-circle-uv"
EXPECTED = {
    "native": "pass",
    "complete": "pass",
    "periodic-uv-equivalent": "pass",
    "offset-circle": "wrong_circle_position",
    "wrong-sphere-latitude": "wrong_sphere_uv",
    "wrong-cylinder-phase": "wrong_cylinder_uv",
    "missing-quarter": "incomplete_circle",
}
CORE = {"box-common", "disjoint", "cut-fuse", "plane-sphere", "hole-classification", "brep-roundtrip"}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": sha(path)}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def geometry(text):
    groups = re.findall(r"^role (\S+)\n(.*?)^verdict \1 (\S+)$", text, re.M | re.S)
    require({role: verdict for role, _, verdict in groups} == EXPECTED and len(groups) == len(EXPECTED)
            and text.rstrip().endswith("TEST_DONE"), "geometry outcomes incomplete")
    data = {}
    for role, trace, verdict in groups:
        found = re.search(r"^circle center=(\S+) radius=(\S+) normal_z=(\S+) span=(\S+)$", trace, re.M)
        require(found is not None, f"{role}: missing circle measurements")
        center = list(map(float, found[1].split(",")))
        radius, direction, angle = map(float, found.groups()[1:])
        require(radius == 3 and direction == 1, f"{role}: invalid circle support")
        require(center == ([0.25, 0, 4] if role == "offset-circle" else [0, 0, 4]), f"{role}: wrong center")
        expected_angle = 1.5*math.pi if role == "missing-quarter" else math.tau
        require(math.isclose(angle, expected_angle, rel_tol=0, abs_tol=1e-8), f"{role}: angle differs")
        uv = {}
        for side, binary, bound, first, last, middle in re.findall(
            r"^uv (sphere|cylinder) certified=([01]) bound=(\S+) first=(\S+) last=(\S+) middle=(\S+)$", trace, re.M
        ):
            metrics = list(map(float, (bound, first, last, middle)))
            require(binary == "1" and all(math.isfinite(x) and x >= 0 for x in metrics)
                    and max(metrics[1:]) <= metrics[0] + 1e-12, f"{role}: uncertified UV")
            uv[side] = dict(zip(("bound", "first", "last", "middle"), metrics))
        if role != "offset-circle":
            require(uv.keys() == {"sphere", "cylinder"}, f"{role}: missing UV side")
            trials = {"sphere": math.sqrt(2) if role == "wrong-sphere-latitude" else 0,
                      "cylinder": math.sqrt(18) if role == "wrong-cylinder-phase" else 0}
            for side, expected in trials.items():
                m = uv[side]
                require(all(math.isclose(m[x], expected, rel_tol=0, abs_tol=1e-9)
                            for x in ("first", "last", "middle")), f"{role}: {side} fixture not formed")
                if expected == 0:
                    require(m["bound"] <= 1e-6, f"{role}: {side} lacks a whole-interval bound")
            search = re.search(r"^coverage edges=(\d+) vertices=(\d+) angle_sum=(\S+) length=(\S+)$", trace, re.M)
            require(search is not None and math.isclose(float(search[3]), expected_angle, rel_tol=0, abs_tol=1e-8)
                    and math.isclose(float(search[4]), 3*expected_angle, rel_tol=0, abs_tol=1e-8),
                    f"{role}: coverage record mismatch")
        data[role] = {"verdict": verdict, "center": center, "radius": radius, "angle": angle, "uv": uv}
    return data


def check_receipts(lock, manifest_path):
    source = read(RECEIPTS / "source.json")
    specialist = read(RECEIPTS / "specialist.json")
    core = read(RECEIPTS / "common-six.json")
    build = read(RECEIPTS / "build-receipt.json")
    manifest = read(manifest_path)
    checkpoint, = manifest["checkpoints"]
    require(source["source_id"] == core["source_id"] == lock["source_id"] == SOURCE
            and source["verification_status"] == "verified_git"
            and source["commit"] == core["baseline_commit"] == lock["commit"]
            and source["tree_sha256"] == core["baseline_tree_sha256"] == lock["materialized_tree_sha256"]
            and core["toolchain"] == specialist["toolchain_id"] == lock["toolchain"]
            and specialist["source"] == source, "wrong source, source tree, or toolchain")
    toolchain = (RECEIPTS / "toolchain.txt").read_text().splitlines()
    require(toolchain[0] == "Linux x86_64" and toolchain[1:3] == ["13.3.0", "13.3.0"]
            and toolchain[3].startswith("cmake version 3.") and toolchain[4].startswith("8.6."), "wrong installed tools")
    require(build["configure"]["return_code"] == build["build"]["return_code"] == 0
            and "-DCMAKE_CXX_FLAGS_RELEASE=-O0 -DNDEBUG" in build["configure"]["command"]
            and build["build"]["command"][-5:] == ["--target", "DRAWEXE", "TKTopTest", "--parallel", "2"],
            "build command or status differs")
    require(specialist["protocol"] == "registered-cpp-checkpoint-existing-build-v1"
            and specialist["suite"] == {"id": SUITE, "version": "1"}
            and specialist["suite_sha256"] == sha(manifest_path)
            and manifest["source_ids"] == [SOURCE]
            and specialist["checkpoint"]["id"] == checkpoint["id"] == CHECKPOINT
            and specialist["checkpoint"]["case"] == checkpoint["case"]
            and specialist["case_sha256"] == sha(BUNDLE / checkpoint["case"])
            and specialist["runner_sha256"] == sha(REPO / "backend/suite_driver.py")
            and specialist["build_receipt_sha256"] == sha(RECEIPTS / "build-receipt.json")
            and specialist["build_files_sha256"] == sha(RECEIPTS / "build-files.sha256")
            and specialist["model_called"] is False and specialist["authored_inputs_only"] is True,
            "formal receipt misses exact manifest, case, runner, or build")
    require((RECEIPTS / "entry-layout.txt").read_text()
            == "output_directory_before_probe=absent\noutput_directory_after_probe=present\n",
            "standard workspace output-directory receipt is missing")
    require(specialist["checkpoint"]["status"] == "passed"
            and specialist["checkpoint"]["compile"]["return_code"] == 0
            and specialist["checkpoint"]["result"]["return_code"] == 0,
            "specialist did not pass through the checkpoint executor")
    require(core["status"] == "PASS" and core["build"]["status"] == "PASS" and core["cases"].keys() == CORE
            and all(c["geometry"]["status"] == "PASS" and c["wrong_shape"]["status"] == "FAIL"
                    and c["expected_fault_rejected"] is True for c in core["cases"].values()),
            "common-six positive/negative controls incomplete")
    for name, digest in core["files_sha256"].items():
        require(name in {"replay.py","probe.cxx"} and digest == sha(HERE.parent / name), "wrong common probe code")
    fingerprints = {Path(name).name: fingerprint for fingerprint, name in
                    (line.split(maxsplit=1) for line in (RECEIPTS / "build-files.sha256").read_text().splitlines())}
    linked = specialist["linked_libraries_sha256"]
    require(linked == core["kernel_libraries_sha256"] and len(linked) == 11 and "CMakeCache.txt" in fingerprints
            and all(fingerprints.get(name.split(".so")[0]+".so") == digest for name, digest in linked.items()),
            "common probes and specialist are not bound to the same libraries")
    artifacts = specialist["artifacts_sha256"]
    require(artifacts.keys() == {f"M27431-{role}.brep" for role in EXPECTED}
            and all(sha(RECEIPTS / name) == digest for name, digest in artifacts.items()), "BREP hash mismatch")
    positives = {artifacts[f"M27431-{role}.brep"] for role, verdict in EXPECTED.items() if verdict == "pass"}
    negatives = {artifacts[f"M27431-{role}.brep"] for role, verdict in EXPECTED.items() if verdict != "pass"}
    require(len(negatives) == 4 and negatives.isdisjoint(positives), "wrong controls did not produce distinct shapes")
    return geometry(specialist["checkpoint"]["result"]["output_tail"]), build


def ledgers():
    previous_versions = PREVIOUS / "ledger.json"
    previous_items = PREVIOUS / "registered-items.json"
    ledger, items = read(previous_versions), read(previous_items)
    lock, = [r for r in read(BUNDLE / "sources.lock.json")["sources"] if r["source_id"] == SOURCE]
    require(ledger["source_lock"] == record(BUNDLE / "sources.lock.json"), "source lock changed")
    entry, = [r for r in read(BUNDLE / "catalog.json")["evaluation_suites"]
              if r["id"] == SUITE and r["version"] == "1"]
    measurements, build = check_receipts(lock, BUNDLE / entry["path"])
    version, = [row for row in ledger["rows"] if row["source_id"] == SOURCE]
    require(version["specialist"] == version["common_six"] == "NOT_RUN"
            and all(version[k] == lock[k] for k in ("commit", "materialized_tree_sha256", "toolchain"))
            and all(group["default_suite"]["id"] != SUITE for group in version["groups"]),
            "prior identity or default route differs")
    require(sum(row["source_id"] == SOURCE and row["status"] == "NOT_RUN" for row in items["rows"]) == 1,
            "prior original reference status changed")
    require(not any(row["suite"] == SUITE + "@1" for row in items["rows"]), "duplicate registered suite")
    evidence = {
        "qualification": "CALIBRATED", "suite": SUITE+"@1",
        "formal": record(RECEIPTS / "specialist.json"), "source": record(RECEIPTS / "source.json"),
        "build_receipt": record(RECEIPTS / "build-receipt.json"),
        "build_fingerprints": record(RECEIPTS / "build-files.sha256"),
        "entry_layout": record(RECEIPTS / "entry-layout.txt"),
        "common": {"status": "CALIBRATED", "receipt": record(RECEIPTS / "common-six.json")},
        "geometry": measurements, "build_seconds": build["build"]["elapsed_seconds"],
    }
    version.update(specialist="CALIBRATED", common_six="CALIBRATED", evidence=evidence,
                   latest_attempt={"status": "CALIBRATED", "scope": "regular synthetic sphere-cylinder only",
                                   "suite": SUITE+"@1", "formal": evidence["formal"]})
    items["blocked_proposals"] = [row for row in items["blocked_proposals"] if row["source_id"] != SOURCE]
    items["rows"].append({"source_id": SOURCE, "suite": SUITE+"@1", "checkpoint": CHECKPOINT,
                          "default_suite": False, "status": "CALIBRATED", "evidence": evidence["formal"]})
    items["rows"].sort(key=lambda row: (row["suite"], row["checkpoint"], row["source_id"]))
    carried = {(row["source_id"], row["suite"], row["checkpoint"]): row
               for row in items["rows"] if row["suite"] != SUITE + "@1"}
    previous = read(previous_items)["rows"]
    require(len(carried) == len(previous) and all(
        carried.get((row["source_id"], row["suite"], row["checkpoint"])) == row for row in previous),
        "previous registered-check records changed")
    items.update(previous=record(previous_items), registered=len(items["rows"]),
                 counts=dict(Counter(row["status"] for row in items["rows"])))
    states = Counter(row["specialist"] for row in ledger["rows"])
    ledger["previous"] = record(previous_versions)
    ledger["counts"].update(specialist_states=dict(states), specialist_calibrated=states["CALIBRATED"],
                            common_and_specialist=sum(row["specialist"] == row["common_six"] == "CALIBRATED"
                                                      for row in ledger["rows"]),
                            blocked_not_run=len(items["blocked_proposals"]))
    return ledger, items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger, items = ledgers()

    def encode(document):
        return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode()

    item_bytes = encode(items)
    item_path = HERE / "registered-items.json"
    ledger["registered_items"] = {"path": item_path.relative_to(REPO).as_posix(),
                                  "sha256": hashlib.sha256(item_bytes).hexdigest(),
                                  "registered": items["registered"], "counts": items["counts"]}
    for path, data in ((item_path, item_bytes), (HERE / "ledger.json", encode(ledger))):
        if args.write:
            path.write_bytes(data)
        else:
            require(path.read_bytes() == data, f"{path.name}: ledger differs from receipts")
    print(ledger["counts"])
    print("Registered:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
