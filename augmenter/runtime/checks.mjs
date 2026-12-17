import path from 'node:path';
import { sandbox } from './sandbox.mjs';
import { command, writeJson } from './io.mjs';

// These checks run only on a future explicit `run` invocation; never at import/prepare.
export async function runChecks(config, layout, specs, label) {
  const launch = await sandbox(config, layout, {buildLayout:config.execution_build_layout ?? 'workspace',readonlyBuild:config.execution_readonly_build===true});
  const records = [];
  for (const spec of specs) {
    const start = Date.now();
    let result;
    try {
      const remaining = config.check_remaining_wall_ms?.() ?? Infinity;
      if (remaining <= 0) throw new Error('round_wall_budget_exhausted');
      result = await command([launch.binary, ...launch.args, '--chdir', `/workspace/${spec.cwd}`, ...spec.argv],
        { env: { PATH: '/usr/bin:/bin' }, timeoutMs: Math.min(remaining, label === 'generated' ? Math.min(spec.timeout_ms, config.generated_test_timeout_ms ?? 120000) : spec.timeout_ms) });
    } catch (error) { result = { status: 'infrastructure_error', exit_code: null, stdout: '', stderr: error.message }; }
    const record = { command_id: spec.id, argv: spec.argv, cwd: spec.cwd, filesystem_layout: config.execution_build_layout ?? 'workspace', duration_ms: Date.now() - start,
      ...result, observation: result.status === 'exited' ? (result.exit_code === 0 ? 'exit_zero' : 'exit_nonzero') : result.status,
      geometry_status: 'not_adjudicated' };
    if (label === 'build' && record.exit_code !== 0 &&
        /CMake Error: The current CMakeCache\.txt directory[\s\S]*different than the directory|CMake Error: The source [\s\S]*does not match the source/.test(record.stdout + '\n' + record.stderr)) {
      record.infrastructure_failure = true;
      record.failure_kind = 'build_cache_layout_mismatch';
    }
    records.push(record);
    await writeJson(path.join(layout.logs, `${label}-${spec.id}.json`), record, true);
    if (label === 'build' && record.observation !== 'exit_zero') break;
  }
  return records;
}
export const allExitZero = records => records.length > 0 && records.every(r => r.observation === 'exit_zero');
