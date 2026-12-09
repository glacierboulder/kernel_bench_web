#!/usr/bin/env python3
"""Replay selected registered checkpoints using the experiment's B/F builds."""
import json
from pathlib import Path
import sys
import tempfile

from backend.occt_runtime import install
from backend.catalog import validate_bundle
from backend.freeze import normalize_suite_case_material
from backend.suite_driver import _execute, checkpoint_status
from cleanup_case import cleanup


def verify(root, issue, checkpoint_ids):
    project = Path(__file__).resolve().parents[3]
    bench = project / 'benchmarks/occt'
    case = root / 'cases' / issue
    bundle = validate_bundle(bench)
    groups = [group for group in bundle['groups'].values()
              if group['kind'] == 'single' and len(group['members']) == 1
              and group['members'][0]['issue_id'] == issue]
    if len(groups) != 1:
        raise ValueError('issue does not identify exactly one single-issue group')
    reference = groups[0]['evaluation_suite']
    catalog = json.loads((bench / 'catalog.json').read_text())
    entry = next(row for row in catalog['evaluation_suites']
                 if row['id'] == reference['id'] and row['version'] == reference['version'])
    suite_path = bench / entry['path']
    suite = json.loads(suite_path.read_text())
    selected = [row for row in suite['checkpoints'] if row['id'] in checkpoint_ids]
    if len(selected) != len(checkpoint_ids):
        raise ValueError('unknown or duplicate checkpoint IDs')
    results = []
    controls = []
    with tempfile.TemporaryDirectory(prefix='augmenter-native-') as temp:
        work = Path(temp)
        (work / 'legacy/scripts').mkdir(parents=True)
        frozen = work / 'bundle'
        suite, _ = normalize_suite_case_material(bundle, catalog, suite, frozen)
        selected = [row for row in suite['checkpoints'] if row['id'] in checkpoint_ids]
        control_checkpoints = [row for row in suite['checkpoints'] if row['category'] == 'regression']
        install(bench, suite, work, case_root=frozen)
        for checkpoint in selected:
            row = {'id': checkpoint['id']}
            for side in ('baseline', 'patched'):
                source = case / ('source-job/control/baseline' if side == 'baseline' else 'source-job/repairer-source')
                build = Path(json.loads((case / f'build-{side}.json').read_text())['directory'])
                verdict = _execute(checkpoint, case_root=frozen, build=build, source=source,
                                   work=work, draw_runner=work / 'legacy/scripts/run_draw_case.py')
                row[side] = checkpoint_status(verdict)
                detail = verdict.get('result', {})
                base = detail.get('raw_result', {}).get('base_runner', detail)
                row[side + '_evidence'] = {key: base.get(key) for key in
                    ('failed_assertions', 'assertions', 'timed_out', 'infrastructure_tcl_error', 'occt_error_detected')}
                if checkpoint['runner'] == 'cpp_case_v1' and base.get('protocol') == 'occt-checkpoint-v1':
                    assertions = base.get('assertions', [])
                    row[side + '_evidence']['failed_assertions'] = sum(item.get('status') == 'fail' for item in assertions)
            failure = row['baseline_evidence']
            row['matches'] = ((row['baseline'], row['patched']) == ('failed', 'passed') and
                              (failure['failed_assertions'] or 0) > 0 and not failure['timed_out'] and
                              not failure['infrastructure_tcl_error'])
            if checkpoint['runner'] == 'cpp_case_v1':
                b_assertions = row['baseline_evidence']['assertions'] or []
                f_assertions = row['patched_evidence']['assertions'] or []
                row['matches'] = row['matches'] and [a['name'] for a in b_assertions] == [a['name'] for a in f_assertions]
            results.append(row)
            print(json.dumps(row), flush=True)
        for checkpoint in control_checkpoints:
            row = {'id': checkpoint['id']}
            for side in ('baseline', 'patched'):
                source = case / ('source-job/control/baseline' if side == 'baseline' else 'source-job/repairer-source')
                build = Path(json.loads((case / f'build-{side}.json').read_text())['directory'])
                verdict = _execute(checkpoint, case_root=frozen, build=build, source=source,
                                   work=work, draw_runner=work / 'legacy/scripts/run_draw_case.py')
                row[side] = checkpoint_status(verdict)
            row['matches'] = (row['baseline'], row['patched']) == ('passed', 'passed')
            controls.append(row)
            print(json.dumps(row), flush=True)
    output = case / 'integrated-validation.json'
    output.write_text(json.dumps({'results': results, 'controls': controls,
                                  'control_checkpoint_ids': [row['id'] for row in control_checkpoints]}, indent=2) + '\n')
    if not all(row['matches'] for row in results + controls):
        raise SystemExit(1)
    try:
        cleaned = cleanup(root, issue)
        print(json.dumps({'cleanup': cleaned['status'], 'issue': issue}), flush=True)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({'cleanup': 'skipped', 'issue': issue, 'reason': str(exc)}), flush=True)


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3:])
