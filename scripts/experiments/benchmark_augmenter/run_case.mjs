import fs from 'node:fs/promises';
import path from 'node:path';
import {assert,command,copyTree,inventory,json,mustCommand,sha256,writeJson} from '../../../../kernforge/src/io.mjs';
import {digest} from '../../../../kernforge/src/campaign-support/evidence.mjs';
import {prepareSource,layoutFor} from '../../../../kernforge/src/execution/workspace.mjs';
import {runChecks,allExitZero} from '../../../../kernforge/src/execution/checks.mjs';
import {compilerConfig} from '../../../../kernforge/src/execution/execution-pool.mjs';
import {runTestAugmenter} from '../../../../kernforge/src/campaign-support/test-augmenter.mjs';
import {publicDrawBuild,resolvePublicDrawBuild,startPublicDrawBuild} from '../../../../kernforge/src/campaign-support/draw-validation.mjs';
import {openLedger} from '../../../../kernforge/src/model/model-ledger.mjs';
import {startModelGateway} from '../../../../kernforge/src/model/model-gateway.mjs';
import {invokeFullDsh} from './full_dsh.mjs';
import {comparable,eligible as admitted} from './admission.mjs';
import {applyReference} from './apply_reference.mjs';
import {qualificationPairMatches,qualificationPairHasFailure,qualificationAttemptLogs,archiveQualificationResult} from './qualification.mjs';

const root=path.resolve(process.argv[2]), issue=process.argv[3], mode=process.argv[4]??'run';
const augmentationName=process.argv[5]??'augmentation';
assert(/^augmentation(?:-[a-zA-Z0-9_-]+)?$/.test(augmentationName),'invalid augmentation directory');
const implementation=await json(path.join(root,'implementation.json')).catch(e=>{if(e.code==='ENOENT')return null;throw e;});
if(implementation)for(const [file,expected] of Object.entries(implementation))
  assert(sha256(await fs.readFile(file))===expected,'experiment implementation changed: '+file);
for(const [file,expected] of Object.entries(await json(path.join(root,'dependencies.json'))))
  assert(sha256(await fs.readFile(file))===expected,'experiment dependency changed: '+file);
const preflight=await json(path.join(root,'preflight.json'));
const chosen=[...preflight.selected,...(preflight.reserves??[])].find(x=>x.issue===issue);
assert(chosen,'issue not selected');
const caseDir=path.join(root,'cases',issue), sourceJob=path.join(caseDir,'source-job');
await fs.mkdir(sourceJob,{recursive:true});
const rawTask=await json(chosen.task_file);
const originalManifest=rawTask.public_assets.find(asset=>asset.destination==='public-original/manifest.json');
const original=originalManifest?await json(originalManifest.source):{checkpoints:[]};
const cppOriginal=original.checkpoints.some(checkpoint=>checkpoint.runner==='cpp_case_v1');
assert(sha256(await fs.readFile(chosen.task_file))===chosen.task_sha256,'frozen task changed');
for(const asset of rawTask.public_assets)
  assert(sha256(await fs.readFile(asset.source))===chosen.public_assets[asset.destination],'frozen task asset changed');
const task={id:issue,stratum:'development',source_commit:rawTask.source.commit,sha256:digest(rawTask)};
const patch={path:chosen.reference,sha256:chosen.reference_sha256,empty:false};
const reference=chosen.reference_source?.kind==='recorded_commit'?chosen.reference_source:null;
assert(sha256(await fs.readFile(patch.path))===patch.sha256,'reference changed');
const qualificationFile=path.join(caseDir,'reference-qualification.json');
if(mode==='run'&&chosen.qualification_required){
  const qualification=await json(qualificationFile);
  assert(qualification.qualified&&qualification.task_sha256===task.sha256&&
    qualification.reference_sha256===patch.sha256,'upstream candidate lacks matching B/F qualification');
}
const spec={public_exploration:true,compiler_jobs:1,budgets:{max_model_requests_per_test_augmentation_challenge:150}};
const config={conda_prefix:process.env.CONDA_PREFIX??'/home/wz/anaconda3/envs/consisqa',node_binary:process.execPath,bwrap_binary:'/usr/bin/bwrap',
  dsh_runtime_root:path.resolve('runtime/dsh'),state_dir:path.join(root,'asset-store'),
  model:{provider:'deepseek-official',name:'deepseek-flash'},forward_env:[],finalization_steps:8,
  budget:{max_output_tokens:65536,max_event_bytes:67108864},generated_test_timeout_ms:120000};
