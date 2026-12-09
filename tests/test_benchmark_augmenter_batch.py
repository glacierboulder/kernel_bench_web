import asyncio
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/batch.py'
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location('augmenter_batch', SCRIPT)
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class BatchTest(unittest.TestCase):
    def test_build_failure_uses_reserve_but_agent_failure_does_not(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'cases/pilot').mkdir(parents=True)
            (root / 'cases/pilot/summary.json').write_text(json.dumps({'paired_replay_count': 1, 'candidate_count': 1}))
            (root / 'cases/pilot/standard-validation.json').write_text(json.dumps({'all_match': True, 'results': []}))
            row = lambda issue: {'issue': issue}
            (root / 'preflight.json').write_text(json.dumps({'selected': list(map(row, ['pilot', 'bad-build', 'bad-agent'])),
                                                             'reserves': list(map(row, ['reserve-1', 'reserve-2']))}))
            calls = []

            async def fake_run(_root, issue, mode):
                calls.append((issue, mode))
                return 1 if (issue, mode) in [('bad-build', 'build'), ('bad-agent', 'run')] else 0

            old = batch.run_case
            old_statvfs = batch.os.statvfs
            batch.run_case = fake_run
            batch.os.statvfs = lambda _: types.SimpleNamespace(f_bavail=100 * 1024**3, f_frsize=1)
            try:
                asyncio.run(asyncio.wait_for(batch.main(root), 5))
            finally:
                batch.run_case = old
                batch.os.statvfs = old_statvfs
            self.assertIn(('reserve-1', 'run'), calls)
            self.assertNotIn(('reserve-2', 'build'), calls)
            started = json.loads((root / 'effective-selection.json').read_text())['started']
            self.assertEqual(set(started), {'pilot', 'bad-agent', 'reserve-1'})

    def test_pilot_without_candidates_does_not_start_batch(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'cases/pilot').mkdir(parents=True)
            (root / 'preflight.json').write_text(json.dumps({'selected': [{'issue': 'pilot'}]}))
            (root / 'cases/pilot/summary.json').write_text(json.dumps({'paired_replay_count': 1, 'candidate_count': 0}))
            with self.assertRaisesRegex(RuntimeError, 'no independently replayed candidate'):
                asyncio.run(batch.main(root))

    def test_batch_without_pilot_starts_first_selected_issue(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'preflight.json').write_text(json.dumps({'selected': [{'issue': 'first'}, {'issue': 'second'}]}))
            calls = []
            async def fake_run(_root, issue, mode):
                calls.append((issue, mode))
                return 0
            old_run, old_statvfs = batch.run_case, batch.os.statvfs
            batch.run_case = fake_run
            batch.os.statvfs = lambda _: types.SimpleNamespace(f_bavail=100 * 1024**3, f_frsize=1)
            try:
                asyncio.run(asyncio.wait_for(batch.main(root, require_pilot=False), 5))
            finally:
                batch.run_case, batch.os.statvfs = old_run, old_statvfs
            self.assertEqual(set(calls), {('first', 'build'), ('first', 'run'), ('second', 'build'), ('second', 'run')})

    def test_required_qualification_runs_before_agent_and_failure_blocks_it(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'preflight.json').write_text(json.dumps({'selected': [
                {'issue': 'good', 'qualification_required': True},
                {'issue': 'bad', 'qualification_required': True}]}))
            calls = []
            async def fake_run(_root, issue, mode):
                calls.append((issue, mode))
                return int((issue, mode) == ('bad', 'qualify'))
            old_run, old_statvfs = batch.run_case, batch.os.statvfs
            batch.run_case = fake_run
            batch.os.statvfs = lambda _: types.SimpleNamespace(f_bavail=100 * 1024**3, f_frsize=1)
            try:
                asyncio.run(asyncio.wait_for(batch.main(root, require_pilot=False), 5))
            finally:
                batch.run_case, batch.os.statvfs = old_run, old_statvfs
            self.assertLess(calls.index(('good', 'qualify')), calls.index(('good', 'run')))
            self.assertIn(('bad', 'qualify'), calls)
            self.assertNotIn(('bad', 'run'), calls)
            results = json.loads((root / 'batch-summary.json').read_text())['results']
            self.assertTrue(any(r['issue'] == 'bad' and r['stage'] == 'qualify' for r in results))


if __name__ == '__main__':
    unittest.main()
