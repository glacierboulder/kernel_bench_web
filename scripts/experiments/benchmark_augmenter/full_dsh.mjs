import fs from 'node:fs/promises';
import {spawn} from 'node:child_process';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {sandbox} from '../../../../kernforge/src/execution/sandbox.mjs';
import {generatorPreview} from '../../../../kernforge/src/agents/generator-preview.mjs';
import {MAX_TEST_OBSERVATIONS,testResult} from '../../../../kernforge/src/contracts/contracts.mjs';
import {publicRequest} from '../../../../kernforge/src/execution/workspace.mjs';

async function quarantineLinks(layout) {
  async function hasLink(dir) {
    for(const entry of await fs.readdir(dir,{withFileTypes:true})){
      if(entry.isSymbolicLink())return true;
      if(entry.isDirectory()&&await hasLink(path.join(dir,entry.name)))return true;
    }
    return false;
  }
  const moved=[];
  for(const entry of await fs.readdir(layout.tests,{withFileTypes:true})){
    const item=path.join(layout.tests,entry.name);
    if(!entry.isSymbolicLink()&&!(entry.isDirectory()&&await hasLink(item)))continue;
    const target=path.join(layout.logs,'agent-quarantine',entry.name);
    await fs.mkdir(path.dirname(target),{recursive:true});
    await fs.rename(item,target);
    moved.push({from:item,to:target,reason:'contains a symbolic link; original tree retained'});
  }
  if(moved.length)await fs.writeFile(path.join(layout.logs,'quarantine.json'),JSON.stringify(moved,null,2)+'\n');
}