const fixedV4={config:{python_binary:'/usr/bin/python3',bwrap_binary:'/usr/bin/bwrap',
  extension:{memory_bytes:268435456,cpu_seconds:30,wall_ms:360000,input_bytes:1048576,output_bytes:1048576,max_actions:256}},
  toolchain:{profile:rawTask.source.source_id}};
const bundle=path.join(root,'augmenter-bundle');
const hash=digest(await inventory(bundle));
const bundleRecord=await json(path.join(root,'bundle-sha256.json')).catch(error=>{if(error.code==='ENOENT')return null;throw error;});
if(bundleRecord)assert(bundleRecord.sha256===hash,'experiment tool bundle changed');
const implementationIdentity=await json(path.join(root,'implementation-identity.json')).catch(error=>{if(error.code==='ENOENT')return null;throw error;});
if(implementationIdentity){
  const current={implementation_sha256:sha256(await fs.readFile(path.join(root,'implementation.json'))),
    dependencies_sha256:sha256(await fs.readFile(path.join(root,'dependencies.json'))),bundle_sha256:hash};
  assert(digest(current)===implementationIdentity.identity_sha256&&Object.entries(current).every(([key,value])=>implementationIdentity[key]===value),
    'experiment implementation identity changed');
}

const manifestFile=path.join(sourceJob,'manifest.json');
let manifest;
try{manifest=await json(manifestFile);}catch(e){
  if(e.code!=='ENOENT')throw e;
  try{await fs.access(path.join(sourceJob,'control')); await fs.rename(sourceJob,sourceJob+'.incomplete-'+Date.now()); await fs.mkdir(sourceJob,{recursive:true});}catch(error){if(error.code!=='ENOENT')throw error;}
  const prepared=await prepareSource(rawTask,sourceJob);
  const repaired=path.join(sourceJob,'repairer-source');
  if(reference){
    const git=['git','--no-replace-objects','-C',reference.repository];
    assert(await mustCommand([...git,'rev-parse','--verify',reference.commit+'^{tree}'])===reference.tree,
      'locked reference tree changed');
    const archive=path.join(sourceJob,'control','reference.tar');
    await mustCommand([...git,'archive','--format=tar','--output='+archive,reference.commit]);
    await fs.mkdir(repaired);
    await mustCommand(['tar','--extract','--file',archive,'--directory',repaired,'--no-same-owner']);
    await fs.unlink(archive);
  }else{
    await copyTree(prepared.baseline,repaired);
    await applyReference(prepared.baseline,repaired,patch.path);
  }
  manifest={task:rawTask,prepared,reference}; await writeJson(manifestFile,manifest,true,{durable:true});
}
assert(digest(manifest.task)===task.sha256,'task changed after preparation');
assert(digest(manifest.reference??null)===digest(reference),'reference changed after preparation');
assert(digest(await inventory(manifest.prepared.baseline))!==digest(await inventory(path.join(sourceJob,'repairer-source'))),
  'reference patch did not change the source tree');
