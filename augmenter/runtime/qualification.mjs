import fs from 'node:fs/promises';
import {constants} from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';

function performanceCpuLimit(b,contract) {
  const e=b.execution;
  return contract.qualification_policy==='cpu_limit_regression_v1' &&
    Array.isArray(contract.expected_baseline_signals) && contract.expected_baseline_signals.includes(24) &&
    b.exit_code===2 && e?.return_code===-24 &&
    ((b.status==='oracle_incomplete' && e.timed_out===false && !e.reason) ||
     (b.status==='timeout' && e.timed_out===true && e.reason==='cpu_limit')) &&
    e.test_done_marker===false && e.tcl_error_detected===false &&
    e.infrastructure_tcl_error===false && e.occt_error_detected===false;
}

export function qualificationPairMatches(b,f,contract) {
  if(b.checkpoint_id!==f.checkpoint_id||b.process_status!=='exited'||f.process_status!=='exited'||f.exit_code!==0)
    return false;
  if(f.status==='geometry_pass') {
    const seen=b.verdict?.expected_failure_signatures_seen;
    const expected=contract.expected_failure_lines;
    const recordedFailure=Array.isArray(seen)&&Array.isArray(expected)&&
      seen.some(s=>typeof s==='string'&&s.length>0&&expected.includes(s))&&
      b.execution?.return_code===0&&b.execution?.timed_out===false;
    const fe=f.execution;
    const verifiedFixed=f.passed===true&&fe?.return_code===0&&fe.timed_out===false&&fe.test_done_marker===true&&
      fe.tcl_error_detected===false&&fe.infrastructure_tcl_error===false&&fe.occt_error_detected===false;
    return (b.exit_code===0&&b.status==='geometry_pass')||
      (b.exit_code===1&&b.status==='geometry_fail'&&
       (b.verdict?.assertion_failure===true||recordedFailure))||
      (verifiedFixed&&performanceCpuLimit(b,contract));
  }
  return f.status==='execution_completed_unadjudicated'&&f.passed===true&&
    b.exit_code===2&&b.status==='oracle_incomplete'&&b.execution?.return_code<0&&
    contract.expected_baseline_signals?.includes(-b.execution.return_code)===true;
}

export function qualificationPairHasFailure(b,contract) {
  return b.status==='geometry_fail'||performanceCpuLimit(b,contract)||
    (b.status==='oracle_incomplete'&&b.execution?.return_code<0&&
     contract.expected_baseline_signals?.includes(-b.execution.return_code)===true);
}

// Keep prior qualification evidence when a frozen case is retried.
export async function qualificationAttemptLogs(logRoot) {
  await fs.mkdir(logRoot,{recursive:true});
  return fs.mkdtemp(path.join(logRoot,'qualification-attempt-'));
}
export async function archiveQualificationResult(file) {
  try { await fs.copyFile(file,`${file}.attempt-${randomUUID()}`,constants.COPYFILE_EXCL); }
  catch(error) { if(error.code!=='ENOENT')throw error; }
}
