import fs from 'node:fs/promises';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import { assert, json, writeJson, sha256, inventory } from './io.mjs';
import { layoutFor } from './workspace.mjs';
import { compilerConfig } from './execution-pool.mjs';
import { runChecks } from './checks.mjs';
import { digest, exists, evidenceFiles, testAugmentationOutcome } from './evidence.mjs';
import { putAsset } from './assets.mjs';
import {stageEvidenceMemory} from './evidence-cards.mjs';
import {resolvePublicDrawBuild,drawTestValidation,stageDrawValidator,drawFinding,verifyDrawValidation,compareDrawExpectations,performanceDrawTest,originalResultLevel,publicOriginalStatus,drawInputDifference} from './draw-validation.mjs';
import {describeDrawSample,drawSampleTest,expandDrawStrategy,maxDrawSamples,readDrawGenerator,stageDrawSample} from './draw-strategy.mjs';
import { testResult } from './contracts.mjs';

async function checkCppSource(tests, test) {
  const code=await fs.readFile(path.join(tests,path.basename(test.cpp)),'utf8');
  assert(!code.includes('/workspace/'),`${test.id}: C++ contains a workspace-specific path; use the original inputs passed in argv`);
}

// Project old public manifests into the directory layout used by their Tcl scripts.
async function stageOriginalAliases(input, manifest, record) {
  const cases=path.join(input,'assets/public-original/cases');
  const files=Object.entries(manifest.case_files??{}).filter(([name])=>name.startsWith('cases/'));
  assert(files.every(([name])=>!name.includes('\\')&&name.split('/').every(part=>part&&part!=='.'&&part!=='..')),
    'invalid public input path');
  const script=files.find(([name])=>name==='cases/'+record.script);
  if(!script||record.runner==='cpp_case_v1')return;
  const original=await fs.readFile(path.join(cases,record.script),'utf8');
  if(!/\[\s*file\s+join\s+\$here\s+assets\s*\]/.test(original))return;
  const directory=path.posix.dirname(record.script);
  const helpers=files.filter(([name])=>name.endsWith('.tcl')&&path.posix.dirname(name.slice(6))===directory);
  const names=new Set();
  for(const [name] of helpers){
    const text=await fs.readFile(path.join(input,'assets/public-original',name),'utf8');
    for(const match of text.matchAll(/\[\s*file\s+join\s+\$assets\s+([A-Za-z0-9_.-]+)\s*\]/g))names.add(match[1]);
  }
  for(const name of names){
    const matches=files.filter(([file])=>path.posix.basename(file)===name);
    assert(matches.length&&new Set(matches.map(([,hash])=>hash)).size===1,'missing or ambiguous public input: '+name);
    const [relative,hash]=matches[0], source=path.join(input,'assets/public-original',relative);
    assert(sha256(await fs.readFile(source))===hash,'public input changed: '+name);
    const target=path.join(cases,directory,'assets',name);
    await fs.mkdir(path.dirname(target),{recursive:true});
    if(await exists(target))assert(sha256(await fs.readFile(target))===hash,'public input alias changed: '+name);
    else await fs.copyFile(source,target);
  }
}

