import test from 'node:test';
import assert from 'node:assert/strict';
import {qualificationPairHasFailure,qualificationPairMatches} from '../scripts/experiments/benchmark_augmenter/qualification.mjs';

test('completion-only DRAW qualifies only with its explicitly recorded B-side CPU signal',()=>{
  const contract={expected_baseline_signals:[24]};
  const baseline={checkpoint_id:'visible_issue_544',process_status:'exited',exit_code:2,status:'oracle_incomplete',
    execution:{return_code:-24}};
  const fixed={checkpoint_id:'visible_issue_544',process_status:'exited',exit_code:0,
    status:'execution_completed_unadjudicated',passed:true};
  assert.equal(qualificationPairMatches(baseline,fixed,contract),true);
  assert.equal(qualificationPairHasFailure(baseline,contract),true);
  assert.equal(qualificationPairMatches({...baseline,execution:{return_code:-11}},fixed,contract),false);
  assert.equal(qualificationPairMatches({...baseline,execution:{return_code:-24}},fixed,{expected_baseline_signals:[9]}),false);
});

test('geometry-oracle qualification retains the existing B fail and F pass contract',()=>{
  const baseline={checkpoint_id:'case',process_status:'exited',exit_code:1,status:'geometry_fail',
    verdict:{assertion_failure:true}};
  const fixed={checkpoint_id:'case',process_status:'exited',exit_code:0,status:'geometry_pass'};
  assert.equal(qualificationPairMatches(baseline,fixed,{}),true);
  assert.equal(qualificationPairHasFailure(baseline,{}),true);
});
