import fs from 'node:fs/promises';
import path from 'node:path';
import {assert, inventory, writeJson, sha256} from './io.mjs';
import {digest} from './evidence.mjs';
import {verifyFinding} from './test-augmentation-verification.mjs';

export async function stageDrawValidator(input, bundle) {
  const tools = path.join(bundle, 'tools');
  for (const name of ['validate-draw.py', 'draw-probe.py', 'draw-checks.tcl']) {
    await fs.copyFile(path.join(tools,name),path.join(input,name));
  }
  const cpp = path.join(tools, 'cpp-probe.py');
  try { await fs.copyFile(cpp, path.join(input, 'cpp-probe.py')); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
}

export function originalResultLevel(record) {
  return record.result_level??(record.native_kind?'native_original':record.runner==='cpp_case_v1'||record.expected_assertion_ids?.length?
    'assertions':record.expected_failure_lines?.length?'expected_failure_only':'completion_only');
}

export function publicOriginalStatus(execution, raw, record, side) {
  const detail=raw?.execution??raw?.verdict??{};
  const cpu=detail.return_code===-24&&(!detail.timed_out||
    (raw?.status==='timeout'&&detail.reason==='cpu_limit'&&detail.timed_out===true));
  const known=['geometry_pass','geometry_fail','execution_completed_unadjudicated','runner_error','oracle_incomplete','not_run','timeout','resource_limit'];
  const wall=execution.status==='timeout'||raw?.status==='timeout'||detail.timed_out===true;
  const limited=cpu||wall||raw?.status==='resource_limit';
  const status=limited?'timeout':execution.status!=='exited'||!raw?'runner_error':
    raw.status==='execution_completed_unadjudicated'||!known.includes(raw.status)?'inconclusive':raw.status;
  const reason=cpu?'cpu_limit':wall?(raw?.reason??raw?.verdict?.reason??'wall_timeout'):raw?.reason??raw?.verdict?.reason??
    (raw?.status==='resource_limit'?'resource_limit':!raw?'invalid_result_identity':null);
  const level=originalResultLevel(record);
  const expected=side==='baseline'?(record.expected_baseline_signals?.includes(24)?'cpu_limit':
    record.expected_failure_lines?.length?'geometry_fail':null):
    ['completion_only','expected_failure_only'].includes(level)?'execution_completed_unadjudicated':
    ['assertions','native_original'].includes(level)?'geometry_pass':null;
  const actual=cpu?'cpu_limit':wall?'wall_timeout':raw?.status;
  const invalidCpu=cpu&&(!['oracle_incomplete','resource_limit','timeout'].includes(raw?.status)||detail.tcl_error_detected!==false||detail.infrastructure_tcl_error!==false||detail.occt_error_detected!==false);
  const comparable=limited?(cpu||wall&&detail.phase!=='compile'&&(record.runner!=='cpp_case_v1'||!!raw)):raw&&known.includes(raw.status)&&
    ['geometry_pass','geometry_fail','execution_completed_unadjudicated'].includes(raw.status);
  const signatureMatches=side!=='baseline'||expected!=='geometry_fail'||
    raw?.verdict?.expected_failure_signatures_seen?.some(line=>record.expected_failure_lines.includes(line));
  const comparison=!expected||invalidCpu||!comparable?'无法核对':actual===expected&&signatureMatches?'一致':'不一致';
  const execution_status=limited?'resource_limit':status==='runner_error'?'runner_error':
    status==='oracle_incomplete'||!raw||!known.includes(raw.status)?'incomplete':status==='not_run'?'not_run':'exited';
  return {status,execution_status,reason,raw_status:raw?.status??null,expected,comparison};
}

// The public contract, not the submitted script, selects the performance budget.
export function performanceDrawTest(test, manifest) {
  if(!test.script||!test.performance_checkpoint_id)return test;
  const records=manifest?.checkpoints?.filter(row=>row.checkpoint_id===test.performance_checkpoint_id &&
    row.qualification_policy==='cpu_limit_regression_v1' &&
    row.expected_baseline_signals?.includes(24) && Number.isSafeInteger(row.timeout_seconds) &&
    row.timeout_seconds>=4 && row.timeout_seconds<=3600)??[];
  if(records.length!==1)throw new Error('unknown public performance checkpoint: '+test.performance_checkpoint_id);
  const wall=records[0].timeout_seconds, cpu=wall-3;
  return {...test,argv:[...test.argv,'--timeout',String(wall),'--cpu-limit',String(cpu)],
    timeout_ms:(wall+15)*1000,performance_policy:{kind:'cpu_limit_regression_v1',wall_seconds:wall,cpu_seconds:cpu}};
}

export function drawValidation(execution) {
  if (execution?.status !== 'exited' || execution.exit_code !== 0 || execution.signal) {
    return {execution_status:execution?.status==='exited'?'runtime_error':execution?.status??'not_run', input_status:'unknown', geometry_status:'unknown',
      ...(execution?{reason:execution.signal??(execution.exit_code!=null?'exit_'+execution.exit_code:execution.status)}:{}),
      ...(execution?.stderr?{diagnostic:execution.stderr.slice(-1500)}:{})};
  }
  const rows = (execution.stdout ?? '').split('\n').filter(line => line.startsWith('KF_DRAW_VALIDATION '));
  if (rows.length === 1) {
    try {
      const receipt = JSON.parse(rows[0].slice('KF_DRAW_VALIDATION '.length));
      if (receipt.schema_version === 'kernforge.draw-validation.v1') return receipt;
    } catch { /* A truncated report is not an assertion result. */ }
  }
  return {execution_status:'incomplete',input_status:'unknown',geometry_status:'unknown'};
}

export async function drawTestValidation(execution,test,layout,assetsHash,exploration=false) {
  if (test.cpp) {
    if (execution?.status!=='exited'||execution.exit_code!==0||execution.signal)return drawValidation(execution);
    let row;
    try { row=JSON.parse(execution.stdout); } catch {}
    if(row?.schema_version!=='kernforge.cpp-observation.v1'||!Array.isArray(row.observations))
      return {execution_status:'incomplete',input_status:'unknown',geometry_status:'unknown'};
    const assertions=(test.observations??[]).map(({name,expected,tolerance=0})=>{
      const values=row.observations.filter(item=>Object.hasOwn(item,name));
      const observed=values.length===1?values[0][name]:null;
      const status=typeof expected==='boolean'&&typeof observed==='boolean'?(observed===expected?'pass':'fail'):
        Number.isFinite(expected)&&Number.isFinite(observed)?(Math.abs(observed-expected)<=tolerance?'pass':'fail'):'unknown';
      return {kind:'script_observation',name,expected,tolerance,observed,status};
    });
    const script_sha256=sha256(await fs.readFile(path.join(layout.tests,path.basename(test.cpp))));
    return {execution_status:'exited',input_status:'pass',
      geometry_status:assertions.length&&assertions.every(x=>x.status!=='unknown')?
        (assertions.some(x=>x.status==='fail')?'geometry_fail':'geometry_pass'):'unknown',
      assertions,observations:row.observations,script_sha256,input_sha256:digest({script_sha256,assetsHash}),
      oracle_sha256:digest(test.observations??[]),
      validator_sha256:sha256(await fs.readFile(path.join(layout.input,'cpp-probe.py'))),
      manifest_sha256:digest({cpp:test.cpp,observations:test.observations??[]})};
  }
  if(!test.script)return drawValidation(execution);
  if(execution?.status!=='exited'||execution.exit_code!==0||execution.signal)return drawValidation(execution);
  let row;
  try{row=JSON.parse(execution.stdout);}catch{}
  const unknown={execution_status:'incomplete',input_status:'unknown',geometry_status:'unknown'};
  if(row?.schema_version!=='kernforge.draw-observation.v1')return {...unknown,reason:row?.error};
  const checks=row.checks??[];
  const input_status=checks.some(check=>check.status==='precondition_fail')?'precondition_fail':
    checks.some(check=>check.status==='unknown')?'unknown':
    !checks.length&&!row.script_complete?'unknown':
    !checks.length||checks.some(check=>check.status==='unsupported')?'unsupported':'pass';
  const readings={execution_status:row.status,input_status,geometry_status:'unknown',
    preconditions:checks,operations:row.operations,operands:row.operands,observations:row.observations,logs:{stdout:row.stdout,stderr:row.stderr},
    draw_version:row.draw_version,exit_code:row.exit_code,limits:row.limits,elapsed_ms:row.duration_seconds*1000,
    reason:row.reason??row.error??(row.observation_errors?.length?row.observation_errors.join('; '):undefined)};
  if(exploration){
    const names=[...new Set((row.observations??[]).flatMap(item=>Object.keys(item)))];
    readings.measurements=names.map(name=>{
      const values=row.observations.filter(item=>Object.hasOwn(item,name));
      const sources=row.observation_sources?.[name]??[];
      const eligible=row.script_complete&&row.status==='exited'&&!row.observation_errors?.length&&input_status==='pass'&&
        values.length===1&&row.bound_observations?.filter(key=>key===name).length===1&&sources.length===1&&!!sources[0]&&
        (Number.isFinite(values[0][name])||typeof values[0][name]==='boolean');
      return {name,value:values.length===1?values[0][name]:null,operation:sources.length===1?sources[0]:null,
        source:eligible?'kf_observe/kf_measure':'unverified',eligible:!!eligible,
        ...(row.resolutions?.[name]?{resolution:row.resolutions[name]}:{}),
        ...(!eligible?{reason:'Check input and execution; emit one value with kf_observe or kf_measure after kf_run.'}:{})};
    });
  }
  const cpuEvidence=test.performance_policy&&row.status==='resource_limit'&&row.reason==='cpu_limit'&&
    row.exit_code===-24&&row.limits?.wall_seconds===test.performance_policy.wall_seconds&&
    row.limits?.cpu_seconds===test.performance_policy.cpu_seconds&&input_status==='pass'&&
    row.operands?.length>0&&row.operands.every(item=>/^[a-f0-9]{64}$/.test(item.sha256??''))&&
    row.operations?.at(-1)?.event==='started'&&!row.operations.some(item=>item.event==='operation_error')&&
    !row.observation_errors?.length;
  if((!row.script_complete||row.status!=='exited'||row.observation_errors?.length)&&!cpuEvidence)return readings;
  const script_sha256=sha256(await fs.readFile(path.join(layout.tests,path.basename(test.script))));
  const identities={script_sha256,input_sha256:digest({script_sha256,assetsHash,operands:row.operands?.map(({name,sha256,comparison_sha256})=>
    ({name,sha256:comparison_sha256??sha256}))}),
    oracle_sha256:digest(test.observations??[]),validator_sha256:digest(await Promise.all(['draw-probe.py','draw-checks.tcl'].map(async name=>
      sha256(await fs.readFile(path.join(layout.input,name)))))),manifest_sha256:digest({script:test.script,observations:test.observations??[]})};
  if(cpuEvidence)return {...readings,...identities,performance_policy:test.performance_policy};
  const assertions=(test.observations??[]).map(({name,expected,tolerance=0})=>{
    const values=row.observations.filter(item=>Object.hasOwn(item,name));
    const observed=values.length===1?values[0][name]:null;
    const resolution=row.resolutions?.[name];
    const error=Number.isFinite(observed)&&Number.isFinite(expected)?Math.abs(observed-expected):null;
    const status=expected!==undefined&&row.bound_observations?.filter(key=>key===name).length!==1?'unbound':
      resolution&&error!==null&&Math.max(0,error-resolution/2)<=tolerance&&tolerance<error+resolution/2?'unresolved':
      expected===undefined?(Number.isFinite(observed)||typeof observed==='boolean'?'measured':'unknown'):
      typeof expected==='boolean'&&typeof observed==='boolean'?(observed===expected?'pass':'fail'):
      Number.isFinite(expected)&&Number.isFinite(observed)?(Math.abs(observed-expected)<=tolerance?'pass':'fail'):'unknown';
    return {kind:'script_observation',name,expected,tolerance,observed,status,...(resolution?{resolution}:{})};
  });
  if(assertions.some(row=>['unknown','unbound','unresolved'].includes(row.status)))return {...readings,execution_status:'incomplete',assertions,
    reason:'missing, repeated, unbound or insufficiently precise script observation'};
  const formal=assertions.length&&assertions.every(row=>row.status!=='measured');
  return {...readings,...identities,seed_scope:{status:'proxy'},
    geometry_status:formal?(assertions.some(row=>row.status==='fail')?'geometry_fail':'geometry_pass'):'unknown',assertions,
    ...(test.performance_policy?{performance_policy:test.performance_policy}:{})};
}

export function drawInputDifference(baseline, patched) {
  if(!baseline?.input_sha256||!patched?.input_sha256||baseline.input_sha256===patched.input_sha256)return null;
  const before=baseline.operands??[], after=patched.operands??[];
  const hash=operand=>operand?.comparison_sha256??operand?.sha256;
  for(let index=0;index<Math.max(before.length,after.length);index++){
    const b=before[index], f=after[index];
    if(b?.name===f?.name&&hash(b)===hash(f))continue;
    const reused=b?.name&&b.name===f?.name&&before.slice(0,index).some((item,i)=>item.name===b.name&&after[i]?.name===b.name);
    return {operand_index:index+1,operation_index:b?.operation_index??f?.operation_index??null,
      baseline:b?.name??null,patched:f?.name??null,
      reason:reused?'A reused operand differs between B and F. Reload the same original inputs for independent operations.':
        'Operand snapshots differ between B and F.'};
  }
  return {reason:'B/F input identity differs outside the operand snapshots.'};
}

// Compare only observations backed by a completed, valid execution and a declared oracle.
export function compareDrawExpectations(result, observations, basis, purpose) {
  const expected=(observations??[]).filter(item=>item.expected!==undefined);
  return Object.fromEntries(['baseline','patched'].filter(side=>result[side]).map(side=>{
    const reading=result[side];
    const items=expected.map(({name,index,kind,expected,tolerance=0,basis:itemBasis})=>{
      const assertion=reading.assertions?.find(item=>name!==undefined?item.name===name:item.index===index&&item.kind===kind);
      const measurement=reading.measurements?.find(item=>item.name===name&&item.eligible);
      const observed=measurement?.value??assertion?.observed;
      let status='无法核对';
      const usable=reading.execution_status==='exited'&&reading.input_status==='pass'&&
        (measurement||assertion&&['pass','fail'].includes(assertion.status));
      if(usable&&((typeof expected==='boolean'&&typeof observed==='boolean')||
        (['valid','invalid','accepted','rejected'].includes(expected)&&typeof observed==='string')))status=observed===expected?'一致':'不一致';
      else if(usable&&Number.isFinite(expected)&&Number.isFinite(observed)&&Number.isFinite(tolerance)&&tolerance>=0){
        const error=Math.abs(observed-expected), resolution=measurement?.resolution??assertion?.resolution??0;
        if(!resolution||error+resolution/2<=tolerance||error-resolution/2>tolerance)
          status=error<=tolerance?'一致':'不一致';
      }
      return {name:name??kind+'#'+index,expected,tolerance,observed:observed??null,status,...(itemBasis?{basis:itemBasis}:{})};
    });
    const policy=reading.performance_policy;
    if(side==='baseline'&&purpose!=='protection'&&policy?.kind==='cpu_limit_regression_v1'&&reading.execution_status==='resource_limit'&&
      reading.reason==='cpu_limit'&&reading.exit_code===-24&&reading.input_status==='pass'&&
      reading.limits?.cpu_seconds===policy.cpu_seconds&&reading.limits?.wall_seconds===policy.wall_seconds)
      return [side,{status:'一致',source:'public CPU limit contract',
        items:[{name:'execution',expected:'cpu_limit',observed:'cpu_limit',status:'一致'}],unmeasured_assertions:items}];
    const status=items.some(item=>item.status==='不一致')?'不一致':
      items.length&&items.every(item=>item.status==='一致')?'一致':'无法核对';
    return [side,{status,source:basis||null,items}];
  }));
}

export async function verifyDrawValidation({finding, receipts, output, task, patch, gate, approvedOracles}) {
  const checked = row => row.input_status==='pass' && row.execution_status==='exited' &&
    ['geometry_pass','geometry_fail'].includes(row.geometry_status);
  const evidence = [];
  const replays = {};
  const result = (kind, reason) => ({validation_status:'unknown', finding_type:kind,
    valid_counterexample:false, reason, evidence});
  for (const side of ['baseline','patched']) {
    const receipt=receipts[side];
    const file=path.join(output,side+'-validation.json');
    await writeJson(file,receipt,true);
    const proof={path:file,sha256:sha256(await fs.readFile(file))};
    evidence.push(proof);
    replays[side]={executed:true,status:checked(receipt)?receipt.geometry_status:'unknown',
      source_commit:task.source_commit, input_sha256:finding.input_sha256,script_sha256:finding.script_sha256,
      oracle_id:finding.oracle_id,tolerance:finding.tolerance,evidence:[proof],
      ...(side==='patched'?{patch_sha256:patch.sha256}:{})};
  }
  if (receipts.baseline.input_status==='precondition_fail') {
    return { ...result('invalid_test','baseline input precondition failed'),validation_status:'invalid' };
  }
  const keys=['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'];
  if (!keys.every(key=>/^[a-f0-9]{64}$/.test(receipts.baseline[key]??'')&&receipts.baseline[key]===receipts.patched[key])) {
    return result('unknown','locked input, script, validator or oracle coverage did not match');
  }
  if (!checked(receipts.baseline)||!checked(receipts.patched)) return result('unknown','independent validation incomplete');
  return verifyFinding({finding,replays,approved_oracles:approvedOracles??[],
    context:{issue_id:task.id,source_commit:task.source_commit,patch_sha256:patch.sha256,
      contract_sha256:gate.contract_sha256,scope:'development'}, allowReference:false});
}

export function drawFinding(finding, receipt) {
  assert(receipt.input_sha256 && receipt.script_sha256 && receipt.oracle_sha256, 'missing DRAW validation identities');
  return {...finding,input_sha256:receipt.input_sha256,script_sha256:receipt.script_sha256,
    tolerance:{declared:finding.tolerance,oracle_sha256:receipt.oracle_sha256}};
}

export async function publicDrawBuild(directory, filesystem_layout, identity) {
  try {
    if(!['host-v4','workspace'].includes(filesystem_layout))return null;
    const root=await fs.realpath(directory);
    if(root!==directory)return null;
    const resolveBuildFile=async file=>{
      const stat=await fs.lstat(file);
      if(stat.isSymbolicLink()){
        const link=await fs.readlink(file);
        if(link.startsWith('/workspace/build/'))
          return fs.realpath(path.join(root,link.slice('/workspace/build/'.length)));
      }
      return fs.realpath(file);
    };
    const candidates=[];
    for await(const name of fs.glob('{bin,lin64/*/bin,*/bin,*/lin64/*/bin}/DRAWEXE',{cwd:root})){
      const file=await resolveBuildFile(path.join(root,name));
      if(file.startsWith(root+path.sep))candidates.push({file,name});
    }
    const distinct=[...new Set(candidates.map(candidate=>candidate.file))];
    const [file]=distinct;
    if(!file){
      const archives=[];
      for await(const name of fs.glob('lin64/*/lib/libTK*.a',{cwd:root})){
        const target=await fs.realpath(path.join(root,name));
        if(!target.startsWith(root+path.sep)||!(await fs.stat(target)).isFile())return null;
        archives.push([name,sha256(await fs.readFile(target))]);
      }
      if(!archives.length)return null;
      archives.sort((a,b)=>a[0].localeCompare(b[0]));
      return {directory,filesystem_layout,identity,draw_sha256:null,libraries_sha256:digest(archives)};
    }
    if(distinct.length!==1)return null;
    await fs.access(file,fs.constants.X_OK);
    const lib=path.join(path.dirname(path.dirname(path.join(root,candidates[0].name))),'lib');
    const names=(await fs.readdir(lib)).filter(name=>/^libTK.*\.so(?:\..+)?$/.test(name)).sort();
    if(!names.length)return null;
    const libraries=[];
    const hashes=new Map();
    for(const name of names){
      const target=await resolveBuildFile(path.join(lib,name));
      if(!target.startsWith(root+path.sep))return null;
      if(!hashes.has(target)){
        if(!(await fs.stat(target)).isFile())return null;
        hashes.set(target,sha256(await fs.readFile(target)));
      }
      libraries.push([name,hashes.get(target)]);
    }
    return {directory,filesystem_layout,identity,draw_sha256:sha256(await fs.readFile(file)),libraries_sha256:digest(libraries)};
  } catch(error) {
    if(['ENOENT','ENOTDIR','EACCES'].includes(error.code))return null;
    throw error;
  }
}

export async function resolvePublicDrawBuild(receipt, identity) {
  if(!receipt||receipt.identity!==identity||!receipt.libraries_sha256)return null;
  const current=await publicDrawBuild(receipt.directory,receipt.filesystem_layout,identity);
  return current?.draw_sha256===receipt.draw_sha256&&current.libraries_sha256===receipt.libraries_sha256?current:null;
}

export async function startPublicDrawBuild({root, config, build, source, bundle, runTest}) {
  const directory=await fs.mkdtemp(path.join(root,'draw-startup-'));
  const layout={source,build:build.directory};
  for(const name of ['input','tests','output','state','logs']){
    layout[name]=path.join(directory,name);
    await fs.mkdir(layout[name]);
  }
  await stageDrawValidator(layout.input,bundle);
  const script=[
    'import os, re, sys',
    'from pathlib import Path',
    'sys.path.insert(0, "/workspace/input")',
    'probe = __import__("draw-probe")',
    'case = Path("/workspace/output/startup.tcl")',
    'case.write_text("box kf_startup 1 1 1\\ncheckshape kf_startup\\n")',
    'os.environ["LD_DEBUG"] = "libs"',
    'build = Path("/workspace/build").resolve()',
    'row = probe.run_draw(case, build, Path("/workspace/source"), Path("/workspace/output"), timeout=15)',
    'libs = re.findall(r"calling init: (\\S*/libTK\\S+)", Path(row["stderr"]).read_text(errors="replace"))',
    'assert row["script_complete"] and libs and all(Path(lib).resolve().is_relative_to(build) for lib in libs), "DRAW failed startup or loaded OCCT libraries outside the verified build"',
  ].join('\n');
  const [row]=await runTest({...config,execution_readonly_build:true,execution_build_layout:build.filesystem_layout},
    layout,[{id:'public-draw-startup',cwd:'build',timeout_ms:30000,argv:['python','-c',script]}],'generated');
  return row?.observation==='exit_zero';
}
