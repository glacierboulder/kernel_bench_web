export function qualificationPairMatches(b,f,contract) {
  if(b.checkpoint_id!==f.checkpoint_id||b.process_status!=='exited'||f.process_status!=='exited'||f.exit_code!==0)
    return false;
  if(f.status==='geometry_pass')
    return (b.exit_code===0&&b.status==='geometry_pass')||
      (b.exit_code===1&&b.status==='geometry_fail'&&b.verdict?.assertion_failure===true);
  return f.status==='execution_completed_unadjudicated'&&f.passed===true&&
    b.exit_code===2&&b.status==='oracle_incomplete'&&b.execution?.return_code<0&&
    contract.expected_baseline_signals?.includes(-b.execution.return_code)===true;
}

export function qualificationPairHasFailure(b,contract) {
  return b.status==='geometry_fail'||
    (b.status==='oracle_incomplete'&&b.execution?.return_code<0&&
     contract.expected_baseline_signals?.includes(-b.execution.return_code)===true);
}
