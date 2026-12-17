"""Single-writer status receipts, readable even after the controller exits."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import fcntl
import json
import os
import tempfile


# A Node child keeps the lock if the controller is killed before it exits.
controller_fd = ContextVar('controller_fd', default=None)


def read(path, default=None):
    return json.loads(path.read_text()) if path.is_file() else default


def write(path, value):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as temp:
        json.dump(value, temp, ensure_ascii=False, indent=2)
        temp.write('\n')
    os.replace(temp.name, path)


def event(root, **fields):
    row = {'time': datetime.now(timezone.utc).isoformat(), **fields}
    line = json.dumps(row, ensure_ascii=False)
    with (root / 'progress.jsonl').open('a') as output:
        output.write(line + '\n')
    if 'issue' in fields:
        write(root / 'cases' / fields['issue'] / 'progress.json', row)
    else:
        write(root / 'status.json', row)
    print(line, flush=True)


@contextmanager
def controller(root, stage):
    with (root / 'controller.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('another controller is running for this directory') from None
        event(root, stage=stage, status='running', pid=os.getpid())
        token = controller_fd.set(lock.fileno())
        try:
            yield
        except BaseException as exc:
            event(root, stage=stage, status='failed', error=str(exc) or type(exc).__name__)
            raise
        else:
            event(root, stage=stage, status='finished')
        finally:
            controller_fd.reset(token)


def sample_status(summary, verified):
    # kf's original counterexample classification answers a different question.
    if not summary:
        return 'pending'
    if not summary.get('candidate_count'):
        return 'no_candidates'
    if not verified:
        return 'needs_verification'
    return 'verified' if verified.get('all_match') else 'verification_failed'


def build_activity(case):
    """Inspect an unfinished build on demand. Counts never substitute for a receipt."""
    side = 'patched' if (case / 'build-baseline.json').is_file() else 'baseline'
    directory = case / f'build-{side}/build'
    count, newest = 0, 0
    for folder, _, files in os.walk(directory):
        for name in files:
            if not name.endswith('.o'):
                continue
            try:
                modified = os.stat(os.path.join(folder, name), follow_symlinks=False).st_mtime
            except OSError:
                continue  # The compiler may move a temporary file as we read.
            count += 1
            newest = max(newest, modified)
    result = {'side': side, 'object_files': count,
              'last_object_at': datetime.fromtimestamp(newest, timezone.utc).isoformat(timespec='seconds') if newest else None}
    if side == 'patched':
        result['baseline_object_files'] = sum(name.endswith('.o')
            for _, _, files in os.walk(case / 'build-baseline/build') for name in files)
    return result


def status(root):
    plan = read(root / 'preflight.json')
    if not plan and not (root / 'status.json').is_file():
        raise ValueError('no experiment in this directory')
    current = read(root / 'status.json', {'stage': 'prepare', 'status': 'finished'})
    if current['status'] == 'running':
        with (root / 'controller.lock').open() as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                current['status'] = 'interrupted'
            except BlockingIOError:
                pass
    if not plan:
        return {**current, 'cases': [], 'requests_admitted': 0}
    rows = []
    selected = {row['issue'] for row in plan['selected']}
    for row in plan['selected'] + plan.get('reserves', []):
        case = root / 'cases' / row['issue']
        last = read(case / 'progress.json', {})
        if last.get('status') == 'running' and current['status'] != 'running':
            last['status'] = 'interrupted'
        if (last.get('stage') == 'build' and last.get('status') in ('running', 'interrupted')
                and not (case / 'build-patched.json').is_file()):
            last['build_activity'] = build_activity(case)
        summary = read(case / 'summary.json', {})
        verified = read(case / 'standard-validation.json', {})
        rows.append({'issue': row['issue'], 'preflight': 'selected' if row['issue'] in selected else 'reserve', **last,
                     'builds': sum((case / f'build-{side}.json').is_file() for side in ('baseline', 'patched')),
                     'requests_admitted': len(list((case / 'ledger/requests').glob('*.json'))),
                     'agent_status': summary.get('status'), 'sample_status': sample_status(summary, verified),
                     'candidates': summary.get('candidate_count'),
                     'input_differences': len(summary.get('input_differences', [])),
                     'replay_differences': len(summary.get('replay_differences', [])),
                     'standard_match': verified.get('all_match')})
    return {**current, 'target': plan.get('target', len(plan['selected'])),
            'blocked': {r['issue']: r.get('reason') for r in plan['decisions'] if r['status'] == 'incompatible'},
            'last_verified_cohort': read(root / 'ready.json', {}).get('issues', []),
            'without_candidates': [r['issue'] for r in rows if r['candidates'] == 0],
            'verified_issues': [r['issue'] for r in rows if r['sample_status'] == 'verified'],
            'requests_admitted': sum(r['requests_admitted'] for r in rows), 'cases': rows}


def brief(info):
    ready = len(info.get('last_verified_cohort', []))
    lines = [f"{info.get('stage', '-')} {info['status']}   target={info.get('target', '-')}   last_verified_cohort={ready}   "
             f"requests={info['requests_admitted']}"]
    if info.get('error'):
        lines.append(info['error'])
    if info.get('blocked'):
        lines.append('blocked=' + ', '.join(info['blocked']))
    for case in info['cases']:
        line = (f"{case['issue']}  {case['preflight']}  {case.get('stage', '-')}/{case.get('status', '-')}  "
                f"builds={case['builds']}/2  samples={case['sample_status']}  requests={case['requests_admitted']}")
        if activity := case.get('build_activity'):
            line += f"  {activity['side']} objects={activity['object_files']}"
            if 'baseline_object_files' in activity:
                line += f" (B={activity['baseline_object_files']})"
            line += f"  last_object={activity['last_object_at'] or '-'}"
        lines.append(line)
    return '\n'.join(lines)
