import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {assert,command,json,sha256,writeJson} from './io.mjs';
import {comparable,eligible as admitted} from './admission.mjs';

// Replay the frozen files in clean workspaces after the generation session.
// This stage uses no model service, including when it runs independently in tests.
export async function replayCandidates({result,caseDir,manifest,builds,bundle,stateDir}){
  const sourceJob=path.join(caseDir,'source-job');
  const eligible=[], inputDifferences=[], replayDifferences=[];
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
    const bundlePath=path.join(stateDir,'assets/sha256',assetId.slice(7));
    const bytes=await fs.readFile(bundlePath);
    assert(sha256(bytes)===assetId.slice(7),'candidate bundle changed');
    await fs.writeFile(path.join(target,'test-bundle.json'),bytes);
    const testBundle=JSON.parse(bytes);
    for(const file of testBundle.files){
      assert(!path.isAbsolute(file.path)&&!file.path.split('/').includes('..'),'invalid candidate path');
      const asset=path.join(stateDir,file.asset.path);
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
      const output=await fs.mkdtemp(path.join(target,'independent-'+side+'-'));
      const replay=await command([process.execPath,fileURLToPath(new URL('./check_candidate.mjs',import.meta.url)),
        target,source,builds[side].directory,path.join(caseDir,'candidate-assets/public'),
        path.join(caseDir,'candidate-assets'),output],{timeoutMs:180000});
      if(replay.status==='exited'&&replay.exit_code===0)checks[side]=await json(path.join(output,'candidate-check.json'));
      else checks[side]={execution_status:'infrastructure_error',reason:replay.stderr};
    }
    await writeJson(path.join(target,'independent-replay.json'),checks,false,{durable:true});
    const identityKeys=['input_sha256','script_sha256','oracle_sha256','validator_sha256','manifest_sha256'];
    const independent={...checks.baseline,patched:checks.patched};
    const changed=identityKeys.filter(key=>checks.baseline[key]!==row[key]||checks.patched[key]!==row[key]);
    if(comparable(independent)&&!changed.length&&
       independent.geometry_status===row.geometry_status&&independent.patched.geometry_status===row.patched.geometry_status){
      replayedPairs++;
      if(admitted(row)&&admitted(independent))independentlyReplayed.push(row);
    }else{
      replayDifferences.push({test_id:row.test_id,changed,
        baseline:checks.baseline.execution_status,patched:checks.patched.execution_status});
    }
  }
  return {candidate_count:independentlyReplayed.length,paired_replay_count:replayedPairs,
    ...(inputDifferences.length?{input_differences:inputDifferences}:{}),
    ...(replayDifferences.length?{replay_differences:replayDifferences}:{}),
    candidates:independentlyReplayed};
}
