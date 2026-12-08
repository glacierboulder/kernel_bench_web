"""Install the observation prelude in the official runner's temporary wrapper only."""

from pathlib import Path
import subprocess
import sys

ENGINE = "/out/evaluation/private/evaluator_assets/five_group_originals/part1/run_draw_case.py"
CASE = "/out/cases/evaluation/cases/mantis-32850/1/regression.tcl"
PRELUDE = b"source /inputs/observe.tcl\n"


def observe_wrapper(wrapper, record, case=CASE):
    original = wrapper.read_bytes()
    assert original.startswith(f'set ::bench_runner_script "{case}"\n'.encode())
    assert original.count(b"source $::bench_runner_script") == 1
    assert PRELUDE not in original
    with record.open("xb") as stream:
        stream.write(original)
    wrapper.write_bytes(PRELUDE + original)


if sys.argv[0] == ENGINE:
    popen = subprocess.Popen

    def observed_launch(args, *positional, **kwargs):
        binary, batch, file_option, wrapper_path = args
        assert Path(binary).name.startswith("DRAWEXE")
        assert Path(binary).parent == Path("/workspace/build/lin64/clang/bin")
        assert (batch, file_option) == ("-b", "-f")
        assert Path(kwargs["cwd"]) == Path(CASE).parent
        wrapper = Path(wrapper_path)
        assert wrapper.parent.parent == Path("/tmp") and wrapper.name == "run_case.tcl"
        observe_wrapper(wrapper, Path("/out/wrapper-original.tcl"))
        return popen(args, *positional, **kwargs)

    subprocess.Popen = observed_launch
