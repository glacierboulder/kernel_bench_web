"""Select one frozen NG-05T checkpoint and capture its single DRAW call."""

from pathlib import Path
import json
import os
import shutil
import sys

from ws01 import BIN, INC, INPUTS, LIB, PROJECT, PROJECTION, WORK
from ws01 import actual_libs, build_info, checked, isolated, load, run, save, sha

CHECKPOINT = "mantis-32850-regression"
SUITE = "NG-05T-v1-checks@1"
ROLES = ("baseline", "reference")


def stage(projection, output):
    from backend.occt_runtime import install

    manifest = load(checked(projection["manifest"]))
    registry = load(checked(projection["registry"]))
    entry, = projection["selected_suite"]["checkpoints"]
    assert [item for item in manifest["checkpoints"] if item["id"] == CHECKPOINT] == [entry]
    excluded = [item["id"] for item in manifest["checkpoints"] if item["id"] != CHECKPOINT]
    assert excluded == projection["excluded_checkpoint_ids"] and len(excluded) == 11
    route = registry["suites"][SUITE]
    assert {**route, "checkpoints": {CHECKPOINT: route["checkpoints"][CHECKPOINT]}} == projection["selected_runtime"]
    lock, = [row for row in load(checked(projection["lock_file"]))["sources"]
             if row["source_id"] == projection["source_lock"]["source_id"]]
    assert lock == projection["source_lock"] and manifest["source_ids"] == [lock["source_id"]]

    control = output / "evaluation"
    assets = control / "private/evaluator_assets"
    cases = output / "cases"
    case = cases / entry["case"]
    case.parent.mkdir(parents=True)
    shutil.copyfile(checked(projection["selected_case"]), case)
    assert sha(case) == projection["selected_case"]["sha256"]
    for item in projection["engine_assets"]:
        path = checked(item)
        target = assets / path.relative_to(PROJECT / "benchmarks/occt/evaluation/cases/evaluator_assets")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    (control / "scripts").mkdir()
    (control / "private/evaluators").mkdir()
    copied_manifest = output / "manifest-copy/evaluation/runtime.json"
    copied_manifest.parent.mkdir(parents=True)
    save(copied_manifest, {"schema_version": 1, "suites": {SUITE: projection["selected_runtime"]}})
    adapter = control / "scripts/run_draw_case.py"
    checked(projection["official_install"])
    assert install(copied_manifest.parents[1], projection["selected_suite"], control, case_root=cases,
                   assets_root=assets, draw_target=adapter, build_target=control / "private/evaluators/run_eval.py") == projection["selected_runtime"]
    assert sha(adapter) == projection["official_adapter"]["sha256"]
    shutil.copyfile(checked(projection["official_suite_driver"]), control / "suite_driver.py")
    save(control / "suite.json", projection["selected_suite"])
    assert list(p for p in cases.rglob("*") if p.is_file()) == [case]


def preflight(projection):
    for name, digest in projection["observer_files"].items():
        assert sha(WORK / name) == digest
    materials = {}
    # Verify both identities before starting either actual DRAW run.
    for role in ROLES:
        build = build_info(role, projection)
        output = WORK / role
        output.mkdir()
        stage(projection, output)
        compiler = run(isolated(build, output, ["/usr/bin/clang++-10", "--version"]), output, "compiler", 20)
        compiler.check_returncode()
        assert compiler.stdout.splitlines()[0].strip() == build["compiler"].strip()
        args = ["/usr/bin/clang++-10", "-std=c++11", "-O2", "-I" + INC,
                "/inputs/read.cxx", "-o", "/out/reader", "-L" + LIB, "-lTKGeomAlgo",
                "-lTKTopAlgo", "-lTKBRep", "-lTKGeomBase", "-lTKG3d", "-lTKG2d",
                "-lTKMath", "-lTKernel"]
        run(isolated(build, output, args), output, "compile-reader", 90).check_returncode()
        materials[role] = {**build, "reader_sha256": sha(output / "reader")}
    save(WORK / "preflight.json", {"suite": SUITE, "checkpoint": CHECKPOINT,
                                  "roles": materials, "projection_sha256": sha(PROJECTION),
                                  "formal_executions": 0})
    print("Verified both retained builds and compiled the geometry readers.", flush=True)


