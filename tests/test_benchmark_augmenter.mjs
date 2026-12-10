import test from 'node:test';
import assert from 'node:assert/strict';
import {eligible} from '../scripts/experiments/benchmark_augmenter/admission.mjs';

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
