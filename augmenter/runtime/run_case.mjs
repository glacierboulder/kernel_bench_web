import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {assert,copyTree,inventory,json,mustCommand,sha256,writeJson} from './io.mjs';
import {digest} from './evidence.mjs';
import {prepareSource} from './workspace.mjs';
import {runChecks,allExitZero} from './checks.mjs';
import {compilerConfig} from './execution-pool.mjs';
import {runTestAugmenter} from './test-augmenter.mjs';
import {publicDrawBuild,resolvePublicDrawBuild,startPublicDrawBuild} from './draw-validation.mjs';
import {openLedger} from './model-ledger.mjs';
import {startModelGateway} from './model-gateway.mjs';
import {invokeFullDsh} from './full_dsh.mjs';
import {replayCandidates} from './replay.mjs';
import {checkPublicInput,openBuildLayout,startPublicCppBuild} from './readiness.mjs';
import {applyReference} from './apply_reference.mjs';
import {qualificationPairMatches,qualificationPairHasFailure,qualificationAttemptLogs,archiveQualificationResult} from './qualification.mjs';

const root=path.resolve(process.argv[2]), issue=process.argv[3], mode=process.argv[4];
assert(['build','qualify','ready','run'].includes(mode),'invalid mode');
const augmentationName=process.argv[5]??'augmentation';
assert(/^augmentation(?:-[a-zA-Z0-9_-]+)?$/.test(augmentationName),'invalid augmentation directory');
assert(process.env.CONDA_PREFIX,'activate the OCCT environment (CONDA_PREFIX)');
const implementation=await json(path.join(root,'implementation.json'));
for(const [file,expected] of Object.entries(implementation))
  assert(sha256(await fs.readFile(file))===expected,'experiment implementation changed: '+file);
for(const [file,expected] of Object.entries(await json(path.join(root,'dependencies.json'))))
  assert(sha256(await fs.readFile(file))===expected,'experiment dependency changed: '+file);
const preflight=await json(path.join(root,'preflight.json'));
if(preflight.conda_prefix)
  assert(await fs.realpath(process.env.CONDA_PREFIX)===preflight.conda_prefix,'build environment changed');
const chosen=[...preflight.selected,...(preflight.reserves??[])].find(x=>x.issue===issue);
assert(chosen,'issue not selected');
const caseDir=path.join(root,'cases',issue), sourceJob=path.join(caseDir,'source-job');
await fs.mkdir(sourceJob,{recursive:true});
const rawTask=await json(chosen.task_file);
const originalManifest=rawTask.public_assets.find(asset=>asset.destination==='public-original/manifest.json');
const original=originalManifest?await json(originalManifest.source):{checkpoints:[]};
assert(rawTask.issue_id===issue&&(!original.issue_id||original.issue_id===issue),'task identity mismatch');
const cppOriginal=original.checkpoints.some(checkpoint=>checkpoint.runner==='cpp_case_v1');
assert(sha256(await fs.readFile(chosen.task_file))===chosen.task_sha256,'frozen task changed');
for(const asset of rawTask.public_assets)
  assert(sha256(await fs.readFile(asset.source))===chosen.public_assets[asset.destination],'frozen task asset changed');
const task={id:issue,stratum:'development',source_commit:rawTask.source.commit,sha256:digest(rawTask)};
const patch={path:chosen.reference,sha256:chosen.reference_sha256,empty:false};
const reference=chosen.reference_source?.kind==='recorded_commit'?chosen.reference_source:null;
assert(sha256(await fs.readFile(patch.path))===patch.sha256,'reference changed');
const qualificationFile=path.join(caseDir,'reference-qualification.json');
if((mode==='run'||mode==='ready')&&chosen.qualification_required){
  const qualification=await json(qualificationFile);
  assert(qualification.qualified&&qualification.task_sha256===task.sha256&&
    qualification.reference_sha256===patch.sha256,'upstream candidate lacks matching B/F qualification');
}
const spec={public_exploration:true,compiler_jobs:1,budgets:{max_model_requests_per_test_augmentation_challenge:150}};
const config={conda_prefix:process.env.CONDA_PREFIX,node_binary:process.execPath,bwrap_binary:'/usr/bin/bwrap',
  dsh_runtime_root:fileURLToPath(new URL('../../runtime/dsh',import.meta.url)),state_dir:path.join(root,'asset-store'),
  model:{provider:'deepseek-official',name:'deepseek-flash'},forward_env:[],finalization_steps:8,
  budget:{max_output_tokens:65536,max_event_bytes:67108864},generated_test_timeout_ms:120000};
const fixedV4={config:{python_binary:'/usr/bin/python3',bwrap_binary:'/usr/bin/bwrap',
  extension:{memory_bytes:268435456,cpu_seconds:30,wall_ms:360000,input_bytes:1048576,output_bytes:1048576,max_actions:256}},
  toolchain:{profile:rawTask.source.source_id}};
