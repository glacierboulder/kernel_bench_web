import fs from 'node:fs/promises';
import path from 'node:path';
import { assert } from './io.mjs';

// sdk-minimal grants its shell full process permissions. Mount isolation is mandatory.
// Only explicit public task files, this attempt's scratch directories and toolchain
// are visible. Controller, source-cache history, memory repository and other runs are absent.
export async function sandbox(config, layout, { runtime = false, systemPrompt = '', writableSource = false, toolsDir = null, readonlyBuild = false, buildLayout = 'workspace' } = {}) {
  const args = ['--die-with-parent', '--unshare-user', '--unshare-pid', '--unshare-uts', '--unshare-ipc', '--unshare-cgroup-try'];
  if (!runtime) args.push('--unshare-net');
  // Callers spawn bwrap with an explicit minimal env. Older deployed bwrap lacks --clearenv.
  args.push('--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp');
  for (const host of ['/usr', '/bin', '/lib', '/lib64']) {
    try { await fs.access(host); args.push('--ro-bind', host, host); } catch { /* platform optional */ }
  }
  args.push('--dir', '/etc');
  for (const host of ['/etc/ssl', '/etc/resolv.conf', '/etc/hosts', '/etc/nsswitch.conf', '/etc/passwd', '/etc/group', '/etc/ld.so.cache']) {
    try { await fs.access(host); args.push('--ro-bind', host, host); } catch { /* optional */ }
  }
  const prefix = await fs.realpath(config.conda_prefix);
  assert(prefix !== '/' && !prefix.startsWith('/workspace'), 'invalid conda prefix');
  const parents = []; let parent = path.dirname(prefix);
  while (parent !== '/') { parents.unshift(parent); parent = path.dirname(parent); }
  for (const dir of parents) if (!['/usr', '/bin', '/lib', '/lib64', '/etc'].includes(dir)) args.push('--dir', dir);
  args.push('--ro-bind', prefix, prefix);
  args.push('--dir', '/workspace', '--dir', '/home', '--dir', '/home/agent');
  for (const name of ['build', 'tests', 'output', 'state']) await fs.mkdir(layout[name], { recursive: true });
  assert(['workspace','host-v4'].includes(buildLayout), 'unknown build filesystem layout');
  // Host-owned task builders resolve /workspace aliases before configuring
  // CMake. The outer build check must expose the identical canonical roots;
  // otherwise an unchanged CMakeCache becomes an apparent relocated build.
  if (buildLayout === 'host-v4') {
    args.push(writableSource ? '--bind' : '--ro-bind', layout.source, '/source');
    args.push(readonlyBuild ? '--ro-bind' : '--bind', layout.build, '/work', '--symlink', '/source', '/workspace/source', '--symlink', '/work', '/workspace/build');
  } else {
    args.push(writableSource ? '--bind' : '--ro-bind', layout.source, '/workspace/source');
    args.push(readonlyBuild ? '--ro-bind' : '--bind', layout.build, '/workspace/build');
  }
  for (const name of ['tests', 'output', 'state']) args.push(name === 'tests' && !runtime ? '--ro-bind' : '--bind', layout[name], `/workspace/${name}`);
  args.push('--ro-bind', layout.input, '/workspace/input');
  if (toolsDir) {
    const toolRoot = await fs.realpath(toolsDir);
    assert(toolRoot !== '/' && path.basename(toolRoot) === 'tools', 'invalid version tool directory');
    args.push('--ro-bind', toolRoot, '/workspace/agent-tools');
  }
  const env = { HOME: '/home/agent', PATH: `${prefix}/bin:/usr/bin:/bin`, CONDA_PREFIX: prefix,
    CONDA_DEFAULT_ENV: path.basename(prefix), LD_LIBRARY_PATH: `${prefix}/lib`, TMPDIR: '/tmp', LANG: 'C.UTF-8' };
  if (runtime) {
    args.push('--ro-bind', config.dsh_runtime_root, '/runtime');
    Object.assign(env, { DSH_HOME: '/workspace/state', DSH_SYSTEM_PROMPT: systemPrompt });
    for (const key of config.forward_env) if (process.env[key] !== undefined &&
      !(config.model_gateway && ['DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL'].includes(key))) env[key] = process.env[key];
    if (config.model_gateway) Object.assign(env, { DEEPSEEK_API_KEY: config.model_gateway.api_key,
      DEEPSEEK_BASE_URL: config.model_gateway.base_url, NO_PROXY: '127.0.0.1,localhost', no_proxy: '127.0.0.1,localhost' });
  }
  for (const key of ['BENCH_COMPILER_JOBS', 'KERNFORGE_COMPILER_JOBS', 'CMAKE_BUILD_PARALLEL_LEVEL']) {
    const value = config.execution_env?.[key];
    if (value !== undefined) {
      assert(/^[1-9][0-9]*$/.test(value) && Number(value) <= 256, 'invalid compiler resource environment');
      env[key] = value;
    }
  }
  if (!runtime && !readonlyBuild && layout.wokReuse) {
    args.push('--ro-bind',layout.wokReuse.seed,'/kf-build-seed',
      '--ro-bind',path.join(layout.wokReuse.tools,'wok_reconcile.py'),'/kf-wok-reconcile.py',
      '--ro-bind',path.join(layout.wokReuse.tools,'wok_ninja.sh'),'/kf-wok-ninja.sh');
    env.BASH_ENV='/kf-wok-ninja.sh';
  }
  for (const [key, value] of Object.entries(env)) args.push('--setenv', key, value);
  args.push('--chdir', '/workspace/source');
  return { binary: config.bwrap_binary, args };
}
