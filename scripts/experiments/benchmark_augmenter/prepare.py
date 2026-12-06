#!/usr/bin/env python3
"""Freeze the catalog draw and prepare eligible single-issue authoring inputs."""
import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KF = ROOT.parent / 'kernforge'
BENCH = ROOT / 'benchmarks/occt'
sys.path.insert(0, str(KF / 'scripts/benchmark'))
spec = importlib.util.spec_from_file_location('dataset', KF / 'scripts/benchmark/prepare-dataset.py')
dataset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dataset)
sys.path.insert(0, str(ROOT))
from backend import catalog, occt_runtime
from freeze_selection import selection


def toolchain_limit(group, bundle):
    source = bundle['sources'][group['source_id']]
    profile = json.loads((BENCH / 'toolchains' / (source['toolchain'] + '.json')).read_text())
    return profile['compiler_jobs_max']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--seed', required=True, type=int)
    parser.add_argument('--count', type=int, default=8)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    tools = root / 'augmenter-bundle'
    shutil.copytree(KF / 'presets/test_augmenter-sdk-minimal', tools)
    with (tools / 'tools/draw-checks.tcl').open('a') as out:
        out.write('\n' + (Path(__file__).with_name('extra_draw_checks.tcl')).read_text())
    reference = tools / 'tools/draw-reference.md'
    text = reference.read_text()
    text = text.replace('an independent basis and replay remain necessary',
                        'a documented basis and replay remain necessary; a measured F value is an allowed basis')
    text = text.replace('with an independent expectation', 'with a fixed expectation from an existing oracle, a mathematical relation, or a measured F value')
    text = text.replace('state the independent public geometry', 'state the mathematical, existing-test, or measured F basis')
    text = text.replace('Reference builds, private replay results and hidden checks are unavailable.',
                        'The paired build is the official F reference. Existing neighborhood tests are in /workspace/input/assets/existing-neighborhood/.')
    text += ('\nFor multi-step geometry operations use kf_run_script RESULT {OPERANDS...} {DRAW commands}. '
             'Put the complete operation setup and execution inside its script argument so precondition checks cannot alter it. '
             'kf_run_script checks and records each input B-Rep before the operation. '
             'Boolean observations must be JSON true or false, not Tcl numeric 0 or 1.\n')
    reference.write_text(text)
    files = [*sorted((KF / 'src').rglob('*.mjs')), *sorted((KF / 'src').rglob('*.py')),
             ROOT / 'runtime/dsh/package-lock.json', ROOT / 'backend/sandbox_entry.py']
    versions = {str(file): hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    (root / 'dependencies.json').write_text(json.dumps(versions, indent=2) + '\n')
    raw = (BENCH / 'catalog.json').read_bytes()
    catalog_json = json.loads(raw)
    candidates, ordering = selection(catalog_json, BENCH, args.seed)
    receipt = {'seed': args.seed, 'catalog_sha256': hashlib.sha256(raw).hexdigest(),
               'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
               'python_version': sys.version,
               'candidates': candidates, 'random_order': ordering}
    (root / 'selection.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n')
    bundle = catalog.validate_bundle(BENCH)
    refs = {(r['id'], r['version']): r for r in catalog_json['issues']}
    repositories = [ROOT.parent / 'OCCT'] + sorted((KF / '.kernforge/source-repositories').glob('*'))
    patches = list((BENCH / 'evaluation/provenance').rglob('*.patch'))
    by_hash = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in patches}
    decisions, selected = [], []
    for item in ordering:
        group = bundle['groups'][(item['id'], item['version'])]
        source = bundle['sources'][group['source_id']]
        suite = bundle['suites'][(group['evaluation_suite']['id'], group['evaluation_suite']['version'])]
        row = {'group': group['id'], 'issue': item['issue_id']}
        try:
            if occt_runtime.configuration(BENCH, suite) is None:
                raise ValueError('no compatible locked runtime')
            source_file = BENCH / source['provenance']
            provenance = json.loads(source_file.read_text())
            issue_source = BENCH / 'evaluation/provenance/single20' / item['issue_id'] / 'source.json'
            if issue_source.is_file():
                detail = json.loads(issue_source.read_text())
                if detail.get('source_commit') == source['commit']:
                    source_file, provenance = issue_source, detail
            patch_hash = (provenance.get('reference_patch_sha256') or provenance.get('reference_sha256')
                          or (provenance.get('reference') or {}).get('patch_sha256'))
            patch = by_hash.get(patch_hash)
            if patch is None:
                raise ValueError('reference patch with matching recorded hash unavailable')
            repository = next((p for p in repositories if p.is_dir() and subprocess.run(
                ['git', '--no-replace-objects', '-C', str(p), 'cat-file', '-e', source['commit'] + '^{commit}'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0), None)
            if repository is None:
                raise ValueError('locked source commit unavailable in local repositories')
            task_id, task_file, task, toolchain = dataset._export_public_task(
                group, bundle, catalog, refs, repository, Path('/home/wz/anaconda3/envs/consisqa'),
                root, ROOT, compiler_jobs=min(2, toolchain_limit(group, bundle)))
            build_args = task['commands']['build'][0]['argv']
            for index, value in enumerate(build_args):
                if not value.startswith('BENCH_CMAKE='):
                    continue
                cmake = value.split('=', 1)[1]
                asset = next((a for a in task['public_assets'] if Path(a['destination']).name == cmake), None)
                if asset:
                    build_args[index] = 'BENCH_CMAKE=/workspace/input/assets/' + asset['destination']
            for checkpoint in suite['checkpoints']:
                if checkpoint['category'] != 'neighborhood':
                    continue
                source_case = BENCH / checkpoint['case']
                dest = root / 'public' / task_id / 'existing-neighborhood' / checkpoint['case']
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_case, dest)
                task['public_assets'].append({'source': str(dest), 'destination': 'existing-neighborhood/' + checkpoint['case']})
            for support in suite.get('support_files', []):
                src = BENCH / support
                dest = root / 'public' / task_id / 'existing-neighborhood' / support
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                task['public_assets'].append({'source': str(dest), 'destination': 'existing-neighborhood/' + support})
            task['description'] += '\nExisting neighborhood tests are in /workspace/input/assets/existing-neighborhood/.\n'
            task_file.write_text(json.dumps(task, indent=2, ensure_ascii=False) + '\n')
            reference = root / 'references' / (task_id + '.patch')
            reference.parent.mkdir(exist_ok=True)
            shutil.copy2(patch, reference)
            row.update(status='selected', task_file=str(task_file), reference=str(reference),
                       reference_sha256=patch_hash, source_provenance=str(source_file),
                       task_sha256=hashlib.sha256(task_file.read_bytes()).hexdigest(),
                       public_assets={a['destination']: hashlib.sha256(Path(a['source']).read_bytes()).hexdigest()
                                      for a in task['public_assets']})
            selected.append(row)
        except (ValueError, FileNotFoundError, KeyError) as exc:
            row.update(status='incompatible', reason=str(exc))
        decisions.append(row)
        (root / 'preflight.json').write_text(json.dumps({'decisions': decisions, 'selected': selected}, indent=2, ensure_ascii=False) + '\n')
        if len(selected) == args.count:
            break
    print(json.dumps({'selected': len(selected), 'examined': len(decisions), 'root': str(root)}))


if __name__ == '__main__':
    main()
