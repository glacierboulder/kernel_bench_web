"""Rebuild frozen patches on the calibrated baseline and replay one optional C++ check."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

WORK = Path(__file__).resolve().parent
ROOT = WORK.parent
PROJECTS = ROOT.parent
CALIBRATION = ROOT / "remaining-controls-20261201"
REFERENCE_CALIBRATION = ROOT / "remaining-controls-20261201-copy-v2"
LIB = "/workspace/build/lin64/gcc/lib"
OLD_RUNNER_SHA = "6fa17d32540a5e75beb36040c2d0671c50d69fd7e1008b9f4c0db5bd0be0e8a0"
SANDBOX_SHA = "13993a66eab78dac44a74755dec6f92ed033d50cdb2d08caa059668b02622dd9"


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay(label):
    assert os.uname().nodename == "ws01"
    old_runner = CALIBRATION / "run_ws01.py"
    assert hashlib.sha256(old_runner.read_bytes()).hexdigest() == OLD_RUNNER_SHA
    calibrated = import_file("calibrated_runner", old_runner)
    sha, read, save = calibrated.sha, calibrated.read, calibrated.save
    job = read(WORK / "manifest.json")[label]
    role = job["role"]
    original_root = CALIBRATION if role == "common" else REFERENCE_CALIBRATION
    prior = original_root / role
    preflight = read(prior / "preflight.json")
    clean = read(prior / "receipt.json")
    assert sha(prior / "receipt.json") == job["clean_receipt_sha256"]
    assert sha(prior / "preflight.json") == clean["preflight_sha256"] and clean["passed"]
    lock = preflight["source_lock"]
    assert (lock["source_id"], lock["commit"], lock["materialized_tree_sha256"]) == (
        job["source_id"], job["base_commit"], job["base_tree_sha256"])
    patch = WORK / "inputs" / job["patch"]
    assert sha(patch) == job["patch_sha256"]

    suite_path = original_root / f"{role}-suite.json"
    suite = read(suite_path)
    entry, = suite["checkpoints"]
    assert suite["source_ids"] == [lock["source_id"]]
    assert entry["runner"] == "cpp_case_v1" and not entry["runner_options"].get("inputs")
    assert sha(suite_path) == job["suite_sha256"] == preflight["suite_sha256"]
    assert preflight["case_sha256"] == sha(original_root / "inputs" / entry["case"])
    driver = ROOT / "backend/suite_driver.py"
    assert sha(driver) == preflight["runner_sha256"]

    sys.path.insert(0, str(ROOT))
    os.environ["BENCH_CONFIG"] = str(WORK / "no-live-config.json")
    from backend.source_cache import tree_sha256

    source = Path(preflight["source"])
    build = Path(preflight["build"])
    assert tree_sha256(source) == job["base_tree_sha256"]
    archive_root, archive_name, _, runtime_hash = calibrated.ARCHIVE[role]
    runtime_path = PROJECTS / archive_root / "receipts" / archive_name / "runtime.json"
    assert sha(runtime_path) == runtime_hash == preflight["runtime_sha256"]
    runtime = read(runtime_path)
    assert sha(build / "CMakeCache.txt") == runtime["cache_sha256"]
    assert {p.name: sha(p) for p in (build / "lin64/gcc/lib").glob("libTK*.so")} == runtime["libraries"]
    sandbox_file = PROJECTS / "rollout12.gIoEAq5S/sandbox_v3.py"
    assert sha(sandbox_file) == SANDBOX_SHA
    sandbox = import_file("sandbox", sandbox_file)
    sandbox.D = original_root
    env = ["--setenv", "LD_LIBRARY_PATH", LIB, "--setenv", "BENCH_CXX", "/usr/bin/g++",
           "--setenv", "BENCH_TOOLCHAIN_NAME", "gcc"]

    out = WORK / "receipts" / label
    out.mkdir(parents=True)
    for path in (driver, old_runner):
        shutil.copyfile(path, out / path.name)
    shutil.copyfile(suite_path, out / "suite.json")
    with tempfile.TemporaryDirectory(prefix=f"{label}-", dir=WORK) as temporary:
        patched_source = Path(temporary) / "source"
        patched_build = Path(temporary) / "build"
        shutil.copytree(source, patched_source, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        subprocess.run(["cp", "-a", "--reflink=auto", str(build), str(patched_build)], check=True)
        assert tree_sha256(patched_source) == job["base_tree_sha256"]
        with (out / "apply.log").open("wb") as log:
            for options in (["--check"], []):
                subprocess.run(["git", "apply", *options, str(patch)], cwd=patched_source,
                               stdout=log, stderr=subprocess.STDOUT, check=True)
        patched_tree = tree_sha256(patched_source)
        assert patched_tree != job["base_tree_sha256"]
        if job.get("expected_patched_tree_sha256"):
            assert patched_tree == job["expected_patched_tree_sha256"]

        build_command = ["/usr/bin/cmake", "--build", "/workspace/build", "--parallel", "2", "--target", job["target"]]
        cmd = sandbox.sandbox("plane", patched_source, patched_build, out, [], write=True)
        compiler = subprocess.check_output([*cmd, *env, "/usr/bin/g++", "--version"], text=True, timeout=20)
        assert compiler.splitlines()[0] == runtime["compiler"]
        save(out / "preflight.json", {
            "source_lock": lock, "patch_sha256": sha(patch), "patched_tree_sha256": patched_tree,
            "clean_receipt_sha256": sha(prior / "receipt.json"), "suite_sha256": sha(suite_path),
            "case_sha256": preflight["case_sha256"], "runner_sha256": sha(driver),
            "sandbox_sha256": sha(sandbox_file), "compiler": compiler.splitlines()[0],
            "clean_cache_sha256": runtime["cache_sha256"], "archived_input_count": 0,
        })
        start = time.monotonic()
        with (out / "build.log").open("wb") as log:
            rebuilt = subprocess.run([*cmd, *env, *build_command], stdout=log,
                                     stderr=subprocess.STDOUT, timeout=600)
        target = patched_build / "lin64/gcc/lib" / f"lib{job['target']}.so"
        save(out / "build.json", {
            "command": build_command, "exit": rebuilt.returncode, "seconds": time.monotonic() - start,
            "log_sha256": sha(out / "build.log"), "cache_sha256": sha(patched_build / "CMakeCache.txt"),
            "rebuilt_library_sha256": sha(target) if target.is_file() else None,
            "clean_library_sha256": runtime["libraries"][target.name],
        })
        if rebuilt.returncode != 0:
            return rebuilt.returncode
        assert sha(target) != runtime["libraries"][target.name], "target still has the baseline library"
        assert tree_sha256(patched_source) == patched_tree

        cmd = sandbox.sandbox("plane", patched_source, patched_build, out, [])
        trace_env = ["--setenv", "LD_DEBUG", "libs", "--setenv", "LD_DEBUG_OUTPUT", "/out/loader"]
        run = subprocess.run([*cmd, *env, *trace_env, "/usr/bin/python3", "-B", "/out/run_ws01.py", "inside"],
                             capture_output=True, text=True, timeout=145)
        save(out / "process.json", {"exit": run.returncode, "stdout": run.stdout, "stderr": run.stderr})
        run.check_returncode()
        result = json.loads(run.stdout)
        assert result["checkpoint"] == entry["id"]
        binary = f"/out/{entry['id']}.exe"
        traces = [path for path in out.glob("loader.*") if any(
            binary in line for line in path.read_text().splitlines() if "transferring control:" in line)]
        loaded = {}
        if traces:
            trace, = traces
            for path in set(re.findall(r"calling init:\s*(/\S+)", trace.read_text())):
                host = patched_build / "lin64/gcc/lib" / Path(path).name if path.startswith(LIB + "/") \
                    else sandbox.IMAGE / path.lstrip("/")
                loaded[path] = sha(host)
            loaded_target, = [key for key in loaded if key.startswith(f"{LIB}/{target.name}.")]
            assert loaded[loaded_target] == sha(target)
            result.update(loader_trace=trace.name, loader_trace_sha256=sha(trace))
        result.update(actual_libraries=loaded, formal_executions=len(traces), preflight_sha256=sha(out / "preflight.json"),
                      build_sha256=sha(out / "build.json"))
        save(out / "receipt.json", result)
        print(label, result["status"], result["result"]["output_tail"], flush=True)
        return 0 if result["passed"] and traces else 1


if __name__ == "__main__":
    sys.exit(replay(sys.argv[1]))