export async function runTestAugmenter({ config, spec, task, patch, gate, sourceJob, root, context, services = {} }) {
  assert(typeof services.invoke === 'function', 'Test Augmenter requires a model adapter');
  config = compilerConfig(config, spec);
  config = { ...config, check_remaining_wall_ms: () => context.remainingWall() * 1000 };
  const resultFile = path.join(root, 'result.json'), stateFile = path.join(root, 'state.json');
  assert(task.stratum === 'development', 'Test Augmenter requires a development issue');
  await fs.mkdir(root, { recursive: true });
  const trialsDir=path.join(root,'trials');
  await fs.mkdir(trialsDir,{recursive:true});
  const sourceManifest = await json(path.join(sourceJob, 'manifest.json'));
  assert(digest(sourceManifest.task) === task.sha256 && sourceManifest.task.source.commit === task.source_commit, 'Test Augmenter source job/task identity mismatch');
  assert(sha256(await fs.readFile(patch.path)) === patch.sha256, 'Test Augmenter patch bytes changed');
  const bundleHash = digest(await inventory(context.test_augmenter_bundle_dir));
  assert(bundleHash === context.test_augmenter_bundle_sha256, 'fixed Test Augmenter harness changed');
  const preset=context.test_augmenter_bundle_dir;
  await fs.access(path.join(preset,'tools','validate-draw.py'));
  const cards = (context.publicEvidenceCards ?? []).filter(card => card.test_design.length);
  const identity = digest({ evidence_cards:cards, task:task.sha256, patch:patch.sha256, gate, bundleHash, budgets:spec.budgets });
  const identityFile = path.join(root, 'manifest.json');
  if (await exists(identityFile)) assert((await json(identityFile)).identity_sha256 === identity, 'cached Test Augmenter challenge identity mismatch');
  else await writeJson(identityFile, { identity_sha256: identity, task_id: task.id,
    patch_sha256: patch.sha256, test_augmenter_bundle_sha256: bundleHash }, true, {durable:true});
  if (await exists(resultFile)) { const saved = await json(resultFile, 32 * 1024 * 1024); assert(saved.identity_sha256 === identity, 'cached Test Augmenter receipt changed'); return saved; }
  const publicAssets=await inventory(path.join(sourceManifest.prepared.publicDir,'assets'));
  if(sourceManifest.prepared.public_assets)assert(digest(publicAssets)===digest(sourceManifest.prepared.public_assets),
    'prepared public assets changed');
  const publicAssetsHash=digest(publicAssets);
  const taskData = sourceManifest.task, account = context.job_id;
  const publicManifest=await json(path.join(sourceManifest.prepared.publicDir,'assets/public-original/manifest.json'))
    .catch(error=>{if(error.code==='ENOENT')return {checkpoints:[]};throw error;});
  assert(!publicManifest.issue_id||publicManifest.issue_id===task.id,'public original task identity mismatch');
  await context.ledger.account(account, spec.budgets.max_model_requests_per_test_augmentation_challenge, { role: 'test_augmenter', round: context.round, job: context.job_id });
  let state = await exists(stateFile) ? await json(stateFile, 32 * 1024 * 1024) : { status: 'running', batches: [], valid: [], invalid: 0, parameter_errors: 0, unknown: 0, attempted: 0, attempted_batches: 0, assets: [] };
  // Complete model output is durable before replay; retries use the same account and workspace.
  let pendingReport = null;
  if(state.pending_replay){
    assert(/^batch-\d+-attempt-\d+$/.test(state.pending_replay.attempt),'invalid saved replay attempt');
    pendingReport=path.join(root,state.pending_replay.attempt);
  }
  assert(state.status !== 'execution_exception' || context.recovery_authorized, 'Test Augmenter exception requires external review');
  const save = () => writeJson(stateFile, state,false,{durable:true});
  const readTrials=async()=>{
    const files=(await fs.readdir(trialsDir)).filter(name=>/^trial-[a-f0-9]{64}\.json$/.test(name));
    return Promise.all(files.map(async name=>{
      const trial=await loadTrial(name.slice(6,-5));
      const {trial_sha256}=trial;
      return {trial_sha256,samples_sha256:trial.samples_sha256,generation_ms:trial.generation_ms,identity:trial.identity,relationship:trial.strategy?.relationship,
        selection:trial.strategy?.selection,sample_ids:trial.samples.map(sample=>sample.id),
        results:trial.results.map(({test_id,parameters,purpose,execution_status,input_status,geometry_status,assertions,reason,elapsed_ms,baseline,patched,comparison,input_difference,reused_from_trial_sha256},index)=>
          ({test_id,parameters,purpose,...describeDrawSample(trial.samples[index]),execution_status,input_status,geometry_status,assertions,reason,elapsed_ms,baseline,patched,comparison,
            ...(input_difference?{input_difference}:{}),
            ...(reused_from_trial_sha256?{reused_from_trial_sha256}:{})}))};
    }));
  };
  const workSessionLimit=state.attempted_batches+(state.attempted_batches===0||context.recovery_authorized&&!pendingReport?1:0);
  // Only reuse within this invocation, which fixes source, patch, and toolchain.
  const publicBuilds=new Map();
  const buildIdentity=side=>digest({task:task.sha256,patch:side==='baseline'?null:patch.sha256,
    toolchain:context.fixedV4?.toolchain,compiler_jobs:spec.compiler_jobs,environment:config.execution_env});
  const loadTrial=async hash=>{
    assert(/^[a-f0-9]{64}$/.test(hash??''),'invalid trial SHA');
    const trial=await json(path.join(trialsDir,'trial-'+hash+'.json'));
    const {trial_sha256,...content}=trial;
    assert(trial_sha256===hash&&digest(content)===trial_sha256&&
      Array.isArray(trial.samples)&&digest(trial.samples)===trial.samples_sha256,'saved trial receipt is missing or has changed');
    assert(trial.issue_id===task.id&&trial.source_commit===task.source_commit&&trial.patch_sha256===patch.sha256&&
      trial.baseline_build_identity===buildIdentity('baseline')&&
      (trial.strategy?.mode!=='paired'||trial.patched_build_identity===buildIdentity('patched'))&&
      (!trial.assets_sha256||trial.assets_sha256===publicAssetsHash)&&
      (!trial.generator_source||sha256(trial.generator_source)===trial.identity?.generator_sha256)&&
      (!trial.strategy||digest(trial.strategy)===trial.identity?.strategy_sha256),
      'saved trial belongs to another task, patch, strategy or baseline build');
    return trial;
  };
  const selectTrial=async test=>{
    const trial=await loadTrial(test.trial_sha256);
    const available=trial.samples.filter(sample=>sample.retain!==false);
    const selected=test.selected_sample_ids??available.map(sample=>sample.id);
    assert(Array.isArray(selected)&&selected.length>0&&selected.length<=maxDrawSamples-state.attempted&&
      selected.every(id=>available.some(sample=>sample.id===id))&&new Set(selected).size===selected.length,
      'selected samples are absent from the measured trial or exceed the remaining sample budget');
    for(const id of selected){
      const sample=available.find(row=>row.id===id);
      if(!sample.script)continue;
      const pair=trial.results.find(row=>row.test_id===id);
      const measured=pair?.baseline;
      const cpuFailure=measured?.performance_policy?.kind==='cpu_limit_regression_v1'&&
        measured.execution_status==='resource_limit'&&measured.reason==='cpu_limit'&&measured.exit_code===-24;
      for(const {name} of test.observations??sample.observations??[]){
        const item=measured?.measurements?.find(row=>row.name===name);
        const legacy=!measured?.measurements&&sample.observations?.some(row=>row.name===name);
        const fixed=cpuFailure&&pair.patched?.measurements?.find(row=>row.name===name&&row.eligible);
        assert(item?.eligible||legacy||fixed,`sample ${id}: ${name} is not a verified observation; use kf_observe/kf_measure after kf_run and rerun`);
      }
    }
    return {trial,available,selected};
  };
  {
    for(const side of ['baseline','patched']){
      const build=await resolvePublicDrawBuild(context.publicDrawBuilds?.[side]??state.public_builds?.[side],buildIdentity(side));
      assert(build,side+' prebuilt artifacts missing or changed');
      publicBuilds.set(side,build);
    }
  }
  const executeSample=async (layout,test,side,assetsHash,remaining=config.check_remaining_wall_ms,exploration=false)=>{
    const build=publicBuilds.get(side);
    test=performanceDrawTest(test,publicManifest);
    layout.build=build.directory;
    const [execution]=await (services.checks??runChecks)({...config,execution_readonly_build:true,
      execution_build_layout:build.filesystem_layout,check_remaining_wall_ms:remaining},layout,[test],'generated');
    const validation={...await drawTestValidation(execution,test,layout,assetsHash,exploration),
      build_identity:buildIdentity(side),source_commit:task.source_commit};
    return {execution,validation};
  };
  // One Agent work session owns the experiment; recovery can grant one new session.
  try {
    while (pendingReport || (!state.invalid_output && state.attempted_batches < workSessionLimit)) {
      if (!pendingReport && (await context.ledger.remaining(account) === 0 || !(await context.ledger.summary()).remaining)) break;
      const batchDir = path.join(root, 'batch-' + String(state.batches.length + 1).padStart(3, '0'));
      // A batch with an existing journal is recovered only after external review;
      // its old trace remains and the same challenge/account quota is retained.
      const resumeDir = pendingReport; pendingReport = null;
      let attemptDir, layout;
      const setup={compile_count:0,compile_ms:0};
      if (resumeDir) {
        attemptDir = resumeDir;
        layout = Object.fromEntries(['input', 'build', 'tests', 'output', 'state', 'logs', 'source'].map(n => [n, path.join(attemptDir, n)]));
        if(!await exists(layout.source))layout.source=sourceManifest.prepared.baseline;
      } else {
        state.attempted_batches++; await save();
        const attempts = await fs.readdir(root);
        attemptDir = batchDir + '-attempt-' + attempts.filter(n => n.startsWith(path.basename(batchDir))).length;
        const originalSource=sourceManifest.prepared.baseline;
        layout = await layoutFor(attemptDir, originalSource, sourceManifest.prepared.publicDir);
        {
          const previous = state.batches.at(-1);
          if (previous) {
            const previousTests = path.join(previous.attempt_dir,'tests');
            for (const {path:file} of await inventory(previousTests)) {
              if (/^[A-Za-z0-9][A-Za-z0-9_.-]*\.(json|py|tcl|cpp|cxx|brep|draw)$/i.test(file)&&!/^strategy-[a-f0-9]{64}\.(json|tcl)$/.test(file)) {
                await fs.copyFile(path.join(previousTests,file),path.join(layout.tests,file));
              }
            }
          }
          await stageDrawValidator(layout.input,preset);
          layout.build=publicBuilds.get('baseline').directory;
        }
        await stageEvidenceMemory(path.join(layout.input,'memory'),cards);
        {
          const generators=path.join(layout.input,'memory/test-augmenter');
          const index=[];
          for(const {id,generator_sha256} of cards){
            if(!generator_sha256)continue;
            try {
              const code=await readDrawGenerator(config.state_dir,generator_sha256);
              await fs.writeFile(path.join(generators,generator_sha256+'.py'),code);
              index.push(`- ${id}: [generator ${generator_sha256}](${generator_sha256}.py)`);
            } catch(error) {
              if(!['ENOENT',undefined].includes(error.code))throw error;
              index.push(`- ${id}: generator unavailable (${error.code??'asset validation failed'})`);
            }
          }
          if(index.length)await fs.appendFile(path.join(generators,'INDEX.md'),index.join('\n')+'\n');
        }
        await fs.copyFile(patch.path, path.join(layout.input, 'patch.diff'));
      }
      const sampleBudget = maxDrawSamples;
      const publicTests=publicManifest.checkpoints.map(record=>({id:record.checkpoint_id,
        description:`Original issue check (${record.runner??'draw_case_v1'})`,
        input:'public-original/cases/'+record.script,
        inputs:Object.keys(publicManifest.case_files??{}).map(file=>'public-original/'+file),
        criteria:{result_level:originalResultLevel(record),
          expected_assertion_ids:record.expected_assertion_ids??[],expected_failure_lines:record.expected_failure_lines??[],
          stdout_contains:record.stdout_contains??(record.runner==='cpp_case_v1'?['TEST_DONE']:[]),
          expected_baseline_signals:record.expected_baseline_signals??[],qualification_policy:record.qualification_policy??null,
          timeout_seconds:record.timeout_seconds,
          cpu_limit_seconds:record.runner==='cpp_case_v1'?null:Math.max(1,record.timeout_seconds-3)}}));
      const request = { schema_version: 'kernforge.exchange.v1', role: 'test_augmenter',
        mode: patch.empty ? 'reproduction' : 'patch_challenge', issue_id: task.id,
        task: { description: taskData.description, source_commit: task.source_commit, commands: taskData.commands },
        public_tests:publicTests, construct_draw_cases:true, evidence_cards:cards.map(({id})=>({id})),
        draw_strategy:{interface:'kernforge.draw-strategy.v1',max_samples:sampleBudget-state.attempted},
        memory_index:'/workspace/input/memory/INDEX.md',
        public_repair_feedback: await exists(path.join(layout.input,'repair-feedback','INDEX.md')) ? '/workspace/input/repair-feedback/INDEX.md' : null,
        available_trials:await readTrials(),
        previous_feedback: state.batches.map(b=>({validation:b.public_validation,errors:b.errors??[]})),
      };
      const replaying=resumeDir&&state.pending_replay;
      const baselineBuild=publicBuilds.get('baseline');
      const preview=context.fixedV4 ? {publicDir:sourceManifest.prepared.publicDir,cards,
        stateDir:config.state_dir,config:context.fixedV4.config,limit:sampleBudget-state.attempted,inputDir:layout.tests,
        publicOriginal:async ({id,side='both'})=>{
          assert(['B','F','both'].includes(side),'side must be B, F or both');
          const record=publicManifest.checkpoints.find(item=>item.checkpoint_id===id);
          assert(record,'unknown public test ID');
          const commands=taskData.commands.regression.filter(command=>{
            const index=command.argv.indexOf('--checkpoint');
            return index>=0&&command.argv[index+1]===id&&command.argv.includes('/workspace/input/assets/public-original/public_original.py');
          });
          assert(commands.length===1,'public test route is missing or ambiguous');
          const directory=await fs.mkdtemp(path.join(trialsDir,'original-'));
          const results={};
          const publicLogs=path.join(layout.output,'public-original',path.basename(directory));
          await fs.mkdir(publicLogs,{recursive:true});
          for(const key of side==='both'?['baseline','patched']:[side==='B'?'baseline':'patched']){
            try {
            const build=publicBuilds.get(key);
            assert(build,`${key} build unavailable`);
            const source=key==='baseline'?sourceManifest.prepared.baseline:path.join(sourceJob,'repairer-source');
            const target=await layoutFor(path.join(directory,key),source,sourceManifest.prepared.publicDir);
            target.build=build.directory;
            await stageOriginalAliases(target.input,publicManifest,record);
            let command=commands[0];
            if(record.runner==='cpp_case_v1'&&await exists(path.join(preset,'tools/public_original.py'))){
              await fs.copyFile(path.join(preset,'tools/public_original.py'),path.join(target.input,'public_original.py'));
              command={...command,argv:command.argv.map(arg=>arg==='/workspace/input/assets/public-original/public_original.py'?
                '/workspace/input/public_original.py':arg)};
            }
            const [execution]=await (services.checks??runChecks)({...config,execution_readonly_build:true,
              execution_build_layout:build.filesystem_layout},target,[command],'public-original');
            let raw;
            try {raw=JSON.parse(execution.stdout);} catch {raw=null;}
            const valid=raw?.issue_id===task.id&&raw?.checkpoint_id===id;
            const detail=valid?raw.execution??raw.verdict??{}:{};
            const summary=publicOriginalStatus(execution,valid?raw:null,record,key);
            const logName=key+'.json';
            await fs.copyFile(path.join(target.logs,`public-original-${commands[0].id}.json`),path.join(publicLogs,logName));
            const returnCode=detail.return_code??(detail.status==='timeout'?null:execution.exit_code);
            results[key]={...summary,
              elapsed_ms:Number.isFinite(detail.elapsed_seconds)?detail.elapsed_seconds*1000:execution.duration_ms,
              exit_code:returnCode<0?null:returnCode,signal:returnCode<0?-returnCode:execution.signal??null,
              budget_seconds:record.timeout_seconds,
              budget:{wall_seconds:record.timeout_seconds,cpu_seconds:record.runner==='cpp_case_v1'?null:Math.max(1,record.timeout_seconds-3)},
              verdict:raw?.verdict??null,execution:detail,
              log:`/workspace/output/public-original/${path.basename(directory)}/${logName}`,build_identity:buildIdentity(key)};
            } catch(error) {
              results[key]={status:'runner_error',reason:error.message,comparison:'无法核对'};
            }
          }
          return {id,results};
        },
        cpp:async ({source:code})=>{
          assert(typeof code==='string'&&Buffer.byteLength(code)<=65536,'invalid C++ preview source');
          assert(publicBuilds.has('baseline')&&publicBuilds.has('patched'),'paired builds unavailable');
          const directory=await fs.mkdtemp(path.join(trialsDir,'cpp-preview-'));
          const readings={};
          for(const side of ['baseline','patched']){
            const source=side==='baseline'?sourceManifest.prepared.baseline:path.join(sourceJob,'repairer-source');
            const target=await layoutFor(path.join(directory,side),source,sourceManifest.prepared.publicDir);
            await stageDrawValidator(target.input,preset);
            await fs.writeFile(path.join(target.tests,'preview.cpp'),code);
            const test={id:'cpp-preview',cpp:'/workspace/tests/preview.cpp',observations:[],timeout_ms:120000,
              argv:['python','/workspace/input/cpp-probe.py','/workspace/tests/preview.cpp','--manifest',
                '/workspace/input/assets/public-original/manifest.json'],cwd:'tests'};
            const {execution,validation}=await executeSample(target,test,side,null,config.check_remaining_wall_ms,true);
            await writeJson(path.join(directory,side+'-execution.json'),execution,true);
            readings[side]=validation;
          }
          return readings;
        },
        submit:async raw=>{
          const parsed=testResult(raw,{cardIds:cards.map(card=>card.id),caseIds:[]});
          assert(!parsed.invalid_tests?.length,parsed.invalid_tests?.map(row=>row.reason).join('; '));
          assert(parsed.tests.length>0,'no tests submitted');
          const comparisons=[];
          for(const test of parsed.tests){
            if(test.cpp){
              await checkCppSource(layout.tests,test);
              continue;
            }
            assert(test.trial_sha256,'submit a measured trial');
            const {trial,available,selected}=await selectTrial(test);
            for(const id of selected){
              const sample=available.find(row=>row.id===id);
              const result=trial.results.find(row=>row.test_id===id);
              const described=describeDrawSample(sample);
              const basis=test.oracle_rationale?.trim()||described.oracle_rationale?.trim();
              let observations=test.observations??sample.observations;
              if(sample.plan){
                assert(!test.observations,'declarative samples use their saved plan assertions');
                assert(sample.plan.assertions?.length&&basis,'provide declared assertions and their basis');
                observations=result?.baseline?.assertions?.length?result.baseline.assertions:result?.patched?.assertions??[];
              }else assert(observations?.length&&observations.every(row=>row.expected!==undefined)&&
                (test.expected_behavior?.trim()||described.expected_behavior?.trim())&&basis,
                'provide expected values and an independent basis');
              const results=Object.fromEntries(['baseline','patched'].filter(side=>result[side]).map(side=>{
                const {execution_status,geometry_status,reason}=result[side];
                return [side,{execution_status,geometry_status,reason}];
              }));
              const inputDifference=drawInputDifference(result.baseline,result.patched);
              comparisons.push({trial_sha256:trial.trial_sha256,sample_id:id,results,
                ...(inputDifference?{input_difference:inputDifference}:{}),
                comparison:compareDrawExpectations(result,observations,basis,sample.purpose??sample.plan?.purpose)});
            }
          }
          return {ok:true,comparisons};
        },
        inspect:async ({trial_sha256,sample_id,side='baseline'})=>{
          assert(/^[a-f0-9]{64}$/.test(trial_sha256)&&/^[a-f0-9]{64}$/.test(sample_id)&&
            ['baseline','patched'].includes(side),'invalid trial inspection request');
          const trial=await loadTrial(trial_sha256);
          const sample=trial.results.find(row=>row.test_id===sample_id);
          const result=sample?.[side];
          assert(result,'sample or side missing in trial');
          const logs={};
          if(result.artifacts&&result.logs){
            const output=path.join(root,result.artifacts,'output');
            for(const stream of ['stdout','stderr']){
              const match=/^\/workspace\/output\/(draw-probe-[A-Za-z0-9_]+)\/(stdout|stderr)\.log$/.exec(result.logs[stream]);
              if(!match||match[2]!==stream)continue;
              const file=path.join(output,match[1],stream+'.log');
              if(await fs.realpath(file).catch(()=>null)!==file)continue;
              const handle=await fs.open(file,'r');
              try {
                const buffer=Buffer.alloc(16384);
                const size=(await handle.stat()).size;
                const {bytesRead}=await handle.read(buffer,0,buffer.length,Math.max(0,size-buffer.length));
                logs[stream]={tail:buffer.subarray(0,bytesRead).toString(),truncated:size>buffer.length};
              } finally { await handle.close(); }
            }
          }
          return {sample_id,parameters:sample.parameters,result,logs};
        },
        measure:async (samples,_scratch,trialIdentity)=>{
          const assetsHash=publicAssetsHash;
          const trialId=digest(samples);
          const paired=trialIdentity.strategy.mode==='paired';
          assert(!paired||!patch.empty,'paired experiments require a candidate patch');
          const trialRoot=await fs.mkdtemp(path.join(trialsDir,'run-'));
          const results=[];
          const prepared=samples.map(sample=>{
            try {
              const test=drawSampleTest(sample,{},10000,true);
              return {sample,test,budget:performanceDrawTest(test,publicManifest).timeout_ms};
            } catch(error) {
              return {sample,error,budget:0};
            }
          });
          const deadline=Date.now()+prepared.reduce((total,{budget})=>total+budget,0)*(paired?2:1);
          const remaining=()=>Math.min(config.check_remaining_wall_ms(),deadline-Date.now());
          for(const {sample,test,error} of prepared){
            const sampleStarted=performance.now();
            const sampleResult={test_id:sample.id,parameters:sample.parameters??{},purpose:sample.purpose??sample.plan?.purpose,
              ...describeDrawSample(sample)};
            const sides={};
            for(const side of paired?['baseline','patched']:['baseline']){
              if(!error&&remaining()<=0){
                sides[side]={execution_status:'not_run',input_status:'unknown',geometry_status:'unknown',reason:'batch_budget_exhausted'};
                continue;
              }
              try {
                if(error)throw error;
                const source=side==='baseline'?sourceManifest.prepared.baseline:path.join(sourceJob,'repairer-source');
                const directory=path.join(trialRoot,sample.id,side);
                const trial=await layoutFor(directory,source,sourceManifest.prepared.publicDir);
                await stageDrawValidator(trial.input,preset);
                await stageDrawSample(trial.tests,sample,test,layout.tests);
                const {execution,validation}=await executeSample(trial,test,side,assetsHash,remaining,true);
                await writeJson(path.join(directory,'execution.json'),execution??null,true);
                sides[side]={...validation,artifacts:path.relative(root,directory)};
              } catch(error) {
                if(['ENOSPC','EIO','EACCES','EMFILE'].includes(error.code))throw error;
                sides[side]={execution_status:'infrastructure_error',input_status:'unknown',geometry_status:'unknown',reason:error.message};
              }
            }
            const differences=Object.fromEntries((sides.baseline.assertions??[]).flatMap(({name,kind,observed},index)=>{
              const patched=sides.patched?.assertions?.[index]?.observed;
              return Number.isFinite(observed)&&Number.isFinite(patched)
                ? [[name??kind+'#'+(index+1),patched-observed]] : [];
            }));
            const inputDifference=drawInputDifference(sides.baseline,sides.patched);
            results.push({...sampleResult,...sides.baseline,...sides,differences,
              ...(inputDifference?{input_difference:inputDifference}:{}),
              comparison:compareDrawExpectations(sides,sample.observations??sides.baseline.assertions,sample.oracle_rationale??sample.plan?.oracle_rationale,sample.purpose??sample.plan?.purpose),
              elapsed_ms:performance.now()-sampleStarted});
          }
          const content={trial_id:randomUUID(),samples_sha256:trialId,identity:trialIdentity.identity,
            strategy:trialIdentity.strategy,seed:trialIdentity.seed??null,generation_ms:trialIdentity.generation_ms,
            generator_source:trialIdentity.generator??null,samples,results,
            baseline_build_identity:buildIdentity('baseline'),patched_build_identity:paired?buildIdentity('patched'):null,assets_sha256:assetsHash,
            issue_id:task.id,source_commit:task.source_commit,patch_sha256:patch.sha256};
          const trial_sha256=digest(content);
          await writeJson(path.join(trialsDir,'trial-'+trial_sha256+'.json'),{...content,trial_sha256},true,{durable:true});
          return {trial_sha256,results};
        }} : undefined;
      const agent = replaying ? await json(path.join(resumeDir,'agent.json'),32*1024*1024) : await services.invoke({ role: 'test_augmenter', versionDir: context.test_augmenter_bundle_dir,
        config:{...config,execution_build_layout:baselineBuild?.filesystem_layout??'workspace'},layout,
        request, account, limit: spec.budgets.max_model_requests_per_test_augmentation_challenge, preview,
        context });
      if(!replaying)await writeJson(path.join(attemptDir,'agent.json'),agent,true,{durable:true});
      if(replaying)assert(state.pending_replay.agent_sha256===digest(agent),'saved Test Augmenter report changed');
      if (resumeDir) { state.status = 'running'; delete state.error; }
      const budgetEnded = agent.runtime.status === 'budget_exhausted' || await context.ledger.remaining(account) === 0 || !(await context.ledger.summary()).remaining;
      if(agent.runtime.status==='invalid_output'){
        state.invalid_output={attempt_dir:attemptDir,reason:agent.runtime.detail};
        console.warn('Test Augmenter report rejected: '+(agent.runtime.detail??'invalid output'));
        await save();
        break;
      }
      assert(['completed','timeout'].includes(agent.runtime.status) || budgetEnded, 'Test Augmenter execution exception: ' + agent.runtime.status);
      if(!resumeDir&&agent.result){
        state.pending_replay={attempt:path.basename(attemptDir),agent_sha256:digest(agent),setup,
          counters:Object.fromEntries(['attempted','parameter_errors','unknown','invalid'].map(key=>[key,state[key]])),
          assets:state.assets.length,valid:state.valid.length};
        await save();
      }
      if(replaying){
        Object.assign(setup,state.pending_replay.setup);
        Object.assign(state,state.pending_replay.counters);
        state.assets.length=state.pending_replay.assets;
        state.valid.length=state.pending_replay.valid;
      }
      const incompleteWork=agent.runtime.status==='timeout'?'timeout':budgetEnded?'budget_exhausted':null;
      const batch = { setup, ...(incompleteWork?{incomplete_work:incompleteWork}:{}), public_validation:[], invalid_tests: agent.result?.invalid_tests ?? [], summary: agent.result?.summary ?? 'Agent did not submit a report.', findings: [], attempt_dir: attemptDir };
      state.parameter_errors += batch.invalid_tests.length;
      const tests=[];
      batch.strategies=[];
      const generatedSamples=new Map(), discardedSamples=new Set();
      for (const test of agent.result?.tests ?? []) {
        const limit=sampleBudget-state.attempted-tests.length;
        if(test.trial_sha256){
          try{
            assert(limit>0,'saved trials are available only in public DRAW exploration');
            const {trial,available,selected}=await selectTrial(test);
            assert(selected.every(id=>!tests.some(previous=>previous.id===id)),'trial sample is already selected');
            const {id:_id,trial_sha256:_trialHash,selected_sample_ids:_selected,
              ...submission}=test;
            const strategyRecord={trial_sha256:trial.trial_sha256,identity:trial.identity,sample_ids:selected,variant_ids:selected,
              relationship:trial.strategy?.relationship,selection:trial.strategy?.selection};
            if(trial.generator_source){
              const generatorPath=path.join(layout.tests,'trial-generator-'+trial.samples_sha256+'.py');
              await fs.writeFile(generatorPath,trial.generator_source,{flag:'wx'}).catch(async error=>{
                if(error.code!=='EEXIST')throw error;
                assert(await fs.readFile(generatorPath,'utf8')===trial.generator_source,'saved trial generator changed');
              });
              const asset=await putAsset(config.state_dir,{file:generatorPath,run_id:context.job_id,
                issue_id:task.id,source_commit:task.source_commit,kind:'draw_generator',visibility:'development'});
              assert(asset.sha256===trial.identity.generator_sha256,'saved trial generator identity mismatch');
              strategyRecord.generator_asset=asset;
            }
            batch.strategies.push(strategyRecord);
            for(const sampleId of selected){
              const sample=available.find(row=>row.id===sampleId);
              const generated=drawSampleTest(sample,submission,test.timeout_ms);
              await stageDrawSample(layout.tests,sample,generated);
              generatedSamples.set(sample.id,sample);
              tests.push(generated);
              if(test.retain===false)discardedSamples.add(sample.id);
            }
          }catch(error){
            if(['ENOSPC','EIO','EACCES','EMFILE'].includes(error.code))throw error;
            state.parameter_errors++;
            (batch.errors??=[]).push({test_id:test.id,stage:'trial',reason:error.message});
          }
          continue;
        }
        if (!test.strategy && limit>0) { tests.push(test); continue; }
        try {
          assert(test.strategy&&context.fixedV4&&limit>0,'no remaining public strategy samples or unsupported strategy mode');
          const id=path.basename(test.strategy);
          const strategy=await expandDrawStrategy({strategyFile:path.join(layout.tests,id),tests:layout.tests,
            publicDir:sourceManifest.prepared.publicDir,cards,stateDir:config.state_dir,config:context.fixedV4.config,
            limit,receiptFile:path.join(attemptDir,'strategy-'+id)});
          const {identity,samples,generation_ms,relationship,selection}=strategy;
          const strategyRecord={identity,sample_ids:samples.map(sample=>sample.id),variant_ids:samples.filter(sample=>(sample.purpose??sample.plan?.purpose)!=='reproduction').map(sample=>sample.id),generation_ms,relationship,selection};
          assert(samples.every(sample=>!tests.some(previous=>previous.id===sample.id)),'strategy repeats a submitted sample ID');
          const detail=await json(path.join(layout.tests,id));
          if(detail.generator){
            const asset=await putAsset(config.state_dir,{file:path.join(layout.tests,detail.generator),run_id:context.job_id,
              issue_id:task.id,source_commit:task.source_commit,kind:'draw_generator',visibility:'development'});
            assert(asset.sha256===identity.generator_sha256,'generator changed after expansion');
            strategyRecord.generator_asset=asset;
          }
          batch.strategies.push(strategyRecord);
          for(const sample of samples){
            if(!sample.retain)discardedSamples.add(sample.id);
            const {strategy:_,...metadata}=test;
            const generated=drawSampleTest(sample,metadata,test.timeout_ms);
            await stageDrawSample(layout.tests,sample,generated);
            generatedSamples.set(sample.id,sample);
            tests.push(generated);
          }
        } catch(error) {
          if(['ENOSPC','EIO','EACCES','EMFILE'].includes(error.code))throw error;
          state.parameter_errors++;
          (batch.errors??=[]).push({test_id:test.id,stage:'strategy',reason:error.message});
        }
      }
      const testFiles = await inventory(layout.tests);
      const assets = [];
      for (const file of testFiles) assets.push(await putAsset(config.state_dir, { file: path.join(layout.tests, file.path), run_id: context.job_id,
        issue_id: task.id, source_commit: task.source_commit, kind: 'test_asset', visibility: 'development' }));
      state.assets.push(...assets);
      let scriptAssetsHash;
      for (const test of tests) {
        state.attempted++;
        if ((test.card_ids??[]).some(id=>!cards.some(card=>card.id===id)) || test.case_ids?.length) {
          state.parameter_errors++;
          batch.public_validation.push({test_id:test.id,execution_status:'validation_error',input_status:'unknown',geometry_status:'unknown',
            error:'the test cites a case or evidence card outside its selected memory'});
          continue;
        }
        const drawTest=test.plan||test.script||test.cpp;
        if (!drawTest) {
          state.parameter_errors++;
          batch.public_validation.push({test_id:test.id,execution_status:'validation_error',input_status:'unknown',geometry_status:'unknown',
            error:'deliver a declarative plan or measured Tcl script under /workspace/tests'});
          continue;
        }
        const sample=generatedSamples.get(test.id);
        const missingOracle=!test.oracle_rationale?.trim() || !test.expected_behavior?.trim();
        const rowMetadata={test_id:test.id,
          expected_behavior:test.expected_behavior,oracle_rationale:test.oracle_rationale,
          ...(missingOracle?{admission_error:'missing oracle rationale or expected behavior'}:{}),
          ...(sample?{parameters:sample.parameters??{steps:sample.plan.steps,operation:sample.plan.operation},purpose:sample.purpose??sample.plan?.purpose}:{}),
          ...(test.script?{test_kind:'script',script:test.script}:{}),
          ...(test.cpp?{test_kind:'cpp',cpp:test.cpp}:{}),
          ...(test.replaces?{replaces:test.replaces}:{}),
          ...(test.retain===false||discardedSamples.has(test.id)?{freeze_selected:false}:{})};
        let failedSide=null;
        try {
          if(test.cpp) await checkCppSource(layout.tests,test);
          const targetDir=path.join(attemptDir,'replay-'+test.id);
          const replayDir=replaying&&await exists(targetDir)?await fs.mkdtemp(targetDir+'-resume-'):targetDir;
          await fs.mkdir(replayDir,{recursive:true});
          const bundleFile = path.join(replayDir, 'test-bundle.json');
          const files=testFiles.map((file,index)=>({path:file.path,asset:assets[index]}));
          const dependencies_sha256=digest(files.map(({path,asset})=>({path,sha256:asset.sha256})));
          await writeJson(bundleFile, { schema_version: 'kernforge.test-bundle.v2', test, files, dependencies_sha256 }, true);
          const bundleAsset = await putAsset(config.state_dir, { file: bundleFile, run_id: context.job_id, issue_id: task.id, source_commit: task.source_commit, kind: 'test_script_bundle', visibility: 'development' });
          state.assets.push(bundleAsset);
          const outputs = {}, builds = {}, timings = {}, drawReceipts={};
          if(test.script||test.cpp)scriptAssetsHash??=publicAssetsHash;
          for (const side of ['baseline', 'patched']) {
            if (side==='patched' && patch.empty) break;
            failedSide=side;
            const started=performance.now();
            const originalSource=side==='baseline'?sourceManifest.prepared.baseline:path.join(sourceJob,'repairer-source');
            const existing=publicBuilds.get(side);
            const target=await layoutFor(path.join(replayDir,side),originalSource,sourceManifest.prepared.publicDir);
            const file=path.basename(drawTest);
            assert(testFiles.some(row=>row.path===file),'missing submitted DRAW plan or script');
            for(const item of files){
              await fs.mkdir(path.dirname(path.join(target.tests,item.path)),{recursive:true});
              await fs.copyFile(path.join(layout.tests,item.path),path.join(target.tests,item.path));
            }
            await stageDrawValidator(target.input,preset);
            const prepare_ms=performance.now()-started;
            target.build=existing.directory;
            const executeStarted=performance.now();
            const {execution,validation}=await executeSample(target,test,side,test.script||test.cpp?digest({public:scriptAssetsHash,dependencies_sha256}):scriptAssetsHash);
            outputs[side]=execution;
            drawReceipts[side]=validation;
            timings[side]={prepare_ms,compile_count:0,compile_ms:0,
              execute_ms:performance.now()-executeStarted};
            builds[side]={identity:buildIdentity(side),filesystem_layout:publicBuilds.get(side).filesystem_layout,
              reused:Boolean(existing)};
            if (side==='baseline') {
              const validation=drawReceipts.baseline;
              batch.public_validation.push({...rowMetadata,...validation,test_bundle_asset:bundleAsset.asset_id});
              if (test.plan&&!sample&&validation.input_status!=='pass') break;
            }
          }
          failedSide=null;
          const raw = path.join(replayDir, 'raw-replay.json'); await writeJson(raw, { test, outputs, builds,timings }, true);
          let finding = { test_id: test.id, script_sha256: digest({ scripts: testFiles.filter(f => /\.(?:py|mjs|sh|tcl)$/.test(f.path)).map(f => f.sha256).sort(), argv: test.argv.map(arg => arg.startsWith('/workspace/tests/') ? testFiles.find(f => '/workspace/tests/' + f.path === arg)?.sha256 ?? arg : arg) }),
            input_sha256: digest({ original: gate.input_sha256, generated: testFiles.filter(f => !/\.(?:py|mjs|sh|tcl)$/.test(f.path)).map(f => f.sha256).sort() }),
            oracle_id: test.oracle_id ?? 'unapproved', tolerance: test.tolerance ?? null, expected_property: test.expected_behavior,
            finding_type: test.finding_type ?? 'unknown', ...(test.invalid_reason ? { reason: test.invalid_reason } : {}) };
          const evidence = [{ path: raw, sha256: sha256(await fs.readFile(raw)) }];
          const reviewDir = path.join(replayDir, 'review'); await fs.mkdir(reviewDir);
          const receipts={baseline:drawReceipts.baseline,
            patched:drawReceipts.patched??{execution_status:'not_run',input_status:'unknown',geometry_status:'unknown'}};
          {
            const row=batch.public_validation.find(item=>item.test_id===test.id);
            row.patched={...receipts.patched,...(!outputs.patched?{reason:patch.empty?'no_usable_parent_patch':'baseline_validation_incomplete'}:{})};
            const inputDifference=drawInputDifference(row,row.patched);
            if(inputDifference)row.input_difference=inputDifference;
            row.timings=timings;
          }
          if(receipts?.baseline.oracle_sha256) finding=drawFinding(finding,receipts.baseline);
          const verification = missingOracle ? { validation_status: 'unknown', finding_type: 'unknown',
            valid_counterexample: false, reason: 'missing oracle rationale or expected behavior', evidence } : await verifyDrawValidation({finding,receipts,output:reviewDir,task,patch,gate});
          await evidenceFiles(verification.evidence?.length?verification.evidence:evidence);
          const counterexampleKey = digest({ source: task.source_commit, patch: patch.sha256, script: finding.script_sha256, input: finding.input_sha256, oracle: finding.oracle_id, tolerance: finding.tolerance, type: verification.finding_type });
          const record = { public_without_reference:true, validation:receipts, counterexample_key: counterexampleKey, finding, verification, assets: [bundleAsset, ...files.map(file=>file.asset)], bundle_asset: bundleAsset, evidence };
          batch.findings.push(record);
          assert(verification.finding_type !== 'execution_exception', 'Test Augmenter independent replay execution exception');
          if (verification.validation_status === 'unknown') state.unknown++;
          if (verification.validation_status === 'invalid') state.invalid++;
          if (verification.valid_counterexample && !state.valid.some(v => v.counterexample_key === counterexampleKey)) state.valid.push(record);
        } catch (error) {
          if (['ENOSPC','EIO','EACCES','EMFILE'].includes(error.code) || context.remainingWall() <= 0) throw error;
          state.unknown++;
          {
            const row=batch.public_validation.find(item=>item.test_id===test.id);
            const failure={replay_status:'incomplete',failed_side:failedSide,error:error.message};
            const patched={execution_status:failedSide==='patched'?'runtime_error':'not_run',geometry_status:'unknown',reason:error.message};
            if(row) Object.assign(row,failure,{patched:row.patched??patched});
            else batch.public_validation.push({...rowMetadata,execution_status:'infrastructure_error',input_status:'unknown',geometry_status:'unknown',...failure,patched});
          }
          (batch.errors ??= []).push({ test_id: test.id, side:failedSide, reason: error.message });
        }
      }
      if(context.fixedV4){
        state.public_builds={};
        for(const [side,build] of publicBuilds){
          const identity=buildIdentity(side);
          const receipt=await resolvePublicDrawBuild(build,identity);
          assert(receipt,side+' build changed during candidate verification');
          state.public_builds[side]=receipt;
        }
      }
      delete state.pending_replay;
      state.batches.push(batch); await save();
    }
    state.status = testAugmentationOutcome({ valid_count: state.valid.length, target: 1,
      attempted: state.attempted, invalid: state.invalid, parameter_errors: state.parameter_errors });
    if (state.status==='no_counterexample_found_within_budget' &&
        (state.unknown>0 || state.interrupted_attempts?.length))
      state.status='inconclusive_replay_or_oracle';
    if(!state.valid.length&&state.batches.at(-1)?.incomplete_work)state.status=state.batches.at(-1).incomplete_work;
    if(state.invalid_output&&!state.valid.length)state.status='invalid_output';
    const receipt = { schema_version: 'kernforge.test_augmentation-receipt.v2', identity_sha256: identity, challenge_id: context.job_id, issue_id: task.id, source_commit: task.source_commit,
      patch_sha256: patch.sha256, status: state.status, target: 1, valid_count: state.valid.length,
      attempted: state.attempted, invalid_count: state.invalid, parameter_error_count: state.parameter_errors,
      unknown_count: state.unknown, replay_error_count:state.batches.reduce((count,b)=>count+(b.errors?.length??0),0),
      validity_assessment: state.unknown ? 'inconclusive_tests_present' : 'bounded_exploration', model_requests: context.ledger.used(account),
      exploration_batches: state.batches.length, test_augmenter_bundle_sha256: bundleHash,
      artifacts_complete: true, public_without_reference:true, semantic_memory_enabled: false, ...state };
    await writeJson(resultFile, receipt, true,{durable:true}); await save(); return receipt;
  } catch (error) { if (context.remainingWall() <= 0) error = new Error('round_wall_budget_exhausted'); state.status = 'execution_exception'; state.error = error.message; await save(); throw error; }
}
