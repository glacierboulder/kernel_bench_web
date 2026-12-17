import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { spawn } from 'node:child_process';
import { StringDecoder } from 'node:string_decoder';

export const sha256 = data => createHash('sha256').update(data).digest('hex');
export function assert(ok, message) { if (!ok) throw new Error(message); }
export function object(value, label) {
  assert(value && typeof value === 'object' && !Array.isArray(value), `${label}: expected object`);
  return value;
}
export function text(value, label, max = 65536) {
  assert(typeof value === 'string' && value.trim() && value.length <= max && !value.includes('\0'), `${label}: invalid string`);
  return value;
}
export function id(value) { assert(/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}$/.test(value), 'invalid identifier'); return value; }
export function integer(value, label, min = 1, max = 86400000) {
  assert(Number.isSafeInteger(value) && value >= min && value <= max, `${label}: invalid integer`); return value;
}
export function relative(value) {
  text(value, 'relative path', 1024);
  assert(!path.isAbsolute(value) && !value.split(/[\\/]/).some(x => x === '..' || x === '.git') && !value.includes('\\'), 'unsafe relative path');
  return value;
}
export async function json(file, maxBytes = 4 * 1024 * 1024) {
  const stat = await fs.lstat(file);
  assert(stat.isFile() && !stat.isSymbolicLink() && stat.size <= maxBytes, `invalid or oversized JSON file: ${file}`);
  return JSON.parse(await fs.readFile(file, 'utf8'));
}
export async function writeJson(file, value, exclusive = false, { durable = false } = {}) {
  await fs.mkdir(path.dirname(file), { recursive: true });
  const raw = `${JSON.stringify(value, null, 2)}\n`;
  if (durable) {
    const target = `${file}.${randomUUID()}.tmp`;
    const handle = await fs.open(target, 'wx', 0o600);
    try {
      try { await handle.writeFile(raw); await handle.sync(); } finally { await handle.close(); }
      if (exclusive) await fs.link(target, file);
      else await fs.rename(target, file);
    } finally {
      await fs.unlink(target).catch(error=>{ if (error.code !== 'ENOENT') throw error; });
    }
    const directory = await fs.open(path.dirname(file), 'r');
    try { await directory.sync(); } finally { await directory.close(); }
    return;
  }
  if (exclusive) return fs.writeFile(file, raw, { flag: 'wx', mode: 0o600 });
  const tmp = `${file}.${randomUUID()}.tmp`;
  await fs.writeFile(tmp, raw, { mode: 0o600 });
  await fs.rename(tmp, file);
}
export async function appendEvent(file, event) {
  await fs.appendFile(file, `${JSON.stringify({ time: new Date().toISOString(), ...event })}\n`, { mode: 0o600 });
}
export async function inventory(root) {
  const entries = [];
  async function visit(dir) {
    for (const name of (await fs.readdir(dir)).sort()) {
      const file = path.join(dir, name), st = await fs.lstat(file);
      assert(!st.isSymbolicLink(), `symlink not allowed in snapshot: ${file}`);
      if (st.isDirectory()) await visit(file);
      else {
        assert(st.isFile(), `special file not allowed: ${file}`);
        entries.push({ path: path.relative(root, file), sha256: sha256(await fs.readFile(file)), executable: Boolean(st.mode & 0o111) });
      }
    }
  }
  await visit(root);
  return entries;
}
export async function copyTree(source, destination) {
  await inventory(source); // Reject links before copying.
  await fs.cp(source, destination, { recursive: true, errorOnExist: true, force: false, preserveTimestamps: true });
}
export function killGroup(child, signal = 'SIGTERM') {
  if (!Number.isInteger(child.pid)) return;
  try { process.kill(-child.pid, signal); } catch (e) { if (e.code !== 'ESRCH') throw e; }
}
// No shell interpolation. Used only by the trusted controller, never from prompts.
export async function command(argv, { cwd, env = process.env, timeoutMs = 300000, maxBytes = 8 * 1024 * 1024 } = {}) {
  assert(Array.isArray(argv) && argv.length > 0 && argv.every(x => typeof x === 'string' && !x.includes('\0')), 'invalid argv');
  return new Promise((resolve, reject) => {
    const child = spawn(argv[0], argv.slice(1), { cwd, env, detached: true, stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '', stderr = '', bytes = 0, state = 'exited', force;
    const outDecoder = new StringDecoder('utf8'), errDecoder = new StringDecoder('utf8');
    const stop = why => {
      if (state !== 'exited') return;
      state = why; killGroup(child); force = setTimeout(() => killGroup(child, 'SIGKILL'), 1000);
    };
    const timer = timeoutMs == null || !Number.isFinite(timeoutMs) ? null : setTimeout(() => stop('timeout'), timeoutMs);
    const collect = key => data => {
      bytes += data.length;
      if (bytes > maxBytes) return stop('output_limit');
      if (key === 'out') stdout += outDecoder.write(data); else stderr += errDecoder.write(data);
    };
    child.stdout.on('data', collect('out')); child.stderr.on('data', collect('err'));
    child.once('error', e => { clearTimeout(timer); clearTimeout(force); reject(e); });
    child.once('close', (code, signal) => {
      clearTimeout(timer); clearTimeout(force);
      stdout += outDecoder.end(); stderr += errDecoder.end();
      resolve({ status: state, exit_code: code, signal, stdout, stderr });
    });
  });
}
export async function mustCommand(argv, options) {
  const result = await command(argv, options);
  assert(result.status === 'exited' && result.exit_code === 0, `controller command failed (${argv[0]}): ${result.stderr.slice(-2000)}`);
  return result.stdout.trim();
}
