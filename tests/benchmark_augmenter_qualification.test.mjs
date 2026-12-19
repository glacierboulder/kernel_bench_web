import test from 'node:test';
import assert from 'node:assert/strict';
import {qualificationPairHasFailure,qualificationPairMatches,qualificationAttemptLogs,archiveQualificationResult} from '../augmenter/runtime/qualification.mjs';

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

test('recorded failure signature qualifies only when declared and execution completed',()=>{
  const b={checkpoint_id:'case',process_status:'exited',exit_code:1,status:'geometry_fail',
    verdict:{assertion_failure:false,expected_failure_signatures_seen:['expected']},execution:{return_code:0,timed_out:false}};
  const f={checkpoint_id:'case',process_status:'exited',exit_code:0,status:'geometry_pass'};
  assert.equal(qualificationPairMatches(b,f,{expected_failure_lines:['expected']}),true);
  assert.equal(qualificationPairMatches(b,f,{expected_failure_lines:['other']}),false);
  assert.equal(qualificationPairMatches(b,f,{}),false);
  assert.equal(qualificationPairMatches({...b,execution:{return_code:-24,timed_out:false}},f,{expected_failure_lines:['expected']}),false);
  assert.equal(qualificationPairMatches({...b,execution:{return_code:0,timed_out:true}},f,{expected_failure_lines:['expected']}),false);
  assert.equal(qualificationPairMatches(b,{...f,exit_code:1},{expected_failure_lines:['expected']}),false);
});

import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

test('qualification attempts preserve old logs and results',async t=>{
  const root=await fs.mkdtemp(path.join(os.tmpdir(),'qual-retry-'));
  t.after(()=>fs.rm(root,{recursive:true,force:true}));
  const logs=path.join(root,'logs');await fs.mkdir(logs);await fs.writeFile(path.join(logs,'qualification-check.json'),'old log');
  const a=await qualificationAttemptLogs(logs),b=await qualificationAttemptLogs(logs);assert.notEqual(a,b);
  await fs.writeFile(path.join(a,'qualification-check.json'),'new log');
  assert.equal(await fs.readFile(path.join(logs,'qualification-check.json'),'utf8'),'old log');
  const result=path.join(root,'qualification.json');await archiveQualificationResult(result);
  await fs.writeFile(result,'old result');await archiveQualificationResult(result);
  const prev=(await fs.readdir(root)).filter(x=>x.startsWith('qualification.json.attempt-'));
  assert.equal(prev.length,1);assert.equal(await fs.readFile(path.join(root,prev[0]),'utf8'),'old result');
});

const b={checkpoint_id:'c',process_status:'exited',exit_code:2,status:'oracle_incomplete',execution:{return_code:-24,timed_out:false,test_done_marker:false,tcl_error_detected:false,infrastructure_tcl_error:false,occt_error_detected:false}};
const f={checkpoint_id:'c',process_status:'exited',exit_code:0,status:'geometry_pass',passed:true,execution:{return_code:0,timed_out:false,test_done_marker:true,tcl_error_detected:false,infrastructure_tcl_error:false,occt_error_detected:false}};
const c={qualification_policy:'cpu_limit_regression_v1',expected_baseline_signals:[24]};
test('explicit performance case with clean CPU limit and passing F',()=>{assert.equal(qualificationPairMatches(b,f,c),true);assert.equal(qualificationPairHasFailure(b,c),true)});
test('never accept undeclared performance cases or other signals',()=>{assert.equal(qualificationPairMatches(b,f,{}),false);assert.equal(qualificationPairMatches(b,f,{expected_baseline_signals:[24]}),false);assert.equal(qualificationPairMatches(b,f,{...c,expected_baseline_signals:[]}),false);assert.equal(qualificationPairMatches({...b,execution:{...b.execution,return_code:-9}},f,c),false)});
test('reject timeout misclassification and infrastructure errors',()=>{for(const [k,v] of Object.entries({timed_out:true,test_done_marker:true,tcl_error_detected:true,infrastructure_tcl_error:true,occt_error_detected:true}))assert.equal(qualificationPairMatches({...b,execution:{...b.execution,[k]:v}},f,c),false)});
test('reject F incomplete, failing, or unclean',()=>{assert.equal(qualificationPairMatches(b,{...f,status:'oracle_incomplete'},c),false);assert.equal(qualificationPairMatches(b,{...f,passed:false},c),false);assert.equal(qualificationPairMatches(b,{...f,exit_code:1},c),false);for(const [k,v] of Object.entries({return_code:1,timed_out:true,test_done_marker:false,tcl_error_detected:true,infrastructure_tcl_error:true,occt_error_detected:true}))assert.equal(qualificationPairMatches(b,{...f,execution:{...f.execution,[k]:v}},c),false)});

test('only a declared inner SIGXCPU qualifies a public timeout',()=>{
  const timeout={...b,status:'timeout',execution:{...b.execution,timed_out:true,reason:'cpu_limit'}};
  assert.equal(qualificationPairMatches(timeout,f,c),true);
  assert.equal(qualificationPairHasFailure(timeout,c),true);
  assert.equal(qualificationPairMatches(timeout,f,{}),false);
  assert.equal(qualificationPairMatches(timeout,{...f,passed:false},c),false);
  for(const patch of [{reason:'wall_timeout'},{return_code:-9},{reason:null},{infrastructure_tcl_error:true}]){
    const bad={...timeout,execution:{...timeout.execution,...patch}};
    assert.equal(qualificationPairMatches(bad,f,c),false);
    assert.equal(qualificationPairHasFailure(bad,c),false);
  }
});
