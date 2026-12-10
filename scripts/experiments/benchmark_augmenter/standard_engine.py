#!/usr/bin/env python3
"""DRAW runner adapter for a frozen augmentation, using the suite driver protocol."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def standard_result(result):
    geometry = result.get('geometry_status')
    executed = (result.get('execution_status') == 'exited' and result.get('input_status') == 'pass'
                and geometry in ('geometry_pass', 'geometry_fail') and bool(result.get('assertions'))
                and all(x.get('status') in ('pass', 'fail') for x in result['assertions']))
    cpu = (result.get('execution_status') == 'resource_limit' and result.get('reason') == 'cpu_limit'
           and result.get('exit_code') == -24 and result.get('input_status') == 'pass'
           and (result.get('performance_policy') or {}).get('kind') == 'cpu_limit_regression_v1')
    wall = result.get('execution_status') == 'timeout'
    errors = ('runtime_error', 'runner_error', 'script_error', 'operation_error', 'validation_error', 'infrastructure_error')
    status = (geometry if executed else 'timeout' if cpu or wall else 'runner_error'
              if result.get('execution_status') in errors else 'not_run'
              if result.get('execution_status') == 'not_run' else 'oracle_incomplete')
    passed = status == 'geometry_pass'
    return {'protocol': 'occt-checkpoint-v1', 'status': status, 'oracle_ran': executed,
            'passed': passed, 'return_code': 0 if passed else 1, 'test_done_marker': passed,
            'timed_out': cpu or wall, 'reason': 'cpu_limit' if cpu else 'wall_timeout' if wall else result.get('reason'),
            'validation': result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--resource-dir', required=True)
    parser.add_argument('--case-dir', type=Path, required=True)
    parser.add_argument('--script', required=True)
    parser.add_argument('--timeout-seconds', type=int, required=True)
    parser.add_argument('--cpu-limit-seconds', type=int, required=True)
    parser.add_argument('--address-space-gib', type=int, default=4)
    # The suite driver passes this for legacy DRAW checkpoints. The candidate's own assertions still apply.
    parser.add_argument('--completion-only', action='store_true')
    args = parser.parse_args()
    try:
        root = Path(os.environ['BENCH_FROZEN_CASE_ROOT']).resolve(strict=True)
        case = (args.case_dir / args.script).resolve(strict=True)
        if not case.is_relative_to(root):
            raise ValueError('case outside frozen suite')
        manifest = json.loads(case.with_suffix('.json').read_text())
        def material(name):
            value = (root / manifest[name]).resolve(strict=True)
            if not value.is_relative_to(root):
                raise ValueError('material outside frozen suite')
            return value
        if hashlib.sha256(case.read_bytes()).hexdigest() != manifest['case_sha256']:
            raise ValueError('frozen case hash mismatch')
        if hashlib.sha256((material('candidate') / 'test-bundle.json').read_bytes()).hexdigest() != manifest['bundle_sha256']:
            raise ValueError('frozen test bundle hash mismatch')
        with tempfile.TemporaryDirectory(prefix='augmentation-check-') as temporary:
            output = Path(temporary) / 'check'
            command = [shutil.which('node') or 'node', str(material('checker')), str(material('candidate')),
                       os.environ['CASROOT'], str(args.build_dir), str(material('public')),
                       str(material('tools')), str(output)]
            child = subprocess.run(command, text=True, capture_output=True, timeout=args.timeout_seconds, check=False)
            if child.returncode:
                raise ValueError('candidate execution failed: ' + child.stderr[-1500:])
            result = json.loads((output / 'candidate-check.json').read_text())
        payload = standard_result(result)
    except subprocess.TimeoutExpired as exc:
        payload = {'protocol': 'occt-checkpoint-v1', 'status': 'timeout', 'oracle_ran': False,
                   'passed': False, 'return_code': 1, 'test_done_marker': False, 'timed_out': True,
                   'reason': 'wall_timeout', 'error': str(exc)}
    except Exception as exc:
        payload = {'protocol': 'occt-checkpoint-v1', 'status': 'runner_error', 'oracle_ran': False,
                   'passed': False, 'return_code': 1, 'test_done_marker': False, 'timed_out': False, 'error': str(exc)}
    print(json.dumps(payload))
    return 0


if __name__ == '__main__':
    sys.exit(main())
