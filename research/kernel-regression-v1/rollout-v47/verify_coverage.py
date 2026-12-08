"""Verify ordinary planar Section receipts without executing an OCCT case."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks/occt"
PREVIOUS = HERE.parent / "rollout-v46"
DRAFT = HERE.parent / "rollout-v41/candidate-controls.json"
SUPPORT = "evaluation/cases/version-regressions/10"
TREE_OBJECT = {"28690":"51acdedd2d80041610711310535bac508dccd5bc",
               "30092":"3c40b482c50ffe627e0b56b7025f7d3eb61438b9"}
FACE_RECORDS = {
    "28690": ["input xy uv=-2,3,-1,1","input crossing uv=-1,2,-1,1","input separated uv=-1,2,2,3"],
    "30092": ["input left uv=-2,0,-2,0","input right uv=0,3,0,2","input xz uv=-1,2,-1,1","shared_origin_vertices=1"],
}
TOL = 1e-7
spec = importlib.util.spec_from_file_location("coverage_v46", PREVIOUS / "verify_coverage.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
read, sha, record, require = prior.read, prior.sha, prior.record, prior.require


def coords(point):
    return tuple(float(Fraction(v)) for v in point)


def match_geometry(text, issue, draft):
    require(all(line+"\n" in text for line in FACE_RECORDS[issue]), f"M{issue}: input qualification missing")
    verdicts = {"native":"pass", **{role: value["expected"] for role,value in draft["outputs"].items()}}
    groups = re.findall(r"^role (\S+)\n(.*?)^verdict \1 (\S+)$",text,re.M | re.S)
    require({key:verdict for key,_,verdict in groups} == verdicts and len(groups)==len(verdicts)
            and text.rstrip().endswith("TEST_DONE"), f"M{issue}: wrong control verdicts")
    measurements = {}
    for role, trace, verdict in groups:
        stats = re.search(r"^section faces=(\d+) edges=(\d+) vertices=(\d+) length=(\S+)$",trace,re.M)
        require(stats is not None,f"{role}: missing actual length or topology")
        faces, edges, vertices = map(int,stats.groups()[:3])
        length = float(stats[4])
        segments = sorted(tuple(sorted((coords(a.split(",")),coords(b.split(",")))))
                          for a,b in re.findall(r"^edge (\S+) (\S+)$",trace,re.M))
        require(faces==0 and edges==len(segments), f"{role}: mismatched section edge count")
        if role == "native":
            right=-1
            for a,b in segments:
                require(abs(a[0]-right)<=TOL and math.hypot(*a[1:])<=TOL and math.hypot(*b[1:])<=TOL
                        and b[0]>a[0], "native: wrong support or missing/overlapping interval")
                right=b[0]
            require(abs(right-2)<=TOL and abs(length-3)<=TOL and vertices==edges+1,
                    "native: incomplete analytic section")
        else:
            wanted = draft["outputs"][role]
            points = {key:coords(v) for key,v in wanted["points"].items()}
            planned = sorted(tuple(sorted((points[a],points[b]))) for a,b in wanted["edges"])
            planned_length = sum(math.dist(a,b) for a,b in planned)
            require(len(planned)==edges and vertices==len(points) and abs(length-planned_length)<=TOL
                    and all(math.dist(p,q)<=TOL for observed,expected in zip(segments,planned)
                            for p,q in zip(observed,expected)), f"{role}: control shape did not form")
        measurements[role]={"verdict":verdict,"length":length,"edges":edges,"vertices":vertices,"endpoints":segments}
    return measurements


def check_receipts(issue, draft, archive, lock, manifest_path):
    out, entry = archive/"output", archive/"entry-check/workspace/output"
    files = {f"M{issue}-{role}.brep" for role in {*draft["outputs"],"native"}}
    expected_files = {f"output/{name}" for name in prior.BASE_FILES}
    expected_files |= {f"entry-check/workspace/output/{name}" for name in files|{"entry-layout.txt","specialist.json"}}
    idxp = out/"evidence-index.json"
    idx = read(idxp)
    actual = {p.relative_to(archive).as_posix() for p in archive.rglob("*") if p.is_file()}
    require(idx["files_sha256"].keys()==expected_files and actual==expected_files|{"output/evidence-index.json"}
            and all(sha(archive/name)==digest for name,digest in idx["files_sha256"].items()),
            f"M{issue}: receipt set or hash mismatch")
    source, build, base, tool = (read(out/name) for name in ("source.json","build-receipt.json","common-six.json","toolchain.json"))
    specialist = read(entry/"specialist.json")
    suite = draft["proposed_suite"].split("@")[0]
    manifest = read(manifest_path)
    checkpoint, = manifest["checkpoints"]
    result = specialist["checkpoint"]
    source_id = draft["source_id"]
    require(source==specialist["source"] and source["source_id"]==base["source_id"]==idx["source_id"]==lock["source_id"]==source_id
            and source["commit"]==base["baseline_commit"]==lock["commit"]
            and source["tree_sha256"]==base["baseline_tree_sha256"]==lock["materialized_tree_sha256"]
            and source["verification_status"]=="verified_git"
            and specialist["toolchain_id"]==base["toolchain"]==lock["toolchain"]
            and (out/"git-tree.txt").read_text().strip()==TREE_OBJECT[issue], f"M{issue}: source identity drift")
    require(tool=={"platform":"Linux x86_64","gcc":"13.3.0","g++":"13.3.0","cmake":"cmake version 3.28.3","tcl":"8.6.14"},
            f"M{issue}: wrong installed toolchain")
    cfg, run = build["configure"], build["build"]
    require(cfg["return_code"]==run["return_code"]==0 and not cfg["timed_out"] and not run["timed_out"]
            and cfg["command"][:5]==["/logger/cmake","-S","/source","-B","/workspace/build"]
            and all(f in cfg["command"] for f in ("-DCMAKE_C_COMPILER=gcc","-DCMAKE_CXX_COMPILER=g++",
                                                  "-DCMAKE_C_FLAGS_RELEASE=-O0 -DNDEBUG","-DCMAKE_CXX_FLAGS_RELEASE=-O0 -DNDEBUG"))
            and run["command"]==["/logger/cmake","--build","/workspace/build","--target","DRAWEXE","TKTopTest","--parallel","2"]
            and (out/"build.exit").read_text().strip()=="0" and (out/"replay.exit").read_text()=="common=0\nspecialist=0\n",
            f"M{issue}: clean build did not qualify")
    require(specialist["protocol"]=="registered-cpp-checkpoint-existing-build-v1"
            and specialist["suite"]=={"id":suite,"version":"1"} and manifest["source_ids"]==[source_id]
            and specialist["suite_sha256"]==sha(manifest_path)
            and result["id"]==checkpoint["id"]==issue+"-regular-section"
            and result["case"]==checkpoint["case"] and specialist["case_sha256"]==sha(BUNDLE/checkpoint["case"])
            and checkpoint["runner_options"]["inputs"]==[f"{SUPPORT}/m{issue}.txt"]
            and specialist["inputs_sha256"]=={f"{SUPPORT}/m{issue}.txt":sha(BUNDLE/SUPPORT/f"m{issue}.txt")}
            and specialist["runner_sha256"]==sha(REPO/"backend/suite_driver.py")
            and specialist["build_receipt_sha256"]==sha(out/"build-receipt.json")
            and specialist["build_files_sha256"]==sha(out/"build-files.sha256")
            and specialist["model_called"] is False and specialist["authored_inputs_only"] is True
            and result["status"]=="passed" and result["compile"]["return_code"]==result["result"]["return_code"]==0
            and (entry/"entry-layout.txt").read_text()=="output_directory_before_probe=absent\noutput_directory_after_probe=present\n",
            f"M{issue}: wrong case, selector, or formal entry")
    require(base["status"]=="PASS" and base["build"]["status"]=="PASS" and base["cases"].keys()==prior.previous.CORE
            and all(v["geometry"]["status"]=="PASS" and v["wrong_shape"]["status"]=="FAIL"
                    and v["expected_fault_rejected"] is True for v in base["cases"].values())
            and base["files_sha256"]=={name:sha(HERE.parent/name) for name in ("replay.py","probe.cxx")},
            f"M{issue}: incomplete common probes")
    libs={Path(name).name:digest for digest,name in (s.split(maxsplit=1) for s in (out/"build-files.sha256").read_text().splitlines())}
    core_fps, special_fps = base["kernel_libraries_sha256"], specialist["linked_libraries_sha256"]
    require(len(core_fps)==idx["build_fingerprints_verified"]==11
            and special_fps and len(special_fps)==idx["specialist_fingerprints_verified"]
            and all(core_fps.get(name)==digest for name,digest in special_fps.items())
            and all(libs.get(name.split(".so")[0]+".so")==digest for name,digest in core_fps.items())
            and "CMakeCache.txt" in libs, f"M{issue}: mismatched build fingerprints")
    shapes=specialist["artifacts_sha256"]
    require(shapes.keys()==files and len(files)==idx["brep_hashes_verified"]
            and all(sha(entry/name)==digest for name,digest in shapes.items()), f"M{issue}: wrong BREP artifacts")
    expected=draft["outputs"]
    bad={shapes[f"M{issue}-{r}.brep"] for r,x in expected.items() if x["expected"]!="pass"}
    good={shapes[f"M{issue}-{r}.brep"] for r,x in expected.items() if x["expected"]=="pass"}|{shapes[f"M{issue}-native.brep"]}
    require(len(bad)==sum(x["expected"]!="pass" for x in expected.values()) and bad.isdisjoint(good),
            f"M{issue}: wrong-output fixtures are not distinct")
    return {
        "qualification":"CALIBRATED","suite":draft["proposed_suite"],"formal":record(entry/"specialist.json"),
        "archive_index":record(idxp),"source":record(out/"source.json"),"build_receipt":record(out/"build-receipt.json"),
        "build_fingerprints":record(out/"build-files.sha256"),"entry_layout":record(entry/"entry-layout.txt"),
        "common":{"status":"CALIBRATED","receipt":record(out/"common-six.json")},
        "geometry":match_geometry(result["result"]["output_tail"],issue,draft),
        "build_seconds":run["elapsed_seconds"],
    }


def ledgers():
    old_ledger, old_items = PREVIOUS/"ledger.json", PREVIOUS/"registered-items.json"
    ledger, items = read(old_ledger), read(old_items)
    lock_path = BUNDLE/"sources.lock.json"
    require(ledger["source_lock"]==record(lock_path),"source lock drift")
    catalog={r["id"]+"@"+r["version"]:r["path"] for r in read(BUNDLE/"catalog.json")["evaluation_suites"]}
    locks={r["source_id"]:r for r in read(lock_path)["sources"]}
    versions={r["source_id"]:r for r in ledger["rows"]}
    added=set()
    for issue,draft in read(DRAFT)["candidates"].items():
        archive = HERE/"receipts"/f"m{issue}"
        suite,source = draft["proposed_suite"],draft["source_id"]
        if not archive.is_dir():
            require(suite not in catalog, f"M{issue}: optional suite has no archive")
            continue
        lock, row = locks[source],versions[source]
        require(row["specialist"]==row["common_six"]=="NOT_RUN"
                and all(row[key]==lock[key] for key in ("commit","materialized_tree_sha256","toolchain"))
                and all(g["default_suite"]["id"]!=suite.split("@")[0] for g in row["groups"]),
                f"M{issue}: prior register state changed")
        evidence=check_receipts(issue,draft,archive,lock,BUNDLE/catalog[suite])
        row.update(specialist="CALIBRATED",common_six="CALIBRATED",evidence=evidence,
                   latest_attempt={"status":"CALIBRATED","scope":"ordinary synthetic planar Section",
                                   "suite":suite,"formal":evidence["formal"]})
        items["blocked_proposals"]=[r for r in items["blocked_proposals"] if r["source_id"]!=source]
        items["rows"].append({"source_id":source,"suite":suite,"checkpoint":issue+"-regular-section",
                              "default_suite":False,"status":"CALIBRATED","evidence":evidence["formal"]})
        added.add(suite)
    require(added,"no archive passed formal qualification")
    items["rows"].sort(key=lambda r:(r["suite"],r["checkpoint"],r["source_id"]))
    require([r for r in items["rows"] if r["suite"] not in added]==read(old_items)["rows"],"prior scores changed")
    items.update(previous=record(old_items),registered=len(items["rows"]),counts=dict(Counter(r["status"] for r in items["rows"])))
    states=Counter(v["specialist"] for v in ledger["rows"])
    ledger["previous"]=record(old_ledger)
    ledger["counts"].update(specialist_states=dict(states),specialist_calibrated=states["CALIBRATED"],
                            common_and_specialist=sum(v["specialist"]==v["common_six"]=="CALIBRATED" for v in ledger["rows"]),
                            blocked_not_run=len(items["blocked_proposals"]))
    return ledger,items


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    ledger,items=ledgers()
    encode=lambda d:(json.dumps(d,indent=2,ensure_ascii=False)+"\n").encode()
    path=HERE/"registered-items.json"
    data=encode(items)
    ledger["registered_items"]={"path":path.relative_to(REPO).as_posix(),"sha256":hashlib.sha256(data).hexdigest(),
                                "registered":items["registered"],"counts":items["counts"]}
    for path,content in ((path,data),(HERE/"ledger.json",encode(ledger))):
        if args.write:
            path.write_bytes(content)
        else:
            require(path.read_bytes()==content,f"{path.name}: archive and ledger differ")
    print(ledger["counts"])
    print("Registered:",items["registered"],items["counts"])


if __name__=="__main__":
    main()
