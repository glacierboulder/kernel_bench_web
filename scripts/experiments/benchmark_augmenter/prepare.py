#!/usr/bin/env python3
"""Freeze the catalog draw and prepare eligible single-issue authoring inputs."""
import argparse
import hashlib
import importlib.util
import json
import os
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


def git_object(repository, revision):
    if not repository.is_dir():
        return None
    result = subprocess.run(
        ['git', '--no-replace-objects', '-C', str(repository), 'rev-parse', '--verify', revision],
        capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def resolve_reference(provenance, patches, repositories, baseline, baseline_repository):
    reference = provenance.get('reference') or {}
    patch_hash = (provenance.get('reference_patch_sha256') or provenance.get('reference_sha256')
                  or reference.get('patch_sha256') or reference.get('reference_patch_sha256'))
    if patch_hash in patches:
        return patches[patch_hash].read_bytes(), {'kind': 'recorded_patch'}
    commit = reference.get('source_commit') or reference.get('commit') or provenance.get('F')
    if not commit or commit == baseline:
        raise ValueError('no matching reference patch or distinct recorded F commit')
    for repository in repositories:
        if git_object(repository, commit + '^{commit}') != commit:
            continue
        tree = git_object(repository, commit + '^{tree}')
        if reference.get('git_tree', tree) != tree:
            raise ValueError('recorded F tree does not match the local commit')
        if baseline_repository is None:
            continue
        objects = subprocess.check_output(
            ['git', '-C', str(baseline_repository), 'rev-parse', '--path-format=absolute', '--git-path', 'objects'],
            text=True).strip()
        delta = subprocess.check_output([
            'git', '--no-replace-objects', '-C', str(repository), 'diff', '--binary',
            '--no-ext-diff', '--no-textconv', '--no-renames', baseline, commit, '--'],
            env={**os.environ, 'GIT_ALTERNATE_OBJECT_DIRECTORIES': objects})
        if not delta:
            raise ValueError('recorded B and F trees are identical')
        return delta, {'kind': 'recorded_commit', 'commit': commit, 'tree': tree,
                       'repository': str(repository), 'provenance_kind': reference.get('kind'),
                       'recorded_patch_sha256': patch_hash}
    raise ValueError('recorded F commit or locked B unavailable locally: ' + commit)


def upstream_patch(candidates, repository, baseline):
    applicable = [row for row in candidates if row.get('apply_check') == 'applies' and row.get('baseline') == baseline]
    preferred = [row for row in applicable if row.get('baseline_is_parent')] or applicable
    if len(preferred) != 1:
        raise ValueError('upstream repair candidate is missing or ambiguous')
    candidate = preferred[0]
    commit = candidate['commit']
    git = ['git', '--no-replace-objects', '-C', str(repository)]
    parents = subprocess.check_output([*git, 'show', '-s', '--format=%P', commit], text=True).split()
    if parents != candidate['parents'] or len(parents) != 1:
        raise ValueError('upstream repair commit parent changed')
    delta = subprocess.check_output([*git, 'diff', '--no-ext-diff', '--no-textconv',
                                     '--no-renames', '--binary', parents[0], commit, '--'])
    if not delta or b'\nGIT binary patch\n' in delta:
        raise ValueError('upstream repair delta is empty or needs a binary patch adapter')
    return delta, {'kind': 'upstream_candidate', 'commit': commit, 'parent': parents[0],
                   'subject': candidate['subject']}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--seed', required=True, type=int)
    parser.add_argument('--count', type=int, default=8)
    parser.add_argument('--upstream-candidates', type=Path, help='stage audited upstream deltas for B/F qualification')
    args = parser.parse_args()
    candidates_to_qualify = (json.loads(args.upstream_candidates.read_text())['candidates']
                             if args.upstream_candidates else {})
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
                        'The paired build is the benchmark’s recorded F reference. Existing neighborhood tests are in /workspace/input/assets/existing-neighborhood/.')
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
            runtime = occt_runtime.configuration(BENCH, suite)
            if runtime is None:
                originals = [cp for cp in suite['checkpoints'] if cp['category'] == 'original']
                if not originals or any(cp['runner'] != 'draw_case_v1' for cp in originals):
                    row['runtime_blocker'] = 'original checkpoint needs a non-DRAW adapter'
                elif any(not (cp.get('runner_options', {}).get('expected_assertion_ids')
                              or cp.get('runner_options', {}).get('expected_failure_lines')) for cp in originals):
                    row['runtime_blocker'] = 'original DRAW checkpoint lacks an explicit geometry verdict contract'
            source_file = BENCH / source['provenance']
            provenance = json.loads(source_file.read_text())
            issue_source = BENCH / 'evaluation/provenance/single20' / item['issue_id'] / 'source.json'
            if issue_source.is_file():
                detail = json.loads(issue_source.read_text())
                if detail.get('source_commit') == source['commit']:
                    source_file, provenance = issue_source, detail
            repository = next((p for p in repositories if git_object(p, source['commit'] + '^{commit}')
                               == source['commit']), None)
            if repository is None:
                row['source_blocker'] = 'locked source commit unavailable in local repositories'
            try:
                patch, reference_source = resolve_reference(provenance, by_hash, repositories, source['commit'], repository)
                row['reference_source'] = reference_source
            except ValueError as exc:
                row['reference_blocker'] = str(exc)
                if not (row.get('runtime_blocker') or row.get('source_blocker')) and item['issue_id'] in candidates_to_qualify:
                    try:
                        patch, reference_source = upstream_patch(
                            candidates_to_qualify[item['issue_id']], repositories[0], source['commit'])
                        row.update(reference_source=reference_source, qualification_required=True)
                        del row['reference_blocker']
                    except ValueError as candidate_error:
                        row['upstream_blocker'] = str(candidate_error)
            blockers = [row[key] for key in ('runtime_blocker', 'source_blocker', 'reference_blocker') if key in row]
            if blockers:
                raise ValueError('; '.join(blockers))
            task_id, task_file, task, toolchain = dataset._export_public_task(
                group, bundle, catalog, refs, repository, Path('/home/wz/anaconda3/envs/consisqa'),
                root, ROOT, compiler_jobs=min(1, toolchain_limit(group, bundle)))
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
            reference.write_bytes(patch)
            row.update(status='selected', task_file=str(task_file), reference=str(reference),
                       reference_sha256=hashlib.sha256(patch).hexdigest(), source_provenance=str(source_file),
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
