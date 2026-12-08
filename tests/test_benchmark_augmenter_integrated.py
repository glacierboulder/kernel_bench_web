import unittest
from pathlib import Path

from backend.catalog import validate_bundle
from backend.occt_runtime import configuration


class IntegratedAugmentationTest(unittest.TestCase):
    def test_all_added_checkpoints_are_registered(self):
        root = Path(__file__).resolve().parents[1] / 'benchmarks/occt'
        bundle = validate_bundle(root)
        counts = {}
        for suite in bundle['suites'].values():
            for row in suite['checkpoints']:
                if '-aug-' in row['id']:
                    counts[row['issue_id']] = counts.get(row['issue_id'], 0) + 1
                    self.assertTrue((root / row['case']).is_file())
        self.assertEqual(counts, {'occt-25111': 9, 'occt-26841': 7, 'occt-28492': 7,
                                  'occt-30092': 7, 'occt-30354': 7, 'occt-31655': 7,
                                  'occt-32578': 7})

    def test_32578_checkpoints_use_standard_assertion_runtime(self):
        root = Path(__file__).resolve().parents[1] / 'benchmarks/occt'
        bundle = validate_bundle(root)
        suite = bundle['suites'][('occt-32578-suite', '1')]
        added = [row for row in suite['checkpoints'] if row['id'].startswith('32578-aug-')]
        self.assertEqual(len(added), 7)
        contract = configuration(root, suite)
        for row in added:
            self.assertEqual(row['category'], 'neighborhood')
            self.assertEqual(row['runner_options']['expected_assertion_ids'], ['result_exists'])
            self.assertIn(row['id'], contract['checkpoints'])
            self.assertTrue((root / row['case']).is_file())


if __name__ == '__main__':
    unittest.main()