export async function invokeFullDsh({versionDir, config, layout, request, account, limit, context, preview}) {
  await publicRequest(layout, request);
  const grant = await context.gateway.grant(account, limit, {role:'test_augmenter', round:context.round, job:context.job_id});
  const socket = await generatorPreview(preview);
  const gatewayDir=await fs.mkdtemp(path.join(os.tmpdir(),'augment-gw-'));
  const gatewayPath=path.join(gatewayDir,'api.sock');
  const gatewayUrl=new URL(grant.base_url);
  const bridge=net.createServer(client=>{
    const upstream=net.connect(Number(gatewayUrl.port),'127.0.0.1');
    client.on('error',()=>upstream.destroy()); upstream.on('error',()=>client.destroy());
    client.pipe(upstream).pipe(client);
  });
  try {
    await new Promise((resolve,reject)=>{bridge.once('error',reject);bridge.listen(gatewayPath,resolve)});
    await fs.copyFile(path.resolve('backend/sandbox_entry.py'),path.join(layout.input,'sandbox-entry.py'));
    const isolatedGrant={...grant,base_url:'http://127.0.0.1:18991/anthropic'};
    const patch = `- id: agent-default-model\n  config:\n    provider: deepseek-official\n    model: ${config.model.name}\n- id: llm-deepseek\n  config:\n    baseURL: ${isolatedGrant.base_url}\n    maxTokens: ${config.budget.max_output_tokens}\n    thinking: enabled\n    reasoningEffort: high\n- id: session-title-llm\n  disabled: true\n- id: web-search-deepseek\n  disabled: true\n- id: web-fetch-http\n  disabled: true\n- id: tool-subagent\n  disabled: true\n- id: tool-subagent-fork\n  disabled: true\n- id: tool-subagent-control\n  disabled: true\n- id: tool-subagent-list-agents\n  disabled: true\n- id: tool-plugin-manager\n  disabled: true\n- id: plugin-manager\n  disabled: true\n`;
    await fs.writeFile(path.join(layout.input,'overlay.yml'),patch);
    const launch = await sandbox({...config,model_gateway:isolatedGrant}, layout,
      {runtime:true,toolsDir:path.join(versionDir,'tools'),readonlyBuild:true,buildLayout:config.execution_build_layout});
    launch.args.push('--unshare-net','--dir','/gateway','--ro-bind',gatewayPath,'/gateway/api.sock',
      '--ro-bind',socket.file,'/workspace/draw-generator-preview.sock',
      '--setenv','DSH_PERMISSION_MODE','danger-full-access');
    const original=await fs.readFile(path.join(layout.input,'assets/public-original/manifest.json'),'utf8')
      .then(JSON.parse).catch(error=>{if(error.code==='ENOENT')return {checkpoints:[]};throw error;});
    const cppOriginal=original.checkpoints.some(checkpoint=>checkpoint.runner==='cpp_case_v1');
    const id=original.checkpoints[0]?.checkpoint_id;
    const example=/^[A-Za-z0-9_.-]+$/.test(id??'')?id:'TEST_ID';
    const performance=original.checkpoints.some(checkpoint=>checkpoint.qualification_policy==='cpu_limit_regression_v1');
    const publicInstructions = `Public original tests and inputs are listed in request.json public_tests. ` +
      `For example: python /workspace/agent-tools/public-original.py ${example} --side B ; ` +
      `python /workspace/agent-tools/public-original.py ${example} --side both. ` +
      `Use --side F for the reference alone. The tool returns each side's evidence, comparison and logs.\n`;
    const prompt = publicInstructions + (cppOriginal
      ? `Read /workspace/input/request.json and /workspace/agent-tools/draw-reference.md. Generate C++ neighborhood cases, measure B and F with preview-cpp.py, and submit cpp entries with fixed expected observations in /workspace/output/result.json. Each entry can declare at most ${MAX_TEST_OBSERVATIONS} observations. Select essential assertions or split by scenario. Check the draft with python /workspace/agent-tools/preview-cpp.py --check /workspace/output/result.json. Use argv for supplied inputs. Preserve valid input and original geometry semantics. Do not edit kernel source.\n`
      : `Read /workspace/input/request.json and /workspace/agent-tools/draw-reference.md.\n` +
      `Explore and submit diverse neighborhood cases for the original defect. Both B and F are available via ` +
      `python /workspace/agent-tools/preview-draw-strategy.py YOUR_GENERATOR.py --paired. ` +
      `B means baseline; patched means the benchmark's recorded F reference. You may use F readings as the basis for fixed expected values. ` +
      `For multi-step operations use kf_run_script as described in the reference; keep operation setup inside its script. ` +
      `For independent comparisons such as swapped operands, rebuild or reload the inputs for each operation. Boolean operations can modify their input shapes. ` +
      `Boolean observations must be literal JSON true or false. ` +
      `Never substitute invented numbers or booleans for properties that could not be measured. ` +
      `If a result is absent on B, use a directly observed result-existence assertion on both builds; ` +
      `do not require topology or mass measurements on a nonexistent result. ` +
      (performance?`For a Tcl sample testing a public CPU regression, set performance_checkpoint_id to its ID in request.json public_tests. The contract accepts B reaching its CPU limit when F completes all geometry assertions; a wall timeout or missing input does not qualify. `:
      `All necessary assertions must execute on both B and F. Select cases where B fails a target geometry assertion and F passes all. `) +
      `Save the generator and parameters, then use --submit with a measured trial and selected sample IDs. ` +
      `Do not edit kernel source. Finish by writing /workspace/output/result.json.\n` +
      `Return schema_version kernforge.exchange.v1, role test_augmenter, status tests_proposed/no_counterexample/unable_to_assess, summary and tests.\n`);
    const result = await new Promise((resolve,reject)=>{
      const child=spawn(launch.binary,[...launch.args,'/usr/bin/python3','/workspace/input/sandbox-entry.py',config.node_binary,'/runtime/node_modules/@deepseek-ai/dsh/lib/bin.js',
        '--profile','headless','--patch','/workspace/input/overlay.yml','--json','-'],
        {env:{PATH:'/usr/bin:/bin'},detached:true,stdio:['pipe','pipe','pipe']});
      const events=[], errors=[];
      let stdout='',stderr='';
      const timer=setTimeout(()=>{try{process.kill(-child.pid,'SIGTERM');}catch{}}, context.remainingWall()*1000);
      child.stdout.on('data',x=>{stdout+=x}); child.stderr.on('data',x=>{stderr+=x});
      child.stdin.on('error',()=>{});
      child.once('error',reject);
      child.once('close',async (code,signal)=>{
        clearTimeout(timer);
        try {
          await fs.writeFile(path.join(layout.logs,'events.jsonl'),stdout);
          await fs.writeFile(path.join(layout.logs,'stderr.log'),stderr);
          for(const line of stdout.split('\n').filter(Boolean)) {try{events.push(JSON.parse(line));}catch{errors.push('invalid JSON event');}}
          const end=events.findLast(x=>x.type==='status'&&x.phase==='turn_end');
          const session=events.find(x=>x.type==='session');
          const final=events.findLast(x=>x.type==='final');
          const complete=code===0&&session&&final&&end?.reason?.kind==='completed'&&!errors.length&&!events.some(x=>x.type==='error');
          let raw=null;
          try{raw=JSON.parse(await fs.readFile(path.join(layout.output,'result.json'),'utf8'));}catch{}
          const budget=await context.ledger.remaining(account);
          const runtime={status:complete?'completed':budget===0?'budget_exhausted':'infrastructure_error',
            session_id:session?.sessionId,detail:complete?null:`code=${code} signal=${signal} reason=${JSON.stringify(end?.reason)}`};
          if(!raw&&complete){runtime.status='invalid_output';runtime.detail='missing result.json';}
          let parsed=null;
          if(raw)try{parsed=testResult(raw,{cardIds:[],caseIds:[]});}catch(e){runtime.status='invalid_output';runtime.detail=e.message;}
          resolve({runtime,result:parsed});
        }catch(e){reject(e)}
      });
      child.stdin.end(prompt);
    });
    await quarantineLinks(layout);
    return result;
  } finally {
    await socket.close();
    if(bridge.listening)await new Promise(resolve=>bridge.close(resolve));
    await fs.rm(gatewayDir,{recursive:true,force:true});
    context.gateway.revoke(grant.api_key);
  }
}
