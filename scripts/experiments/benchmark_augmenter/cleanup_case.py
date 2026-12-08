#!/usr/bin/env python3
"""Remove a completed issue's rebuildable B/F artifacts, retaining evidence."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TARGETS = ('build-baseline/build', 'build-patched/build',
           'source-job/control/baseline', 'source-job/control/baseline.git',
           'source-job/control/source.tar', 'source-job/repairer-source')


def cleanup(root, issue):
    root = Path(root).resolve()
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', issue):
        raise ValueError('invalid issue identifier')
    cases = root / 'cases'
    case = cases / issue
    if cases.is_symlink() or case.is_symlink() or case.resolve().parent != cases.resolve():
        raise ValueError('case path must be a real directory in this run')
    receipt = case / 'cleanup.json'
    if receipt.exists():
        previous = json.loads(receipt.read_text())
        if previous.get('status') == 'completed':
            return previous
    preflight = json.loads((root / 'preflight.json').read_text())
    selected = preflight['selected'] + preflight.get('reserves', [])
    choices = [row for row in selected if row['issue'] == issue]
    if len(choices) != 1:
        raise ValueError('issue is not uniquely registered in this run')
    summary = json.loads((case / 'summary.json').read_text())
    audit = json.loads((case / 'duplicate-audit.json').read_text())['records']
    standard = json.loads((case / 'standard-validation.json').read_text())
    validation = json.loads((case / 'integrated-validation.json').read_text())
    integrated = validation['results']
    controls = validation['controls']
    if ({row['id'] for row in controls} != set(validation['control_checkpoint_ids']) or
            not all(row.get('matches') is True for row in controls)):
        raise ValueError('regression controls have not all passed')
    if not summary.get('candidate_count') or not standard.get('results'):
        raise ValueError('candidate and standard validation records are required')
    candidates = {row['test_id'] for row in summary.get('candidates', [])}
    standard_ids = {row['id'].removeprefix('augment-') for row in standard['results']}
    if len(candidates) != summary['candidate_count'] or candidates != standard_ids:
        raise ValueError('standard validation does not cover every candidate')
    verified = {row['id'] for row in integrated if row.get('matches') is True}
    if not integrated or len(verified) != len(integrated):
        raise ValueError('integrated validation is incomplete or failed')
    qualifying = {row['id'].removeprefix('augment-') for row in standard['results'] if row.get('matches')}
    recorded = {row['sample_id'] for row in audit}
    if recorded != candidates or not any(row['status'] in {'different_input', 'assertions_merged'} for row in audit):
        raise ValueError('qualified candidates are missing from duplicate audit')
    for row in audit:
        status = row['status']
        if status != 'replay_incomplete' and row['sample_id'] not in qualifying:
            raise ValueError('candidate has not passed standard validation')
        if status == 'replay_incomplete' and row['sample_id'] in qualifying:
            raise ValueError('audit disagrees with standard validation')
        if status == 'different_input':
            if issue.removeprefix('occt-') + '-aug-' + row['sample_id'][:16] not in verified:
                raise ValueError('distinct candidate has not passed integrated validation')
        elif status == 'assertions_merged':
            if row.get('existing_checkpoint') not in verified:
                raise ValueError('merged assertion has not passed integrated validation')
        elif status not in {'duplicate', 'duplicate_candidate', 'replay_incomplete'}:
            raise ValueError('duplicate review is not complete: ' + status)
    manifest = json.loads((case / 'source-job/manifest.json').read_text())
    source = manifest['task']['source']
    check = subprocess.run(['git', '--no-replace-objects', '-C', source['repository'], 'cat-file', '-e',
                            source['commit'] + '^{commit}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    patch = root / 'references' / (issue + '.patch')
    if check.returncode or not patch.is_file() or hashlib.sha256(patch.read_bytes()).hexdigest() != choices[0]['reference_sha256']:
        raise ValueError('locked source or reference patch is unavailable')
    reference = manifest.get('reference')
    if reference:
        commit = subprocess.run(
            ['git', '--no-replace-objects', '-C', reference['repository'], 'rev-parse', '--verify',
             reference['commit'] + '^{tree}'], capture_output=True, text=True)
        if commit.returncode or commit.stdout.strip() != reference['tree']:
            raise ValueError('locked reference commit is unavailable')
    targets = []
    for name in TARGETS:
        target = case / name
        current = case
        for part in Path(name).parts:
            current = current / part
            if current.is_symlink():
                raise ValueError('cleanup path contains a symlink: ' + name)
        if target.exists():
            targets.append(target)
    result = {'issue': issue, 'status': 'in_progress', 'started_at': datetime.now(timezone.utc).isoformat(),
              'targets': [str(p.relative_to(root)) for p in targets]}
    receipt.write_text(json.dumps(result, indent=2) + '\n')
    for target in targets:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
    result.update(status='completed', completed_at=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    print(json.dumps(cleanup(Path(sys.argv[1]), sys.argv[2]), ensure_ascii=False))
