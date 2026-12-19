import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend.runtime import occt_adapter, wok_build
from backend.suite_driver import _draw_result, _execute, _run, checkpoint_status


class ProcessEvidenceTests(unittest.TestCase):
    def test_draw_abnormal_exit_overrides_pass_and_records_output(self):
        passed = dict(protocol="occt-checkpoint-v1", checkpoint_id="cp", status="geometry_pass",
                      return_code=0, test_done_marker=True, passed=True, oracle_ran=True)
        for code, timeout, record in (
            (-signal.SIGTERM, False, passed), (1, False, passed), (None, True, passed),
            (0, False, dict(passed, checkpoint_id="wrong")),
            (0, False, dict(passed, oracle_ran=False)), (0, False, None),
        ):
            with self.subTest(code=code, record=record):
                output = json.dumps(record)
                result = _draw_result(dict(return_code=code, timed_out=timeout, output_tail=output), "cp")
                self.assertFalse(result["passed"])
                self.assertFalse(result["oracle_ran"])
                self.assertEqual(result["output_tail"], output)
                self.assertEqual(result["status"], "timeout" if timeout else "runner_error")

    def test_staged_verdict_requires_matching_identity_and_completed_execution(self):
        route = dict(checkpoint_id="cp", category="original")
        good = dict(schema_version="bf-group2-staged-run-v1", process_return_code=0,
                    oracle={"status": "geometry_pass"}, checkpoint_id="cp")
        for update in (dict(checkpoint_id="other"), dict(timed_out=True),
                       dict(execution={"oracle_ran": False}), dict(execution={"timed_out": True}),
                       dict(draw_process_return_code=-11), dict(process_return_code=1)):
            payload = dict(good, **update)
            with self.subTest(update=update):
                process = dict(return_code=0, timed_out=False, output_tail=json.dumps(payload))
                for result in (_draw_result(process, "cp"), occt_adapter._normalize(payload, 0, route)):
                    self.assertFalse(result["oracle_ran"])
                    self.assertIn(result["status"], ("runner_error", "timeout"))
        for raw in ({}, dict(good, oracle=None)):
            result = _draw_result(dict(return_code=0, timed_out=False, output_tail=json.dumps(raw)), "cp")
            self.assertEqual(checkpoint_status({"result": result}), "error")
        raw = dict(return_code=-11, oracle_summary_found=True)
        self.assertFalse(occt_adapter._normalize(raw, 1, route)["oracle_ran"])

    def test_cpu_limit_and_wall_timeout_are_recorded_separately(self):
        with tempfile.TemporaryDirectory() as folder:
            for timeout, command, reason in (
                (3, "import os,signal; os.kill(os.getpid(),signal.SIGXCPU)", "cpu_limit"),
                (0.4, "import time; time.sleep(3)", "wall_timeout"),
            ):
                with self.subTest(reason=reason):
                    result = _run([sys.executable, "-c", "print('probe',flush=True); " + command],
                                  cwd=folder, timeout=timeout, cpu=3, memory_gib=1)
                    self.assertTrue(result["timed_out"])
                    self.assertEqual(result["reason"], reason)
                    self.assertIn("probe", result["output_tail"])

    def test_signal_and_timeout_do_not_turn_into_geometry_verdicts(self):
        route = dict(checkpoint_id="cp", category="original")
        for code, state in ((0, "timeout"), (-signal.SIGTERM, "runner_error")):
            raw = dict(return_code=1, passed=False, status="geometry_fail", timed_out=(code == 0))
            result = occt_adapter._normalize(raw, code, route)
            self.assertEqual(result["status"], state)
            self.assertFalse(result["oracle_ran"])

    def test_missing_compiler_is_an_execution_error(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, BENCH_CXX="/missing/cxx"):
            root = Path(folder)
            (root / "example.cpp").touch()
            spec = dict(id="cpp", runner="cpp_case_v1", case="example.cpp", timeout_seconds=20)
            result = _execute(spec, case_root=root, build=root, source=root, work=root, draw_runner=None)
            self.assertEqual(checkpoint_status(result), "error")
            self.assertEqual(result["phase"], "compile")
            self.assertEqual(result["result"]["reason"], "launch_error")
            self.assertIn("/missing/cxx", result["result"]["output_tail"])

    def test_wok_passes_build_environment_and_uses_supervisor_run(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "test build.sh"
            script.write_text('echo "$CPLUS_INCLUDE_PATH|$1|$2|$BENCH_COMPILER_JOBS"\n')
            with patch.dict(os.environ, BENCH_PUBLIC_BUILD=str(script), CONDA_PREFIX=folder,
                            BENCH_COMPILER_JOBS="1"), patch.object(wok_build, "run", wraps=wok_build.run) as run:
                result = wok_build.configure_and_build(root, root / "out")["build"]
            self.assertEqual(run.call_args.args[1:], (root / "out", 3600))
            self.assertEqual(result["return_code"], 0, result)
            self.assertEqual(result["output_tail"].strip(), f"{root}/include|{root}|{root}/out|1")
