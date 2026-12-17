import fs from 'node:fs/promises';
import { assert, sha256, text } from './io.mjs';
export const digest = value => sha256(JSON.stringify(value));
export const exists = file => fs.access(file).then(() => true, () => false);
export async function evidenceFiles(rows) {
  assert(Array.isArray(rows) && rows.length > 0, 'raw evidence is required');
  for (const row of rows) {
    text(row.path, 'evidence path', 4096);
    const stat = await fs.lstat(row.path);
    assert(stat.isFile() && !stat.isSymbolicLink() && stat.size <= 64 * 1024 * 1024, 'invalid evidence file');
    assert(sha256(await fs.readFile(row.path)) === row.sha256, 'raw evidence hash mismatch');
  }
  return rows;
}
export function testAugmentationOutcome({ valid_count, target, attempted, invalid, parameter_errors = 0, exception = false }) {
  if (exception) return 'execution_exception';
  if (valid_count >= target) return 'target_reached';
  if (valid_count > 0) return 'budget_exhausted_below_target';
  // Parameter errors are tracked separately from replayed geometric tests.
  if ((attempted === 0 && parameter_errors > 0) || (attempted > 0 && invalid === attempted)) return 'invalid_tests_only';
  return 'no_counterexample_found_within_budget';
}
