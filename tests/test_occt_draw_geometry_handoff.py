"""Contract tests for DRAW checkpoint reporting, not native geometry replays."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from backend.runtime.assertion_oracle import completed_failure_status, validate_base_result


ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "occt"
ISSUE_ROOT = ROOT / "issues"
ISSUES = ("31850-default", "24161", "24811", "25242", "25385", "25781",
          "25890-section", "25952-bopcurves", "29028")


def suite(issue):
    spec = json.loads((ISSUE_ROOT / f"occt-{issue}" / "1/suite.json").read_text(encoding="utf-8"))
    # These fixtures exercise the original handoff scripts with stub DRAW commands.
    spec["checkpoints"] = [c for c in spec["checkpoints"] if not c["id"].startswith("augment-")]
    return spec


def run_fixture(route, setup):
    case = (ROOT / route["case"]).as_posix()
    script = setup + f"\nif {{[catch {{source {{{case}}}}} msg]}} {{puts stderr $msg; exit 1}}\n"
    proc = subprocess.run(["tclsh"], input=script, text=True, capture_output=True, timeout=10)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return validate_base_result(
        {"passed": True, "return_code": 0, "stdout_tail": proc.stdout}, route["runner_options"])


class DrawGeometryHandoff(unittest.TestCase):
    def test_assertion_routes(self):
        for issue in ISSUES:
            spec = suite(issue)
            with self.subTest(issue=issue):
                self.assertIn("evaluation/cases/single20/assertions.tcl", spec["support_files"])
                self.assertTrue(all((ROOT / f).is_file() for f in spec["support_files"]))
            for route in spec["checkpoints"]:
                with self.subTest(issue=issue, case=route["id"]):
                    ids = route["runner_options"]["expected_assertion_ids"]
                    self.assertGreater(len(ids), 1)
                    self.assertEqual(len(ids), len(set(ids)))
                    self.assertTrue((ROOT / route["case"]).is_file())

    @unittest.skipUnless(shutil.which("tclsh"), "requires tclsh")
    def test_empty_measurements_fail_every_registered_criterion(self):
        setup = """
            foreach cmd {
                pload restore explode bclearobjects bcleartools baddobjects baddtools bfillds
                bbop bbuild box bcommon bfuse bcut bop bopcut bopfuse trotate ttranslate vertex edge
                checkshape nbshapes vprops lprops plane mkface bopsection bsection dump copy
                pcylinder ptorus bopcurves trim dset distmini
            } {proc $cmd args {}}
            proc dval args {return -1}
        """
        for issue in ISSUES:
            for route in suite(issue)["checkpoints"]:
                with self.subTest(issue=issue, case=route["id"]):
                    result = run_fixture(route, setup)
                    self.assertEqual(completed_failure_status(result), "geometry_fail")
                    expected = route["runner_options"]["expected_assertion_ids"]
                    self.assertCountEqual([e["id"] for e in result["observed_assertion_events"]
                                           if e["status"] == "FAIL"], expected)

    @unittest.skipUnless(shutil.which("tclsh"), "requires tclsh")
    def test_section_reporting(self):
        route = next(c for c in suite("29028")["checkpoints"] if c["category"] == "original")
        # Supply DRAW responses to the real case Tcl; the oracle itself is not stubbed.
        for gap, failed in (("1e-5", False), ("1.0001e-5", True), ("-1", True)):
            with self.subTest(gap=gap):
                setup = """
                    foreach cmd {pload restore trim mkface bop bopsection vprops mkcurve bounds cvalue vertex dset distmini} {
                        proc $cmd args {}
                    }
                    proc nbshapes args {return "EDGE : 2"}
                    proc checkshape args {return "This shape seems to be valid"}
                    proc lprops args {return "Mass : 8.5688"}
                    proc explode args {return {e1 e2}}
                    proc dval name {if {$name eq "delta_val"} {return $::gap}; return 0}
                """
                result = run_fixture(route, setup + f"\nset gap {gap}")
                self.assertTrue(result["summary_pair_valid"])
                self.assertEqual(completed_failure_status(result), "geometry_fail" if failed else "geometry_pass")
                self.assertEqual(result["passed"], not failed)

    @unittest.skipUnless(shutil.which("tclsh"), "requires tclsh")
    def test_support_requires_a_measured_distance(self):
        route = next(c for c in suite("25890-section")["checkpoints"] if c["category"] == "original")
        setup = """
            foreach cmd {pload restore bsection mkcurve bounds cvalue vertex dset distmini} {
                proc $cmd args {}
            }
            proc nbshapes args {return "EDGE : 1"}
            proc checkshape args {return "This shape seems to be valid"}
            proc lprops args {return "Mass : 5.03636"}
            proc explode args {return {e1}}
            proc dval name {if {$name eq "delta_val"} {return $::sample}; return 0}
        """
        for sample, expected in (("1e-5", "PASS"), ("1.0001e-5", "FAIL"),
                                 ("NaN", "FAIL"), ("", "FAIL"), ("-1", "FAIL")):
            with self.subTest(sample=sample):
                result = run_fixture(route, setup + f"\nset sample {{{sample}}}")
                events = {e["id"]: e["status"] for e in result["observed_assertion_events"]}
                self.assertTrue(result["summary_pair_valid"])
                self.assertEqual(events["support_distance"], expected)
                self.assertEqual(result["passed"], expected == "PASS")

    @unittest.skipUnless(shutil.which("tclsh"), "requires tclsh")
    def test_tolerance_requires_finite_readings_before_and_after(self):
        route = next(c for c in suite("25385")["checkpoints"] if c["category"] == "original")
        setup = """
            foreach cmd {pload restore plane mkface bop bopsection copy nbshapes checkshape vprops lprops explode} {
                proc $cmd args {}
            }
            set n 0
            proc dump args {
                if {[incr ::n] == 1} {return "Tolerance : 1\nTolerance : $::before"}
                return "Tolerance : 1"
            }
        """
        for before, expected in (("1", "PASS"), ("NaN", "FAIL"), ("1e999", "FAIL"), ("1e+", "FAIL")):
            with self.subTest(before=before):
                result = run_fixture(route, setup + f"\nset before {{{before}}}")
                events = {e["id"]: e["status"] for e in result["observed_assertion_events"]}
                self.assertTrue(result["summary_pair_valid"])
                self.assertEqual(events["tolerance_inflation"], expected)
