import {assert} from './io.mjs';

export function compilerConfig(config, spec) {
  if (spec?.compiler_jobs === undefined) return config;
  assert(Number.isSafeInteger(spec.compiler_jobs) && (spec.compiler_jobs) > 0, 'positive compiler_jobs required');
  const value = String(spec.compiler_jobs);
  return { ...config, execution_env: { ...config.execution_env, BENCH_COMPILER_JOBS: value,
    KERNFORGE_COMPILER_JOBS: value, CMAKE_BUILD_PARALLEL_LEVEL: value } };
}
