import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from augmenter import batch, prebuild, progress
from augmenter.freeze_implementation import bundle_digest, freeze


class BatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = [{'issue': i} for i in ('first', 'second', 'reserve')]
        self.plan = {'target': 2, 'selected': self.rows[:2], 'reserves': self.rows[2:], 'decisions': []}
        progress.write(self.root / 'preflight.json', self.plan)
        tools = self.root / 'augmenter-bundle'
        tools.mkdir()
        (tools / 'tool').write_text('initial')
        progress.write(self.root / 'bundle-sha256.json', {'sha256': bundle_digest(tools)})
        freeze(self.root)
        for row in self.rows:
            (self.root / 'cases' / row['issue']).mkdir(parents=True)
        for mocked in [patch.dict(os.environ, DEEPSEEK_API_KEY='test'), patch.object(batch, 'check_space')]:
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_build_failure_uses_reserve_but_agent_failure_does_not(self):
        calls = []

        async def run(root, issue, stage):
            calls.append((issue, stage))
            if (issue, stage) in [('first', 'build'), ('second', 'run')]:
                return 1
            if stage == 'run':
                progress.write(root / 'cases' / issue / 'summary.json', {'candidate_count': 0})
            return 0

        with patch.object(batch, 'run_case', run):
            rows = asyncio.run(prebuild.build(self.root, 1))
            self.assertEqual(rows, self.rows[1:])
            with self.assertRaisesRegex(RuntimeError, 'second'):
                asyncio.run(batch.generate(self.root, rows, 1))
        self.assertEqual(calls[-2:], [('second', 'run'), ('reserve', 'run')])
        self.assertEqual(progress.read(self.root / 'effective-selection.json')['started'], ['second', 'reserve'])
        self.assertEqual(progress.read(self.root / 'batch-summary.json')['results'][0]['exit_code'], 1)

    def test_tool_drift_stops_entire_wave(self):
        (self.root / 'augmenter-bundle/tool').chmod(0o755)
        with patch.object(batch, 'run_case', AsyncMock()) as run:
            with self.assertRaisesRegex(ValueError, 'tool bundle changed'):
                asyncio.run(prebuild.build(self.root, 2))
            run.assert_not_awaited()

    def test_wrong_build_environment_stops_before_using_any_reserves(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            progress.write(root / 'preflight.json', {**self.plan, 'conda_prefix': str(root / 'tools')})
            (root / 'augmenter-bundle').mkdir()
            progress.write(root / 'bundle-sha256.json', {'sha256': bundle_digest(root / 'augmenter-bundle')})
            freeze(root)
            with patch.dict(os.environ, CONDA_PREFIX=str(self.root)), patch.object(batch, 'run_case', AsyncMock()) as run:
                with self.assertRaisesRegex(ValueError, 'build environment changed'):
                    asyncio.run(prebuild.build(root, 2))
                run.assert_not_awaited()

    def test_completed_issues_are_not_billed_on_resume(self):
        for row in self.rows[:2]:
            progress.write(self.root / 'cases' / row['issue'] / 'summary.json', {'candidate_count': 0})
        with patch.object(batch, 'run_case', AsyncMock()) as run:
            asyncio.run(batch.generate(self.root, self.rows[:2], 1))
            run.assert_not_awaited()

    def test_resume_without_intact_cohort_does_not_activate_agents(self):
        with patch.object(batch, 'run_case', AsyncMock(return_value=0)) as run:
            with self.assertRaisesRegex(ValueError, 'no complete'):
                asyncio.run(prebuild.resume(self.root, 2))
            run.assert_not_awaited()
            asyncio.run(prebuild.build(self.root, 2))
            run.reset_mock()
            rows = asyncio.run(prebuild.resume(self.root, 2))
            self.assertEqual(rows, self.rows[:2])
            self.assertEqual([c.args[2] for c in run.await_args_list], ['ready', 'ready'])
            (self.root / 'preflight.json').write_text(json.dumps(self.plan) + ' ')
            with self.assertRaisesRegex(ValueError, 'frozen preflight changed'):
                asyncio.run(prebuild.resume(self.root, 1))

    def test_status_identifies_failure_interruption_and_concurrent_writers(self):
        with self.assertRaisesRegex(ValueError, 'artifact changed'):
            with progress.controller(self.root, 'build'):
                current = progress.status(self.root)
                self.assertEqual(current['status'], 'running')
                self.assertEqual([case['preflight'] for case in current['cases']], ['selected', 'selected', 'reserve'])
                with self.assertRaisesRegex(RuntimeError, 'another controller'):
                    with progress.controller(self.root, 'generate'):
                        self.fail()
                raise ValueError('artifact changed')
        self.assertEqual(progress.status(self.root)['status'], 'failed')
        self.assertIn('artifact changed', progress.status(self.root)['error'])
        progress.write(self.root / 'status.json', {'status': 'running'})
        self.assertEqual(progress.status(self.root)['status'], 'interrupted')

    def test_sample_verification_is_independent_of_agent_counterexample_classification(self):
        case = self.root / 'cases/first'
        agent = 'inconclusive_replay_or_oracle'
        progress.write(case / 'summary.json', {'status': agent, 'candidate_count': 1})
        self.assertEqual(progress.status(self.root)['cases'][0]['sample_status'], 'needs_verification')
        for matches, expected in [(False, 'verification_failed'), (True, 'verified')]:
            progress.write(case / 'standard-validation.json', {'all_match': matches})
            current = progress.status(self.root)['cases'][0]
            self.assertEqual(current['sample_status'], expected)
            self.assertEqual(current['agent_status'], agent)

    def test_status_reports_compile_activity_without_counting_objects_as_receipts(self):
        case = self.root / 'cases/first'
        with progress.controller(self.root, 'build'):
            progress.event(self.root, issue='first', stage='build', status='running')
            for side in ['baseline', 'patched']:
                obj = case / f'build-{side}/build/lib/module.o'
                obj.parent.mkdir(parents=True)
                obj.touch()
                os.utime(obj, (1609459200, 1609459200))
                (obj.parent / 'module.o.d').touch()
                info = progress.status(self.root)
                row = info['cases'][0]
                self.assertEqual(row['builds'], 0 if side == 'baseline' else 1)
                self.assertEqual(row['build_activity']['side'], side)
                self.assertEqual(row['build_activity']['object_files'], 1)
                self.assertEqual(row['build_activity']['last_object_at'], '2021-01-01T00:00:00+00:00')
                self.assertIn(f'{side} objects=1', progress.brief(info))
                self.assertFalse(info['last_verified_cohort'])
                progress.write(case / f'build-{side}.json', {})
            self.assertIn('(B=1)', progress.brief(info))
            self.assertNotIn('build_activity', progress.status(self.root)['cases'][0])
            self.assertNotIn('build_activity', progress.status(self.root)['cases'][2])


if __name__ == '__main__':
    unittest.main()
