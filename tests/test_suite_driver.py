import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.suite_driver import _execute, checkpoint_status


class SuiteDriverTests(unittest.TestCase):
    def test_cpu_policy_keeps_cpu_threshold_separate_from_wall_watchdog(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'case.tcl').write_text('puts TEST_DONE')
            for case, outer, policy, cpu, wall in (
                (60, 75, True, 57, 75), (55, 70, True, 52, 70),
                (55, 180, True, 52, 180), (60, 75, False, 357, 360),
            ):
                opts = dict(case_timeout_seconds=case)
                if policy:
                    opts['qualification_policy'] = 'cpu_limit_regression_v1'
                cp = dict(id='clock', runner='draw_case_v1', case='case.tcl',
                          timeout_seconds=outer, runner_options=opts)
                result = dict(output_tail='{}', return_code=0, timed_out=False)
                with self.subTest(cp=cp), patch('backend.suite_driver._run', return_value=result) as run:
                    _execute(cp, case_root=root, build=root, source=root, work=root, draw_runner=root / 'runner')
                    cmd = run.call_args.args[0]
                    self.assertEqual(cmd[cmd.index('--cpu-limit-seconds') + 1], str(cpu))
                    self.assertEqual(cmd[cmd.index('--timeout-seconds') + 1], str(wall))
                    self.assertGreater(run.call_args.kwargs['timeout'], wall)

    def test_draw_cache_absolute_links_are_mapped_without_mutating_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build = root / "build"
            entry = build / "lin64/gcc"
            for kind, name in [("bin", "DRAWEXE"), ("lib", "libTKBO.so")]:
                (entry / kind).mkdir(parents=True)
                (build / name).write_text("fixture")
                (entry / kind / name).symlink_to("/workspace/build/" + name)
            (root / "case.tcl").write_text("puts TEST_DONE")
            cp = dict(id="cached", runner="draw_case_v1", case="case.tcl", timeout_seconds=30)
            with patch("backend.suite_driver._run", return_value={"output_tail": "{}", "return_code": 0, "timed_out": False}) as run:
                _execute(cp, case_root=root, build=build, source=root, work=root, draw_runner=root / "runner")
            cmd = run.call_args.args[0]
            view = Path(cmd[cmd.index("--build-dir") + 1]) / "lin64/gcc"
            self.assertEqual((view / "bin/DRAWEXE").resolve(), build / "DRAWEXE")
            self.assertEqual((view / "lib/libTKBO.so").resolve(), build / "libTKBO.so")
            self.assertEqual(os.readlink(entry / "bin/DRAWEXE"), "/workspace/build/DRAWEXE")

    def test_draw_completion_oracle_is_passed_to_runner(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'case.tcl').write_text('puts TEST_DONE\n')
            spec = {'id': 'completion', 'runner': 'draw_case_v1', 'case': 'case.tcl',
                    'timeout_seconds': 20, 'oracle': 'draw_test_done_v1'}
            record = {'return_code': 0, 'timed_out': False, 'test_done_marker': True}
            import json
            with patch('backend.suite_driver._run', return_value={'output_tail': json.dumps(record), 'return_code': 0, 'timed_out': False}) as runner:
                result = _execute(spec, case_root=root, build=root, source=root,
                                  work=root, draw_runner=root / 'runner.py')
            self.assertTrue(result['passed'])
            self.assertIn('--completion-only', runner.call_args.args[0])

            spec['runner_options'] = {'expected_assertion_ids': ['geometry']}
            with patch('backend.suite_driver._run', return_value={'output_tail': json.dumps(record), 'return_code': 0, 'timed_out': False}) as runner:
                _execute(spec, case_root=root, build=root, source=root,
                         work=root, draw_runner=root / 'runner.py')
            self.assertNotIn('--completion-only', runner.call_args.args[0])

    def test_cpp_observation_verdict_is_consistent_at_both_levels(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "case.cxx").touch()
            spec = dict(id="cpp", runner="cpp_case_v1", case="case.cxx", timeout_seconds=20,
                        runner_options={"observations": [{"name": "valid", "expected": True}]})
            for value, status in (("true", "geometry_pass"), ("false", "geometry_fail"),
                                  ("missing", "oracle_incomplete")):
                output = ("KF_CPP_INPUT_VALID true\nKF_CPP_OBSERVATION valid " + value +
                          "\nKF_CPP_COMPLETE\nTEST_DONE")
                with self.subTest(value=value), patch("backend.suite_driver._run", side_effect=[
                    {"return_code": 0}, {"return_code": 0, "output_tail": output, "timed_out": False}
                ]):
                    detail = _execute(spec, case_root=root, build=root, source=root, work=root, draw_runner=None)
                    self.assertEqual(detail["result"]["status"], status)
                    self.assertIs(detail["result"]["oracle_ran"], status != "oracle_incomplete")
                    self.assertIs(detail["passed"], status == "geometry_pass")
                    self.assertIs(detail["result"]["passed"], detail["passed"])

    def test_native_cpp_oracle_requires_a_recognizable_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "case.cxx").touch()
            spec = {"id":"cpp","runner":"cpp_case_v1","case":"case.cxx","timeout_seconds":20,
                    "runner_options":{"stdout_contains":["verdict=pass"]}}
            compiled = {"return_code": 0}
            for code, output, expected in (
                (0, "verdict=pass", "geometry_pass"),
                (1, "verdict=geometry_fail", "geometry_fail"),
                (1, "failed unexpectedly", "oracle_incomplete"),
            ):
                with self.subTest(output=output), patch('backend.suite_driver._run', side_effect=[
                    compiled, {"return_code":code, "output_tail":output, "timed_out":False}
                ]):
                    result = _execute(spec, case_root=root, build=root, source=root, work=root, draw_runner=None)
                    self.assertEqual(result['result']['status'], expected)

    def test_legacy_clang_layout_only_changes_opted_in_checkpoints(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "case.cxx").write_text("int main() {}")
            (root / "inc").mkdir()
            spec = {"id": "legacy-layout", "runner": "cpp_case_v1", "case": "case.cxx",
                    "timeout_seconds": 20, "runner_options": {"libraries": ["TKernel"]}}
            success = {"return_code": 0, "output_tail": "TEST_DONE", "timed_out": False}
            for legacy in (False, True):
                with self.subTest(legacy=legacy), patch.dict(os.environ, {"BENCH_TOOLCHAIN_NAME": "clang-o0"}), \
                        patch("backend.suite_driver._run", return_value=success) as runner:
                    spec["runner_options"]["legacy_clang_layout"] = legacy
                    self.assertTrue(_execute(spec, case_root=root, build=root, source=root,
                                             work=root, draw_runner=root / "unused")["passed"])
                    compile_call, test_call = runner.call_args_list
                    lib = root / "lin64" / ("clang" if legacy else "clang-o0") / "lib"
                    include = root / "inc" if legacy else root / "include/opencascade"
                    self.assertIn(str(lib), compile_call.args[0])
                    self.assertIn(f'-Wl,-rpath-link,{lib}', compile_call.args[0])
                    self.assertIn(str(include), compile_call.args[0])
                    env = test_call.kwargs["env"]
                    if legacy:
                        self.assertEqual(env["LD_LIBRARY_PATH"].split(os.pathsep)[0], str(lib))
                    else:
                        self.assertIsNone(env)

    def test_manifest_case_selects_each_draw_script_in_the_same_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);cases=root/"cases";case_dir=cases/"issues/new-check"
            case_dir.mkdir(parents=True)
            one=case_dir/"one.tcl";one.write_text("puts TEST_DONE_ONE\n")
            two=case_dir/"two.tcl";two.write_text("puts TEST_DONE_TWO\n")
            build=root/"build";source=root/"source";work=root/"work"
            build.mkdir();source.mkdir();work.mkdir();(source/"src"/"DrawResources").mkdir(parents=True)
            draw_runner=root/"draw_runner.py"
            draw_runner.write_text(
                "import argparse,json,os\n"
                "from pathlib import Path\n"
                "p=argparse.ArgumentParser()\n"
                "p.add_argument('--build-dir');p.add_argument('--resource-dir');p.add_argument('--case-dir')\n"
                "p.add_argument('--script');p.add_argument('--timeout-seconds');p.add_argument('--cpu-limit-seconds')\n"
                "p.add_argument('--completion-only',action='store_true')\n"
                "a=p.parse_args();script=Path(a.case_dir)/a.script;text=script.read_text()\n"
                "assert Path(a.resource_dir)/'DrawResources'; assert (Path(a.resource_dir)/'DrawResources').is_dir()\n"
                "assert Path(os.environ['CASROOT'])/'src' == Path(a.resource_dir)\n"
                "print(json.dumps({'return_code':0,'test_done_marker':'TEST_DONE' in text,"
                "'elapsed_seconds':0.01,'script':str(script),'stdout_tail':text}))\n"
            )
            spec={"id":"checkpoint_added_without_runner_code_change","runner":"draw_case_v1",
                  "oracle":"draw_test_done_v1","case":"issues/new-check/one.tcl",
                  "timeout_seconds":20,"runner_options":{"case_timeout_seconds":18}}
            result=_execute(spec,case_root=cases,build=build,source=source,work=work,draw_runner=draw_runner)
            self.assertTrue(result["passed"])
            self.assertEqual(result["result"]["elapsed_seconds"],0.01)
            self.assertEqual(Path(result["result"]["script"]).name,"one.tcl")
            self.assertIn("TEST_DONE_ONE",result["result"]["stdout_tail"])

            spec["case"]="issues/new-check/two.tcl"
            result=_execute(spec,case_root=cases,build=build,source=source,work=work,draw_runner=draw_runner)
            self.assertTrue(result["passed"])
            self.assertEqual(Path(result["result"]["script"]).name,"two.tcl")
            self.assertIn("TEST_DONE_TWO",result["result"]["stdout_tail"])

    def test_staged_geometry_record_uses_oracle_verdict(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "case.tcl").write_text("puts TEST_DONE\n")
            spec = {"id": "staged", "runner": "draw_case_v1", "case": "case.tcl", "timeout_seconds": 20}
            for schema in ("bf-group2-staged-run-v1", "bf-group3-staged-run-v1"):
                for status, code in (("geometry_pass", 0), ("geometry_fail", 1), ("not_run", 2)):
                    with self.subTest(schema=schema, status=status):
                        record = {"schema_version": schema, "process_return_code": code,
                                  "oracle": {"status": status}, "duration_seconds": 0.1}
                        envelope = {"return_code": code, "output_tail": json.dumps(record), "timed_out": False}
                        with patch("backend.suite_driver._run", return_value=envelope):
                            result = _execute(spec, case_root=root, build=root, source=root,
                                              work=root, draw_runner=root / "runner.py")
                        self.assertEqual(result["passed"], status == "geometry_pass")
                        self.assertEqual(result["result"]["runner_record"], record)
                        self.assertEqual(checkpoint_status(result), ("passed", "failed", "not_run")[code])

    def test_writable_bundle_preserves_frozen_files_and_hidden_helpers(self):
        from backend.suite_driver import _writable_case_root
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frozen = root / "frozen"
            case = frozen / "issues/occt-test/1/public"
            case.mkdir(parents=True)
            (case / "case.tcl").write_bytes(b"puts TEST_DONE\n")
            assets = root / "private/evaluator_assets/group"
            assets.mkdir(parents=True)
            (assets / "oracle.tcl").write_bytes(b"# locked geometry helper\n")
            work = root / "work"
            work.mkdir()
            copied = _writable_case_root(frozen, work, assets.parent)
            self.assertEqual((copied / "issues/occt-test/1/public/case.tcl").read_bytes(), (case / "case.tcl").read_bytes())
            (copied / "issues/occt-test/1/public/images").mkdir()
            self.assertFalse((case / "images").exists())
            self.assertEqual((copied / "evaluation/cases/evaluator_assets/group/oracle.tcl").read_bytes(), (assets / "oracle.tcl").read_bytes())

    def test_missing_draw_case_fails_without_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);cases=root/"cases";case_dir=cases/"issues/new-check"
            case_dir.mkdir(parents=True);(case_dir/"reproduce.tcl").write_text("puts TEST_DONE_FALLBACK\n")
            build=root/"build";source=root/"source";work=root/"work"
            build.mkdir();source.mkdir();work.mkdir();(source/"src"/"DrawResources").mkdir(parents=True)
            draw_runner=root/"draw_runner.py";invoked=draw_runner.with_suffix(".invoked")
            draw_runner.write_text(
                "from pathlib import Path\n"
                f"Path({str(invoked)!r}).write_text('invoked')\n"
                "print('{\"return_code\":0,\"test_done_marker\":true}')\n"
            )
            spec={"id":"missing-case","runner":"draw_case_v1","oracle":"draw_test_done_v1",
                  "case":"issues/new-check/missing.tcl","timeout_seconds":20}
            with self.assertRaises(FileNotFoundError):
                _execute(spec,case_root=cases,build=build,source=source,work=work,draw_runner=draw_runner)
            self.assertFalse(invoked.exists())


if __name__=="__main__":
    unittest.main()