const builds={};
for(const side of ['baseline','patched']){
  const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
  const dir=path.join(caseDir,'build-'+side), receipt=path.join(caseDir,'build-'+side+'.json');
  let build;
  try{build=await json(receipt);}catch(e){
    if(e.code!=='ENOENT')throw e;
    let layout;
    try{
      await fs.access(dir);
      layout={source,...Object.fromEntries(['input','build','tests','output','state','logs'].map(n=>[n,path.join(dir,n)]))};
      const old=path.join(layout.logs,'build-build.json');
      await fs.rename(old,old+'.attempt-'+Date.now()).catch(error=>{if(error.code!=='ENOENT')throw error;});
    }catch(error){if(error.code!=='ENOENT')throw error; layout=await layoutFor(dir,source,manifest.prepared.publicDir);}
    const started=Date.now();
    let checks, attempts=0;
    do{
      if(attempts){
        const old=path.join(layout.logs,'build-build.json');
        await fs.rename(old,old+'.attempt-'+Date.now());
      }
      checks=await runChecks(compilerConfig(config,spec),layout,rawTask.commands.build,'build');
      attempts++;
    }while(!allExitZero(checks)&&attempts<5&&(()=>{
      try{
        const result=JSON.parse(checks.at(-1)?.stdout??'');
        return result.configure?.return_code===0&&result.build?.return_code!==0&&!result.build?.timed_out;
      }catch{return false;}
    })());
    assert(allExitZero(checks),`${side} build failed: ${(checks.at(-1)?.stderr||checks.at(-1)?.stdout||'').slice(-1800)}`);
    const identity=digest({task:task.sha256,patch:side==='baseline'?null:patch.sha256,
      toolchain:fixedV4.toolchain,compiler_jobs:spec.compiler_jobs,environment:compilerConfig(config,spec).execution_env});
    build=await publicDrawBuild(layout.build,'workspace',identity);
    assert(build,`${side} build lacks DRAW or libraries`);
    await writeJson(receipt,{...build,compile_ms:Date.now()-started,attempts},true,{durable:true});
  }
  const identity=digest({task:task.sha256,patch:side==='baseline'?null:patch.sha256,
    toolchain:fixedV4.toolchain,compiler_jobs:spec.compiler_jobs,environment:compilerConfig(config,spec).execution_env});
  builds[side]=await resolvePublicDrawBuild(build,identity);
  assert(builds[side],`${side} build receipt changed`);
}
assert(builds.baseline.libraries_sha256!==builds.patched.libraries_sha256,
  'B and F library sets are identical');
if(mode==='build')process.exit(0);
if(mode==='qualify'){
  const pair={};
  for(const side of ['baseline','patched']){
    const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
    const dir=path.join(caseDir,'build-'+side);
    const layout={source,...Object.fromEntries(['input','build','tests','output','state','logs'].map(n=>[n,path.join(dir,n)]))};
    layout.logs=await qualificationAttemptLogs(layout.logs);
    const checks=await runChecks(compilerConfig(config,spec),layout,rawTask.commands.regression,'qualification');
    pair[side]=checks.map(check=>{
      try{
        return {...JSON.parse(check.stdout),exit_code:check.exit_code,process_status:check.status};
      }catch{
        return {status:'runner_error',exit_code:check.exit_code,process_status:check.status};
      }
    });
  }
  const qualified=pair.baseline.length>0&&pair.baseline.length===pair.patched.length&&
    pair.baseline.every((b,i)=>{
      const f=pair.patched[i];
      const contract=original.checkpoints.find(checkpoint=>checkpoint.checkpoint_id===b.checkpoint_id);
      return qualificationPairMatches(b,f,contract??{});
    })&&pair.baseline.some(b=>qualificationPairHasFailure(b,
      original.checkpoints.find(checkpoint=>checkpoint.checkpoint_id===b.checkpoint_id)??{}));
  await archiveQualificationResult(qualificationFile);
  await writeJson(qualificationFile,{issue,qualified,task_sha256:task.sha256,reference_sha256:patch.sha256,...pair},false,{durable:true});
  console.log(JSON.stringify({issue,qualified}));
  process.exit(qualified?0:1);
}
const startupRoot=path.join(caseDir,'startup');
await fs.mkdir(startupRoot,{recursive:true});
for(const side of cppOriginal?[]:['baseline','patched']){
  const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
  assert(await startPublicDrawBuild({root:startupRoot,config:compilerConfig(config,spec),build:builds[side],source,bundle,runTest:runChecks}),
    `${side} DRAW startup or library identity check failed`);
}
const ledger=await openLedger(path.join(caseDir,'ledger'),150);
const gateway=await startModelGateway({ledger,model:config.model.name,apiKey:process.env.DEEPSEEK_API_KEY,
  maxTokens:config.budget.max_output_tokens,retryOutputLimit:true,auditFile:path.join(caseDir,'gateway.jsonl')});
