import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/freeze_selection.py'
spec = importlib.util.spec_from_file_location('augmenter_selection', SCRIPT)
selection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selection)


class SelectionTest(unittest.TestCase):
    def test_seed_and_full_catalog_single_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entries = []
            for i in range(12):
                group = {'id': str(i), 'version': '1', 'kind': 'group' if i == 11 else 'single',
                         'members': [{'issue_id': 'issue-' + str(i)}]}
                file = root / (str(i) + '.json')
                file.write_text(json.dumps(group))
                entries.append({'id': str(i), 'version': '1', 'path': file.name})
            a, order = selection.selection({'groups': entries}, root, 42)
            b, repeated = selection.selection({'groups': list(reversed(entries))}, root, 42)
            self.assertEqual((a, order), (b, repeated))
            self.assertEqual(len(a), 11)
            self.assertEqual({x['id'] for x in a}, {x['id'] for x in order})
            self.assertEqual(len({x['id'] for x in order}), len(order))


if __name__ == '__main__':
    unittest.main()
