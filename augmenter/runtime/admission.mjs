const keys=['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'];

export function cpuRegression(row) {
  const p=row.performance_policy;
  return p?.kind==='cpu_limit_regression_v1'&&Number.isSafeInteger(p.wall_seconds)&&p.wall_seconds>=4&&
    p.cpu_seconds===p.wall_seconds-3&&row.execution_status==='resource_limit'&&row.reason==='cpu_limit'&&
    row.exit_code===-24&&row.input_status==='pass'&&row.limits?.cpu_seconds===p.cpu_seconds&&
    row.limits?.wall_seconds===p.wall_seconds;
}

export function comparable(row) {
  const f=row.patched, cpu=cpuRegression(row);
  const fixed=f?.input_status==='pass'&&f.execution_status==='exited'&&
    ['geometry_fail','geometry_pass'].includes(f.geometry_status)&&f.assertions?.length>0&&
    f.assertions.every(a=>['pass','fail'].includes(a.status));
  const baseline=cpu ? f?.performance_policy?.kind===row.performance_policy.kind&&
    f.performance_policy.wall_seconds===row.performance_policy.wall_seconds&&
    f.performance_policy.cpu_seconds===row.performance_policy.cpu_seconds :
    row.input_status==='pass'&&row.execution_status==='exited'&&
    ['geometry_fail','geometry_pass'].includes(row.geometry_status)&&row.assertions?.length===f?.assertions?.length&&
    row.assertions?.length>0&&row.assertions.every(a=>['pass','fail'].includes(a.status));
  return row.freeze_selected!==false&&fixed&&baseline&&
    keys.every(k=>/^[a-f0-9]{64}$/.test(row[k]??'')&&row[k]===f[k]);
}

export function eligible(row) {
  return comparable(row)&&row.patched.geometry_status==='geometry_pass'&&
    row.patched.assertions.every(a=>a.status==='pass')&&
    (cpuRegression(row)||(row.geometry_status==='geometry_fail'&&row.assertions.some(a=>a.status==='fail')));
}
