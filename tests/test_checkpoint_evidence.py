import unittest

from backend.runtime.assertion_oracle import completed_failure_status
from backend.suite_driver import cpu_regression


class CheckpointEvidenceTests(unittest.TestCase):
    def test_child_cpu_requires_unambiguous_progress_and_signal(self):
        checkpoint = dict(issue_id='occt-544', runner='draw_case_v1', category='neighborhood',
                          runner_options=dict(qualification_policy='cpu_limit_regression_v1',
                                              expected_baseline_signals=[24]))
        stdout = ('KF_CHECK brep_valid 31\nKF_CHECK brep_valid 32\nKF_CHECK started 33\n'
                  'AUG_CHILD exit=CHILDKILLED 6 SIGXCPU {exceeded CPU time limit} elapsed_ms=4120\n'
                  'AUG_CHILD stdout=DRAW is running in batch mode\\nCHILD_INPUT_READY\\n\n'
                  'AUG_CHILD stderr=\nAUG_CHILD_CPU_LIMIT\n')
        base = dict(return_code=0, timed_out=False, test_done_marker=False,
                    infrastructure_tcl_error=False, occt_error_detected=False, tcl_error_detected=False)
        def qualifies(text):
            detail = dict(protocol='occt-checkpoint-v1', status='timeout', timed_out=True, passed=False,
                          oracle_ran=False, driver_process_return_code=1, runner_process_return_code=0,
                          raw_result={'base_runner': dict(base, stdout_tail=text)})
            return cpu_regression(checkpoint, detail)
        self.assertTrue(qualifies(stdout))
        self.assertTrue(qualifies(stdout.replace('stderr=', r'stderr=timeout: the monitored command dumped core\n')))
        for old, new in [('SIGXCPU', 'SIGKILL'), ('CHILD_INPUT_READY', ''),
                         ('CHILD_INPUT_READY', 'CHILD_INPUT_READY CHILD_SOLVED'),
                         ('stderr=', 'stderr=ERROR'), ('AUG_CHILD_CPU_LIMIT', 'AUG_CHILD_TIMEOUT'),
                         ('AUG_CHILD exit=', 'AUG_CHILD exit=OK\nAUG_CHILD exit=')]:
            with self.subTest(new=new):
                self.assertFalse(qualifies(stdout.replace(old, new)))

    def test_diagnostic_requires_completed_matching_assertion(self):
        for name, message, report in (
            ('operation_completed', 'An exception was caught 0xabcdef : Standard_ConstructionError: GeomInt_IntSS::MakeCurve', ''),
            ('boolean_geometry', 'Error: The intersection of the arguments has failed', 'missing_result=1 splitter_report='),
        ):
            base = dict(return_code=0, stdout_tail=message+'\n'+report, diagnostic_lines=[message])
            result = dict(status='runtime_error', summary_pair_valid=True, completion_sentinel_count=1,
                          base_runner=base, observed_assertion_events=[dict(id=name, status='FAIL')])
            self.assertEqual(completed_failure_status(result), 'geometry_fail')
            for patch in (dict(completion_sentinel_count=0), dict(observed_assertion_events=[]),
                          dict(base_runner=dict(base, diagnostic_lines=[message, 'Error: input missing']))):
                self.assertEqual(completed_failure_status(dict(result, **patch)), 'runtime_error')
