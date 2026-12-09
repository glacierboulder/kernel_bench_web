import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('integrate_draw', ROOT / 'scripts/experiments/benchmark_augmenter/integrate_draw.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class DrawIntegrationTest(unittest.TestCase):
    def test_registered_case_keeps_test_inputs_and_requires_bf_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bench, run = root / 'bench', root / 'run'
            (bench / 'evaluation/suites').mkdir(parents=True)
            (bench / 'catalog.json').write_text(json.dumps({'evaluation_suites': [
                {'id': 'suite', 'version': '1', 'path': 'evaluation/suites/one.json'}]}))
            suite_path = bench / 'evaluation/suites/one.json'
            suite_path.write_text(json.dumps({'checkpoints': [], 'support_files': []}))
            case = run / 'cases/occt-1'
            candidate = case / 'candidates/sample'
            (candidate / 'tests').mkdir(parents=True)
            (candidate / 'tests/case.tcl').write_text('restore /workspace/tests/input.draw shape\n')
            (candidate / 'tests/input.draw').write_text('public input')
            (candidate / 'test-bundle.json').write_text(json.dumps({'test': {
                'script': '/workspace/tests/case.tcl', 'observations': [{'name': 'edges', 'expected': 2}]}}))
            (case / 'candidate-assets/public/assets').mkdir(parents=True)
            (case / 'duplicate-audit.json').write_text(json.dumps({'records': [
                {'sample_id': 'sample', 'status': 'different_input'}]}))
            validation = case / 'standard-validation.json'
            validation.write_text(json.dumps({'results': [{'id': 'augment-sample', 'matches': False}]}))
            (run / 'augmenter-bundle/tools').mkdir(parents=True)
            (run / 'augmenter-bundle/tools/draw-checks.tcl').write_text('# fixture\n')
            group = {'kind': 'single', 'members': [{'issue_id': 'occt-1'}],
                     'evaluation_suite': {'id': 'suite', 'version': '1'}}
            with patch.object(MODULE, 'BENCH', bench), patch.object(MODULE, 'validate_bundle', return_value={'groups': {'one': group}}):
                with self.assertRaisesRegex(ValueError, 'B/F verification'):
                    MODULE.integrate(run, 'occt-1')
                validation.write_text(json.dumps({'results': [{'id': 'augment-sample', 'matches': True}]}))
                self.assertEqual(MODULE.integrate(run, 'occt-1'), 1)
            suite = json.loads(suite_path.read_text())
            checkpoint = suite['checkpoints'][0]
            content = (bench / checkpoint['case']).read_text()
            self.assertIn('$::augmenter_tests/input.draw', content)
            self.assertTrue(any(p.endswith('/tests/input.draw') for p in suite['support_files']))
            self.assertNotIn(str(run), json.dumps(suite))


if __name__ == '__main__':
    unittest.main()