const bundle=path.join(root,'augmenter-bundle');
const hash=digest(await inventory(bundle));
const bundleRecord=await json(path.join(root,'bundle-sha256.json'));
assert(bundleRecord.sha256===hash,'experiment tool bundle changed');
const implementationIdentity=await json(path.join(root,'implementation-identity.json'));
{
  const current={implementation_sha256:sha256(await fs.readFile(path.join(root,'implementation.json'))),
    dependencies_sha256:sha256(await fs.readFile(path.join(root,'dependencies.json'))),bundle_sha256:hash,
    preflight_sha256:sha256(await fs.readFile(path.join(root,'preflight.json')))};
  assert(digest(current)===implementationIdentity.identity_sha256&&Object.entries(current).every(([key,value])=>implementationIdentity[key]===value),
    'experiment implementation identity changed');
}

if(mode==='run'){
  const cohort=await json(path.join(root,'ready.json'));
  assert(cohort.identity===implementationIdentity.identity_sha256&&cohort.issues.includes(issue)&&
    cohort.issues.length===preflight.target&&new Set(cohort.issues).size===preflight.target,
    'a complete verified cohort is required before generation');
  assert(process.env.DEEPSEEK_API_KEY,'missing DEEPSEEK_API_KEY');
}
const manifestFile=path.join(sourceJob,'manifest.json');
let manifest;
try{manifest=await json(manifestFile);}catch(e){
  if(e.code!=='ENOENT')throw e;
  assert(mode==='build','missing source manifest');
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
  manifest={task:rawTask,prepared,reference,patched_sha256:digest(await inventory(repaired))}; await writeJson(manifestFile,manifest,true,{durable:true});
}
assert(digest(manifest.task)===task.sha256,'task changed after preparation');
assert(digest(manifest.reference??null)===digest(reference),'reference changed after preparation');
assert(manifest.prepared.source_tree_sha256!==manifest.patched_sha256,'reference patch did not change the source tree');
assert(digest(await inventory(manifest.prepared.baseline))===manifest.prepared.source_tree_sha256,'baseline source changed');
assert(digest(await inventory(path.join(sourceJob,'repairer-source')))===manifest.patched_sha256,'patched source changed');
await checkPublicInput(manifest.prepared,original,chosen.public_assets);
const builds={};
for(const side of ['baseline','patched']){
  const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
  const dir=path.join(caseDir,'build-'+side), receipt=path.join(caseDir,'build-'+side+'.json');
  let build;
  try{build=await json(receipt);}catch(e){
    if(e.code!=='ENOENT')throw e;
    assert(mode==='build',side+' build receipt missing');
    const layout=await openBuildLayout(dir,source,manifest.prepared.publicDir);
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
    assert(allExitZero(checks),`${side} build failed (${checks.at(-1)?.status}): ${(checks.at(-1)?.stderr||checks.at(-1)?.stdout||'').slice(-1800)}`);
    const identity=digest({task:task.sha256,patch:side==='baseline'?null:patch.sha256,
      toolchain:fixedV4.toolchain,compiler_jobs:spec.compiler_jobs,environment:compilerConfig(config,spec).execution_env});
    build=await publicDrawBuild(layout.build,'workspace',identity);
    assert(build,`${side} build lacks DRAW or libraries`);
    await writeJson(receipt,{...build,compile_ms:Date.now()-started,attempts},true,{durable:true});
  }
  const identity=digest({task:task.sha256,patch:side==='baseline'?null:patch.sha256,
    toolchain:fixedV4.toolchain,compiler_jobs:spec.compiler_jobs,environment:compilerConfig(config,spec).execution_env});
  assert(build.directory===path.join(dir,'build'),side+' build location changed');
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
for(const side of ['baseline','patched']){
  const source=side==='baseline'?manifest.prepared.baseline:path.join(sourceJob,'repairer-source');
  const startup={root:startupRoot,config:compilerConfig(config,spec),build:builds[side],source,bundle};
  if(cppOriginal)await startPublicCppBuild({...startup,publicDir:manifest.prepared.publicDir});
  else assert(await startPublicDrawBuild({...startup,runTest:runChecks}),
    `${side} DRAW startup or library identity check failed`);
}
if(mode==='ready'){
  await fs.access(path.join(bundle,'tools','validate-draw.py'));
  process.exit(0);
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
    services:{invoke:invokeFullDsh}});
  const replay=await replayCandidates({result,caseDir,manifest,builds,bundle,stateDir:config.state_dir});
  await writeJson(path.join(caseDir,'summary.json'),{issue,status:result.status,requests:result.model_requests,
    ...replay,elapsed_ms:Date.now()-started},true,{durable:true});
  console.log(JSON.stringify({issue,status:result.status,requests:result.model_requests,
    candidates:replay.candidate_count,replay_differences:replay.replay_differences?.length??0}));
}finally{await gateway.close();}
