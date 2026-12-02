"""Capture the retained NG-05T baseline geometry without invoking the scorer."""

import os
from pathlib import Path
import re
import shutil
import sys

WORK = Path(__file__).resolve().parent
PROJECT = WORK.parent
BASELINE = PROJECT / "m32850-group-replay-20261201"
REFERENCE = PROJECT / "m32850-group-replay-20261201-reference"
CHECKPOINT = "mantis-32850-regression"
SUITE = "NG-05T-v1-checks@1"

GATE = r'''proc m32850_binary_bytes {path} {
    set channel [open $path rb]
    set data [read $channel]
    close $channel
    return $data
}
foreach face {f1 f2} {
    set filename /out/generated-$face.brep
    save $face $filename
    if {[m32850_binary_bytes $filename] ne [m32850_binary_bytes /inputs/expected/$face.brep]} {
        error "generated face differs from its qualified frozen bytes: $face"
    }
}
set marker [open /out/input-qualified.txt {WRONLY CREAT EXCL}]
puts $marker "f1 and f2 match qualified BREP bytes before intersection"
close $marker
'''


def load_helpers(fingerprints):
    import hashlib
    path = BASELINE / "ws01.py"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == fingerprints["ws01.py"]
    sys.path.insert(0, str(BASELINE))
    import ws01
    ws01.WORK = WORK
    sys.path.insert(0, str(PROJECT))
    return ws01


def trace_command(helper, build, output, label, command, environment=()):
    sandbox = helper.isolated(build, output, command)
    settings = ["--setenv", "LD_DEBUG", "libs", "--setenv", "LD_DEBUG_OUTPUT", "/out/" + label]
    return sandbox[:-len(command)] + settings + list(environment) + command


def confirm_libraries(helper, build, libraries):
    for path, digest in libraries.items():
        if path.startswith(helper.LIB + "/"):
            host = Path(build["build"]) / "lin64/clang/lib" / Path(path).name
        elif path.startswith("/py/"):
            host = helper.PYROOT / path.removeprefix("/py/")
        else:
            assert path.startswith(("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")), path
            host = Path(path)
        assert helper.sha(host) == digest, path


def stage_inputs(helper, expected, case):
    text = case.read_text()
    payload = text.split("\npload MODELING\n", 1)[1]
    assert payload.count("set log [bopcurves f2 f1]\n") == 1
    generator, _ = payload.split("set log [bopcurves f2 f1]\n", 1)
    assert re.fullmatch(r"cylinder s1 [^\n]+\ntrim s1 s1 [^\n]+\n"
                        r"cylinder s2 [^\n]+\ntrim s2 s2 [^\n]+\nmkface f1 s1; mkface f2 s2\n", generator)
    inputs = WORK / "inputs"
    (inputs / "expected").mkdir(parents=True)
    observer = REFERENCE / "inputs/observe.tcl"
    assert helper.sha(observer) == expected["fixed_observer_sha256"]
    shutil.copyfile(observer, inputs / "observe.tcl")
    for name, digest in expected["input_brep_sha256"].items():
        path = REFERENCE / "reference" / name
        assert helper.sha(path) == digest
        shutil.copyfile(path, inputs / "expected" / name)
    (inputs / "generate.tcl").write_text("pload MODELING\n" + generator + GATE)
    (inputs / "intersect.tcl").write_text("set diagnostic [bopcurves f2 f1]\nputs $diagnostic\n")
    (inputs / "diagnose.tcl").write_text(
        "source /inputs/generate.tcl\nsource /inputs/observe.tcl\nsource /inputs/intersect.tcl\n")


def read_curves(helper, build, output, count):
    reader = BASELINE / "baseline/reader"
    assert helper.sha(reader) == build["reader_sha256"]
    shutil.copyfile(reader, output / "reader")
    (output / "reader").chmod(0o700)
    records = []
    for i in range(1, count + 1):
        name = f"c_{i}"
        bounds = (output / f"{name}.draw").read_text().splitlines()[1].split()
        kind, low, high = bounds
        assert kind == "8"
        records.append(f"{name} {low} {high}")
    (output / "curves.txt").write_text("\n".join(records) + "\n")
    result = helper.run(trace_command(helper, build, output, "reader-loader", ["/out/reader"]),
                        output, "reader", 45)
    result.check_returncode()
    (output / "geometry.txt").write_text(result.stdout)
    helper.save(output / "reader-libraries.json", helper.actual_libs(build, output, "reader-loader", "/out/reader"))


