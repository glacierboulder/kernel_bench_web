import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';

// This module classifies externally executed Test Augmenter replays. It never runs a model
// or geometry tool. Status values and evidence provenance are supplied by the
// trusted runner; file hashes and protocol bindings are checked here.
const REPLAY_STATUSES = new Set(['geometry_pass', 'geometry_fail', 'invalid_test', 'runtime_error', 'unknown']);
const SHA256 = /^[a-f0-9]{64}$/i;
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const canonical = value => {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`;
  if (isObject(value)) return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${canonical(value[key])}`).join(',')}}`;
  const result = JSON.stringify(value);
  if (result === undefined) throw new TypeError('value is not JSON serializable');
  return result;
};
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const digest = value => sha256(JSON.stringify(value));
const isHash = value => typeof value === 'string' && SHA256.test(value);
const text = (value, field, max = 4096) => {
  if (typeof value !== 'string' || !value.trim() || value.length > max || value.includes('\0')) throw new TypeError(`${field} is invalid`);
  return value;
};
const same = (a, b) => canonical(a) === canonical(b);

function validateTolerance(value, label) {
  if (typeof value === 'number') {
    if (!Number.isFinite(value) || value <= 0) throw new Error(`${label} must be finite and positive`);
  } else if (typeof value === 'string') {
    text(value, label, 512);
  } else if (isObject(value)) {
    if (Object.keys(value).length === 0) throw new Error(`${label} object must not be empty`);
    canonical(value);
  } else {
    throw new Error(`${label} is invalid`);
  }
}

function safeFingerprint(input) {
  try {
    const replayIdentity = {};
    for (const side of ['baseline', 'patched', 'reference']) {
      const replay = input?.replays?.[side];
      if (!replay) continue;
      replayIdentity[side] = {
        executed: replay.executed,
        status: replay.status,
        source_commit: replay.source_commit,
        patch_sha256: replay.patch_sha256 ?? null,
        input_sha256: replay.input_sha256,
        script_sha256: replay.script_sha256,
        oracle_id: replay.oracle_id,
        tolerance: replay.tolerance,
        evidence_sha256: Array.isArray(replay.evidence) ? replay.evidence.map(item => item?.sha256).sort() : [],
      };
    }
    const identity = {
      finding: input?.finding ?? null,
      context: input?.context ?? null,
      replays: replayIdentity,
    };
    return sha256(canonical(identity));
  } catch {
    return sha256(String(input));
  }
}

async function verifyEvidence(rows, role, resultEvidence) {
  if (!Array.isArray(rows) || rows.length === 0) throw new Error(`${role} evidence is required`);
  const seen = new Set();
  for (const [index, row] of rows.entries()) {
    if (!isObject(row)) throw new TypeError(`${role} evidence[${index}] must be an object`);
    for (const key of Object.keys(row)) if (!['path', 'sha256'].includes(key)) throw new Error(`${role} evidence[${index}] has unsupported field ${key}`);
    const suppliedPath = text(row.path, `${role} evidence path`);
    if (!isHash(row.sha256)) throw new Error(`${role} evidence[${index}] sha256 is invalid`);
    const file = path.resolve(suppliedPath);
    const stat = await fs.lstat(file);
    if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 64 * 1024 * 1024) throw new Error(`${role} evidence[${index}] is not a valid regular file`);
    if (await fs.realpath(file) !== file) throw new Error(`${role} evidence[${index}] traverses a symlink`);
    const actual = sha256(await fs.readFile(file));
    if (actual !== row.sha256.toLowerCase()) throw new Error(`${role} evidence[${index}] hash mismatch`);
    const identity = `${file}:${actual}`;
    if (seen.has(identity)) throw new Error(`${role} evidence contains a duplicate file`);
    seen.add(identity);
    resultEvidence.push({ role, path: suppliedPath, sha256: actual });
  }
}

function validateReplayShape(replay, role) {
  if (!isObject(replay)) throw new TypeError(`${role} replay is required`);
  const allowed = new Set([
    'executed', 'status', 'source_commit', 'input_sha256', 'script_sha256',
    'oracle_id', 'tolerance', 'evidence', 'patch_sha256', 'exit_code', 'signal',
  ]);
  for (const key of Object.keys(replay)) if (!allowed.has(key)) throw new Error(`${role} replay has unsupported field ${key}`);
  if (replay.executed !== true) throw new Error(`${role} replay was not independently executed`);
  if (!REPLAY_STATUSES.has(replay.status)) throw new Error(`${role} replay status is unknown`);
  text(replay.source_commit, `${role}.source_commit`, 256);
  if (!isHash(replay.input_sha256) || !isHash(replay.script_sha256)) throw new Error(`${role} replay input/script hash is invalid`);
  text(replay.oracle_id, `${role}.oracle_id`, 256);
  // Validate tolerance as JSON data. Its meaning is defined by the oracle
  // contract, never inferred or widened by this classifier.
  validateTolerance(replay.tolerance, `${role}.tolerance`);
}

async function approvedOracleFor(approvedOracles, finding, context, evidence) {
  if (!Array.isArray(approvedOracles)) throw new TypeError('approved_oracles must be an array');
  for (const oracle of approvedOracles) {
    if (!isObject(oracle)) continue;
    const allowed = new Set(['oracle_id', 'contract_sha256', 'preconditions_verified', 'tolerance', 'evidence', 'original_issue_ids']);
    if (Object.keys(oracle).some(key => !allowed.has(key))) continue;
    if (oracle.oracle_id !== finding.oracle_id || typeof oracle.contract_sha256 !== 'string' ||
        oracle.contract_sha256.toLowerCase() !== context.contract_sha256.toLowerCase() || oracle.preconditions_verified !== true) continue;
    const candidateEvidence = [];
    try {
      if (!same(oracle.tolerance, finding.tolerance)) continue;
      if (oracle.original_issue_ids !== undefined && (!Array.isArray(oracle.original_issue_ids) || !oracle.original_issue_ids.every(item => typeof item === 'string'))) continue;
      await verifyEvidence(oracle.evidence, 'approved_oracle', candidateEvidence);
    }
    catch { continue; }
    evidence.push(...candidateEvidence);
    return oracle;
  }
  return null;
}

async function validHumanApproval(approval, finding, evidence) {
  if (!isObject(approval)) return false;
  const allowed = new Set(['operator', 'decision', 'finding_sha256', 'preconditions_verified', 'evidence', 'original_issue_attribution']);
  if (Object.keys(approval).some(key => !allowed.has(key))) return false;
  if (typeof approval.operator !== 'string' || !approval.operator.trim() || approval.decision !== 'approve' ||
      approval.finding_sha256 !== digest(finding) || approval.preconditions_verified !== true) return false;
  const candidateEvidence = [];
  try { await verifyEvidence(approval.evidence, 'human_approval', candidateEvidence); }
  catch { return false; }
  evidence.push(...candidateEvidence);
  return true;
}

/**
 * Verify one Test Augmenter finding against independent baseline/patched/reference replays.
 * Returns validated only for an approved-oracle/human-reviewed geometry result.
 * `replays.patched.patch_sha256` is checked when supplied; older replay records
 * without that extra binding remain attributable to the caller's execution
 * provenance, represented by context.patch_sha256.
 */
export async function verifyFinding({ finding, replays, context, approval = null, approved_oracles = [], allowReference = true } = {}) {
  const fingerprint = safeFingerprint({ finding, replays, context });
  const evidence = [];
  const bindings = {
    issue_id: context?.issue_id ?? null,
    source_commit: context?.source_commit ?? null,
    patch_sha256: context?.patch_sha256 ?? null,
    contract_sha256: context?.contract_sha256 ?? null,
    scope: context?.scope ?? null,
  };
  const result = (validation_status, finding_type, reason, valid_counterexample = false, requires_external_review = validation_status === 'unknown') => ({
    validation_status, finding_type, valid_counterexample, reason, fingerprint, bindings, evidence,
    requires_external_review,
  });
  const unknown = (reason, finding_type = 'unknown') => result('unknown', finding_type, reason, false, true);

  try {
    if (!isObject(finding) || !isObject(replays) || !isObject(context)) throw new TypeError('finding, replays, and context must be objects');
    const findingKeys = new Set(['test_id', 'script_sha256', 'input_sha256', 'oracle_id', 'tolerance', 'expected_property', 'finding_type', 'reason']);
    for (const key of Object.keys(finding)) if (!findingKeys.has(key)) throw new Error(`finding has unsupported field ${key}`);
    for (const key of ['test_id', 'oracle_id', 'expected_property', 'finding_type']) text(finding[key], `finding.${key}`, key === 'expected_property' ? 4000 : 256);
    if (finding.reason !== undefined) text(finding.reason, 'finding.reason', 2000);
    if (!isHash(finding.script_sha256) || !isHash(finding.input_sha256)) throw new Error('finding input/script hash is invalid');
    validateTolerance(finding.tolerance, 'finding.tolerance');

    const contextKeys = new Set(['issue_id', 'source_commit', 'patch_sha256', 'contract_sha256', 'scope']);
    for (const key of Object.keys(context)) if (!contextKeys.has(key)) throw new Error(`context has unsupported field ${key}`);
    text(context.issue_id, 'context.issue_id', 256);
    text(context.source_commit, 'context.source_commit', 256);
    if (!isHash(context.patch_sha256) || !isHash(context.contract_sha256)) throw new Error('context patch/contract hash is invalid');
    if (context.scope !== 'development') throw new Error('only development findings can be verified');
    Object.assign(bindings, {
      issue_id: context.issue_id,
      source_commit: context.source_commit,
      patch_sha256: context.patch_sha256.toLowerCase(),
      contract_sha256: context.contract_sha256.toLowerCase(),
      scope: context.scope,
      test_id: finding.test_id,
      input_sha256: finding.input_sha256.toLowerCase(),
      script_sha256: finding.script_sha256.toLowerCase(),
      oracle_id: finding.oracle_id,
      tolerance: finding.tolerance,
    });
    if (Object.keys(replays).some(key => !['baseline', 'patched', 'reference'].includes(key))) throw new Error('replays contains an unsupported side');
    validateReplayShape(replays.baseline, 'baseline');
    validateReplayShape(replays.patched, 'patched');
    if (replays.reference !== undefined && !allowReference) throw new Error('reference replay is offline only');
    if (replays.reference !== undefined) validateReplayShape(replays.reference, 'reference');

    const sides = [['baseline', replays.baseline], ['patched', replays.patched]];
    if (replays.reference !== undefined) sides.push(['reference', replays.reference]);
    for (const [role, replay] of sides) {
      if (replay.input_sha256.toLowerCase() !== finding.input_sha256.toLowerCase() ||
          replay.script_sha256.toLowerCase() !== finding.script_sha256.toLowerCase() ||
          replay.oracle_id !== finding.oracle_id || !same(replay.tolerance, finding.tolerance)) {
        throw new Error(`${role} replay does not match the finding input/script/oracle/tolerance`);
      }
      if (role === 'baseline' && replay.source_commit !== context.source_commit) throw new Error('baseline replay source_commit does not match context');
      if (role === 'baseline' && replay.patch_sha256 != null) throw new Error('baseline replay must not carry a candidate patch binding');
      if (role === 'patched' && replay.patch_sha256 != null && replay.patch_sha256.toLowerCase() !== context.patch_sha256.toLowerCase()) {
        throw new Error('patched replay patch_sha256 does not match context');
      }
      await verifyEvidence(replay.evidence, role, evidence);
    }
  } catch (error) {
    return unknown(error.message);
  }

  const { baseline, patched, reference } = replays;
  if ([baseline, patched].some(replay => replay.status === 'runtime_error' || replay.status === 'unknown')) {
    return unknown('replay did not produce a geometry verdict; external execution review is required', 'execution_exception');
  }
  if (baseline.status === 'invalid_test' || patched.status === 'invalid_test') {
    if (!finding.reason) return unknown('independent invalid-test status lacks a grounded reason', 'invalid_test');
    return result('invalid', 'invalid_test', `independent verifier marked the test invalid: ${finding.reason}`, false, false);
  }

  const approvedEvidence = [];
  const humanEvidence = [];
  let oracle = null, humanApproved = false;
  try { oracle = await approvedOracleFor(approved_oracles, finding, context, approvedEvidence); }
  catch { oracle = null; }
  try { humanApproved = await validHumanApproval(approval, finding, humanEvidence); }
  catch { humanApproved = false; }
  const approved = Boolean(oracle || humanApproved);
  if (approved) evidence.push(...approvedEvidence, ...humanEvidence);

  if (baseline.status === 'geometry_pass' && patched.status === 'geometry_fail') {
    if (!approved) return unknown('geometry regression is observed but its oracle contract is not approved', 'regression');
    return result('validated', 'regression', 'independent replay passed on baseline and failed on the patched source', true, false);
  }
  if (baseline.status === 'geometry_fail' && patched.status === 'geometry_fail') {
    if (allowReference && (!reference || reference.status !== 'geometry_pass')) return unknown('baseline and patched source fail; a passing reference replay is required for attribution', 'residual_issue');
    const attributed = (humanApproved && approval.original_issue_attribution === context.issue_id) ||
      Boolean(oracle?.original_issue_ids?.includes(context.issue_id));
    if (!attributed) return unknown('the oracle lacks explicit attribution to the original issue', 'residual_issue');
    if (!approved) return unknown('residual issue has no approved oracle contract or bound human approval', 'residual_issue');
    return result('validated', 'residual_issue', allowReference ? 'independent baseline and patched failures were attributed to the original issue with a passing reference' : 'an approved public oracle attributed both failures to the original issue', true, false);
  }
  if (patched.status === 'geometry_pass') {
    if (!approved) return unknown('patched replay passed, but the oracle contract is not approved for a no-counterexample conclusion', 'no_counterexample');
    return result('validated', 'no_counterexample', 'patched replay passed; no counterexample was observed within this challenge', false, false);
  }
  return unknown('replay status combination does not establish a supported Test Augmenter outcome');
}
