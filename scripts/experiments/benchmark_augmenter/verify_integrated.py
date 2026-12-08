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
    suite_path = bench / (f'evaluation/suites/new/{issue}/1.json' if issue == 'occt-25111' else f'evaluation/suites/{issue}-suite/1.json')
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
        catalog = json.loads((bench / 'catalog.json').read_text())
        suite, _ = normalize_suite_case_material(validate_bundle(bench), catalog, suite, frozen)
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
            failure = row['baseline_evidence']
            row['matches'] = ((row['baseline'], row['patched']) == ('failed', 'passed') and
                              (failure['failed_assertions'] or 0) > 0 and not failure['timed_out'] and
                              not failure['infrastructure_tcl_error'])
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
