import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'augmenter'


def load(name):
    folder = ROOT / 'scripts/experiments/legacy_augmentation' if name == 'integrate_cpp' else SCRIPTS
    spec = importlib.util.spec_from_file_location(name, folder / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CppAugmentationPipelineTest(unittest.TestCase):
    def test_export_and_standard_entry_replay_both_builds(self):
        export = load('export_standard')
        verify = load('verify_standard')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            issue, sample = 'occt-1', 'example'
            case = root / 'cases' / issue
            candidate = case / 'candidates' / sample
            (candidate / 'tests').mkdir(parents=True)
            (candidate / 'tests/case.cpp').write_text(
                '#include <cstdio>\nextern "C" int edge_count();\n'
                'int main() { std::puts("KF_CPP_INPUT_VALID true");'
                'std::printf("KF_CPP_OBSERVATION edges %d\\n", edge_count());'
                'std::puts("KF_CPP_COMPLETE"); return 0; }\n')
            test = {'cpp': '/workspace/tests/case.cpp', 'observations': [{'name': 'edges', 'expected': 1}]}
            (candidate / 'test-bundle.json').write_text(json.dumps({'test': test}))
            (case / 'summary.json').write_text(json.dumps({'candidates': [
                {'test_id': sample, 'input_sha256': 'a', 'script_sha256': 'b', 'oracle_sha256': 'c'}]}))
            original = case / 'candidate-assets/public/assets/public-original'
            original.mkdir(parents=True)
            (original / 'manifest.json').write_text(json.dumps({'checkpoints': [
                {'runner': 'cpp_case_v1', 'libraries': ['TKBO'], 'inputs': []}]}))
            (case / 'source-job/control/baseline').mkdir(parents=True)
            (case / 'source-job/repairer-source').mkdir()
            (case / 'source-job/manifest.json').write_text(json.dumps({
                'task': {'source': {'source_id': 'source'}, 'group_id': 'group'},
                'prepared': {'baseline': str(case / 'source-job/control/baseline')}}))
            (case / 'candidate-assets/tools').mkdir()
            for rel in export.HELPERS:
                path = export.HERE / 'runtime' / rel
                assert path.is_file()
            (root / 'dependencies.json').write_text(json.dumps({
                str(export.HERE / 'runtime' / rel): hashlib.sha256((export.HERE / 'runtime' / rel).read_bytes()).hexdigest()
                for rel in export.HELPERS}))
            for side, count in [('baseline', 2), ('patched', 1)]:
                build = case / ('build-' + side)
                (build / 'include/opencascade').mkdir(parents=True)
                libdir = build / 'lin64/clang/lib'
                libdir.mkdir(parents=True)
                lib = root / (side + '.cpp')
                lib.write_text(f'extern "C" int edge_count() {{ return {count}; }}\n')
                subprocess.run(['/usr/bin/g++', '-shared', '-fPIC', str(lib), '-o', str(libdir / 'libTKBO.so')], check=True)
                (case / ('build-' + side + '.json')).write_text(json.dumps({'directory': str(build)}))
            suite = export.export(root, issue)
            self.assertEqual(suite['checkpoints'][0]['runner'], 'cpp_case_v1')
            with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'clang'}):
                result = verify.verify(root, issue)
            self.assertTrue(result['all_match'])
            self.assertEqual(result['results'][0]['baseline']['status'], 'failed')
            self.assertEqual(result['results'][0]['patched']['status'], 'passed')
            integrate = load('integrate_cpp')
            bench = root / 'benchmark'
            (bench / 'evaluation/suites').mkdir(parents=True)
            suite_path = bench / 'evaluation/suites/suite.json'
            suite_path.write_text(json.dumps({'checkpoints': [], 'support_files': []}))
            (bench / 'catalog.json').write_text(json.dumps({'evaluation_suites': [
                {'id': 'suite', 'version': '1', 'path': 'evaluation/suites/suite.json'}]}))
            (case / 'duplicate-audit.json').write_text(json.dumps({'records': [
                {'sample_id': sample, 'status': 'different_input'}]}))
            group = {'kind': 'single', 'members': [{'issue_id': issue}],
                     'evaluation_suite': {'id': 'suite', 'version': '1'}}
            with patch.object(integrate, 'BENCH', bench), patch.object(integrate, 'validate_bundle', return_value={'groups': {'one': group}}):
                self.assertEqual(integrate.integrate(root, issue), 1)
            result_suite = json.loads(suite_path.read_text())
            checkpoint = result_suite['checkpoints'][0]
            self.assertTrue((bench / checkpoint['case']).is_file())
            self.assertNotIn(str(root / 'cases'), json.dumps(result_suite))


if __name__ == '__main__':
    unittest.main()
