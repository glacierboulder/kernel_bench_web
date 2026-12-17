import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {eligible} from '../augmenter/runtime/admission.mjs';
import {inventory} from '../augmenter/runtime/io.mjs';
import {checkPublicInput,openBuildLayout} from '../augmenter/runtime/readiness.mjs';

test('resume reuses only complete build inputs and preserves previous attempts', async t => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'augmenter-resume-'));
  t.after(() => fs.rm(root, {recursive:true, force:true}));
  const dir = path.join(root, 'build-baseline');
  const publicDir = path.join(root, 'public');
  await fs.mkdir(publicDir);
  await fs.writeFile(path.join(publicDir, 'input'), 'original');
  await fs.mkdir(path.join(dir, 'input'), {recursive:true});
  const layout = await openBuildLayout(dir, 'source', publicDir);
  await fs.writeFile(path.join(layout.logs, 'build-build.json'), 'timeout');
  await fs.writeFile(path.join(layout.build, 'work.o'), 'built');
  await openBuildLayout(dir, 'source', publicDir);
  assert.equal(await fs.readFile(path.join(layout.build, 'work.o'), 'utf8'), 'built');
  assert.match((await fs.readdir(layout.logs))[0], /^build-build\.json\.attempt-/);
  await fs.writeFile(path.join(layout.input, 'input'), 'partial');
  await openBuildLayout(dir, 'source', publicDir);
  assert.equal(await fs.readFile(path.join(layout.input, 'input'), 'utf8'), 'original');
  assert.deepEqual(await fs.readdir(layout.build), []);
  assert.equal((await fs.readdir(root)).filter(x => x.startsWith('build-baseline.incomplete-')).length, 2);
});

test('public files must match the preflight even if the prepared receipt was refreshed', async t => {
  const publicDir = await fs.mkdtemp(path.join(os.tmpdir(), 'augmenter-public-'));
  t.after(() => fs.rm(publicDir, {recursive:true, force:true}));
  const root = path.join(publicDir, 'assets');
  const name = 'public-original/cases/start.tcl';
  await fs.mkdir(path.dirname(path.join(root, name)), {recursive:true});
  await fs.writeFile(path.join(root, name), 'puts OK');
  const prepared = {publicDir, public_assets:await inventory(root)};
  const expected = {[name]:prepared.public_assets[0].sha256};
  const original = {checkpoints:[{script:'start.tcl'}], case_files:{'cases/start.tcl':expected[name]}};
  await checkPublicInput(prepared, original, expected);
  await assert.rejects(checkPublicInput(prepared, {...original, checkpoints:[{script:'../other'}]}, expected),
    /unsafe relative path/);
  await fs.writeFile(path.join(root, name), 'changed');
  prepared.public_assets = await inventory(root);
  await assert.rejects(checkPublicInput(prepared, original, expected), /differ from preflight/);
});

test('admission needs identical executed assertions and the B-fail/F-pass direction',()=>{
  const identity=Object.fromEntries(['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'].map(k=>[k,'a'.repeat(64)]));
  const base={...identity,input_status:'pass',execution_status:'exited',geometry_status:'geometry_fail',assertions:[{status:'fail'}]};
  const fixed={...identity,input_status:'pass',execution_status:'exited',geometry_status:'geometry_pass',assertions:[{status:'pass'}]};
  assert.ok(eligible({...base,patched:fixed}));
  assert.ok(!eligible({...base,patched:{...fixed,assertions:[]}}));
  assert.ok(!eligible({...base,patched:{...fixed,oracle_sha256:'b'.repeat(64)}}));
  assert.ok(!eligible({...base,execution_status:'runtime_error',patched:fixed}));
  assert.ok(!eligible({...base,assertions:[{status:'unknown'}],patched:fixed}));
  assert.ok(!eligible({...base,patched:{...fixed,geometry_status:'geometry_fail'}}));
});


test('CPU regression needs the exact declared budget, clean input and matching fixed geometry',()=>{
  const identity=Object.fromEntries(['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'].map(k=>[k,'a'.repeat(64)]));
  const policy={kind:'cpu_limit_regression_v1',wall_seconds:55,cpu_seconds:52};
  const f={...identity,input_status:'pass',execution_status:'exited',geometry_status:'geometry_pass',assertions:[{status:'pass'}],performance_policy:policy};
  const b={...identity,input_status:'pass',execution_status:'resource_limit',reason:'cpu_limit',exit_code:-24,limits:{wall_seconds:55,cpu_seconds:52},performance_policy:policy,patched:f};
  assert.ok(eligible(b));
  for(const change of [{reason:'wall_timeout'},{exit_code:-9},{input_status:'unknown'}, {performance_policy:null}, {limits:{wall_seconds:55,cpu_seconds:51}}, {execution_status:'runner_error'}])assert.ok(!eligible({...b,...change}));
  assert.ok(!eligible({...b,patched:{...f,geometry_status:'unknown'}}));
  assert.ok(!eligible({...b,patched:{...f,oracle_sha256:'b'.repeat(64)}}));
});
