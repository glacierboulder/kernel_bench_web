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
