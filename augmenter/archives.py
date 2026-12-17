"""Review packages and offline replay of hash-checked, indexed augmentation archives."""
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile

from backend.catalog import resolve_relative
from backend.dataset import unique
from .export_standard import install_checker
from .freeze_implementation import bundle_digest, sha
from .prepare import BENCH
from .progress import read, write
from .verify_standard import pair_matches, verify


def choice(root, issue):
    plan = read(root / 'preflight.json')
    return unique(plan['selected'] + plan.get('reserves', []), 'issue')[issue]


def unpack_suite(archive, issue, out):
    """Copy just test data, never restore controllers, links or absolute run paths."""
    base = f'cases/{issue}/'
    prefix = base + 'standard-suite/'
    expected = None
    with tarfile.open(archive, 'r|xz') as tar:
        for member in tar:
            if member.name == base + 'standard-validation.json' and member.isfile():
                expected = json.load(tar.extractfile(member))
            if not member.name.startswith(prefix) or member.isdir():
                continue
            relative = PurePosixPath(member.name[len(prefix):])
            if (not member.isfile() or relative.is_absolute() or not relative.parts or
                    '..' in relative.parts or '\\' in str(relative)):
                raise ValueError(f'invalid archive member: {member.name}')
            if relative.parts[0] not in {'cases', 'shared', 'suite.json'}:
                continue
            dest = out.joinpath(*relative.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as f:
                shutil.copyfileobj(tar.extractfile(member), f)
            dest.chmod(0o755 if member.mode & 0o111 else 0o644)
    if not expected or expected.get('issue') != issue:
        raise ValueError('missing original validation receipt')
    return unique(expected['results'], 'id')


def replay(root, issue):
    index = read(BENCH / 'evaluation/augmentations.json')
    record = unique(index['issues'], 'issue_id').get(issue)
    if not record or not record.get('archive'):
        raise ValueError('no indexed archive for this issue, use check-suite for registered checkpoints')
    archive = (BENCH / 'evaluation' / record['archive']).resolve(strict=True)
    if not archive.is_relative_to(BENCH) or sha(archive) != record['archive_sha256']:
        raise ValueError('augmentation archive identity mismatch')
    task = choice(root, issue)
    source = read(Path(task['task_file']))['source']
    if (source['commit'] != record['baseline_commit'] or source['source_id'] != record['source_id']
            or task['reference_sha256'] != record['reference_sha256']):
        raise ValueError('B/F reference differs from archived evidence')
    case = root / 'cases' / issue
    with tempfile.TemporaryDirectory(dir=case, prefix='archive-replay-') as directory:
        out = Path(directory)
        expected = unpack_suite(archive, issue, out)
        checker = install_checker(root, out)
        checkpoints = unique(read(out / 'suite.json')['checkpoints'], 'id')
        if set(checkpoints) != {'augment-' + t['id'] for t in record['candidates']} or expected.keys() != checkpoints.keys():
            raise ValueError('archived candidate inventory differs from index or receipt')
        for checkpoint in checkpoints.values():
            if checkpoint['issue_id'] != issue:
                raise ValueError('archive belongs to another issue')
            if checkpoint['runner'] == 'draw_case_v1':
                manifest = resolve_relative(out, checkpoint['case']).with_suffix('.json')
                data = read(manifest)
                data['checker'] = checker.relative_to(out).as_posix()
                write(manifest, data)
        result = verify(root, issue, archived_suite=out)
    for pair in result['results']:
        previous = expected[pair['id']]
        pair['prior_status'] = {side: previous[side]['status'] for side in ('baseline', 'patched')}
        pair['same_status'] = all(pair[side]['status'] == prior for side, prior in pair['prior_status'].items())
    result['archive_sha256'] = record['archive_sha256']
    result['all_same_status'] = all(p['same_status'] for p in result['results'])
    write(case / 'archive-replay.json', result)
    print(json.dumps({'issue': issue, 'candidates': len(result['results']), 'all_match': result['all_match'],
                      'all_same_status': result['all_same_status']}))
    if not result['all_match'] or not result['all_same_status']:
        raise RuntimeError('archive replay differs, inspect archive-replay.json')


def validate_pair(sample, paired, independent, builds):
    """All four observations must refer to the same validated candidate."""
    identities = ('input_sha256', 'script_sha256', 'oracle_sha256', 'validator_sha256', 'manifest_sha256')
    if paired['test_id'] != sample or paired.get('freeze_selected') is False:
        raise ValueError('unexpected candidate identity: ' + sample)
    for side, observed in [('baseline', paired), ('patched', paired['patched'])]:
        if observed['build_identity'] != builds[side]['identity']:
            raise ValueError('candidate build differs: ' + sample)
        for result in (observed, independent[side]):
            if (result['input_status'] != 'pass' or not all(
                    re.fullmatch('[a-f0-9]{64}', paired[key]) and result[key] == paired[key] for key in identities)):
                raise ValueError('unverified input or mismatched replay identity: ' + sample)
            if side == 'baseline' and observed.get('reason') == 'cpu_limit':
                policy = result.get('performance_policy', {})
                if not (result['execution_status'] == 'resource_limit' and result.get('exit_code') == -24
                        and result.get('reason') == 'cpu_limit' and policy == paired['patched'].get('performance_policy')
                        and policy.get('kind') == 'cpu_limit_regression_v1'
                        and policy['cpu_seconds'] == policy['wall_seconds'] - 3
                        and all(result['limits'][k] == policy[k] for k in ('cpu_seconds', 'wall_seconds'))):
                    raise ValueError('unconfirmed CPU limit: ' + sample)
                continue
            statuses = [a['status'] for a in result['assertions']]
            if not (result['execution_status'] == 'exited' and statuses and set(statuses) <= {'pass', 'fail'}
                    and result['geometry_status'] == ('geometry_fail' if side == 'baseline' else 'geometry_pass')
                    and ('fail' in statuses) == (side == 'baseline')):
                raise ValueError('unconfirmed B/F verdict: ' + sample)


def review_candidates(issue, suite, verified, duplicate, builds, independent):
    if not verified or not verified.get('all_match') or not verified['results']:
        raise ValueError('verify all candidates before packaging')
    if verified['issue'] != issue or verified.get('suite_sha256') != bundle_digest(suite):
        raise ValueError('suite changed after replay or belongs to another issue')
    checkpoints = unique(read(suite / 'suite.json')['checkpoints'], 'id')
    if (unique(verified['results'], 'id').keys() != checkpoints.keys()
            or not all(p['matches'] and pair_matches(p) for p in verified['results'])):
        raise ValueError('standard replay does not cover every checkpoint')
    audit = unique(duplicate['records'], 'sample_id')
    candidates = []
    for checkpoint in checkpoints.values():
        sample = checkpoint['id'].removeprefix('augment-')
        if (not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}', sample)
                or checkpoint['id'] != 'augment-' + sample or checkpoint['issue_id'] != issue):
            raise ValueError('invalid sample or issue')
        review = audit[sample]
        if review['status'] not in ('candidate_retained', 'similar_candidate'):
            raise ValueError('incomplete duplicate review: ' + sample)
        base = resolve_relative(suite, f'cases/{sample}')
        paired = read(base / 'paired-replay.json')
        if paired['test_bundle_asset'] != 'sha256:' + sha(base / 'test-bundle.json'):
            raise ValueError('test bundle differs from replay: ' + sample)
        validate_pair(sample, paired, independent(sample), builds)
        candidates.append({'id': sample, 'runner': checkpoint['runner'],
            'baseline': 'cpu_limit' if paired.get('reason') == 'cpu_limit' else paired['geometry_status'],
            'fixed': paired['patched']['geometry_status'], 'duplicate_review': review['status'],
            'duplicate_reason': review['reason'], 'recorded_workload': review['recorded_workload']})
    return candidates


