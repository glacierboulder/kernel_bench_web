import fs from 'node:fs/promises';
import path from 'node:path';
import {assert, json, sha256, writeJson} from './io.mjs';
import {digest, exists} from './evidence.mjs';
import {testResult} from './contracts.mjs';
import {runExtension} from './extensions.mjs';

export const maxDrawSamples = 10;
const schema = 'kernforge.draw-strategy.v1';
const filename = /^[A-Za-z0-9][A-Za-z0-9_.-]*$/;

async function readDrawInput(directory, name) {
  assert(typeof name==='string'&&filename.test(name)&&/\.(brep|draw)$/i.test(name),
    'DRAW input must be a .brep or .draw file directly under /workspace/tests');
  const file=path.join(directory,name);
  assert((await fs.lstat(file)).isFile(),'DRAW input must be a regular file: '+name);
  return fs.readFile(file);
}

export async function readDrawGenerator(stateDir, reference) {
  assert(typeof reference === 'string' && /^[a-f0-9]{64}$/.test(reference), 'generator card is absent or has no validated asset');
  const file = path.join(stateDir, 'assets', 'sha256', reference);
  const stat=await fs.lstat(file);
  assert(stat.isFile() && stat.size<=32*1024, 'invalid archived generator asset');
  const code = await fs.readFile(file, 'utf8');
  assert(sha256(code) === reference, 'generator asset version mismatch');
  return code;
}

