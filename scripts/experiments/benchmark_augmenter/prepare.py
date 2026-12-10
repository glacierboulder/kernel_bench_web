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
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KF = Path(os.environ.get('KERNFORGE_ROOT', ROOT.parent / 'kernforge')).resolve()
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


def stage_existing(task, source, destination, asset_path):
    existing = next((item for item in task['public_assets'] if item['destination'] == asset_path), None)
    if existing:
        if Path(existing['source']).read_bytes() != source.read_bytes():
            raise ValueError('conflicting existing neighborhood asset: ' + asset_path)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.read_bytes() != source.read_bytes():
        raise ValueError('conflicting existing neighborhood file: ' + asset_path)
    if not destination.exists():
        shutil.copy2(source, destination)
    task['public_assets'].append({'source': str(destination), 'destination': asset_path})


def filter_issue_order(ordering, requested):
    requested = list(requested)
    if not requested:
        raise ValueError('issue list is empty')
    if len(requested) != len(set(requested)):
        raise ValueError('issue list contains duplicates')
    missing = set(requested) - {row['issue_id'] for row in ordering}
    if missing:
        raise ValueError('unknown single-issue IDs: ' + ', '.join(sorted(missing)))
    selected = set(requested)
    return [row for row in ordering if row['issue_id'] in selected]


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


def recorded_issue_reference(issue, repository, baseline):
    matrix_path = BENCH / 'provenance/evidence10/coverage_matrix.json'
    if issue.startswith('mantis-') and matrix_path.is_file():
        rows = json.loads(matrix_path.read_text())['rows']
        rows = [r for r in rows if r['canonical_issue'] == issue.replace('-', ':', 1)
                and r['category'] == 'original' and r['accepted_expected_verdict'] is True]
        bs = {(r['source_commit'], r['source_git_tree']) for r in rows
              if r['binary_role'] == 'B' and r['observed_status'] == 'geometry_fail'}
        fs = {(r['source_commit'], r['source_git_tree']) for r in rows
              if r['binary_role'] == 'F' and r['observed_status'] == 'geometry_pass'}
        if rows:
            if len(bs) != 1 or len(fs) != 1 or next(iter(bs))[0] != baseline:
                raise ValueError('recorded issue B/F matrix is ambiguous or does not match the locked baseline')
            b_commit, b_tree = next(iter(bs))
            f_commit, f_tree = next(iter(fs))
            if git_object(repository, b_commit + '^{tree}') != b_tree:
                raise ValueError('recorded issue B tree does not match the local commit')
            delta, provenance = resolve_reference(
                {'reference': {'commit': f_commit, 'git_tree': f_tree, 'kind': 'recorded B/F matrix'}},
                {}, [repository], baseline, repository)
            provenance['evidence'] = str(matrix_path)
            return delta, provenance
    paths = {
        'occt-544': BENCH / 'evaluation/provenance/occt-544/reference.patch',
        'occt-23612': BENCH / 'evaluation/provenance/geometry-928/reference.patch',
        'occt-25237': BENCH / 'evaluation/provenance/geometry-25237/reference.patch',
        'occt-28366': BENCH / 'evaluation/provenance/geometry-28366/reference.patch',
        **{'occt-github-' + number: BENCH / ('evaluation/provenance/geometry-' + number + '/reference.patch')
           for number in ('1501', '1550', '1587', '1601', '1610')},
        'occt-24161': ROOT / 'research/occt-authoring-20261114/mantis-24161/reference.patch',
        'occt-github-1701': ROOT / 'research/occt-authoring-20261114/github-1701/reference-commit.patch',
    }
    patch = paths.get(issue)
    if patch is None:
        raise ValueError('no recorded issue reference')
    with tempfile.TemporaryDirectory(prefix='reference-check-') as folder:
        env = {**os.environ, 'GIT_INDEX_FILE': str(Path(folder) / 'index')}
        git = ['git', '--no-replace-objects', '-C', str(repository)]
        subprocess.run([*git, 'read-tree', baseline], env=env, check=True, capture_output=True)
        subprocess.run([*git, 'apply', '--cached', '--check', str(patch)], env=env, check=True, capture_output=True)
    return patch.read_bytes(), {'kind': 'recorded_issue_patch', 'path': str(patch)}


