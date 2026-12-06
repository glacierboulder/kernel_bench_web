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


if __name__ == '__main__':
    unittest.main()
