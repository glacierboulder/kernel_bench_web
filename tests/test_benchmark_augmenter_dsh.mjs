import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {invokeFullDsh} from '../augmenter/runtime/full_dsh.mjs';
import {SCHEMA} from '../augmenter/runtime/contracts.mjs';

function recordedAnswer(runner) {
  const cpp=runner==='cpp_case_v1';
  const file=cpp?'/workspace/tests/edges.cpp':'/workspace/tests/edges.tcl';
  const source=cpp?'int main(){return 0;}\n':'puts "test"\n';
  // Test transport and schema acceptance. Geometry validation has its own fixture.
  const answer={schema_version:SCHEMA,role:'test_augmenter',status:'tests_proposed',summary:'Check edge count.',
    tests:[{id:'edges',[cpp?'cpp':'script']:file,timeout_ms:12000,observations:[{name:'edges',expected:12}],
      oracle_rationale:'The input is a box.',expected_behavior:'Twelve edges.'}]};
  return [{file_path:file,content:source},{file_path:'/workspace/output/result.json',content:JSON.stringify(answer)}];
}

for(const runner of ['draw_case_v1','cpp_case_v1']) for(const submit of [false,true])
test(`headless DSH ${runner} ${submit?'writes a candidate':'rejects a missing result'} through the scoped gateway`, {timeout:90000}, async()=>{
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'augment-dsh-'));
  const nested=path.join(dir,'long-experiment-directory-name'.repeat(4));
  const layout=Object.fromEntries(['source','input','build','tests','output','state','logs'].map(n=>[n,path.join(nested,n)]));
  for(const p of Object.values(layout))await fs.mkdir(p,{recursive:true});
  const requests=[];
  const writes=submit?recordedAnswer(runner):[];
  await fs.mkdir(path.join(layout.input,'assets/public-original'),{recursive:true});
  await fs.writeFile(path.join(layout.input,'assets/public-original/manifest.json'),JSON.stringify({checkpoints:[{checkpoint_id:'original',runner}]}));
  const server=http.createServer((req,res)=>{
    let body=''; req.on('data',chunk=>body+=chunk);
    req.on('end',()=>requests.push(body));
    req.on('end',()=>{
      const write=writes[requests.length-1];
      const part=write?{type:'tool_use',id:'write_'+requests.length,name:'write',input:{}}:{type:'text',text:''};
      const delta=write?{type:'input_json_delta',partial_json:JSON.stringify(write)}:
        {type:'text_delta',text:submit?'Saved the candidate.':'No sample is available.'};
      res.writeHead(200,{'content-type':'text/event-stream'});
      for(const event of [
        {type:'message_start',message:{id:'msg_fake',type:'message',role:'assistant',model:'deepseek-flash',content:[],stop_reason:null,usage:{input_tokens:1,output_tokens:0}}},
        {type:'content_block_start',index:0,content_block:part},
        {type:'content_block_delta',index:0,delta},
        {type:'content_block_stop',index:0},
        {type:'message_delta',delta:{stop_reason:write?'tool_use':'end_turn',stop_sequence:null},usage:{output_tokens:5}},
        {type:'message_stop'},
      ])res.write(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`);
      res.end();
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const limit=writes.length+1;
  const grant={base_url:`http://127.0.0.1:${server.address().port}/anthropic`,api_key:'fixture',remaining:limit};
  const config={conda_prefix:process.env.CONDA_PREFIX,node_binary:process.execPath,bwrap_binary:'/usr/bin/bwrap',
    dsh_runtime_root:path.resolve('runtime/dsh'),model:{name:'deepseek-flash'},forward_env:[],budget:{max_output_tokens:4096},execution_build_layout:'workspace'};
  const context={round:1,job_id:'fixture',remainingWall:()=>75,ledger:{remaining:async()=>1},
    gateway:{grant:async()=>grant,revoke:()=>{}}};
  const preview={submit:async()=>({ok:true}),inspect:async()=>({}),measure:async()=>({results:[]})};
  try{
    const response=await invokeFullDsh({versionDir:path.resolve('augmenter/preset'),
      config,layout,request:{public_tests:[{id:'original'}]},account:'fixture',limit,context,preview});
    assert.equal(response.runtime.status,submit?'completed':'invalid_output',response.runtime.detail);
    if(submit){
      assert.deepEqual(response.result.tests.map(test=>test.id),['edges']);
      assert.equal(await fs.readFile(path.join(layout.tests,path.basename(writes[0].file_path)),'utf8'),writes[0].content);
    }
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
