"""Local checks for the inputs consumed by kf's single-issue importer."""
import json
from pathlib import Path
import unittest

from backend.catalog import public_task, validate_bundle
from backend.occt_runtime import configuration

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'benchmarks/occt'


class KfConsumerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = validate_bundle(BUNDLE)
        cls.catalog = json.loads((BUNDLE / 'catalog.json').read_text())
        cls.groups = [cls.bundle['groups'][(r['id'], r['version'])]
                      for r in cls.catalog['groups']]

    def test_current_singles_and_consumer_references(self):
        singles = [g for g in self.groups if g['kind'] == 'single']
        self.assertTrue(singles)
        ids = []
        runners = set()
        for group in singles:
            with self.subTest(group=group['id']):
                self.assertEqual(len(group['members']), 1)
                member = group['members'][0]
                ids.append(member['issue_id'].replace('mantis-', 'occt-'))
                self.assertIn((member['issue_id'], member['issue_version']), self.bundle['issues'])
                suite_ref = group['evaluation_suite']
                suite = self.bundle['suites'][(suite_ref['id'], suite_ref['version'])]
                self.assertTrue(any(c['category'] == 'original' for c in suite['checkpoints']))
                for cp in suite['checkpoints']:
                    self.assertTrue({'id', 'category', 'visibility', 'case', 'runner'} <= cp.keys())
                    if cp['category'] != 'original':
                        self.assertEqual(cp['visibility'], 'hidden')
                    runners.add(cp['runner'])
                config = configuration(BUNDLE, suite)
                if config is not None:
                    self.assertEqual(set(config['checkpoints']), {c['id'] for c in suite['checkpoints']})
                task = public_task(self.bundle, group)
                self.assertEqual(len(task['issues']), 1)
                self.assertEqual(task['issues'][0]['id'], member['issue_id'])
                self.assertEqual(task['evaluation_suite'], suite_ref)
                self.assertEqual(task['source_id'], group['source_id'])
                self.assertTrue({'id', 'version', 'title', 'body'} <= task['issues'][0].keys())
                for value in (task, *task['issues']):
                    self.assertFalse({'checkpoints', 'runner_options', 'reference', 'evaluator_assets',
                                      'reference_patch', 'support_files', 'private_tests'} & value.keys())
                source = self.bundle['sources'][group['source_id']]
                self.assertEqual(task['base_commit'], source['commit'])
                self.assertRegex(source['commit'], r'^[0-9a-f]{40}$')
                tool = json.loads((BUNDLE / 'toolchains' / (source['toolchain'] + '.json')).read_text())
                self.assertTrue({'id', 'compiler_output_directory', 'tools_directory', 'tcl_version'} <= tool.keys())
                self.assertTrue({'cmake', 'c_compiler', 'cxx_compiler'} <= tool['executables'].keys())
                self.assertTrue((BUNDLE / 'tools' / tool['tools_directory'] / 'build.sh').is_file())
                if config is not None and 'toolchain_build_sha256' in config:
                    self.assertTrue((BUNDLE / tool['evaluator_directory'] / 'run_eval.py').is_file())
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({'draw_case_v1', 'cpp_case_v1'} <= runners)

    def test_lock_sources_resolve(self):
        lock = json.loads((BUNDLE / 'sources.lock.json').read_text())
        sources = {r['source_id']: r for r in lock['sources']}
        self.assertEqual(sources, self.bundle['sources'])
        singles = json.loads((BUNDLE / 'singles.lock.json').read_text())
        self.assertEqual(singles['schema_version'], 1)
        paths = {kind: {(r['id'], r['version']): r['path'] for r in self.catalog[kind]}
                 for kind in ('groups', 'issues', 'evaluation_suites')}
        observed = set()
        for group in self.groups:
            if group['kind'] != 'single':
                continue
            member, = group['members']
            issue = member['issue_id']
            observed.add(issue)
            with self.subTest(issue=issue):
                entry = singles['singles'][issue]
                source = sources[group['source_id']]
                self.assertEqual(entry['source_id'], source['source_id'])
                self.assertEqual(entry['commit'], source['commit'])
                self.assertEqual(entry['toolchain'], f"toolchains/{source['toolchain']}.json")
                self.assertEqual(entry['issue'], paths['issues'][issue, member['issue_version']])
                self.assertEqual(entry['group'], paths['groups'][group['id'], group['version']])
                ref = group['evaluation_suite']
                key = ref['id'], ref['version']
                self.assertEqual(entry['suite'], paths['evaluation_suites'][key])
                self.assertEqual(entry['checkpoints'], len(self.bundle['suites'][key]['checkpoints']))
                self.assertRegex(entry['sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(observed, singles['singles'].keys())


if __name__ == '__main__':
    unittest.main()
