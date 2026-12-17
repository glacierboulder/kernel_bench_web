#!/usr/bin/env python3
"""Replay an exported candidate suite through the benchmark suite driver."""
import json
import re
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from backend.suite_driver import _execute, checkpoint_status
from augmenter import sandbox_replay
from augmenter.progress import write
from augmenter.freeze_implementation import bundle_digest, sha
from augmenter.export_standard import HELPERS, HERE
from backend.catalog import resolve_relative


def pair_matches(pair):
    if pair['patched']['status'] != 'passed':
        return False
    if pair['baseline']['status'] == 'failed':
        return True
    if pair['baseline']['status'] != 'timeout':
        return False
    b = pair['baseline']['result'].get('result', {})
    f = pair['patched']['result'].get('result', {})
    before, after = b.get('validation', {}), f.get('validation', {})
    policy = before.get('performance_policy') or {}
    keys = ('input_sha256', 'script_sha256', 'oracle_sha256', 'validator_sha256', 'manifest_sha256')
    wall, cpu = policy.get('wall_seconds'), policy.get('cpu_seconds')
    return (b.get('reason') == 'cpu_limit' and before.get('execution_status') == 'resource_limit'
            and before.get('reason') == 'cpu_limit' and before.get('exit_code') == -24
            and before.get('input_status') == 'pass' and policy.get('kind') == 'cpu_limit_regression_v1'
            and type(wall) is int and wall >= 4 and type(cpu) is int and cpu == wall - 3
            and policy == after.get('performance_policy') and before.get('limits', {}).get('cpu_seconds') == cpu
            and before.get('limits', {}).get('wall_seconds') == wall
            and after.get('execution_status') == 'exited' and after.get('input_status') == 'pass'
            and after.get('geometry_status') == 'geometry_pass' and bool(after.get('assertions'))
            and all(row.get('status') == 'pass' for row in after['assertions'])
            and all(isinstance(before.get(key), str) and re.fullmatch(r'[a-f0-9]{64}', before[key])
                    and before[key] == after.get(key) for key in keys))


def verify(root, issue, *, archived_suite=None):
    case = root / 'cases' / issue
    suite_root = archived_suite or case / 'standard-suite'
    before = bundle_digest(suite_root)
    suite = json.loads((suite_root / 'suite.json').read_text())
    if any(cp['runner'] == 'draw_case_v1' for cp in suite['checkpoints']):
        if sha(suite_root / 'engine.py') != sha(HERE / 'standard_engine.py') or any(
                sha(suite_root / 'portable' / name) != sha(HERE / 'runtime' / name) for name in HELPERS):
            raise ValueError('standard checker differs from local implementation')
    source = json.loads((case / 'source-job/manifest.json').read_text())['prepared']['baseline']
    sources = {'baseline': Path(source), 'patched': case / 'source-job/repairer-source'}
    results = []
    for checkpoint in suite['checkpoints']:
        if checkpoint['runner'] not in ('draw_case_v1', 'cpp_case_v1') or checkpoint['issue_id'] != issue:
            raise ValueError('unexpected runner or issue in candidate suite')
        script = resolve_relative(suite_root, checkpoint['case'])
        if checkpoint['runner'] == 'draw_case_v1':
            manifest = json.loads(script.with_suffix('.json').read_text())
            if manifest['checker'] != 'portable/check_candidate.mjs':
                raise ValueError('unexpected standard checker')
        pair = {}
        for side in ('baseline', 'patched'):
            build = json.loads((case / ('build-' + side + '.json')).read_text())['directory']
            if checkpoint['runner'] == 'cpp_case_v1':
                result = sandbox_replay.execute(checkpoint, suite_root, Path(build), sources[side])
            else:
                with tempfile.TemporaryDirectory(prefix='standard-check-') as tmp:
                    result = _execute(checkpoint, case_root=suite_root, build=Path(build), source=sources[side],
                                  work=Path(tmp), draw_runner=suite_root / 'engine.py')
            pair[side] = {'status': checkpoint_status(result), 'result': result}
        pair['matches'] = pair_matches(pair)
        results.append({'id': checkpoint['id'], **pair})
    if before != bundle_digest(suite_root):
        raise ValueError('candidate suite changed during standard replay')
    output = {'issue': issue, 'results': results, 'suite_sha256': before,
              'all_match': bool(results) and all(r['matches'] for r in results)}
    if archived_suite is None:
        write(case / 'standard-validation.json', output)
    return output


if __name__ == '__main__':
    result = verify(Path(sys.argv[1]).resolve(), sys.argv[2])
    print(json.dumps({'issue': result['issue'], 'count': len(result['results']), 'all_match': result['all_match']}))
    sys.exit(0 if result['all_match'] else 1)
