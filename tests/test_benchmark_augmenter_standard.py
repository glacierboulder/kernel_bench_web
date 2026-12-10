import json
import hashlib
import tempfile
import unittest
from pathlib import Path

from backend.suite_driver import _execute, checkpoint_status


class StandardCandidateTest(unittest.TestCase):
    def test_missing_candidate_material_is_runner_error(self):
        engine = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/standard_engine.py'
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'case.tcl').write_text('# candidate fixture\n')
            (root / 'case.json').write_text(json.dumps({'checker': 'missing'}))
            checkpoint = {'id': 'fixture', 'case': 'case.tcl', 'runner': 'draw_case_v1', 'timeout_seconds': 10}
            result = _execute(checkpoint, case_root=root, build=root, source=root, work=root, draw_runner=engine)
            self.assertEqual(checkpoint_status(result), 'error')
            self.assertFalse(result['result']['oracle_ran'])

    def test_completed_geometry_failure_reaches_standard_result(self):
        engine = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/standard_engine.py'
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for folder in ('candidate', 'public', 'tools'):
                (root / folder).mkdir()
            (root / 'checker.mjs').write_text(
                'import fs from "node:fs"; const out=process.argv[7]; fs.mkdirSync(out); '
                'fs.writeFileSync(out+"/candidate-check.json",JSON.stringify({'
                'execution_status:"exited",input_status:"pass",geometry_status:"geometry_fail",'
                'assertions:[{status:"fail"}]}));')
            (root / 'case.tcl').write_text('# candidate fixture\n')
            (root / 'candidate/test-bundle.json').write_text('{}')
            (root / 'case.json').write_text(json.dumps({'checker': 'checker.mjs', 'candidate': 'candidate',
                                                        'public': 'public', 'tools': 'tools',
                                                        'case_sha256': hashlib.sha256((root / 'case.tcl').read_bytes()).hexdigest(),
                                                        'bundle_sha256': hashlib.sha256(b'{}').hexdigest()}))
            checkpoint = {'id': 'fixture', 'case': 'case.tcl', 'runner': 'draw_case_v1', 'timeout_seconds': 10}
            result = _execute(checkpoint, case_root=root, build=root, source=root, work=root, draw_runner=engine)
            self.assertEqual(checkpoint_status(result), 'failed')
            self.assertTrue(result['result']['oracle_ran'])



import importlib.util
from pathlib import Path
import unittest

file = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/verify_standard.py'
spec = importlib.util.spec_from_file_location('verify_augmentation_standard', file)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class StandardPerformanceTests(unittest.TestCase):
    def test_runtime_failures_timeouts_and_unknowns_stay_distinct(self):
        engine_file = file.with_name('standard_engine.py')
        engine_spec = importlib.util.spec_from_file_location('augmentation_engine', engine_file)
        engine = importlib.util.module_from_spec(engine_spec)
        engine_spec.loader.exec_module(engine)
        self.assertEqual(engine.standard_result({'execution_status': 'runtime_error', 'reason': 'missing_library'})['status'], 'runner_error')
        self.assertEqual(engine.standard_result({'execution_status': 'timeout'})['reason'], 'wall_timeout')
        self.assertEqual(engine.standard_result({'execution_status': 'future_state'})['status'], 'oracle_incomplete')

    def test_only_declared_cpu_evidence_matches(self):
        policy = {'kind': 'cpu_limit_regression_v1', 'cpu_seconds': 52, 'wall_seconds': 55}
        keys = ('input_sha256', 'script_sha256', 'oracle_sha256', 'validator_sha256', 'manifest_sha256')
        identity = {key: 'a' * 64 for key in keys}
        before = {**identity, 'input_status': 'pass', 'execution_status': 'resource_limit', 'reason': 'cpu_limit', 'exit_code': -24, 'performance_policy': policy,
                  'limits': {'cpu_seconds': 52, 'wall_seconds': 55}}
        after = {**identity, 'performance_policy': policy, 'input_status': 'pass', 'execution_status': 'exited',
                 'geometry_status': 'geometry_pass', 'assertions': [{'status': 'pass'}]}
        b = {'status': 'timeout', 'result': {'result': {'reason': 'cpu_limit', 'validation': before}}}
        f = {'status': 'passed', 'result': {'result': {'validation': after}}}
        pair = {'baseline': b, 'patched': f}
        self.assertTrue(module.pair_matches(pair))
        for reason in ('wall_timeout', 'missing_dependency', 'unknown'):
            detail = {**b['result']['result'], 'reason': reason}
            self.assertFalse(module.pair_matches({**pair, 'baseline': {**b, 'result': {'result': detail}}}))
        unknown = {**before, 'execution_status': 'unrecognized'}
        self.assertFalse(module.pair_matches({**pair, 'baseline': {**b, 'result': {'result': {'reason': 'cpu_limit', 'validation': unknown}}}}))
        self.assertFalse(module.pair_matches({**pair, 'patched': {**f, 'status': 'error'}}))
        self.assertFalse(module.pair_matches({**pair, 'baseline': {**b, 'status': 'error'}}))
        self.assertFalse(module.pair_matches({**pair, 'patched': {**f, 'result': {'result': {'validation': {**after, 'oracle_sha256': 'b' * 64}}}}}))


if __name__ == '__main__':
    unittest.main()