export async function expandDrawStrategy({strategyFile, tests, inputDir=tests, publicDir, cards, stateDir, config, limit, receiptFile}) {
  const started = performance.now();
  const strategy = await json(strategyFile, 64 * 1024);
  const tcl = strategy.kind === 'tcl';
  assert(strategy.mode===undefined||['baseline','paired'].includes(strategy.mode), 'experiment mode must be baseline or paired');
  if (strategy.max_samples !== undefined) {
    assert(Number.isSafeInteger(strategy.max_samples) && strategy.max_samples >= 1 && strategy.max_samples <= limit,
      'strategy max_samples exceeds the remaining sample budget');
    limit = strategy.max_samples;
  }
  const {seed_plan, sampling_seed, relationship, selection, parameters, variants, sweep, generator, generator_card} = strategy;
  assert(strategy.schema_version === schema && (tcl ? seed_plan === undefined && typeof generator === 'string' :
    typeof seed_plan === 'string' && filename.test(seed_plan)) &&
    Number.isSafeInteger(sampling_seed) && typeof relationship === 'string' && relationship.trim() &&
    typeof selection === 'string' && selection.trim() &&
    (strategy.repeat_measurement===undefined||typeof strategy.repeat_measurement==='boolean'),
    'strategy needs a seed plan, sampling seed, preserved relationship and selection rule');
  assert([variants, sweep, generator, generator_card].filter(value=>value!==undefined).length === 1,
    'choose built-in variants, a sweep, a generator file or a selected generator card');
  const seed = tcl ? null : await json(path.join(tests, seed_plan), 64 * 1024);
  let public_sha256 = null;
  if (seed) {
    const asset = seed.seed?.id;
    assert(['analytic','public_asset','public_original'].includes(seed.seed?.kind) &&
      typeof asset === 'string' && asset.split('/').every(part=>filename.test(part)),
      'strategy seed must identify an analytic template or public asset');
    if(seed.seed.kind!=='analytic'){
      const assets = path.join(publicDir, 'assets');
      const file = path.join(assets, asset);
      assert((await fs.lstat(file)).isFile() && await fs.realpath(file) === path.join(await fs.realpath(assets), asset),
        'strategy seed asset is outside the public inputs');
      public_sha256 = sha256(await fs.readFile(file));
    }
  }
  let code;
  if (generator !== undefined) {
    assert(typeof generator === 'string' && filename.test(generator) && generator.endsWith('.py'), 'generator must be a local Python file');
    const file = path.join(tests, generator);
    const stat = await fs.lstat(file);
    assert(stat.isFile() && stat.size <= 32 * 1024, 'invalid generator file');
    code = await fs.readFile(file, 'utf8');
  } else if (generator_card !== undefined) {
    code=await readDrawGenerator(stateDir,cards.find(card=>card.id===generator_card)?.generator_sha256);
  }
  const identity = {interface:schema,strategy_sha256:digest(strategy),seed_sha256:digest(seed),public_sha256,
    generator_sha256:code===undefined?null:sha256(code),sampling_seed,limit};
  if (receiptFile && await exists(receiptFile)) {
    const saved = await json(receiptFile);
    assert(digest(saved.identity)===digest(identity) && digest(saved.samples)===saved.samples_sha256, 'saved strategy expansion changed');
    return saved;
  }
  assert(limit>=1,'strategy exceeds the remaining sample budget');
  let automatic;
  if(sweep!==undefined){
    const {step,axis,start,end,count,control}=sweep;
    assert(Number.isSafeInteger(step)&&step>=0&&['x','y','z'].includes(axis)&&
      ['translate','ttranslate'].includes(seed.steps?.[step]?.command),'sweep must target a translation axis');
    assert([start,end].every(Number.isFinite)&&(control===undefined||Number.isFinite(control))&&start<end&&
      Number.isSafeInteger(count)&&count>=2&&count+(control===undefined?0:1)<=limit&&
      (control===undefined||control<start||control>end),'invalid sweep range, sample count or control');
    const arg=['x','y','z'].indexOf(axis);
    const variant=(value,purpose)=>({purpose,edits:[{step,arg,value}]});
    automatic=[...Array.from({length:count},(_,i)=>variant(i===count-1?end:start+(end-start)*i/(count-1),'regression')),
      ...(control===undefined?[]:[variant(control,'protection')])];
  }
  const rows = code === undefined ? automatic??variants : await runExtension({
    code,input:{seed,parameters:parameters??{},sampling_seed,max_samples:limit},capabilities:[],allowedCapabilities:[],config,
  });
  assert(Array.isArray(rows) && rows.length > 0 && rows.length <= limit, 'strategy exceeds available sample count or yielded no samples');
  const samples = tcl ? await Promise.all(rows.map(async row=>{
    const {script,parameters,observations,expected_behavior,oracle_rationale,performance_checkpoint_id,
      input_files=[],purpose='regression',retain=true}=row;
    assert(typeof script==='string' && script.trim() && Buffer.byteLength(script)<=32*1024 &&
      parameters && typeof parameters==='object' && !Array.isArray(parameters) &&
      Buffer.byteLength(JSON.stringify(parameters))<=4096 && typeof retain==='boolean' &&
      ['reproduction','regression','protection'].includes(purpose)&&
      (performance_checkpoint_id===undefined||purpose!=='protection'),'invalid generated Tcl sample');
    assert(Array.isArray(input_files)&&new Set(input_files).size===input_files.length,'DRAW input_files must list distinct filenames');
    const inputs=await Promise.all(input_files.map(async name=>({name,sha256:sha256(await readDrawInput(inputDir,name))})));
    const sample={script,parameters,observations,expected_behavior,oracle_rationale,purpose,retain,
      ...(inputs.length?{input_files:inputs}:{}),
      ...(performance_checkpoint_id===undefined?{}:{performance_checkpoint_id})};
    const id=digest({identity,sample});
    drawSampleTest({...sample,id}, {}, 10000, true);
    return {...sample,id};
  })) : rows.map(row=>{
    const {edits=[],steps,operation,coverage,purpose,retain=true,assertions,preconditions}=row;
    const structural=steps!==undefined||operation!==undefined;
    assert(typeof retain==='boolean','strategy retain must be a boolean');
    assert((structural||Object.hasOwn(row,'edits'))&&Array.isArray(edits)&&edits.length<=48, 'invalid strategy edits');
    assert(structural
      ? code!==undefined&&typeof coverage==='string'&&coverage.trim()&&coverage.length<=2000
      : coverage===undefined,'structural variants require a Python generator and a coverage rationale');
    assert(steps===undefined||(Array.isArray(steps)&&steps.length>0&&steps.length<=48&&!edits.length),
      'replacement steps must be a nonempty construction without numeric edits');
    assert(operation===undefined||(operation&&typeof operation==='object'&&!Array.isArray(operation)),
      'replacement operation must be a declarative operation object');
    assert(['reproduction','regression','protection'].includes(purpose), 'invalid strategy sample purpose');
    const plan = structuredClone(seed);
    plan.purpose = purpose;
    if(steps!==undefined)plan.steps=steps;
    if(operation!==undefined)plan.operation=operation;
    if(coverage!==undefined)plan.coverage=coverage;
    const targets = new Set();
    for (const {step,arg,value} of edits) {
      const target = plan.steps?.[step]?.args;
      assert(Number.isSafeInteger(step) && step>=0 && Number.isSafeInteger(arg) && arg>=0 &&
        Array.isArray(target) && typeof target[arg]==='number' && Number.isFinite(value) && !targets.has(step+':'+arg),
        'edit must target a unique numeric construction argument');
      targets.add(step+':'+arg);
      target[arg] = value;
    }
    if(purpose!=='reproduction'&&code!==undefined)assert(digest(plan.steps)!==digest(seed.steps)||digest(plan.operation??null)!==digest(seed.operation??null),
      'generator variant must change a construction argument, sequence or operation');
    if(assertions!==undefined)plan.assertions=assertions;
    if(preconditions!==undefined)plan.preconditions=preconditions;
    return {id:digest({identity,plan}),plan,edits,retain};
  });
  assert(new Set(samples.map(row=>row.id)).size===samples.length, 'strategy contains duplicate samples');
  const receipt = {identity,relationship,selection,samples,samples_sha256:digest(samples),generation_ms:performance.now()-started};
  if(receiptFile)await writeJson(receiptFile,receipt,true,{durable:true});
  return receipt;
}

