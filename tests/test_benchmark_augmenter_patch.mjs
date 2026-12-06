import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {applyReference} from '../scripts/experiments/benchmark_augmenter/apply_reference.mjs';

test('reference patch changes a source nested in an unrelated Git worktree', async()=>{
  const root=await fs.mkdtemp(path.join(os.tmpdir(),'augment-patch-'));
  try{
    execFileSync('git',['init','-q',root]);
    const baseline=path.join(root,'baseline'), target=path.join(root,'nested','target');
    await fs.mkdir(baseline,{recursive:true}); await fs.mkdir(target,{recursive:true});
    await fs.writeFile(path.join(baseline,'a.txt'),'before\n');
    await fs.writeFile(path.join(target,'a.txt'),'before\n');
    const patch=path.join(root,'fix.patch');
    await fs.writeFile(patch,'diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-before\n+after\n');
    await applyReference(baseline,target,patch);
    assert.equal(await fs.readFile(path.join(target,'a.txt'),'utf8'),'after\n');
    assert.equal(await fs.readFile(path.join(baseline,'a.txt'),'utf8'),'before\n');
  }finally{await fs.rm(root,{recursive:true,force:true});}
});
