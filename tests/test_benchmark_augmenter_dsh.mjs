import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {invokeFullDsh} from '../scripts/experiments/benchmark_augmenter/full_dsh.mjs';

for(const runner of ['draw_case_v1','cpp_case_v1']) test(`headless DSH delivers ${runner} prompts through the scoped gateway`, {timeout:90000}, async()=>{
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'augment-dsh-'));
  const nested=path.join(dir,'long-experiment-directory-name'.repeat(4));
  const layout=Object.fromEntries(['source','input','build','tests','output','state','logs'].map(n=>[n,path.join(nested,n)]));
  for(const p of Object.values(layout))await fs.mkdir(p,{recursive:true});
  const requests=[];
  await fs.mkdir(path.join(layout.input,'assets/public-original'),{recursive:true});
  await fs.writeFile(path.join(layout.input,'assets/public-original/manifest.json'),JSON.stringify({checkpoints:[{checkpoint_id:'original',runner}]}));
  const server=http.createServer((req,res)=>{
    let body=''; req.on('data',chunk=>body+=chunk);
    req.on('end',()=>requests.push(body));
    req.on('end',()=>{
      res.writeHead(200,{'content-type':'text/event-stream'});
      for(const event of [
        {type:'message_start',message:{id:'msg_fake',type:'message',role:'assistant',model:'deepseek-flash',content:[],stop_reason:null,usage:{input_tokens:1,output_tokens:0}}},
        {type:'content_block_start',index:0,content_block:{type:'text',text:''}},
        {type:'content_block_delta',index:0,delta:{type:'text_delta',text:'No sample is available.'}},
        {type:'content_block_stop',index:0},
        {type:'message_delta',delta:{stop_reason:'end_turn',stop_sequence:null},usage:{output_tokens:5}},
        {type:'message_stop'},
      ])res.write(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`);
      res.end();
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const grant={base_url:`http://127.0.0.1:${server.address().port}/anthropic`,api_key:'fixture',remaining:1};
  const config={conda_prefix:process.env.CONDA_PREFIX??'/home/wz/anaconda3/envs/consisqa',node_binary:process.execPath,bwrap_binary:'/usr/bin/bwrap',
    dsh_runtime_root:path.resolve('runtime/dsh'),model:{name:'deepseek-flash'},forward_env:[],budget:{max_output_tokens:4096},execution_build_layout:'workspace'};
  const context={round:1,job_id:'fixture',remainingWall:()=>75,ledger:{remaining:async()=>1},
    gateway:{grant:async()=>grant,revoke:()=>{}}};
  const preview={submit:async()=>({ok:true}),inspect:async()=>({}),measure:async()=>({results:[]})};
  try{
    const response=await invokeFullDsh({versionDir:path.resolve('../kernforge/presets/test_augmenter-sdk-minimal'),
      config,layout,request:{public_tests:[{id:'original'}]},account:'fixture',limit:1,context,preview});
    assert.equal(response.runtime.status,'invalid_output',response.runtime.detail);
    assert.ok((await fs.readFile(path.join(layout.logs,'events.jsonl'),'utf8')).includes('"type":"final"'));
    assert.equal(JSON.parse(await fs.readFile(path.join(layout.input,'request.json'),'utf8')).public_tests[0].id,'original');
    assert.ok(requests.some(body=>body.includes('public-original.py original --side B')));
    assert.ok(requests.some(body=>body.includes('public-original.py original --side both')));
    assert.ok(requests.some(body=>body.includes(runner==='cpp_case_v1'?'preview-cpp.py':'preview-draw-strategy.py')));
    if(runner==='cpp_case_v1')assert.ok(requests.some(body=>body.includes('at most 12 observations')&&
      body.includes('preview-cpp.py --check /workspace/output/result.json')));
  }finally{
    await new Promise(resolve=>server.close(resolve));
    await fs.rm(dir,{recursive:true,force:true});
  }
});