export async function previewDrawStrategy({strategy,seed,generator},options) {
  assert(strategy && (strategy.kind==='tcl'||typeof strategy.seed_plan==='string'&&filename.test(strategy.seed_plan)),
    'strategy needs a sibling seed plan filename');
  const tests=await fs.mkdtemp(path.join(options.scratch,'preview-'));
  try {
    if(strategy.generator!==undefined){
      assert(typeof strategy.generator==='string'&&filename.test(strategy.generator)&&strategy.generator.endsWith('.py')&&
        typeof generator==='string'&&Buffer.byteLength(generator)<=32*1024,'invalid generator file');
      await fs.writeFile(path.join(tests,strategy.generator),generator,{flag:'wx'});
    }
    const strategyFile=path.join(tests,'strategy-input');
    await writeJson(strategyFile,strategy,true);
    if(strategy.kind!=='tcl')await writeJson(path.join(tests,strategy.seed_plan),seed,true);
    const {identity,samples,samples_sha256,generation_ms}=await expandDrawStrategy({...options,tests,strategyFile});
    const generatorSource=generator??(strategy.generator_card
      ?await readDrawGenerator(options.stateDir,options.cards.find(card=>card.id===strategy.generator_card)?.generator_sha256)
      :null);
    const measured=options.measure
      ?await options.measure(samples,tests,{identity,samples_sha256,strategy,seed,generator:generatorSource,generation_ms})
      :null;
    const measurement=Array.isArray(measured)?{results:measured}:measured??{};
    return {identity,...(options.measure?{samples_sha256,...measurement}:{samples})};
  }finally{await fs.rm(tests,{recursive:true,force:true});}
}

export function describeDrawSample(sample) {
  const assertions=sample.plan?.assertions??[];
  return {
    expected_behavior:sample.expected_behavior??assertions.map(({kind,entity,expected,tolerance})=>
      `${kind}${entity?`(${entity})`:''}${expected===undefined?'':'='+JSON.stringify(expected)}${tolerance===undefined?'':` ± ${tolerance}`}`).join('; '),
    oracle_rationale:sample.oracle_rationale??assertions.map(row=>row.basis).filter(Boolean).join(' '),
    measurement:sample.plan
      ?{kind:'declarative',preconditions:sample.plan.preconditions,assertions:sample.plan.assertions}
      :{kind:'tcl',script_sha256:sha256(sample.script),observations:sample.observations},
  };
}

export function drawSampleTest(sample, submission, timeout_ms, exploration=false) {
  const {id,plan,script,observations,expected_behavior,oracle_rationale}=sample;
  const file='/workspace/tests/strategy-'+id+(plan?'.json':'.tcl');
  if(plan){
    const described=describeDrawSample(sample);
    return {...submission,id,timeout_ms,plan:file,cwd:'build',argv:['python','/workspace/input/validate-draw.py',file],
      expected_behavior:submission.expected_behavior?.trim()?submission.expected_behavior:described.expected_behavior,
      oracle_rationale:submission.oracle_rationale?.trim()?submission.oracle_rationale:described.oracle_rationale};
  }
  const row={...submission,id,timeout_ms,script:file,performance_checkpoint_id:sample.performance_checkpoint_id,
    observations:submission.observations??observations??[],
    expected_behavior:submission.expected_behavior?.trim()||expected_behavior,
    oracle_rationale:submission.oracle_rationale?.trim()||oracle_rationale};
  const report=testResult({schema_version:'kernforge.exchange.v1',role:'test_augmenter',status:'tests_proposed',
    summary:'Generated Tcl sample',tests:[row]}, {cardIds:row.card_ids??[],caseIds:row.case_ids??[],exploration});
  assert(report.tests.length===1,report.invalid_tests?.[0]?.reason??'invalid generated Tcl sample');
  return {...report.tests[0],...(sample.input_files?{input_files:sample.input_files}:{})};
}

export async function stageDrawSample(tests,sample,test,inputDir=tests) {
  for(const {name,sha256:expected} of sample.input_files??[]){
    const bytes=await readDrawInput(inputDir,name);
    assert(sha256(bytes)===expected,'DRAW input changed since the batch was generated: '+name);
    if(inputDir!==tests)await fs.writeFile(path.join(tests,name),bytes,{flag:'wx'});
  }
  const file=path.join(tests,path.basename(test.plan??test.script));
  const content=sample.plan?JSON.stringify(sample.plan,null,2)+'\n':sample.script;
  if(await exists(file)){
    const current=await fs.readFile(file,'utf8');
    assert(sample.plan?digest(JSON.parse(current))===digest(sample.plan):current===content,'expanded sample file changed');
  }else await fs.writeFile(file,content,{flag:'wx'});
}
