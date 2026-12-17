import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from collections import Counter

from augmenter.backlog import build


class BacklogTests(unittest.TestCase):
    def test_current_backlog_consistency(self):
        root = Path(__file__).resolve().parents[1] / 'benchmarks/occt'
        singles = json.loads((root / 'singles.lock.json').read_text())['singles']
        records = {r['issue_id']: r for r in json.loads((root / 'evaluation/augmentations.json').read_text())['issues']}
        rows = build(root)
        self.assertEqual(len(rows), len(singles))
        self.assertEqual(len(rows), len({r['issue_id'] for r in rows}))
        for row in rows:
            record = records.get(row['issue_id'])
            admitted = record and (record.get('registered_checkpoints') or any(c.get('admission') == 'registered' for c in record.get('candidates', [])))
            self.assertEqual(row['status'], 'augmentation' if record is None else 'admitted' if admitted else 'validation')
            if row['status'] == 'validation':
                self.assertEqual(row['admission_reasons'], dict(Counter(c.get('admission', 'missing') for c in record.get('candidates', []))))
            suite = json.loads((root / row['suite']).read_text())
            self.assertEqual(row['runners'], sorted({c['runner'] for c in suite['checkpoints'] if c['category'] == 'original'}))

    def test_cli_filters_and_formats(self):
        cmd = [sys.executable, '-m', 'augmenter.backlog']
        def run(*args):
            return subprocess.check_output(cmd + list(args), text=True)
        self.assertIn('--status', run('--help'))
        ids = run('--status', 'validation', '--format', 'ids').splitlines()
        rows = json.loads(run('--status', 'validation', '--format', 'json'))
        self.assertEqual(ids, [r['issue_id'] for r in rows])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(run('--clue', 'any', '--format', 'markdown'), run('--clue', 'any', '--format', 'markdown'))
        self.assertTrue(all(r['clues'] for r in json.loads(run('--clue', 'any', '--format', 'json'))))

    def test_legacy_and_replay_discrepancy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'evaluation').mkdir()
            (root / 'suite.json').write_text(json.dumps({'checkpoints': [{'category': 'original', 'runner': 'draw_case_v1'}]}))
            (root / 'singles.lock.json').write_text(json.dumps({'singles': {k: {'suite': 'suite.json'} for k in ('legacy', 'pending', 'new')}}))
            (root / 'evaluation/augmentations.json').write_text(json.dumps({'issues': [
                {'issue_id': 'legacy', 'registered_checkpoints': [{'id': 'old'}]},
                {'issue_id': 'pending', 'candidates': [{'id': 'a', 'admission': 'similar_candidate', 'baseline': 'geometry_fail', 'native_replay': {'baseline': 'runtime_error'}}]},
            ]}))
            rows = {r['issue_id']: r for r in build(root)}
            self.assertEqual({k: v['status'] for k, v in rows.items()}, {'legacy': 'admitted', 'pending': 'validation', 'new': 'augmentation'})
            self.assertEqual(rows['pending']['admission_reasons'], {'similar_candidate': 1})
            self.assertEqual(rows['pending']['clues'][0]['kind'], 'native_replay_discrepancy')


if __name__ == '__main__':
    unittest.main()
