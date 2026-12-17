import fs from 'node:fs/promises';
import { spawn } from 'node:child_process';
import { StringDecoder } from 'node:string_decoder';
import { fileURLToPath } from 'node:url';

const worker = fileURLToPath(new URL('./extension-worker.py', import.meta.url));

// Candidate code never runs in the credential-bearing model or host process.
export async function runExtension({ code, input, templates = {}, capabilities, allowedCapabilities, invoke, config }) {
  const limits = config.extension;
  for (const key of ['memory_bytes', 'cpu_seconds', 'wall_ms', 'input_bytes', 'output_bytes', 'max_actions']) {
    if (!Number.isSafeInteger(limits?.[key]) || limits[key] <= 0) throw new Error(`missing finite extension.${key}`);
  }
  const request = JSON.stringify({ code, input, templates, limits }) + '\n';
  if (Buffer.byteLength(request) > limits.input_bytes) throw new Error('extension input budget exhausted');
  const granted = new Set(capabilities.filter(name => allowedCapabilities.includes(name)));
  const args = ['--die-with-parent', '--unshare-all', '--new-session', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp'];
  for (const dir of ['/usr', '/bin', '/lib', '/lib64']) {
    try { await fs.access(dir); args.push('--ro-bind', dir, dir); } catch { /* platform optional */ }
  }
  args.push('--ro-bind', worker, '/worker.py', '--chdir', '/tmp', config.python_binary, '-I', '-B', '/worker.py');
  const child = spawn(config.bwrap_binary, args, { env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8' }, stdio: ['pipe', 'pipe', 'pipe'] });
  const decoder = new StringDecoder('utf8');
  let bytes = 0, actions = 0, buffer = '', errorText = '', result, failure, chain = Promise.resolve();
  const stop = error => { failure ??= error; child.kill('SIGKILL'); };
  const timer = setTimeout(() => stop(new Error('extension wall budget exhausted')), limits.wall_ms);
  child.stdin.on('error', error => stop(error));
  child.stdout.on('data', chunk => {
    bytes += chunk.length;
    if (bytes > limits.output_bytes) return stop(new Error('extension output budget exhausted'));
    buffer += decoder.write(chunk);
    let end;
    while ((end = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, end); buffer = buffer.slice(end + 1);
      chain = chain.then(async () => {
        if (failure) return;
        const message = JSON.parse(line);
        if (Object.hasOwn(message, 'result')) { result = message.result; return; }
        if (++actions > limits.max_actions) throw new Error('extension action budget exhausted');
        if (!granted.has(message.host)) throw new Error(`capability denied: ${message.host}`);
        let reply;
        try { reply = { result: await invoke(message.host, message.parameters) }; }
        catch (error) { reply = { error: error.message }; }
        const encoded = JSON.stringify(reply) + '\n';
        if (Buffer.byteLength(encoded) > limits.input_bytes) throw new Error('host reply budget exhausted');
        child.stdin.write(encoded);
      }).catch(stop);
    }
  });
  child.stderr.on('data', chunk => {
    bytes += chunk.length;
    if (bytes > limits.output_bytes) stop(new Error('extension output budget exhausted'));
    else errorText += chunk;
  });
  child.stdin.write(request);
  try {
    const exit = await new Promise((resolve, reject) => { child.once('error', reject); child.once('close', (code, signal) => resolve({ code, signal })); });
    await chain;
    if (failure) throw failure;
    if (exit.code !== 0) throw new Error(`extension failed (${exit.code ?? exit.signal}): ${errorText.trim()}`);
    if (result === undefined) throw new Error('extension returned no result');
    return result;
  } finally { clearTimeout(timer); child.stdin.destroy(); }
}