def package(root, issue):
    """Produce a reviewable entry and a deterministic, allowlisted evidence archive."""
    case = root / 'cases' / issue
    suite = case / 'standard-suite'
    verified = read(case / 'standard-validation.json')
    duplicate = read(case / 'duplicate-audit.json')
    task = choice(root, issue)
    group = unique(read(BENCH / 'catalog.json')['groups'], 'path')
    lock = read(BENCH / 'singles.lock.json')['singles'][issue]
    source = read(Path(task['task_file']))['source']
    if lock['commit'] != source['commit'] or lock['source_id'] != source['source_id']:
        raise ValueError('source lock changed since preparation')
    builds = {}
    for side in ('baseline', 'patched'):
        receipt = read(case / f'build-{side}.json')
        builds[side] = {key: receipt[key] for key in ('identity', 'libraries_sha256', 'draw_sha256', 'filesystem_layout')}
    candidates = review_candidates(issue, suite, verified, duplicate, builds,
        lambda sample: read(resolve_relative(case, f'candidates/{sample}/independent-replay.json')))
    entry = {'issue_id': issue, 'phase': 'standalone', 'origin_run': root.name,
             'group': group[lock['group']], 'source_id': lock['source_id'], 'baseline_commit': lock['commit'],
             'reference_sha256': task['reference_sha256'], 'builds': builds,
             'implementation_identity': read(root / 'implementation-identity.json')['identity_sha256'],
             'archive': '../' + (Path(lock['issue']).parent / 'augmented/verified.tar.xz').as_posix(),
             'candidate_count': len(candidates), 'candidates': candidates}
    files = {'standard-validation.json': case / 'standard-validation.json', 'duplicate-audit.json': case / 'duplicate-audit.json'}
    for file in sorted(suite.rglob('*')):
        if file.is_symlink():
            raise ValueError('links cannot be packaged')
        if file.is_file() and '__pycache__' not in file.parts:
            files[file.relative_to(case).as_posix()] = file
    for record in candidates:
        sample = record['id']
        files[f'evidence/independent/{sample}.json'] = resolve_relative(case, f'candidates/{sample}/independent-replay.json')
    destination = root / 'review' / issue
    destination.parent.mkdir(exist_ok=True)
    if destination.exists():
        raise ValueError(f'review already exists: {destination}')
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)
        archive = folder / 'verified.tar.xz'
        with tarfile.open(archive, 'w:xz', preset=3) as tar:
            for name, file in files.items():
                if not file.is_file() or file.is_symlink():
                    raise ValueError('not a regular evidence file')
                info = tarfile.TarInfo(f'cases/{issue}/{name}')
                info.size = file.stat().st_size
                info.mode = 0o755 if file.stat().st_mode & 0o111 else 0o644
                with file.open('rb') as f:
                    tar.addfile(info, f)
        entry['archive_sha256'] = sha(archive)
        write(folder / 'entry.json', entry)
        folder.rename(destination)
    print(json.dumps({'review': str(destination), 'candidates': len(candidates)}))


def inspect_review(archive, item):
    """Validate untrusted review data without executing anything from the archive."""
    issue = item['issue_id']
    prefix = f'cases/{issue}/'
    with tempfile.TemporaryDirectory(prefix='review-') as tmp, tarfile.open(archive, 'r|xz') as tar:
        root = Path(tmp)
        for member in tar:
            if not member.isfile() or not member.name.startswith(prefix):
                raise ValueError('unexpected review member')
            name = member.name[len(prefix):]
            if not (name.startswith(('standard-suite/', 'evidence/independent/'))
                    or name in ('duplicate-audit.json', 'standard-validation.json')):
                raise ValueError(f'unexpected review file: {name}')
            path = resolve_relative(root, name, must_exist=False)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as target:
                shutil.copyfileobj(tar.extractfile(member), target)
            path.chmod(0o755 if member.mode & 0o111 else 0o644)
        candidates = review_candidates(issue, root / 'standard-suite', read(root / 'standard-validation.json'),
            read(root / 'duplicate-audit.json'), item['builds'],
            lambda key: read(resolve_relative(root, f'evidence/independent/{key}.json')))
        if not candidates or candidates != item['candidates'] or len(candidates) != item['candidate_count']:
            raise ValueError('review inventory differs from its evidence')
