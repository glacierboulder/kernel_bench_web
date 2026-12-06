import subprocess
import tempfile
import unittest
from pathlib import Path


class MultiStepDrawTest(unittest.TestCase):
    def test_checks_happen_before_operation_setup(self):
        helper = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/extra_draw_checks.tcl'
        with tempfile.TemporaryDirectory() as directory:
            script = f'''
set ::env(KERNFORGE_DRAW_OUTPUT) {{{directory}}}
proc kf_record {{kind value}} {{lappend ::trace $kind}}
proc isdraw {{name}} {{return 1}}
proc bsave {{name target}} {{set f [open $target w]; puts $f $name; close $f}}
proc checkshape {{name}} {{lappend ::trace check; return "This shape seems to be valid"}}
source {{{helper}}}
set ::trace {{}}
kf_run_script result {{input}} {{lappend ::trace setup; lappend ::trace execute}}
if {{$::trace ne "operand check brep_valid operation started setup execute completed"}} {{error $::trace}}
if {{$::kf_checked_result ne "result"}} {{error "wrong result binding"}}
'''
            result = subprocess.run(['tclsh'], input=script, text=True, capture_output=True, check=True)
        self.assertEqual(result.stderr, '')


if __name__ == '__main__':
    unittest.main()