def prepare_tools(tools):
    shutil.copytree(KF / 'presets/test_augmenter-sdk-minimal', tools)
    shutil.copy2(KF / 'scripts/benchmark/public_original.py', tools / 'tools/public_original.py')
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
    return subprocess.check_output([
        'node', '--input-type=module', '-e',
        'import {pathToFileURL} from "node:url";'
        'const {inventory,sha256}=await import(pathToFileURL(process.argv[1]));'
        'console.log(sha256(JSON.stringify(await inventory(process.argv[2]))));',
        str(KF / 'src/io.mjs'), str(tools),
    ], text=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--seed', required=True, type=int)
    parser.add_argument('--count', type=int, default=8)
    parser.add_argument('--issues-file', type=Path, help='limit preflight to one issue ID per line; # starts a comment')
    parser.add_argument('--upstream-candidates', type=Path, help='stage audited upstream deltas for B/F qualification')
    args = parser.parse_args()
    candidates_to_qualify = (json.loads(args.upstream_candidates.read_text())['candidates']
                             if args.upstream_candidates else {})
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    bundle_sha256 = prepare_tools(root / 'augmenter-bundle')
    (root / 'bundle-sha256.json').write_text(json.dumps({'sha256': bundle_sha256}, indent=2) + '\n')
    files = [*sorted((KF / 'src').rglob('*.mjs')), *sorted((KF / 'src').rglob('*.py')),
             ROOT / 'runtime/dsh/package-lock.json', ROOT / 'backend/sandbox_entry.py']
    versions = {str(file): hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    (root / 'dependencies.json').write_text(json.dumps(versions, indent=2) + '\n')
    raw = (BENCH / 'catalog.json').read_bytes()
    catalog_json = json.loads(raw)
    candidates, ordering = selection(catalog_json, BENCH, args.seed)
    issue_ids = None
    if args.issues_file:
        issue_ids = [line.partition('#')[0].strip() for line in args.issues_file.read_text().splitlines()]
        issue_ids = [issue for issue in issue_ids if issue]
        try:
            ordering = filter_issue_order(ordering, issue_ids)
        except ValueError as exc:
            parser.error(str(exc))
    receipt = {'seed': args.seed, 'catalog_sha256': hashlib.sha256(raw).hexdigest(),
               'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
               'python_version': sys.version, 'issue_filter': issue_ids,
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
                if not originals or any(cp['runner'] not in ('draw_case_v1', 'cpp_case_v1') for cp in originals):
                    row['runtime_blocker'] = 'original checkpoint needs a non-DRAW adapter'
                elif any(cp['runner'] == 'draw_case_v1' and not (cp.get('runner_options', {}).get('expected_assertion_ids')
                              or cp.get('runner_options', {}).get('expected_failure_lines')
                              or cp.get('runner_options', {}).get('expected_baseline_signals')) for cp in originals):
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
                source_id = source['source_id']
                helper = ('prepare_single20_source.py' if source_id.startswith('occt-single20-') else
                          'prepare_additional_source.py' if source_id.startswith(
                              ('occt23612-derived-', 'occt33570-derived-', 'oce013-authoring-b-',
                               'occt801-1163-b-', 'occt75-32929-b-')) else None)
                if helper:
                    candidate = root / 'source-repositories' / source_id
                    command = [sys.executable, str(ROOT / 'scripts' / helper), source_id,
                               '--upstream-repo', str(repositories[0]), '--destination', str(candidate)]
                    if helper == 'prepare_single20_source.py':
                        command.extend(['--bundle', str(BENCH)])
                    result = subprocess.run(command, capture_output=True, text=True)
                    if result.returncode == 0 and git_object(candidate, source['commit'] + '^{commit}') == source['commit']:
                        repository = candidate
                        repositories.append(candidate)
                    else:
                        row['source_reconstruction_error'] = result.stderr[-2000:]
            if repository is None:
                row['source_blocker'] = 'locked source commit unavailable in local repositories'
            try:
                patch, reference_source = resolve_reference(provenance, by_hash, repositories, source['commit'], repository)
                row['reference_source'] = reference_source
            except ValueError as exc:
                row['reference_blocker'] = str(exc)
                if repository is not None:
                    try:
                        patch, reference_source = recorded_issue_reference(item['issue_id'], repository, source['commit'])
                        row.update(reference_source=reference_source, qualification_required=True)
                        del row['reference_blocker']
                    except (ValueError, OSError, subprocess.SubprocessError):
                        pass
                if item['issue_id'] == 'occt-github-1163' and repository is not None and row.get('reference_blocker'):
                    try:
                        evidence = json.loads((BENCH / 'evaluation/provenance/authoring-fillet-20261112/occt-github-1163/source.json').read_text())
                        patch, reference_source = resolve_reference({'F': evidence['F_official_commit']}, by_hash,
                                                                    repositories, source['commit'], repository)
                        row.update(reference_source=reference_source, qualification_required=True)
                        del row['reference_blocker']
                    except (ValueError, OSError, subprocess.SubprocessError) as reference_error:
                        row['reference_blocker'] = str(reference_error)
                if item['issue_id'] in {'occt-github-1371', 'occt-github-1702'} and repository is not None and row.get('reference_blocker'):
                    try:
                        evidence = json.loads((BENCH / 'evaluation/provenance/authoring-fillet-20261112/occt-github-1371/source.json').read_text())
                        reference_repo = root / 'source-repositories' / 'occt1371-reference'
                        if not reference_repo.exists():
                            helper_spec = importlib.util.spec_from_file_location('additional_source', ROOT / 'scripts/prepare_additional_source.py')
                            helper_module = importlib.util.module_from_spec(helper_spec)
                            helper_spec.loader.exec_module(helper_module)
                            helper_module.prepare_shared_reference(reference_repo, 'github-1371/occt1371-source.bundle', evidence['F_derived_commit'])
                        if reference_repo not in repositories:
                            repositories.append(reference_repo)
                        patch, reference_source = resolve_reference({'F': evidence['F_derived_commit']}, by_hash,
                                                                    repositories, source['commit'], repository)
                        row.update(reference_source=reference_source, qualification_required=True)
                        del row['reference_blocker']
                    except (ValueError, OSError, subprocess.SubprocessError) as reference_error:
                        row['reference_blocker'] = str(reference_error)
                shared_reference_issues = {'occt-24811', 'occt-25242', 'occt-25385', 'occt-25781',
                                           'occt-25890-section', 'occt-25952-bopcurves', 'occt-29028', 'occt-31850-default'}
                if item['issue_id'] in shared_reference_issues and repository is not None and row.get('reference_blocker'):
                    try:
                        shared = root / 'source-repositories' / 'occt75-shared-reference'
                        if not shared.exists():
                            helper_spec = importlib.util.spec_from_file_location('additional_source', ROOT / 'scripts/prepare_additional_source.py')
                            helper_module = importlib.util.module_from_spec(helper_spec)
                            helper_spec.loader.exec_module(helper_module)
                            helper_module.prepare_shared_reference(shared)
                        if shared not in repositories:
                            repositories.append(shared)
                        patch, reference_source = resolve_reference({'F': '9dd2d67c21767c7198a7e0b474f6c464fcd39b15'},
                                                                    by_hash, repositories, source['commit'], repository)
                        row.update(reference_source=reference_source, qualification_required=True)
                        del row['reference_blocker']
                    except (ValueError, OSError, subprocess.SubprocessError) as reference_error:
                        row['reference_blocker'] = str(reference_error)
                if row.get('reference_blocker') and not (row.get('runtime_blocker') or row.get('source_blocker')) and item['issue_id'] in candidates_to_qualify:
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
                group, bundle, catalog, refs, repository, Path(sys.prefix),
                root, ROOT, compiler_jobs=min(1, toolchain_limit(group, bundle)))
            if 'wok' in source['toolchain']:
                public_build = 'members/' + item['issue_id'] + '/public/public-build.sh'
                if not any(asset['destination'] == public_build for asset in task['public_assets']):
                    raise ValueError('locked WOK public builder is missing')
                task['commands']['build'][0]['argv'] = [
                    'env', 'BENCH_COMPILER_JOBS=1', 'BENCH_CXX=g++',
                    'CPLUS_INCLUDE_PATH=' + str(Path(sys.prefix) / 'include'),
                    'bash', '/workspace/input/assets/' + public_build, '/workspace/source', '/workspace/build']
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
                stage_existing(task, source_case, dest, 'existing-neighborhood/' + checkpoint['case'])
            for support in suite.get('support_files', []):
                src = BENCH / support
                dest = root / 'public' / task_id / 'existing-neighborhood' / support
                stage_existing(task, src, dest, 'existing-neighborhood/' + support)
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
