import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter'
sys.path.insert(0, str(SCRIPTS))
from cleanup_case import cleanup
import verify_integrated


class CleanupCaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = self.root / 'cases/occt-12345'
        self.case.mkdir(parents=True)
        (self.root / 'references').mkdir()
        patch_file = self.root / 'references/occt-12345.patch'
        patch_file.write_text('reference')
        self.write(self.root / 'preflight.json', {'selected': [{'issue': 'occt-12345',
            'reference_sha256': hashlib.sha256(patch_file.read_bytes()).hexdigest()}]})
        self.write(self.case / 'summary.json', {'candidate_count': 1,
                                                'candidates': [{'test_id': 'abcdef0123456789'}]})
        self.write(self.case / 'standard-validation.json', {'results': [{'id': 'augment-abcdef0123456789', 'matches': True}]})
        self.write(self.case / 'duplicate-audit.json', {'records': [{'sample_id': 'abcdef0123456789', 'status': 'different_input'}]})
        self.write(self.case / 'integrated-validation.json', {'results': [{'id': '12345-aug-abcdef0123456789', 'matches': True}],
                                                            'controls': [], 'control_checkpoint_ids': []})
        self.write(self.case / 'source-job/manifest.json', {'task': {'source': {'repository': '/source', 'commit': 'abc'}}})
        (self.case / 'source-job/repairer-source').mkdir()
        (self.case / 'source-job/repairer-source/source.cxx').write_text('source')
        (self.case / 'build-baseline/build').mkdir(parents=True)
        (self.case / 'build-baseline/build/binary').write_text('binary')
        (self.case / 'build-baseline/logs').mkdir()
        (self.case / 'build-baseline/logs/build.log').write_text('evidence')

    def write(self, path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj))

    @patch('cleanup_case.subprocess.run')
    def test_completed_case_cleans_artifacts_but_keeps_evidence(self, run):
        run.return_value.returncode = 0
        result = cleanup(self.root, 'occt-12345')
        self.assertEqual(result['status'], 'completed')
        self.assertFalse((self.case / 'build-baseline/build').exists())
        self.assertFalse((self.case / 'source-job/repairer-source').exists())
        self.assertTrue((self.case / 'build-baseline/logs/build.log').is_file())
        self.assertTrue((self.case / 'source-job/manifest.json').is_file())
        self.assertEqual(cleanup(self.root, 'occt-12345'), result)

    def test_unvalidated_candidate_prevents_cleanup(self):
        self.write(self.case / 'integrated-validation.json', {'results': [{'id': 'unrelated', 'matches': True}],
                                                            'controls': [], 'control_checkpoint_ids': []})
        with self.assertRaisesRegex(ValueError, 'distinct candidate'):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'build-baseline/build/binary').exists())

    def test_unresolved_duplicate_prevents_cleanup(self):
        self.write(self.case / 'duplicate-audit.json', {'records': [
            {'sample_id': 'abcdef0123456789', 'status': 'needs_comparison'}]})
        with self.assertRaises(ValueError):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'build-baseline/build/binary').exists())

    def test_missing_candidate_from_standard_validation_prevents_cleanup(self):
        self.write(self.case / 'summary.json', {'candidate_count': 2, 'candidates': [
            {'test_id': 'abcdef0123456789'}, {'test_id': 'second'}]})
        with self.assertRaisesRegex(ValueError, 'every candidate'):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'build-baseline/build/binary').exists())

    def test_failed_control_prevents_cleanup(self):
        self.write(self.case / 'integrated-validation.json', {
            'results': [{'id': '12345-aug-abcdef0123456789', 'matches': True}],
            'controls': [{'id': '12345-control', 'matches': False}],
            'control_checkpoint_ids': ['12345-control']})
        with self.assertRaisesRegex(ValueError, 'controls'):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'build-baseline/build/binary').exists())

    @patch('cleanup_case.subprocess.run')
    def test_missing_rebuild_source_prevents_cleanup(self, run):
        run.return_value.returncode = 1
        with self.assertRaisesRegex(ValueError, 'locked source'):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'build-baseline/build/binary').exists())

    @patch('cleanup_case.subprocess.run')
    def test_symlinked_build_parent_prevents_cleanup(self, run):
        run.return_value.returncode = 0
        shutil_target = self.case / 'build-baseline'
        (shutil_target / 'build/binary').unlink()
        (shutil_target / 'build').rmdir()
        (shutil_target / 'logs/build.log').unlink()
        (shutil_target / 'logs').rmdir()
        shutil_target.rmdir()
        shutil_target.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            cleanup(self.root, 'occt-12345')
        self.assertTrue((self.case / 'source-job/repairer-source/source.cxx').exists())


class CleanupHookTest(unittest.TestCase):
    @patch('verify_integrated.cleanup')
    @patch('verify_integrated._execute')
    @patch('verify_integrated.install')
    @patch('verify_integrated.normalize_suite_case_material')
    @patch('verify_integrated.validate_bundle')
    def test_cleanup_runs_only_after_sample_and_control_pass(self, bundle, normalize, install, execute, clean):
        bundle.return_value = {'groups': {'single': {
            'kind': 'single', 'members': [{'issue_id': 'occt-32578'}],
            'evaluation_suite': {'id': 'occt-32578-suite', 'version': '1'}}}}
        normalize.side_effect = lambda _bundle, _catalog, suite, _frozen: (suite, [])
        clean.return_value = {'status': 'completed'}
        def verdict(checkpoint, **kwargs):
            baseline = kwargs['build'].name == 'baseline'
            passed = not baseline or checkpoint['category'] == 'regression'
            return {'passed': passed, 'result': {'timed_out': False, 'test_done_marker': passed,
                    'failed_assertions': 0 if passed else 1, 'infrastructure_tcl_error': False}}
        execute.side_effect = verdict
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            case = root / 'cases/occt-32578'
            case.mkdir(parents=True)
            for side in ('baseline', 'patched'):
                (case / f'build-{side}.json').write_text(json.dumps({'directory': str(root / side)}))
            verify_integrated.verify(root, 'occt-32578', ['32578-aug-8e85bb8cff36adbf'])
            clean.assert_called_once_with(root, 'occt-32578')
            result = json.loads((case / 'integrated-validation.json').read_text())
            self.assertEqual(result['control_checkpoint_ids'], ['32578-control'])
            self.assertTrue(result['controls'][0]['matches'])


if __name__ == '__main__':
    unittest.main()
