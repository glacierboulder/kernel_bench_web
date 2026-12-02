"""Verify M28492 archived receipts and carry their qualification into both ledgers."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = HERE.parent / "rollout-v44"
BUNDLE = REPO / "benchmarks/occt"
ARCHIVE = HERE / "receipts"
OUTPUT = ARCHIVE / "output"
ENTRY = ARCHIVE / "entry-check/workspace/output"
SOURCE = "occt71-28492-b-176a7959209e"
SUITE = "occt-28492-bounded-section-version-regression"
CHECKPOINT = "28492-bounded-section"
VERDICTS = {
    "native": "pass", "complete": "pass", "valid-subdivision": "pass",
    "extra-beyond-end": "outside_trim", "offset-support": "wrong_support",
    "duplicate-coverage": "overlapping_coverage",
}
BASE_FILES = {
    "source.json", "git-tree.txt", "toolchain.json", "build-receipt.json",
    "build-files.sha256", "build.exit", "replay.exit", "common-six.json",
}
BREPS = {f"M28492-{role}.brep" for role in VERDICTS}
previous_spec = importlib.util.spec_from_file_location("coverage_v44", PREVIOUS / "verify_coverage.py")
previous = importlib.util.module_from_spec(previous_spec)
previous_spec.loader.exec_module(previous)
read, sha, record, require = previous.read, previous.sha, previous.record, previous.require


def check_geometry(text):
    require("input xy origin=0,0,1 uv=-1,5,-3,2\n" in text
            and "input xz origin=0,-1,0 uv=0,4,-2,3\n" in text, "wrong prescribed planes")
    records = re.findall(r"^role (\S+)\n(.*?)^verdict \1 (\S+)$", text, re.M | re.S)
    require({role: verdict for role, _, verdict in records} == VERDICTS
            and len(records) == len(VERDICTS) and text.rstrip().endswith("TEST_DONE"), "wrong control verdicts")
    left, mid, right, extra = (0,-1,1), (1.75,-1,1), (4,-1,1), (4.25,-1,1)
    full = [(left, right)]
    expected = {
        "native": (2, 4, full), "complete": (2, 4, full),
        "valid-subdivision": (3, 4, [(left, mid), (mid, right)]),
        "extra-beyond-end": (3, 4.25, [(left, right), (right, extra)]),
        "offset-support": (2, 4, [((0,-.75,1),(4,-.75,1))]),
        "duplicate-coverage": (4, 8, full * 2),
    }
    summary = {}
    for role, trace, verdict in records:
        got = re.search(r"^section faces=(\d+) edges=(\d+) vertices=(\d+) length=(\S+)$", trace, re.M)
        require(got is not None, f"{role}: missing length and topology")
        nface, nedge, nvert = map(int, got.groups()[:3])
        length = float(got[4])
        vertices, wanted_length, wanted_edges = expected[role]
        segments = [tuple(sorted((tuple(map(float, start.split(","))), tuple(map(float,end.split(","))))))
                    for start,end in re.findall(r"^edge (\S+) (\S+)$", trace, re.M)]
        segments.sort()
        require(nface == 0 and nedge == len(segments) == len(wanted_edges) and nvert == vertices
                and math.isclose(length,wanted_length,rel_tol=0,abs_tol=1e-7)
                and all(math.dist(p,q)<=1e-7 for edge,want in zip(segments,wanted_edges) for p,q in zip(edge,want)),
                f"{role}: expected contrast did not form")
        summary[role] = {"verdict": verdict, "edges": nedge, "vertices": nvert, "length": length, "endpoints": segments}
    return summary


def check_receipts(locked, manifest_path):
    index_path = OUTPUT / "evidence-index.json"
    index = read(index_path)
    indexed = {f"output/{name}" for name in BASE_FILES}
    indexed |= {f"entry-check/workspace/output/{name}" for name in BREPS | {"entry-layout.txt","specialist.json"}}
    actual = {p.relative_to(ARCHIVE).as_posix() for p in ARCHIVE.rglob("*") if p.is_file()}
    require(index["source_id"] == SOURCE and index["brep_hashes_verified"] == len(BREPS)
            and index["build_fingerprints_verified"] == index["specialist_fingerprints_verified"] == 11
            and index["files_sha256"].keys() == indexed and actual == indexed | {"output/evidence-index.json"}
            and all(sha(ARCHIVE / path) == checksum for path, checksum in index["files_sha256"].items()),
            "archive differs from the defined on-server receipt set")
    source_path, build_path, core_path = (OUTPUT / f for f in ("source.json","build-receipt.json","common-six.json"))
    specialist_path = ENTRY / "specialist.json"
    source, build, core, specialist = map(read, (source_path, build_path, core_path, specialist_path))
    manifest = read(manifest_path)
    cp, = manifest["checkpoints"]
    require(source == specialist["source"] and source["verification_status"] == "verified_git"
            and source["source_id"] == core["source_id"] == locked["source_id"] == SOURCE
            and source["commit"] == core["baseline_commit"] == locked["commit"]
            and source["tree_sha256"] == core["baseline_tree_sha256"] == locked["materialized_tree_sha256"]
            and specialist["toolchain_id"] == core["toolchain"] == locked["toolchain"]
            and (OUTPUT / "git-tree.txt").read_text().strip() == "de45a325b069e2c39f45bd9d6fe234995c50041c",
            "source or toolchain lock does not match receipts")
    require(read(OUTPUT / "toolchain.json") == {"platform":"Linux x86_64","gcc":"13.3.0","g++":"13.3.0",
                                             "cmake":"cmake version 3.28.3","tcl":"8.6.14"}, "toolchain version drift")
    cfg, run = build["configure"], build["build"]
    require(cfg["return_code"] == run["return_code"] == 0 and not cfg["timed_out"] and not run["timed_out"]
            and cfg["command"][:5] == ["/logger/cmake","-S","/source","-B","/workspace/build"]
            and all(flag in cfg["command"] for flag in (
                "-DCMAKE_C_FLAGS_RELEASE=-O0 -DNDEBUG","-DCMAKE_CXX_FLAGS_RELEASE=-O0 -DNDEBUG",
                "-DCMAKE_C_COMPILER=gcc","-DCMAKE_CXX_COMPILER=g++"))
            and run["command"] == ["/logger/cmake","--build","/workspace/build","--target","DRAWEXE","TKTopTest","--parallel","2"]
            and (OUTPUT/"build.exit").read_text().strip()=="0"
            and (OUTPUT/"replay.exit").read_text()=="common=0\nspecialist=0\n", "build settings or exit code differ")
    result = specialist["checkpoint"]
    require(specialist["protocol"]=="registered-cpp-checkpoint-existing-build-v1"
            and specialist["suite"]=={"id":SUITE,"version":"1"} and manifest["source_ids"]==[SOURCE]
            and specialist["suite_sha256"]==sha(manifest_path)
            and cp["id"]==result["id"]==CHECKPOINT and cp["case"]==result["case"]
            and specialist["case_sha256"]==sha(BUNDLE / cp["case"])
            and specialist["runner_sha256"]==sha(REPO / "backend/suite_driver.py")
            and specialist["build_files_sha256"]==sha(OUTPUT / "build-files.sha256")
            and specialist["build_receipt_sha256"]==sha(build_path)
            and specialist["model_called"] is False and specialist["authored_inputs_only"] is True
            and result["status"]=="passed" and result["compile"]["return_code"]==result["result"]["return_code"]==0
            and (ENTRY/"entry-layout.txt").read_text()=="output_directory_before_probe=absent\noutput_directory_after_probe=present\n",
            "formal checkpoint, manifest, or workspace-layout proof differs")
    require(core["status"]=="PASS" and core["build"]["status"]=="PASS" and core["cases"].keys()==previous.CORE
            and all(c["geometry"]["status"]=="PASS" and c["wrong_shape"]["status"]=="FAIL"
                    and c["expected_fault_rejected"] is True for c in core["cases"].values())
            and core["files_sha256"]=={name:sha(HERE.parent/name) for name in ("probe.cxx","replay.py")},
            "common-six qualification incomplete")
    fingerprints={Path(name).name: checksum for checksum, name in
                  (line.split(maxsplit=1) for line in (OUTPUT/"build-files.sha256").read_text().splitlines())}
    linked=specialist["linked_libraries_sha256"]
    require(linked==core["kernel_libraries_sha256"] and len(linked)==11 and "CMakeCache.txt" in fingerprints
            and all(fingerprints.get(name.split(".so")[0]+".so")==checksum for name,checksum in linked.items()),
            "common-six and specialist have different linked builds")
    artifacts=specialist["artifacts_sha256"]
    require(artifacts.keys()==BREPS and all(sha(ENTRY/name)==checksum for name,checksum in artifacts.items()),
            "BREP receipt does not match the archived files")
    good={artifacts[f"M28492-{role}.brep"] for role,verdict in VERDICTS.items() if verdict=="pass"}
    bad={artifacts[f"M28492-{role}.brep"] for role,verdict in VERDICTS.items() if verdict!="pass"}
    require(len(bad)==3 and good.isdisjoint(bad), "wrong geometries share artifact hashes")
    return {
        "qualification":"CALIBRATED","suite":SUITE+"@1","formal":record(specialist_path),
        "archive_index":record(index_path),"source":record(source_path),"build_receipt":record(build_path),
        "build_fingerprints":record(OUTPUT/"build-files.sha256"),"entry_layout":record(ENTRY/"entry-layout.txt"),
        "common":{"status":"CALIBRATED","receipt":record(core_path)},
        "geometry":check_geometry(result["result"]["output_tail"]),"build_seconds":run["elapsed_seconds"],
    }


def ledgers():
    old_ledger, old_items = PREVIOUS/"ledger.json", PREVIOUS/"registered-items.json"
    ledger, items = read(old_ledger), read(old_items)
    lock_path = BUNDLE/"sources.lock.json"
    locked, = [r for r in read(lock_path)["sources"] if r["source_id"]==SOURCE]
    require(ledger["source_lock"]==record(lock_path), "source lock drift")
    entry, = [r for r in read(BUNDLE/"catalog.json")["evaluation_suites"] if r["id"]==SUITE and r["version"]=="1"]
    evidence=check_receipts(locked,BUNDLE/entry["path"])
    row, = [r for r in ledger["rows"] if r["source_id"]==SOURCE]
    require(row["specialist"]==row["common_six"]=="NOT_RUN"
            and all(row[k]==locked[k] for k in ("commit","materialized_tree_sha256","toolchain"))
            and all(g["default_suite"]["id"]!=SUITE for g in row["groups"]), "prior row or default route changed")
    require(not any(r["suite"]==SUITE+"@1" for r in items["rows"]), "duplicate optional registration")
    row.update(specialist="CALIBRATED",common_six="CALIBRATED",evidence=evidence,
               latest_attempt={"status":"CALIBRATED","scope":"regular bounded planar Section only",
                               "suite":SUITE+"@1","formal":evidence["formal"]})
    items["blocked_proposals"]=[r for r in items["blocked_proposals"] if r["source_id"]!=SOURCE]
    items["rows"].append({"source_id":SOURCE,"suite":SUITE+"@1","checkpoint":CHECKPOINT,
                          "default_suite":False,"status":"CALIBRATED","evidence":evidence["formal"]})
    items["rows"].sort(key=lambda r:(r["suite"],r["checkpoint"],r["source_id"]))
    prior_rows=read(old_items)["rows"]
    require([r for r in items["rows"] if r["suite"]!=SUITE+"@1"]==prior_rows,
            "historical checkpoint rows changed")
    items.update(previous=record(old_items), registered=len(items["rows"]),
                 counts=dict(Counter(r["status"] for r in items["rows"])))
    states=Counter(r["specialist"] for r in ledger["rows"])
    ledger["previous"]=record(old_ledger)
    ledger["counts"].update(specialist_states=dict(states),specialist_calibrated=states["CALIBRATED"],
                            common_and_specialist=sum(r["specialist"]==r["common_six"]=="CALIBRATED" for r in ledger["rows"]),
                            blocked_not_run=len(items["blocked_proposals"]))
    return ledger,items


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    ledger,items=ledgers()
    encode=lambda x:(json.dumps(x,indent=2,ensure_ascii=False)+"\n").encode("utf-8")
    items_path=HERE/"registered-items.json"
    body=encode(items)
    ledger["registered_items"]={"path":items_path.relative_to(REPO).as_posix(),
                                "sha256":hashlib.sha256(body).hexdigest(),
                                "registered":items["registered"],"counts":items["counts"]}
    for path,content in ((items_path,body),(HERE/"ledger.json",encode(ledger))):
        if args.write:
            path.write_bytes(content)
        else:
            require(path.read_bytes()==content,f"{path.name}: archived receipts and ledger differ")
    print(ledger["counts"])
    print("Registered:",items["registered"],items["counts"])


if __name__=="__main__":
    main()
