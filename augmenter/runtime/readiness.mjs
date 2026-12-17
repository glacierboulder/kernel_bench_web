import fs from 'node:fs/promises';
import path from 'node:path';
import {assert, inventory, copyTree, json, relative} from './io.mjs';
import {digest} from './evidence.mjs';
import {runChecks} from './checks.mjs';
import {layoutFor} from './workspace.mjs';

// Only used before a successful build receipt exists. Keep a valid incremental
// build after a timeout, but never reuse a partially copied input directory.
export async function openBuildLayout(dir, source, publicDir) {
  const stat = await fs.lstat(dir).catch(error => {
    if (error.code !== 'ENOENT') throw error;
    return null;
  });
  if (stat) {
    assert(stat.isDirectory(), 'invalid build directory: ' + dir);
    const names = ['input', 'build', 'tests', 'output', 'state', 'logs'];
    const dirs = new Set((await fs.readdir(dir, {withFileTypes:true})).filter(d => d.isDirectory()).map(d => d.name));
    const layout = {source, ...Object.fromEntries(names.map(name => [name, path.join(dir, name)]))};
    if (names.every(name => dirs.has(name)) &&
        digest(await inventory(layout.input)) === digest(await inventory(publicDir))) {
      const previous = path.join(layout.logs, 'build-build.json');
      await fs.rename(previous, previous + '.attempt-' + Date.now()).catch(error => {
        if (error.code !== 'ENOENT') throw error;
      });
      return layout;
    }
    await fs.rename(dir, dir + '.incomplete-' + Date.now());
  }
  return layoutFor(dir, source, publicDir);
}

export async function checkPublicInput(prepared, original, expected) {
  const assets = await inventory(path.join(prepared.publicDir, 'assets'));
  assert(digest(assets) === digest(prepared.public_assets), 'prepared public assets changed');
  const files = new Map(assets.map(asset => [asset.path, asset.sha256]));
  assert(files.size === Object.keys(expected).length &&
    assets.every(asset => expected[asset.path] === asset.sha256), 'public assets differ from preflight');
  assert(original.checkpoints?.length && original.case_files, 'missing public original checkpoints');
  for (const [name, hash] of Object.entries(original.case_files)) {
    assert(files.get('public-original/' + name) === hash, 'public case hash mismatch: ' + name);
  }
  for (const record of original.checkpoints) {
    for (const file of [record.script, ...(record.inputs ?? [])]) {
      assert(original.case_files['cases/' + relative(file)], 'missing public original file: ' + file);
    }
  }
}

// Use exactly the generated-test compiler, libraries and input handling, but
// never submit a sample or interpret this smoke check as a geometry verdict.
export async function startPublicCppBuild({root, config, build, source, bundle, publicDir}) {
  const directory = await fs.mkdtemp(path.join(root, 'cpp-startup-'));
  const layout = {source, build:build.directory};
  for (const name of ['input', 'tests', 'output', 'state', 'logs']) {
    layout[name] = path.join(directory, name);
    await fs.mkdir(layout[name]);
  }
  await copyTree(path.join(publicDir, 'assets/public-original'), path.join(layout.input, 'original'));
  await fs.copyFile(path.join(bundle, 'tools/cpp-probe.py'), path.join(layout.input, 'cpp-probe.py'));
  // Old WOK headers require feature macros declared by the public reproducer.
  const original = path.join(layout.input, 'original');
  const manifest = await json(path.join(original, 'manifest.json'));
  const record = manifest.checkpoints.find(cp => cp.runner === 'cpp_case_v1');
  const script = await fs.readFile(path.join(original, 'cases', relative(record.script)), 'utf8');
  const flags = script.match(/^#define[ \t]+(?:HAVE_IOSTREAM|HAVE_FSTREAM|HAVE_LIMITS_H|HAVE_IOMANIP|CSFDB)[ \t]*$/gm) ?? [];
  await fs.writeFile(path.join(layout.tests, 'startup.cxx'), flags.join('\n') + '\n' +
    '#include <climits>\n#include <Standard.hxx>\n#include <cstdio>\nint main(){std::puts("KF_CPP_INPUT_VALID true\\nKF_CPP_COMPLETE");}\n');
  const [row] = await runChecks({...config, execution_readonly_build:true}, layout, [{
    id:'public-cpp-startup', cwd:'build', timeout_ms:120000, argv:[
      'python', '/workspace/input/cpp-probe.py', '/workspace/tests/startup.cxx',
      '--manifest', '/workspace/input/original/manifest.json',
    ],
  }], 'generated');
  assert(row?.observation === 'exit_zero', 'C++ startup failed: ' + (row?.stderr || row?.status).slice(-1600));
}
