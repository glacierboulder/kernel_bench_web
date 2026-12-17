import fs from 'node:fs/promises';
import path from 'node:path';
import { assert, text, sha256, appendEvent } from './io.mjs';

function assertInside(root, target, label) {
  const relative = path.relative(root, target);
  assert(relative !== '' && relative !== '..' && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative), `${label} must be inside stateDir`);
  return relative;
}

async function regularFileBytes(file, label, { root } = {}) {
  const resolved = path.resolve(file);
  if (root) assertInside(root, resolved, label);
  const stat = await fs.lstat(resolved);
  assert(stat.isFile() && !stat.isSymbolicLink(), `${label} must be a regular non-symlink file`);
  if (root) assert(await fs.realpath(resolved) === resolved, `${label} path must not traverse symlinks`);
  return fs.readFile(resolved);
}

export async function putAsset(stateDir, { file, run_id, issue_id, source_commit, kind, visibility = 'development' }) {
  text(file, 'file', 4096);
  text(run_id, 'run_id', 256); text(issue_id, 'issue_id', 256); text(source_commit, 'source_commit', 256);
  text(kind, 'kind', 128);
  assert(visibility === 'development', 'only development assets may be stored');
  const source = path.resolve(file);
  const bytes = await regularFileBytes(source, 'asset source');
  const digest = sha256(bytes);
  const root = path.resolve(stateDir);
  await fs.mkdir(path.join(root, 'assets', 'sha256'), { recursive: true });
  const relative = path.posix.join('assets', 'sha256', digest);
  const destination = path.resolve(root, ...relative.split('/'));
  try { await fs.writeFile(destination, bytes, { flag: 'wx', mode: 0o600 }); }
  catch (error) {
    if (error.code !== 'EEXIST') throw error;
    const existing = await regularFileBytes(destination, 'stored asset', { root: await fs.realpath(root) });
    assert(sha256(existing) === digest, 'content-addressed asset path contains different bytes');
  }
  const asset = {
    asset_id: `sha256:${digest}`,
    sha256: digest,
    path: relative,
    run_id,
    issue_id,
    source_commit,
    kind,
    visibility: 'development',
  };
  await appendEvent(path.join(root, 'assets', 'events.jsonl'), { event: 'asset_stored', ...asset });
  return asset;
}
