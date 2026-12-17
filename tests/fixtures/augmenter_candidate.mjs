// Exercise the same Test Augmenter with a deterministic local result in place of DSH.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { testResult, SCHEMA } from '../../augmenter/runtime/contracts.mjs';
import { digest } from '../../augmenter/runtime/evidence.mjs';
import { json, writeJson } from '../../augmenter/runtime/io.mjs';
import { openLedger } from '../../augmenter/runtime/model-ledger.mjs';
import { runTestAugmenter } from '../../augmenter/runtime/test-augmenter.mjs';
import { eligible } from '../../augmenter/runtime/admission.mjs';
import { replayCandidates } from '../../augmenter/runtime/replay.mjs';

const root = process.argv[2];
const row = (await json(path.join(root, 'preflight.json'))).selected[0];
const raw = await json(row.task_file);
const work = path.join(root, 'cases', row.issue);
const task = {id:row.issue, stratum:'development', source_commit:raw.source.commit, sha256:digest(raw)};
const builds = {};
for (const side of ['baseline', 'patched']) builds[side] = await json(path.join(work, 'build-' + side + '.json'));
const model = async ({layout}) => {
  await fs.writeFile(path.join(layout.tests, 'probe.cpp'), [
    '#include <cstdio>',
    'int edges();',
    'int main() {',
    '  std::puts("KF_CPP_INPUT_VALID true");',
    '  std::printf("KF_CPP_OBSERVATION edges %d\\n", edges());',
    '  std::puts("KF_CPP_COMPLETE");',
    '}',
  ].join('\n'));
  const result = testResult({
    schema_version:SCHEMA, role:'test_augmenter', status:'tests_proposed', summary:'Check the edge count.',
    tests:[{id:'edges', cpp:'/workspace/tests/probe.cpp', timeout_ms:20000,
      observations:[{name:'edges', expected:1}], expected_behavior:'One edge.',
      oracle_rationale:'The fixture specifies one edge.'}],
  }, {cardIds:[], caseIds:[]});
  assert.equal(result.tests.length, 1, JSON.stringify(result.invalid_tests));
  return {runtime:{status:'completed'}, result};
};
const ledger = await openLedger(path.join(work, 'fixture-ledger'), 1);
const result = await runTestAugmenter({
  config:{conda_prefix:process.env.CONDA_PREFIX, bwrap_binary:'/usr/bin/bwrap',
    state_dir:path.join(root,'fixture-state'), generated_test_timeout_ms:30000},
  spec:{public_exploration:true, compiler_jobs:1, budgets:{max_model_requests_per_test_augmentation_challenge:1}},
  task, patch:{path:row.reference, sha256:row.reference_sha256, empty:false},
  gate:{status:'public_exploration', improved_checkpoints:[], input_sha256:task.sha256,
    contract_sha256:digest(raw.commands.regression)},
  sourceJob:path.join(work,'source-job'), root:path.join(work,'fixture-augmentation'),
  context:{job_id:'offline-fixture', round:1, ledger, remainingWall:()=>120, publicDrawBuilds:builds,
    fixedV4:{config:{},toolchain:{profile:raw.source.source_id}},
    test_augmenter_bundle_dir:path.join(root,'augmenter-bundle'),
    test_augmenter_bundle_sha256:(await json(path.join(root,'bundle-sha256.json'))).sha256},
  services:{invoke:model},
});
assert.equal(result.model_requests,0);
assert.equal(result.batches[0].setup.compile_count,0);
assert.ok(eligible(result.batches[0].public_validation[0]), JSON.stringify(result.batches[0]));
const replay = await replayCandidates({result, caseDir:work, builds,
  manifest:await json(path.join(work,'source-job/manifest.json')),
  bundle:path.join(root,'augmenter-bundle'), stateDir:path.join(root,'fixture-state')});
assert.equal(replay.candidate_count, 1, JSON.stringify(replay.replay_differences));
assert.equal(replay.paired_replay_count, 1);
assert.equal(replay.replay_differences, undefined);
await writeJson(path.join(work,'summary.json'), {issue:row.issue, status:result.status,
  requests:result.model_requests, ...replay});
