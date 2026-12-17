import importlib.util
from pathlib import Path
import unittest

FILE = Path(__file__).resolve().parents[1] / 'augmenter/duplicate_check.py'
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
            'candidate_retained', 'candidate_retained', 'candidate_retained', 'candidate_retained'])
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

    def test_only_equivalent_assertions_on_same_workload_are_similar(self):
        receipt = {'input_status': 'pass', 'execution_status': 'exited', 'input_sha256': 'b' * 64,
                   'script_sha256': 'c' * 64, 'validator_sha256': 'a' * 64}
        pair = {'baseline': receipt, 'patched': receipt}
        records = [{'sample_id': name, 'status': 'candidate_retained',
                    'assertions': [{'name': 'length', 'expected': 1, 'tolerance': tolerance, 'observed': observed}]}
                   for name, tolerance, observed in [('original', 0.02, 1), ('same', 0.02, 0.99),
                                                      ('stricter', 0.01, 1)]]
        module.compare_workloads(records, {row['sample_id']: pair for row in records})
        self.assertEqual([r['status'] for r in records], ['candidate_retained', 'similar_candidate', 'candidate_retained'])
        self.assertEqual(records[1]['duplicate_of'], 'original')
        self.assertNotIn('duplicate_of', records[2])

    def test_unknown_and_mismatched_inputs_never_imply_equivalence(self):
        receipt = {'input_status': 'pass', 'execution_status': 'exited', 'input_sha256': 'b' * 64,
                   'script_sha256': 'c' * 64, 'validator_sha256': 'a' * 64}
        for changed in [{'input_status': 'unknown'}, {'input_sha256': 'd' * 64}]:
            self.assertIsNone(module.recorded_workload({'baseline': receipt, 'patched': {**receipt, **changed}}))


if __name__ == '__main__':
    unittest.main()