def inside():
    root = Path("/out")
    control = root / "evaluation"
    sys.path.insert(0, str(control))
    from suite_driver import _execute, checkpoint_status

    suite = load(control / "suite.json")
    assert f'{suite["id"]}@{suite["version"]}' == SUITE
    entry, = suite["checkpoints"]
    assert entry["id"] == CHECKPOINT
    result = _execute(entry, case_root=root / "cases", build=Path("/workspace/build"),
                      source=Path("/workspace/source"), work=root,
                      draw_runner=control / "scripts/run_draw_case.py")
    print(json.dumps({"suite": SUITE, "id": CHECKPOINT, "status": checkpoint_status(result), **result}))


def traced(build, output, prefix, command, capture=False):
    args = isolated(build, output, command)
    env = ["--setenv", "LD_DEBUG", "libs", "--setenv", "LD_DEBUG_OUTPUT", "/out/" + prefix]
    if capture:
        env += ["--setenv", "PYTHONPATH", "/inputs"]
    return args[:-len(command)] + env + command


def evaluate(role, projection):
    pre = load(WORK / "preflight.json")
    assert sha(PROJECTION) == pre["projection_sha256"]
    build = pre["roles"][role]
    output = WORK / role
    assert sha(output / "reader") == build["reader_sha256"]
    save(output / "formal-started.json", {"suite": SUITE, "checkpoint": CHECKPOINT,
                                         "case_sha256": projection["selected_case"]["sha256"],
                                         "preflight_sha256": sha(WORK / "preflight.json")})
    proc = run(traced(build, output, "formal-loader",
                      ["/py/bin/python", "-B", "/out/replay.py", "inside"], capture=True), output, "formal", 130)
    proc.check_returncode()
    formal = json.loads(proc.stdout)
    assert formal["id"] == CHECKPOINT and formal["suite"] == SUITE
    assert formal["result"]["case_sha256"] == projection["selected_case"]["sha256"]
    save(output / "formal-result.json", formal)
    libraries = actual_libs(build, output, "formal-loader", BIN)
    assert any("libTKTopTest.so" in path for path in libraries["libraries"])
    save(output / "formal-libraries.json", libraries)
    assert not (output / "observation-error.txt").exists()
    call, count, tol = (output / "observation.txt").read_text().splitlines()
    assert call == "bopcurves f2 f1"
    raw = formal["result"]["raw_result"]
    assert raw["return_code"] == 0 and not raw["timed_out"]
    assert not raw["infrastructure_tcl_error"] and not raw["occt_error_detected"]
    assert raw["assertions"] == int(count) + 3
    assert raw["passed"] or raw["expected_oracle_error"]

    records = []
    for index in range(1, int(count)+1):
        name = f"c_{index}"
        line = (output / (name + ".draw")).read_text().splitlines()[1]
        _, lo, hi = line.split()
        records.append(f"{name} {lo} {hi}")
    (output / "curves.txt").write_text("\n".join(records) + "\n")
    reader = run(traced(build, output, "reader-loader", ["/out/reader"]), output, "read-geometry", 40)
    reader.check_returncode()
    (output / "geometry.txt").write_text(reader.stdout)
    save(output / "reader-libraries.json", actual_libs(build, output, "reader-loader", "/out/reader"))
    files = (["f1.brep", "f2.brep", "wrapper-original.tcl", "geometry.txt", "observation.txt",
              "formal-result.json", "formal-libraries.json", "reader-libraries.json"]
             + [f"c_{index}.draw" for index in range(1, int(count)+1)])
    save(output / "result.json", {"role": role, "formal_verdict": formal["status"], "curve_count": int(count),
                                  "reported_tolerance": float(tol), "formal_executions": 1,
                                  "observed_source_tree": build["tree_sha256"],
                                  "sha256": {name: sha(output / name) for name in files}})
    print(f"{role}: {formal['status']}, {count} observed intersection curves", flush=True)


if __name__ == "__main__":
    phase, = sys.argv[1:]
    if phase == "inside":
        inside()
    else:
        assert os.uname().nodename == "ws01"
        sys.path.insert(0, str(PROJECT))
        os.environ["BENCH_CONFIG"] = str(WORK / "no-live-config.json")
        projection = load(PROJECTION)
        assert (projection["suite"], projection["checkpoint"]) == (SUITE, CHECKPOINT)
        if phase == "preflight":
            preflight(projection)
            for role in ROLES:
                shutil.copyfile(__file__, WORK / role / "replay.py")
                shutil.copyfile(__file__.replace("replay.py", "ws01.py"), WORK / role / "ws01.py")
        else:
            assert phase in ROLES
            evaluate(phase, projection)
