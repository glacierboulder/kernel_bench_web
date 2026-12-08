const keys=['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'];

export function comparable(row) {
  const f=row.patched;
  return row.freeze_selected!==false&&row.input_status==='pass'&&f?.input_status==='pass'&&
    row.execution_status==='exited'&&f.execution_status==='exited'&&
    ['geometry_fail','geometry_pass'].includes(row.geometry_status)&&['geometry_fail','geometry_pass'].includes(f.geometry_status)&&
    row.assertions?.length>0&&f.assertions?.length>0&&
    f.assertions.every(a=>['pass','fail'].includes(a.status))&&row.assertions.length===f.assertions.length&&
    row.assertions.every(a=>['pass','fail'].includes(a.status))&&
    keys.every(k=>/^[a-f0-9]{64}$/.test(row[k]??'')&&row[k]===f[k]);
}

export function eligible(row) {
  return comparable(row)&&row.geometry_status==='geometry_fail'&&row.patched.geometry_status==='geometry_pass'&&
    row.assertions.some(a=>a.status==='fail')&&row.patched.assertions.every(a=>a.status==='pass');
}
