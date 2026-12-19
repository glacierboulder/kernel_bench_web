import json
import unittest

from augmenter.verify_integrated import cpu_regression
from backend.suite_driver import _draw_result, checkpoint_status


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.checkpoint = dict(runner='draw_case_v1', category='neighborhood',
                               runner_options=dict(qualification_policy='cpu_limit_regression_v1',
                                                   expected_baseline_signals=[24], case_timeout_seconds=55))
        self.base = dict(reason='cpu_limit', return_code=-24, timed_out=True, test_done_marker=False,
                         infrastructure_tcl_error=False, occt_error_detected=False, tcl_error_detected=False,
                         stdout_tail='KF_CHECK brep_valid 31\nKF_CHECK brep_valid 32\nKF_CHECK started 33\n')

    def verdict(self, code=1, **overrides):
        raw = dict(protocol='occt-checkpoint-v1', status='timeout', test_done_marker=False,
                   passed=False, oracle_ran=False, timed_out=True, runner_process_return_code=0,
                   raw_result={'base_runner': dict(self.base, **overrides)})
        return _draw_result(dict(return_code=code, timed_out=False, output_tail=json.dumps(raw)), 'cp')

    def test_cpu_evidence_never_counts_as_a_pass_or_geometry_failure(self):
        result = self.verdict()
        self.assertTrue(cpu_regression(self.checkpoint, result))
        self.assertEqual(checkpoint_status({'result': result}), 'timeout')
        self.assertFalse(result['passed'])
        self.assertFalse(result['oracle_ran'])
        self.assertFalse(cpu_regression(dict(self.checkpoint, runner_options={}), result))

    def test_incomplete_or_unrelated_evidence_is_rejected(self):
        for change in [dict(reason='wall_timeout'), dict(return_code=-9), dict(code=-24),
                       dict(stdout_tail='KF_CHECK started 33'), dict(infrastructure_tcl_error=True),
                       dict(stdout_tail=self.base['stdout_tail']+'KF_CHECK completed 34')]:
            with self.subTest(change=change):
                self.assertFalse(cpu_regression(self.checkpoint, self.verdict(**change)))

    def test_original_requires_a_verified_operation_start(self):
        original = dict(self.checkpoint, category='original')
        started = 'BENCH_VALIDATED_INPUTS_START_OPERATION\n'
        self.assertTrue(cpu_regression(original, self.verdict(stdout_tail=started)))
        for text in ('', started * 2, started + 'BENCH_OPERATION_DONE\n'):
            self.assertFalse(cpu_regression(original, self.verdict(stdout_tail=text)))

    def test_recovered_inventory_is_reproducible(self):
        from backend.dataset import ROOT, read
        from scripts.integrate_verified import promote
        lock = read(ROOT / 'singles.lock.json')['singles']
        for item in read(ROOT / 'evaluation/augmentations.json')['issues']:
            if 'revalidation' not in item:
                continue
            key = item['issue_id']
            with self.subTest(issue=key):
                outputs = {}
                promote(item, lock[key], outputs)
                self.assertTrue(outputs)
                for name, data in outputs.items():
                    self.assertEqual((ROOT / name).read_bytes(), data)
                item['revalidation']['sha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'archive contract mismatch'):
                    promote(item, lock[key], {})
