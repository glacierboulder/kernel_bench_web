import importlib.util
from pathlib import Path
import unittest

FILE = Path(__file__).resolve().parents[1] / 'scripts/experiments/benchmark_augmenter/duplicate_check.py'
spec = importlib.util.spec_from_file_location('duplicate_check', FILE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DuplicateCheckTest(unittest.TestCase):
    def test_compares_whole_draw_trace_and_ordered_operands(self):
        def replay(input_hash, second_operand='d', last_command='bfuse'):
            receipt = {'input_status': 'pass', 'execution_status': 'exited',
                       'input_sha256': input_hash * 64, 'script_sha256': input_hash * 64,
                       'validator_sha256': 'a' * 64,
                       'operations': [{'event': event, 'detail': command}
                                      for command in ('bcommon', last_command)
                                      for event in ('operation', 'started', 'completed')],
                       'operands': [{'operation_index': index + 1, 'name': 'operand',
                                     'sha256': byte * 64} for index, byte in enumerate(('c', second_operand))]}
            return {'baseline': receipt, 'patched': receipt}

        replays = {'first': replay('f'), 'same': replay('e'), 'input': replay('b', 'c'),
                   'operation': replay('c', last_command='bcut')}
        records = [{'sample_id': name, 'status': 'needs_comparison'} for name in replays]
        module.compare_workloads(records, replays)
        self.assertEqual([row['status'] for row in records], [
            'needs_comparison', 'same_candidate_input_review_assertions', 'needs_comparison', 'needs_comparison'])
        self.assertEqual(records[1]['recorded_workload']['representative'], 'first')
        self.assertEqual(records[1]['recorded_workload']['group_size'], 2)
        self.assertEqual(records[2]['recorded_workload']['status'], 'no_candidate_match')

        # Identical outer traces do not identify the work performed inside a Tcl block.
        for pair in replays.values():
            for item in pair['patched']['operations']:
                if item['event'] in ('started', 'completed'):
                    item['detail'] = 'script'
        records = [{'sample_id': name, 'status': 'needs_comparison'} for name in replays]
        module.compare_workloads(records, replays)
        self.assertTrue(all(row['recorded_workload']['status'] == 'no_candidate_match' for row in records))

    def test_incomplete_and_unverified_rows_cannot_be_representatives(self):
        receipt = {'input_status': 'pass', 'execution_status': 'exited',
                   'input_sha256': 'b' * 64, 'script_sha256': 'c' * 64, 'validator_sha256': 'a' * 64}
        pair = {'baseline': receipt, 'patched': receipt}
        replays = {'failed': pair, 'ready': pair, 'unpaired': {'patched': receipt}}
        records = [{'sample_id': sample, 'status': 'replay_incomplete' if sample == 'failed' else 'needs_comparison'}
                   for sample in replays]
        module.compare_workloads(records, replays)
        self.assertEqual([r['recorded_workload']['status'] for r in records],
                         ['unavailable', 'no_candidate_match', 'unavailable'])

    def test_known_translation_requires_script_and_existing_evidence(self):
        params = {'mode': 'translated'}
        script = 'restore a350.brep a\nrestore b350.brep b\nttranslate a b 1 -2 3\nbsection sec a b'
        old = 'ttranslate f1 f2 1 -2 3'
        self.assertEqual(module.match_existing('occt-28492', params, script, old)[0], '28492-translated')
        self.assertIsNone(module.match_existing('occt-28492', params, script.replace('1 -2 3', '2 -2 3'), old))
        self.assertIsNone(module.match_existing('occt-28492', params, script, old.replace('1 -2 3', '2 -2 3')))

    def test_stricter_assertions_are_merged_only_when_installed(self):
        assertions = [{'name': 'vertices', 'expected': 5}, {'name': 'edges', 'expected': 4},
                      {'name': 'valid', 'expected': True},
                      {'name': 'length', 'expected': 1250.46, 'tolerance': 0.02}]
        old = 'set lengthTolerance 0.02; {5 4 1250.46} : {5 4 1250.44}'
        self.assertTrue(module.assertions_merged('occt-30092', assertions, {'case': 'alternate_half_0p21'}, old))
        self.assertFalse(module.assertions_merged('occt-30092', assertions, {'case': 'alternate_half_0p21'}, old.replace('0.02', '0.1')))

    def test_unrecognized_generated_parameters_do_not_become_distinct(self):
        self.assertIsNone(module.distinct_input('occt-31655', {}, '', 'set depth 0.005'))
        self.assertIsNone(module.distinct_input('occt-30092', {}, '', ''))


if __name__ == '__main__':
    unittest.main()
