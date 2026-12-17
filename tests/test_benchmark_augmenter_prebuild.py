import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from augmenter import batch, prebuild
from augmenter.progress import write


class PrebuildTests(unittest.TestCase):
    def run_plan(self, run, *, reserve=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = {'target': 2, 'selected': [{'issue': 'a'}, {'issue': 'b', 'qualification_required': True}],
                    'reserves': [{'issue': 'c'}] if reserve else []}
            write(root / 'preflight.json', plan)
            with patch.object(batch, 'run_case', run), patch.object(batch, 'check_space'), \
                    patch.object(prebuild, 'check_snapshot', return_value='identity'):
                return asyncio.run(prebuild.build(root, 1))

    def test_missing_artifact_at_final_check_blocks_all_calls(self):
        checks = []

        async def run(root, issue, stage):
            self.assertNotEqual(stage, 'run')
            if issue == 'a' and stage == 'ready':
                checks.append(issue)
            return int(issue == 'a' and len(checks) == 2)

        with self.assertRaisesRegex(RuntimeError, 'final build verification failed'):
            self.run_plan(run)

    def test_failed_qualification_replaced_before_generation(self):
        async def run(root, issue, stage):
            return int(stage == 'qualify')

        rows = self.run_plan(run)
        self.assertEqual([r['issue'] for r in rows], ['a', 'c'])
        with self.assertRaisesRegex(RuntimeError, 'only 1/2'):
            self.run_plan(run, reserve=False)

    def test_global_dependency_errors_stop_queued_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / 'preflight.json', {'target': 1, 'selected': [{'issue': 'a'}], 'reserves': [{'issue': 'b'}]})
            run = AsyncMock(return_value=1)
            with patch.object(batch, 'run_case', run), patch.object(batch, 'check_space'), \
                    patch.object(prebuild, 'check_snapshot', side_effect=['identity', 'identity', ValueError('changed')]):
                with self.assertRaisesRegex(ValueError, 'changed'):
                    asyncio.run(prebuild.build(root, 1))
            run.assert_awaited_once_with(root, 'a', 'build')
