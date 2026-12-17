#!/usr/bin/env python3
"""Freeze the catalog draw and prepare eligible single-issue authoring inputs."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
BENCH = ROOT / 'benchmarks/occt'
DEFAULT_REPO = ROOT / 'data/dependencies/occt.git'
from augmenter.public.task import export_public_task
from augmenter.freeze_implementation import freeze
from augmenter.progress import controller
from augmenter.freeze_selection import selection
from backend import catalog, occt_runtime
from backend.dataset import source_problem
from scripts.prepare_additional_source import prepare_shared_reference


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
        ['git', '--no-replace-objects', '-c', 'protocol.allow=never', '-C', str(repository), 'rev-parse', '--verify', revision],
        capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def source_repository(repositories, commit, check=source_problem):
    """Prefer a complete local tree over a promisor repository with just its commit."""
    incomplete = {}
    for repo in repositories:
        if git_object(repo, commit + '^{commit}') != commit:
            continue
        problem = check(repo, commit)
        if not problem:
            return repo, incomplete
        incomplete[str(repo)] = problem
    return None, incomplete


def resolve_reference(provenance, patches, repositories, baseline, baseline_repository):
    reference = provenance.get('reference') or {}
    patch_hash = (provenance.get('reference_patch_sha256') or provenance.get('reference_sha256')
                  or reference.get('patch_sha256') or reference.get('reference_patch_sha256'))
    if patch_hash in patches:
        return patches[patch_hash].read_bytes(), {'kind': 'recorded_patch'}
    commit = reference.get('source_commit') or reference.get('commit') or provenance.get('F')
    if not commit or commit == baseline:
        raise ValueError('no matching reference patch or distinct recorded F commit')
    repository, incomplete = source_repository(repositories, commit)
    if incomplete and not repository:
        raise ValueError('incomplete reference tree: ' + str(incomplete))
    if repository is not None and baseline_repository is not None:
        tree = git_object(repository, commit + '^{tree}')
        if reference.get('git_tree', tree) != tree:
            raise ValueError('recorded F tree does not match the local commit')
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
    shutil.copytree(HERE / 'preset', tools, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copy2(HERE / 'public/public_original.py', tools / 'tools/public_original.py')
    return subprocess.check_output([
        'node', '--input-type=module', '-e',
        'import {pathToFileURL} from "node:url";'
        'const {inventory,sha256}=await import(pathToFileURL(process.argv[1]));'
        'console.log(sha256(JSON.stringify(await inventory(process.argv[2]))));',
        str(HERE / 'runtime/io.mjs'), str(tools),
    ], text=True).strip()


def arguments(parser):
    parser.add_argument('--repository', action='append', type=Path,
                        help='OCCT Git repo, repeat for additional object stores. Default: data/dependencies/occt.git')
    parser.add_argument('--build-timeout', type=int, default=7200, metavar='SECONDS',
                        help='build wall time per side (default 7200)')
    parser.add_argument('--include-registered', action='store_true',
                        help='allow explicitly listed issues with existing augmentation records')
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--count', type=int, help='target size, defaults to the full issue list')
    parser.add_argument('--reserves', type=int, default=0, help='additional eligible replacements')
    parser.add_argument('--issues-file', type=Path, help='limit preflight to one issue ID per line; # starts a comment')
    parser.add_argument('--upstream-candidates', type=Path, help='stage audited upstream deltas for B/F qualification')


def prepare(args):
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    with controller(root, 'prepare'):
        _prepare(args, root)
    return 0


def _prepare(args, root):
    if args.include_registered and not args.issues_file:
        raise ValueError('--include-registered requires --issues-file')
    if args.reserves < 0 or args.build_timeout <= 0 or (args.count is not None and args.count < 1):
        raise ValueError('invalid count, reserves or build timeout')
    repositories = list(dict.fromkeys(p.resolve() for p in (args.repository or [DEFAULT_REPO])))
    for path in repositories:
        if not path.is_dir() or subprocess.run(
                ['git', '-C', str(path), 'rev-parse', '--git-dir'], capture_output=True).returncode:
            raise ValueError(f'OCCT repository missing or invalid: {path}. Pass --repository.')
    if not os.environ.get('CONDA_PREFIX') or Path(os.environ['CONDA_PREFIX']).resolve() != Path(sys.prefix).resolve():
        raise ValueError('activate the build environment before preparing tasks (CONDA_PREFIX)')
    prefix = Path(sys.prefix).resolve()
    candidates_to_qualify = (json.loads(args.upstream_candidates.read_text())['candidates']
                             if args.upstream_candidates else {})
    raw = (BENCH / 'catalog.json').read_bytes()
    catalog_json = json.loads(raw)
    candidates, ordering = selection(catalog_json, BENCH, args.seed)
    issue_ids = None
    if args.issues_file:
        issue_ids = [line.partition('#')[0].strip() for line in args.issues_file.read_text().splitlines()]
        issue_ids = [issue for issue in issue_ids if issue]
        ordering = filter_issue_order(ordering, issue_ids)
    registered = {row['issue_id'] for row in json.loads(
        (BENCH / 'evaluation/augmentations.json').read_text())['issues']}
    excluded = [] if args.include_registered else [r['issue_id'] for r in ordering if r['issue_id'] in registered]
    ordering = [row for row in ordering if row['issue_id'] not in excluded]
    if not ordering:
        raise ValueError('no unregistered issues in selection (use --include-registered for explicit rechecks)')
    target = args.count if args.count is not None else len(ordering)
    if target > len(ordering):
        raise ValueError(f'only {len(ordering)} issues available for requested {target}')
    bundle_sha256 = prepare_tools(root / 'augmenter-bundle')
    (root / 'bundle-sha256.json').write_text(json.dumps({'sha256': bundle_sha256}, indent=2) + '\n')
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, capture_output=True)
    receipt = {'seed': args.seed, 'catalog_sha256': hashlib.sha256(raw).hexdigest(),
               'git_commit': revision.stdout.strip() if revision.returncode == 0 else None,
               'repositories': [str(p) for p in repositories], 'excluded_registered': excluded,
               'python_version': sys.version, 'issue_filter': issue_ids,
               'candidates': candidates, 'random_order': ordering}
    (root / 'selection.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n')
    bundle = catalog.validate_bundle(BENCH)
    refs = {(r['id'], r['version']): r for r in catalog_json['issues']}
    patches = list((BENCH / 'evaluation/provenance').rglob('*.patch'))
    by_hash = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in patches}
    decisions, selected = [], []
    checked = {}

    def source_error(repo, commit):
        if (repo, commit) not in checked:
            checked[repo, commit] = source_problem(repo, commit)
        return checked[repo, commit]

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
            repository, incomplete = source_repository(repositories, source['commit'], source_error)
            if incomplete:
                row['incomplete_sources'] = incomplete
            source_id = source['source_id']
            # A shallow consumer checkout can contain B alone. The split bundle
            # for 32929 also carries the distinct, derived F tree.
            needs_pair = source_id.startswith('occt75-32929-b-') and not any(
                git_object(p, provenance['F'] + '^{commit}') == provenance['F'] for p in repositories)
            if repository is None or needs_pair:
                helper = ('prepare_single20_source.py' if source_id.startswith('occt-single20-') else
                          'prepare_additional_source.py' if source_id.startswith(
                              ('occt-ng04', 'occt23612-derived-', 'occt33570-derived-', 'oce013-authoring-b-',
                               'occt801-1163-b-', 'occt75-32929-b-')) else None)
                if helper:
                    candidate = root / 'source-repositories' / source_id
                    command = [sys.executable, str(ROOT / 'scripts' / helper), source_id,
                               '--upstream-repo', str(repositories[0]), '--destination', str(candidate)]
                    if helper == 'prepare_single20_source.py':
                        command.extend(['--bundle', str(BENCH)])
                    result = subprocess.run(command, capture_output=True, text=True)
                    rebuilt, problems = None, {}
                    if result.returncode == 0:
                        rebuilt, problems = source_repository([candidate], source['commit'], source_error)
                    if rebuilt:
                        repository = rebuilt
                        repositories.append(rebuilt)
                    else:
                        row['source_reconstruction_error'] = (result.stderr[-2000:] or
                            problems.get(str(candidate)) or 'reconstructed repository lacks locked source')
            if repository is None:
                row['source_blocker'] = 'locked source commit or tree unavailable in local repositories'
                if incomplete:
                    row['source_blocker'] += ': ' + ', '.join(sorted(set(incomplete.values())))
                if row.get('source_reconstruction_error', '').strip():
                    row['source_blocker'] += ' (' + row['source_reconstruction_error'].strip().splitlines()[-1] + ')'
            try:
                patch, reference_source = resolve_reference(provenance, by_hash, repositories, source['commit'], repository)
                row['reference_source'] = reference_source
            except (ValueError, subprocess.SubprocessError) as exc:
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
                            prepare_shared_reference(reference_repo, 'github-1371/occt1371-source.bundle', evidence['F_derived_commit'])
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
                            prepare_shared_reference(shared)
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
            if repository is not None:
                problem = source_error(repository, source['commit'])
                if problem:
                    row['source_blocker'] = problem
            blockers = [row[key] for key in ('runtime_blocker', 'source_blocker', 'reference_blocker') if key in row]
            if blockers:
                raise ValueError('; '.join(blockers))
            task_id, task_file, task, toolchain = export_public_task(
                group, bundle, catalog, refs, repository, prefix,
                root, ROOT, compiler_jobs=min(1, toolchain_limit(group, bundle)))
            task['commands']['build'][0]['timeout_ms'] = args.build_timeout * 1000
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
        except (ValueError, FileNotFoundError, KeyError, subprocess.SubprocessError) as exc:
            row.update(status='incompatible', reason=str(exc))
        decisions.append(row)
        if len(selected) == target + args.reserves:
            break
    plan = {'target': target, 'include_registered': args.include_registered, 'conda_prefix': str(prefix),
            'decisions': decisions,
            'selected': selected[:target], 'reserves': selected[target:]}
    (root / 'preflight.json').write_text(json.dumps(plan, indent=2, ensure_ascii=False) + '\n')
    freeze(root)
    print(json.dumps({'target': target, 'selected': len(plan['selected']), 'reserves': len(plan['reserves']),
                      'examined': len(decisions), 'excluded_registered': excluded,
                      'blocked': {r['issue']: r['reason'] for r in decisions if r['status'] != 'selected'},
                      'root': str(root)}, ensure_ascii=False))
    if len(selected) < target:
        raise ValueError(f'only {len(selected)}/{target} eligible, see preflight.json')
