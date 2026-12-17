import fs from 'node:fs/promises';
import path from 'node:path';
import { assert, copyTree, inventory, mustCommand, sha256, writeJson } from './io.mjs';

export async function prepareSource(task, runDir) {
  const control = path.join(runDir, 'control');
  const baseline = path.join(control, 'baseline');
  await fs.mkdir(baseline, { recursive: true });
  // Export exactly the locked tree; no upstream history or remote configuration enters the sandbox.
  const locked = await mustCommand(['git', '--no-replace-objects', '-C', task.source.repository, 'rev-parse', `${task.source.commit}^{commit}`]);
  assert(locked === task.source.commit, 'source commit mismatch');
  const archive = path.join(control, 'source.tar');
  await mustCommand(['git', '--no-replace-objects', '-C', task.source.repository, 'archive', '--format=tar', `--output=${archive}`, locked]);
  await mustCommand(['tar', '--extract', '--file', archive, '--directory', baseline, '--no-same-owner']);
  const tree = await inventory(baseline);
  const gitDir = path.join(control, 'baseline.git');
  await mustCommand(['git', 'init', '--bare', gitDir]);
  const git = ['git', `--git-dir=${gitDir}`, `--work-tree=${baseline}`];
  await mustCommand([...git, 'add', '--force', '--all']);
  await mustCommand([...git, '-c', 'user.name=Kernforge', '-c', 'user.email=kernforge@invalid', 'commit', '--allow-empty', '-m', 'locked public task tree']);
  const baseRef = await mustCommand([...git, 'rev-parse', 'HEAD']);
  const input = path.join(control, 'public');
  await fs.mkdir(path.join(input, 'assets'), { recursive: true });
  for (const asset of task.public_assets) {
    const dest = path.join(input, 'assets', asset.destination);
    assert(!path.relative(path.join(input, 'assets'), dest).startsWith('..'), 'asset path escape');
    await fs.mkdir(path.dirname(dest), { recursive: true });
    const st = await fs.lstat(asset.source);
    assert(st.isFile() && !st.isSymbolicLink(), 'public asset must be an explicit regular file');
    await fs.copyFile(asset.source, dest, fs.constants.COPYFILE_EXCL);
  }
  const assets = await inventory(path.join(input, 'assets'));
  return { baseline, gitDir, baseRef, publicDir: input, source_tree_sha256: sha256(JSON.stringify(tree)), public_assets: assets };
}
export async function layoutFor(dir, source, publicDir, buildSeed = null, seedBaseline = false) {
  const layout = { source, input: path.join(dir, 'input') };
  await fs.mkdir(dir, { recursive: true });
  for (const name of ['build', 'tests', 'output', 'state', 'logs', ...(seedBaseline ? ['baseline-build'] : [])]) {
    layout[name] = path.join(dir, name);
    if ((name === 'build' || name === 'baseline-build') && buildSeed) {
      // Builds use stable sandbox paths. Copy, never share mutable objects or hard links.
      await mustCommand(['cp', '-a', '--reflink=auto', buildSeed, layout[name]]);
      await mustCommand(['chmod', '-R', 'u+w', layout[name]]);
    } else await fs.mkdir(layout[name]);
  }
  await copyTree(publicDir, layout.input);
  return layout;
}

export async function publicRequest(layout, value) { await writeJson(path.join(layout.input, 'request.json'), value, true); }