const started=Date.now();
try{
  let recovery=false;
  try{
    const previous=await json(path.join(caseDir,augmentationName,'state.json'));
    recovery=previous.status==='execution_exception'&&(
      previous.error==='Test Augmenter execution exception: infrastructure_error'||
      Boolean(previous.pending_replay)&&previous.error?.startsWith('symlink not allowed in snapshot:'));
  }catch(e){if(e.code!=='ENOENT')throw e;}
  const result=await runTestAugmenter({config,spec,task,patch,sourceJob,root:path.join(caseDir,augmentationName),
    gate:{status:'public_exploration',improved_checkpoints:[],input_sha256:task.sha256,contract_sha256:digest(rawTask.commands.regression)},
    context:{job_id:'augment-'+issue,round:1,fixedV4,ledger,gateway,recovery_authorized:recovery,remainingWall:()=>Math.max(0,28800-(Date.now()-started)/1000),
      publicDrawBuilds:builds,test_augmenter_bundle_dir:bundle,test_augmenter_bundle_sha256:hash},
    services:{invoke:invokeFullDsh,build:()=>{throw Error('B/F builds must already exist');}}});
  const eligible=[], inputDifferences=[];
  for(const batch of result.batches)for(const row of batch.public_validation??[]){
    if(comparable(row))eligible.push(row);
    else if(row.input_difference)inputDifferences.push({test_id:row.test_id,...row.input_difference});
  }
  const independentlyReplayed=[];
  let replayedPairs=0;
  if(eligible.length){
    const shared=path.join(caseDir,'candidate-assets');
    await fs.mkdir(shared,{recursive:true});
    await fs.cp(manifest.prepared.publicDir,path.join(shared,'public'),{recursive:true});
    await fs.mkdir(path.join(shared,'tools'),{recursive:true});
    const helpers=['validate-draw.py','draw-probe.py','draw-checks.tcl'];
    if(eligible.some(row=>row.test_kind==='cpp'))helpers.push('cpp-probe.py');
    for(const name of helpers)
      await fs.copyFile(path.join(bundle,'tools',name),path.join(shared,'tools',name));
  }
  for(const row of eligible){
    const assetId=row.test_bundle_asset;
    assert(/^sha256:[a-f0-9]{64}$/.test(assetId),'missing candidate bundle');
    const target=path.join(caseDir,admitted(row)?'candidates':'nonqualifying-replays',row.test_id);
    await fs.mkdir(target,{recursive:true});
    const bundlePath=path.join(config.state_dir,'assets/sha256',assetId.slice(7));
    const bytes=await fs.readFile(bundlePath);
    assert(sha256(bytes)===assetId.slice(7),'candidate bundle changed');
    await fs.writeFile(path.join(target,'test-bundle.json'),bytes);
    const testBundle=JSON.parse(bytes);
    for(const file of testBundle.files){
      assert(!path.isAbsolute(file.path)&&!file.path.split('/').includes('..'),'invalid candidate path');
      const asset=path.join(config.state_dir,file.asset.path);
      const content=await fs.readFile(asset);
      assert(sha256(content)===file.asset.sha256,'candidate file changed');
      const destination=path.join(target,'tests',file.path);
      await fs.mkdir(path.dirname(destination),{recursive:true});
      await fs.writeFile(destination,content);
    }
    await writeJson(path.join(target,'paired-replay.json'),row,false,{durable:true});
    const checks={};
    for(const side of ['baseline','patched']){
      const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
      const output=path.join(target,'independent-'+side);
      const replay=await command([process.execPath,new URL('./check_candidate.mjs',import.meta.url).pathname,
        target,source,builds[side].directory,path.join(caseDir,'candidate-assets/public'),
        path.join(caseDir,'candidate-assets'),output],{timeoutMs:180000});
      if(replay.status==='exited'&&replay.exit_code===0)checks[side]=await json(path.join(output,'candidate-check.json'));
      else checks[side]={execution_status:'infrastructure_error',reason:replay.stderr};
    }
    await writeJson(path.join(target,'independent-replay.json'),checks,false,{durable:true});
    const identityKeys=['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'];
    const independent={...checks.baseline,patched:checks.patched};
    if(comparable(independent)&&identityKeys.every(key=>checks.baseline[key]===row[key])&&
       independent.geometry_status===row.geometry_status&&independent.patched.geometry_status===row.patched.geometry_status){
      replayedPairs++;
      if(admitted(row)&&admitted(independent))independentlyReplayed.push(row);
    }
  }
  await writeJson(path.join(caseDir,'summary.json'),{issue,status:result.status,requests:result.model_requests,
    candidate_count:independentlyReplayed.length,paired_replay_count:replayedPairs,
    ...(inputDifferences.length?{input_differences:inputDifferences}:{}),
    candidates:independentlyReplayed,elapsed_ms:Date.now()-started},true,{durable:true});
  console.log(JSON.stringify({issue,status:result.status,requests:result.model_requests,candidates:independentlyReplayed.length}));
}finally{await gateway.close();}
