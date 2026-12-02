"""Run the one ordinary M25102 Section in the retained benchmark sandbox."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

RUN = Path(__file__).resolve().parent
PROJECT = RUN.parent
BACKEND = PROJECT / "rollout38.lb0mgUeB"
ARCHIVE = PROJECT / "m24097-m25102-m25342-20261126.Uf9F1Mb6/formal"
CASE = Path("evaluation/cases/single20/occt-25102/1/qualified_geometry.tcl")
LIB = "/workspace/build/lin64/clang/lib"
DRAW = "/workspace/build/lin64/clang/bin/DRAWEXE"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def generated_program(case):
    lines = case.read_text().split("if {$healthy} {\n", 1)[1].splitlines()[:4]
    assert lines == [
        "    plane first_support 0 0 0 0 0 1",
        "    plane second_support 0 0 0 0 1 0",
        "    mkface first first_support -5 5 -5 5",
        "    mkface second second_support -5 5 -5 5",
    ]
    assert "if {$healthy} {set operation_error [catch {bsection result first second} operation_log]}" in case.read_text()
    return "\n".join(["pload TOPTEST", *(line.strip() for line in lines), "bsection result first second",
                      "save result /workspace/result.brep", 'puts "CAPTURED_SECTION"']) + "\n"


def execute(argv, out, name, timeout, limits):
    started = time.monotonic()
    done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, preexec_fn=limits)
    save(out / (name + ".json"), {"exit": done.returncode, "seconds": time.monotonic() - started,
                                 "stdout": done.stdout, "stderr": done.stderr})
    done.check_returncode()
    return done.stdout


def loaded(out, prefix, binary, build, proof, python_root):
    traces = [p for p in out.glob(prefix + ".*") if any(binary in line for line in p.read_text().splitlines()
              if "transferring control:" in line)]
    trace, = traces
    libraries = {}
    for filename in set(re.findall(r"calling init:\s*(/\S+)", trace.read_text())):
        name = Path(filename).name
        if filename.startswith(LIB + "/"):
            host = build / "lin64/clang/lib" / name
            key = "lin64/clang/lib/" + name.split(".so")[0] + ".so"
            assert sha(host) == proof["binaries_sha256"][key], filename
        else:
            assert not name.startswith("libTK")
            assert filename.startswith(("/lib/", "/usr/lib/", "/lib64/", str(python_root) + "/")), filename
            host = Path(filename)
        libraries[filename] = sha(host)
    assert any("libTKBRep.so" in name for name in libraries)
    return {"trace": trace.name, "trace_sha256": sha(trace), "libraries": dict(sorted(libraries.items()))}


def main():
    assert os.uname().nodename == "ws01"
    plan = read(RUN / "plan.json")
    for name, digest in plan["backend_sha256"].items():
        assert sha(BACKEND / name) == digest, name
    assert sha(ARCHIVE / "build.json") == plan["archive_build_sha256"]
    receipt_file = ARCHIVE / "25102/receipt.json"
    assert sha(receipt_file) == plan["archive_receipt_sha256"]
    receipt = read(receipt_file)
    assert receipt["suite"] == "occt-single20-25102-checks@1" and receipt["checkpoint"]["passed"]
    case = ARCHIVE / "25102/workspace/cases" / CASE
    assert sha(case) == receipt["inputs_sha256"][CASE.as_posix()] == plan["case_sha256"]
    assert sha(RUN / "inspect.cxx") == plan["reader_sha256"]
    proof = read(ARCHIVE / "build.json")
    assert proof["source"] == plan["source_lock"]
    source, build = (Path(proof[k]) for k in ("source_directory", "build_directory"))
    sys.path.insert(0, str(BACKEND))
    os.environ["BENCH_CONFIG"] = str(RUN / "no-config.json")
    os.environ.pop("CONDA_EXE", None)
    from backend.sandbox import CONDA, command, limits
    from backend.source_cache import tree_sha256

    assert str(CONDA) == str(PROJECT / "runtime/py311")
    assert tree_sha256(source) == proof["source_tree_sha256"] == plan["source_lock"]["materialized_tree_sha256"]
    assert sha(build / "CMakeCache.txt") == proof["cmake_cache_sha256"]
    assert all(sha(build / name) == digest for name, digest in proof["binaries_sha256"].items())
    assert len(proof["binaries_sha256"]) == 24
    print("Verified the source tree, CMake cache and 24 frozen binaries.", flush=True)
    out = RUN / "capture"
    out.mkdir()
    (out / "capture.tcl").write_text(generated_program(case))
    profile = proof["source"]["toolchain"]
    init_script = CONDA / "lib/tcl8.6/init.tcl"
    assert sha(init_script) == plan["tcl_init_sha256"]
    env = {"CASROOT":"/workspace/source", "DRAWHOME":"/workspace/source/src/DrawResources",
           "DRAWDEFAULT":"/workspace/source/src/DrawResources/DrawDefault",
           "CSF_DrawPluginDefaults":"/workspace/source/src/DrawResources",
           "CSF_OCCTResourcePath":"/workspace/source/src", "CSF_OCCTLibPath":LIB,
           "LD_LIBRARY_PATH":LIB + ":" + str(CONDA / "lib"), "TCL_LIBRARY":str(init_script.parent),
           "MMGT_CLEAR":"1", "BENCH_TOOLCHAIN_NAME":"clang-o0"}
    mounts = [(source, "/workspace/source", False), (build, "/workspace/build", False),
              (RUN / "inspect.cxx", "/inspect.cxx", False)]
    sandbox = command(out, mounts=mounts, env=env)
    compiler = execute([*sandbox, "/usr/bin/clang++-10", "--version"], out, "compiler", 20, limits)
    assert "clang version 10." in compiler
    execute([*sandbox, "/usr/bin/clang++-10", "-std=c++11", "-O0", "-I/workspace/build/inc",
             "/inspect.cxx", "-L"+LIB, "-lTKTopAlgo", "-lTKBRep", "-lTKGeomBase",
             "-lTKG3d", "-lTKG2d", "-lTKMath", "-lTKernel", "-ldl", "-o", "/workspace/inspect"],
            out, "compile-reader", 90, limits)
    save(out / "preflight.json", {"source":proof["source"], "profile":profile,
                                "source_tree_sha256":proof["source_tree_sha256"], "binary_count":len(proof["binaries_sha256"]),
                                "original_receipt_sha256":sha(receipt_file), "plan_sha256":sha(RUN / "plan.json")})
    save(out / "capture-started.json", {"formal_scoring":False,"section_calls_requested":1})
    capture = command(out, mounts=mounts, env={**env,"LD_DEBUG":"libs","LD_DEBUG_OUTPUT":"/workspace/draw-loader"})
    log = execute([*capture, DRAW, "-b", "-f", "/workspace/capture.tcl"], out, "draw-process", 90, limits)
    assert log.splitlines().count("CAPTURED_SECTION") == 1 and (out / "result.brep").is_file()
    draw_libs = loaded(out, "draw-loader", DRAW, build, proof, CONDA)
    assert any("libTKTopTest.so" in path for path in draw_libs["libraries"])
    save(out / "draw-libraries.json", draw_libs)
    observe = command(out, mounts=mounts, env={**env,"LD_DEBUG":"libs","LD_DEBUG_OUTPUT":"/workspace/reader-loader"})
    geometry = execute([*observe, "/workspace/inspect", "/workspace/result.brep"], out, "inspect-process", 50, limits)
    save(out / "geometry.json", json.loads(geometry))
    save(out / "reader-libraries.json", loaded(out, "reader-loader", "/workspace/inspect", build, proof, CONDA))
    print("Captured one finite result edge and its parameter interval.", flush=True)


if __name__ == "__main__":
    main()
