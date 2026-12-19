"""Check registered checkpoints and regression controls with the frozen evaluator."""
import json
from pathlib import Path
import tempfile

from backend.catalog import validate_bundle
from backend.freeze import freeze_evaluation
from backend.suite_driver import checkpoint_status, cpu_regression
from augmenter.progress import read, write
from augmenter.sandbox_replay import execute


def comparison(checkpoint, case, supervisor):
    row = {'id': checkpoint['id']}
    for side in ('baseline', 'patched'):
        source = case / ('source-job/control/baseline' if side == 'baseline' else 'source-job/repairer-source')
        build = Path(read(case / f'build-{side}.json')['directory'])
        verdict = execute(checkpoint, suite=supervisor / 'cases/bundle', build=build, source=source,
                          supervisor=supervisor)
        row[side] = checkpoint_status(verdict)
        detail = verdict.get('result', {})
        base = detail.get('raw_result', {}).get('base_runner', detail)
        evidence = {key: base.get(key) for key in
                    ('failed_assertions', 'assertions', 'timed_out', 'infrastructure_tcl_error', 'occt_error_detected')}
        if checkpoint['runner'] == 'cpp_case_v1' and base.get('protocol') == 'occt-checkpoint-v1':
            evidence['failed_assertions'] = sum(a.get('status') == 'fail' for a in base.get('assertions', []))
        if side == 'baseline' and row[side] == 'timeout':
            evidence['cpu_regression'] = cpu_regression(checkpoint, detail)
        if row[side] in ('error', 'timeout', 'inconclusive', 'not_run'):
            evidence['diagnostic'] = detail
        row[side + '_evidence'] = evidence
    failure = row['baseline_evidence']
    if checkpoint['category'] == 'regression':
        row['matches'] = (row['baseline'], row['patched']) == ('passed', 'passed')
    elif row['baseline'] == 'timeout':
        row['matches'] = failure['cpu_regression'] and row['patched'] == 'passed'
    else:
        row['matches'] = ((row['baseline'], row['patched']) == ('failed', 'passed')
                          and (failure['failed_assertions'] or 0) > 0 and not failure['timed_out']
                          and not failure['infrastructure_tcl_error'])
        if checkpoint['runner'] == 'cpp_case_v1':
            names = [[a['name'] for a in row[side + '_evidence']['assertions'] or []]
                     for side in ('baseline', 'patched')]
            row['matches'] = row['matches'] and names[0] == names[1]
    print(json.dumps({k: row[k] for k in ('id', 'baseline', 'patched', 'matches')}), flush=True)
    return row


def verify(root, issue, checkpoint_ids):
    bench = Path(__file__).resolve().parents[1] / 'benchmarks/occt'
    case = root / 'cases' / issue
    bundle = validate_bundle(bench)
    lock = read(bench / 'singles.lock.json')['singles'][issue]
    suite = read(bench / lock['suite'])
    source = bundle['sources'][lock['source_id']]
    toolchain = read(bench / lock['toolchain'])
    if not checkpoint_ids or len(set(checkpoint_ids)) != len(checkpoint_ids):
        raise ValueError('empty or duplicate checkpoint IDs')
    with tempfile.TemporaryDirectory(prefix='augmenter-native-') as temp:
        work = Path(temp)
        freeze_evaluation(bundle, read(bench / 'catalog.json'), suite, source, toolchain, work)
        checkpoints = read(work / 'suite.json')['checkpoints']
        selected = [c for c in checkpoints if c['id'] in checkpoint_ids and c['category'] != 'regression']
        if len(selected) != len(checkpoint_ids):
            raise ValueError('unknown checkpoint ID or regression already included as a control')
        results = [comparison(c, case, work / 'supervisor') for c in selected]
        controls = [comparison(c, case, work / 'supervisor') for c in checkpoints if c['category'] == 'regression']
    write(case / 'integrated-validation.json',
          {'results': results, 'controls': controls, 'control_checkpoint_ids': [c['id'] for c in controls]})
    if not all(row['matches'] for row in results + controls):
        raise RuntimeError('registered checkpoint or regression mismatch, inspect integrated-validation.json')
