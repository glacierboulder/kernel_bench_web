import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'augmenter'
sys.path.insert(0, str(SCRIPTS))
import prepare
from prepare import filter_issue_order, stage_existing


class PrepareAssetsTest(unittest.TestCase):
    def test_issue_filter_keeps_seed_order_and_rejects_bad_lists(self):
        ordering = [{'issue_id': issue} for issue in ('a', 'b', 'c')]
        self.assertEqual([r['issue_id'] for r in filter_issue_order(ordering, ['c', 'a'])], ['a', 'c'])
        with self.assertRaisesRegex(ValueError, 'unknown'):
            filter_issue_order(ordering, ['missing'])
        with self.assertRaisesRegex(ValueError, 'duplicates'):
            filter_issue_order(ordering, ['a', 'a'])

    def test_duplicate_neighborhood_asset_is_deduplicated_without_overwriting(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first, second, dest = root / 'first', root / 'second', root / 'public/input'
            first.write_text('same')
            second.write_text('same')
            task = {'public_assets': []}
            stage_existing(task, first, dest, 'existing-neighborhood/input')
            stage_existing(task, second, dest, 'existing-neighborhood/input')
            self.assertEqual(len(task['public_assets']), 1)
            second.write_text('different')
            with self.assertRaisesRegex(ValueError, 'conflicting'):
                stage_existing(task, second, dest, 'existing-neighborhood/input')
            self.assertEqual(dest.read_text(), 'same')

    def test_missing_git_blob_uses_complete_alternative(self):
        with tempfile.TemporaryDirectory() as name:
            partial = Path(name) / 'partial'
            complete = Path(name) / 'complete'

            def git(*args):
                return subprocess.check_output(['git', *args], text=True).strip()

            git('init', '-q', str(partial))
            (partial / 'source.cpp').write_text('locked')
            git('-C', str(partial), 'add', '.')
            git('-C', str(partial), '-c', 'user.email=test@example.invalid', '-c', 'user.name=test',
                'commit', '-qm', 'fixture')
            commit = git('-C', str(partial), 'rev-parse', 'HEAD')
            blob = git('-C', str(partial), 'rev-parse', 'HEAD:source.cpp')
            git('clone', '--bare', '-q', str(partial), str(complete))
            (partial / '.git/objects' / blob[:2] / blob[2:]).unlink()
            chosen, incomplete = prepare.source_repository([partial, complete], commit)
            self.assertEqual(chosen, complete)
            self.assertIn('missing 1 Git objects', incomplete[str(partial)])
            self.assertIsNone(prepare.source_repository([partial], commit)[0])

    def test_recorded_matrix_uses_issue_specific_reference_and_checks_baseline(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            matrix = root / 'provenance/evidence10/coverage_matrix.json'
            matrix.parent.mkdir(parents=True)
            common = {'canonical_issue': 'mantis:123', 'category': 'original',
                      'accepted_expected_verdict': True}
            rows = [{**common, 'binary_role': 'B', 'source_commit': 'baseline',
                     'source_git_tree': 'btree', 'observed_status': 'geometry_fail'},
                    {**common, 'binary_role': 'F', 'source_commit': 'fixed',
                     'source_git_tree': 'ftree', 'observed_status': 'geometry_pass'}]
            matrix.write_text(json.dumps({'rows': rows}))
            with patch.object(prepare, 'BENCH', root), patch.object(prepare, 'git_object', return_value='btree'), \
                 patch.object(prepare, 'resolve_reference', return_value=(b'diff', {})) as resolve:
                delta, provenance = prepare.recorded_issue_reference('mantis-123', root, 'baseline')
                self.assertEqual(delta, b'diff')
                self.assertEqual(provenance['evidence'], str(matrix))
                self.assertEqual(resolve.call_args.args[0]['reference']['commit'], 'fixed')
                with self.assertRaisesRegex(ValueError, 'baseline'):
                    prepare.recorded_issue_reference('mantis-123', root, 'wrong')
                rows.append({**rows[1], 'source_commit': 'other'})
                matrix.write_text(json.dumps({'rows': rows}))
                with self.assertRaisesRegex(ValueError, 'ambiguous'):
                    prepare.recorded_issue_reference('mantis-123', root, 'baseline')


if __name__ == '__main__':
    unittest.main()
