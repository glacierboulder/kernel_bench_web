import fs from 'node:fs/promises';
import path from 'node:path';
import {assert,inventory,json,sha256,writeJson} from '../../../../kernforge/src/io.mjs';
import {digest} from '../../../../kernforge/src/campaign-support/evidence.mjs';
import {layoutFor} from '../../../../kernforge/src/execution/workspace.mjs';
import {runChecks} from '../../../../kernforge/src/execution/checks.mjs';
import {stageDrawValidator,drawTestValidation,performanceDrawTest} from '../../../../kernforge/src/campaign-support/draw-validation.mjs';

const [candidate,source,build,publicDir,bundle,output]=process.argv.slice(2).map(x=>path.resolve(x));
const testBundle=await json(path.join(candidate,'test-bundle.json'));
const layout=await layoutFor(output,source,publicDir);
layout.build=build;
await stageDrawValidator(layout.input,bundle);
for(const file of testBundle.files){
  assert(!path.isAbsolute(file.path)&&!file.path.split('/').includes('..'),'invalid file path');
  const bytes=await fs.readFile(path.join(candidate,'tests',file.path));
  assert(sha256(bytes)===file.asset.sha256,'candidate file hash mismatch');
  const dst=path.join(layout.tests,file.path);
  await fs.mkdir(path.dirname(dst),{recursive:true});
  await fs.writeFile(dst,bytes);
}
const config={conda_prefix:process.env.CONDA_PREFIX??'/home/wz/anaconda3/envs/consisqa',bwrap_binary:'/usr/bin/bwrap',
  execution_readonly_build:true,generated_test_timeout_ms:120000};
const manifest=await json(path.join(publicDir,'assets/public-original/manifest.json'));
const test=performanceDrawTest(testBundle.test,manifest);
const [execution]=await runChecks(config,layout,[test],'generated');
const dependencies_sha256=digest(testBundle.files.map(({path,asset})=>({path,sha256:asset.sha256})));
const assetsHash=testBundle.test.script||testBundle.test.cpp?
  digest({public:digest(await inventory(path.join(publicDir,'assets'))),dependencies_sha256}):null;
const validation=await drawTestValidation(execution,test,layout,assetsHash);
await writeJson(path.join(output,'candidate-check.json'),validation,true,{durable:true});
console.log(JSON.stringify({execution_status:validation.execution_status,input_status:validation.input_status,
  geometry_status:validation.geometry_status,assertions:validation.assertions}));
