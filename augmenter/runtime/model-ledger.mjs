import fs from 'node:fs/promises';
import path from 'node:path';
import { assert, id, integer, json, writeJson, sha256 } from './io.mjs';

const persist = (file, value, exclusive = false) => writeJson(file, value, exclusive, { durable: true });

// A single controller owns this append-only journal. Admission records are
// committed BEFORE a request leaves the host; restart replays them, never resets.
export async function openLedger(root, totalLimit) {
  if (totalLimit !== null) integer(totalLimit, 'experiment_total_model_requests', 1, 10000000);
  const ceiling = totalLimit ?? Infinity;
  await fs.mkdir(path.join(root, 'requests'), { recursive: true });
  await fs.mkdir(path.join(root, 'accounts'), { recursive: true });
  await fs.mkdir(path.join(root, 'usage'), { recursive: true });
  const identity = path.join(root, 'identity.json');
  let highWater = 0;
  if (await fs.access(identity).then(() => true, () => false)) { const prior = await json(identity); assert(prior.limit === totalLimit, 'ledger total limit changed'); highWater = prior.high_water_mark ?? 0; }
  else await persist(identity, { schema_version: 'kernforge.model-ledger.v2', limit: totalLimit, high_water_mark: 0 }, true);
  const requests = [];
  for (const file of (await fs.readdir(path.join(root, 'requests'))).sort()) {
    // An interrupted atomic create may leave an unpublished temporary file.
    if (/^\d{9}\.json\.[0-9a-f-]{36}\.tmp$/.test(file)) continue;
    requests.push(await json(path.join(root, 'requests', file)));
  }
  for (let i = 0; i < requests.length; i++) assert(requests[i].ordinal === i + 1, 'request ledger sequence is corrupt');
  assert(requests.length >= highWater, 'request ledger suffix loss detected; external inspection required');
  if (requests.length > highWater) await persist(identity, { schema_version: 'kernforge.model-ledger.v2', limit: totalLimit, high_water_mark: requests.length });
  let chain = Promise.resolve();
  const serial = fn => { const next = chain.then(fn); chain = next.catch(() => {}); return next; };
  for (const r of requests) if (r.recovery?.account_candidates) {
    const c = r.recovery.account_candidates;
    assert(r.account === 'recovery-unattributed' && r.request_sha256 === null && Array.isArray(c) && c.length > 0 && new Set(c).size === c.length && r.recovery.review_file, 'invalid recovery reservation');
    c.forEach(id);
  }
  const bounds = account => {
    const confirmed = requests.filter(r => r.account === account).length;
    const uncertain = requests.filter(r => r.recovery?.account_candidates?.includes(account)).length;
    return { confirmed, uncertain, charged: confirmed + uncertain };
  };
  const used = account => bounds(account).charged;
  return {
    bounds,
    async account(account, limit, metadata = {}) {
      id(account); integer(limit, 'account request limit', 1, 1000000);
      const file = path.join(root, 'accounts', account + '.json');
      const record = { account, limit, metadata };
      return serial(async () => {
        if (await fs.access(file).then(() => true, () => false)) assert(JSON.stringify(await json(file)) === JSON.stringify(record), 'account identity or quota changed');
        else await persist(file, record, true);
        return record;
      });
    },
    async remaining(account) {
      const record = await json(path.join(root, 'accounts', id(account) + '.json'));
      return Math.max(0, Math.min(ceiling - requests.length, record.limit - used(account)));
    },
    async admit(account, requestHash) {
      return serial(async () => {
        const record = await json(path.join(root, 'accounts', id(account) + '.json'));
        assert(requests.length < ceiling && used(account) < record.limit, 'model_request_budget_exhausted');
        const entry = { ordinal: requests.length + 1, account, request_sha256: requestHash,
          timestamp: new Date().toISOString(), metadata: record.metadata };
        await persist(path.join(root, 'requests', String(entry.ordinal).padStart(9, '0') + '.json'), entry, true);
        await persist(identity, { schema_version: 'kernforge.model-ledger.v2', limit: totalLimit, high_water_mark: entry.ordinal });
        requests.push(entry); return entry;
      });
    },
    async usage(ordinal, value) {
      assert(requests[ordinal - 1]?.ordinal === ordinal, 'unknown request ordinal');
      await persist(path.join(root, 'usage', String(ordinal).padStart(9, '0') + '.json'), value, true);
    },
    async summary() {
      const accounts = {};
      for (const r of requests) accounts[r.account] = (accounts[r.account] ?? 0) + 1;
      let input = 0, output = 0, unmeasured = 0;
      for (const r of requests) {
        const file = path.join(root, 'usage', String(r.ordinal).padStart(9, '0') + '.json');
        const usage = await json(file).catch(() => null);
        if (!Number.isSafeInteger(usage?.input_tokens) || !Number.isSafeInteger(usage?.output_tokens)) unmeasured++;
        else { input += usage.input_tokens; output += usage.output_tokens; }
      }
      return { recovery_unattributed_requests: requests.filter(r => r.recovery?.account_candidates).length, account_bounds: Object.fromEntries((await fs.readdir(path.join(root, 'accounts'))).filter(f=>f.endsWith('.json')).map(f=>{const a=f.slice(0,-5);return [a,bounds(a)];})), limit: totalLimit, unlimited: totalLimit === null, used: requests.length, remaining: ceiling - requests.length, accounts,
        measured_input_tokens: input, measured_output_tokens: output, requests_with_unmeasured_tokens: unmeasured,
        journal_sha256: sha256(JSON.stringify(requests)) };
    },
    used: account => used(account),
  };
}