def main():
    import json
    assert os.uname().nodename == "ws01"
    expected = json.loads((WORK / "plan.json").read_text())
    helper = load_helpers(expected["original_sha256"])
    os.environ["BENCH_CONFIG"] = str(WORK / "no-live-config.json")
    for name, digest in expected["original_sha256"].items():
        assert helper.sha(BASELINE / name) == digest, name
    assert helper.sha(REFERENCE / "reference/formal-result.json") == expected["reference_formal_receipt_sha256"]
    projection = helper.load(BASELINE / "projection.json")
    prior = helper.load(BASELINE / "preflight.json")
    assert (prior["suite"], prior["checkpoint"]) == (SUITE, CHECKPOINT)
    assert projection["generated_input"]["external_fixture"] is False
    case = helper.checked(projection["selected_case"])
    assert helper.sha(case) == expected["case_sha256"]
    stage_inputs(helper, expected, case)

    build = helper.build_info("baseline", projection)
    receipt = prior["roles"]["baseline"]
    assert build == {key: value for key, value in receipt.items() if key != "reader_sha256"}
    build = receipt
    native = helper.load(BASELINE / "baseline/formal-libraries.json")["libraries"]
    confirm_libraries(helper, build, native)
    binary = Path(build["build"]) / "lin64/clang/bin/DRAWEXE"
    assert helper.sha(binary) == build["draw_sha256"]
    output = WORK / "receipts"
    output.mkdir()
    helper.save(output / "preflight.json", {
        "build": build, "expected_input_brep_sha256": expected["input_brep_sha256"],
        "case_sha256": helper.sha(case), "previous_loaded_library_count_verified": len(native),
        "observer_sha256": helper.sha(WORK / "inputs/observe.tcl"),
        "input_generator_sha256": helper.sha(WORK / "inputs/generate.tcl"),
        "formal_runs_requested": 0,
    })
    helper.save(output / "diagnostic-started.json", {"operation": "bopcurves f2 f1", "score": False})
    extra_env = ["--setenv", "DRAWDEFAULT", "/workspace/source/src/DrawResources/DrawDefault",
                 "--setenv", "CSF_OCCTLibPath", helper.LIB, "--setenv", "MMGT_CLEAR", "1"]
    command = [helper.BIN, "-b", "-f", "/inputs/diagnose.tcl"]
    process = helper.run(trace_command(helper, build, output, "draw-loader", command, extra_env),
                         output, "diagnostic", 100)
    process.check_returncode()
    assert (output / "input-qualified.txt").is_file()
    for name, digest in expected["input_brep_sha256"].items():
        assert helper.sha(output / name) == helper.sha(output / ("generated-" + name)) == digest
    assert not (output / "observation-error.txt").exists()
    call, count, tolerance = (output / "observation.txt").read_text().splitlines()
    assert call == "bopcurves f2 f1" and 1 <= int(count) <= 8
    libs = helper.actual_libs(build, output, "draw-loader", helper.BIN)
    assert libs["libraries"] == native
    helper.save(output / "diagnostic-libraries.json", libs)
    read_curves(helper, build, output, int(count))
    helper.save(output / "result.json", {
        "curve_count": int(count), "reported_tolerance": float(tolerance),
        "diagnostic_intersection_calls": 1, "new_formal_scoring_calls": 0, "new_reference_calls": 0,
        "loaded_libraries_equal_to_formal_baseline": True, "source_tree_sha256": build["tree_sha256"],
    })
    print(f"Saved {count} base curves; both input faces and all {len(native)} loaded libraries match.", flush=True)


if __name__ == "__main__":
    main()
