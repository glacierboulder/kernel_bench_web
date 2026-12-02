"""Replay the new synthetic controls on their separately locked retained builds."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

WORK = Path(__file__).resolve().parent
ROOT = WORK.parent
PROJECTS = ROOT.parent
CASE_ROOT = WORK / "inputs"
LIB = "/workspace/build/lin64/gcc/lib"
ARCHIVE = {
    "common": ("rollout16.UFbkiaU1", "common",
             "5ce5cb25437134dd80c145851e91d38772688c7007978b5350e2f67b5db60853",
             "fae3b4396b7fa886827deb57122cbb052eef39f8eac262e9fed1c599e1ab0a4d"),
    "copy": ("rollout11.YaEfGahr", "fillet",
             "28e3536187ce34f81f628f9ec37e15f7639b32281fa0f527c8f2eee7501d349f",
             "33af2a7bc2fc0c2a73da4fc60c13ce15ff1e1dd5a790e5d14f04608af215d74f"),
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def inside():
    output = Path("/out")
    from suite_driver import _execute, checkpoint_status

    entry, = read(output / "suite.json")["checkpoints"]
    assert entry["id"] in ("valid-disjoint-arcs", "copied-box-fillet")
    result = _execute(entry, case_root=Path("/inputs"), build=Path("/workspace/build"),
                      source=Path("/workspace/source"), work=output, draw_runner=output / "unused")
    print(json.dumps({"checkpoint": entry["id"], "status": checkpoint_status(result), **result}))


def main(role):
    assert os.uname().nodename == "ws01"
    sys.path.insert(0, str(ROOT))
    os.environ["BENCH_CONFIG"] = str(WORK / "no-live-config.json")
    from backend.source_cache import tree_sha256

    dirname, component, identity_hash, runtime_hash = ARCHIVE[role]
    archive = PROJECTS / dirname / "receipts" / component
    identity, runtime = archive / "identity.json", archive / "runtime.json"
    assert sha(identity) == identity_hash and sha(runtime) == runtime_hash
    archived, config = read(identity), read(runtime)
    source, build = Path(archived["source"]), Path(archived["build"])
    assert tree_sha256(source) == archived["observed_tree"] == archived["materialized_tree_sha256"]
    assert sha(build / "CMakeCache.txt") == config["cache_sha256"]
    toolkits = {p.name: sha(p) for p in sorted((build / "lin64/gcc/lib").glob("libTK*.so"))}
    assert toolkits == config["libraries"]
    lock, = [row for row in read(ROOT / "benchmarks/occt/sources.lock.json")["sources"]
             if row["source_id"] == archived["source_id"]]
    assert (lock["toolchain"], lock["commit"], lock["materialized_tree_sha256"]) == (
        config["toolchain"], archived["source_commit"], archived["observed_tree"])
    suite = read(WORK / f"{role}-suite.json")
    entry, = suite["checkpoints"]
    assert suite["source_ids"] == [lock["source_id"]]
    assert entry["case"].startswith("evaluation/cases/version-regressions/16/")
    assert not entry["runner_options"].get("inputs")
    case = CASE_ROOT / entry["case"]
    driver = ROOT / "backend/suite_driver.py"
    assert sha(driver) == "144cbdc3bc0bef78180e0e8c107149aa8ffe9b86709af51f61f97d8225fedca5"
    out = WORK / role
    out.mkdir()
    for file in (driver, Path(__file__)):
        shutil.copyfile(file, out / file.name)
    save(out / "suite.json", suite)
    save(out / "preflight.json", {"source_lock": lock, "source": str(source), "build": str(build),
                                  "identity_sha256": identity_hash, "runtime_sha256": runtime_hash,
                                  "case_sha256": sha(case), "suite_sha256": sha(WORK / f"{role}-suite.json"),
                                  "frozen_input_count": 0, "runner_sha256": sha(driver)})

    archived_sandbox = PROJECTS / "rollout12.gIoEAq5S/sandbox_v3.py"
    assert sha(archived_sandbox) == "13993a66eab78dac44a74755dec6f92ed033d50cdb2d08caa059668b02622dd9"
    spec = importlib.util.spec_from_file_location("sandbox", archived_sandbox)
    sandbox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sandbox)
    sandbox.D = WORK
    args = sandbox.sandbox("plane", source, build, out, [])
    env = ["--setenv", "LD_LIBRARY_PATH", LIB, "--setenv", "BENCH_CXX", "/usr/bin/g++",
           "--setenv", "BENCH_TOOLCHAIN_NAME", "gcc"]
    version = subprocess.check_output([*args, *env, "/usr/bin/g++", "--version"], text=True, timeout=20)
    assert version.splitlines()[0] == config["compiler"]
    tracing = ["--setenv", "LD_DEBUG", "libs", "--setenv", "LD_DEBUG_OUTPUT", "/out/loader"]
    result = subprocess.run([*args, *env, *tracing, "/usr/bin/python3", "-B", "/out/run_ws01.py", "inside"],
                            text=True, capture_output=True, timeout=145)
    save(out / "process.json", {"exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
    result.check_returncode()
    verdict = json.loads(result.stdout)
    assert verdict["checkpoint"] == entry["id"]
    print(json.dumps(verdict), flush=True)
    native_binary = f"/out/{entry['id']}.exe"
    traces = [p for p in out.glob("loader.*") if any(
        native_binary in line for line in p.read_text().splitlines() if "transferring control:" in line)]
    if traces:
        trace, = traces
        loaded = {}
        for name in set(re.findall(r"calling init:\s*(/\S+)", trace.read_text())):
            if name.startswith(LIB + "/"):
                key = Path(name).name
                digest = sha(build / "lin64/gcc/lib" / key)
                assert digest == toolkits[key.split(".so")[0] + ".so"]
            else:
                assert not Path(name).name.startswith("libTK"), name
                digest = sha(sandbox.IMAGE / name.lstrip("/"))
            loaded[name] = digest
        assert any("libTKBRep.so." in name for name in loaded)
        verdict.update(actual_libraries=loaded, loader_trace=trace.name, loader_trace_sha256=sha(trace))
    verdict.update(preflight_sha256=sha(out / "preflight.json"), formal_executions=1 if traces else 0)
    save(out / "receipt.json", verdict)
    return 0 if verdict["passed"] and traces else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["inside"]:
        inside()
    else:
        sys.exit(main(sys.argv[1]))
