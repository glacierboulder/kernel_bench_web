import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.runtime.assertion_oracle import validate_base_result

CASES = Path(__file__).resolve().parents[1] / "benchmarks/occt/evaluation/cases/augmented/occt-544"


class ChildDrawTests(unittest.TestCase):
    def test_all_eight_scripts_use_checked_child(self):
        cases = list(CASES.glob("?" * 24 + ".tcl"))
        self.assertEqual(len(cases), 8)
        for case in cases:
            text = case.read_text()
            self.assertLess(text.index("aug_child_start $fh"), text.index("puts $fh {restore"))
            self.assertLess(text.index("CHILD_INPUT_READY"), text.index("aug_child_finish $fh"))
            self.assertLess(text.index("aug_run_child "), text.index("kf_observe result_exists"))

    @unittest.skipUnless(shutil.which("tclsh"), "needs Tcl 8.6")
    def test_child_completion_and_error_propagation(self):
        # Use Tcl in place of DRAW, keeping a real child process and exit status.
        harness = r"""
source [lindex $argv 0]
set ::aug_inputs {some path/$x [brackets]}
set fh [open child.tcl w]
aug_child_start $fh
puts $fh {
    if {$::aug_inputs ne {some path/$x [brackets]}} {error bad_path}
    puts CHILD_INPUT_READY
    puts CHILD_SOLVED
}
puts $fh [lindex $argv 1]
close $fh
rename exec run
proc exec {timeout seconds limit budget sep exe batch file child args} {
    run $timeout $seconds $limit $budget $sep $exe $child {*}$args
}
aug_run_child child.tcl out err
"""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "run.tcl"
            script.write_text(harness)
            for command, expected in (("puts CHILD_DONE", "complete"), ("", "incomplete"),
                                      ("puts CHILD_DONE; exit 1", "incomplete"),
                                      ("exit 124", "timeout_unmeasured")):
                with self.subTest(command=command):
                    proc = subprocess.run(["tclsh", script, Path(__file__).resolve().parents[1] / "augmenter/occt-544-child.tcl", command],
                                          cwd=folder, text=True, capture_output=True, timeout=8)
                    self.assertIn("CHILD_INPUT_READY", proc.stdout)
                    self.assertIn("elapsed_ms=", proc.stdout)
                    self.assertEqual(proc.returncode == 0, expected == "complete")
                    if expected != "complete":
                        verdict = validate_base_result({"stdout_tail": proc.stdout, "return_code": 0},
                                                       {"expected_assertion_ids": ["result_valid"]})
                        self.assertEqual(verdict["status"], "timeout_unmeasured" if expected.startswith("timeout")
                                         else "oracle_incomplete")
