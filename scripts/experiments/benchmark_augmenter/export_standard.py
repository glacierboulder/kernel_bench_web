#!/usr/bin/env python3
"""Export replayed samples as a standalone candidate DRAW suite."""
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
KF = (PROJECT.parent / 'kernforge').resolve()
HELPERS = ['io.mjs', 'execution/workspace.mjs', 'execution/checks.mjs', 'execution/sandbox.mjs',
           'campaign-support/evidence.mjs', 'campaign-support/draw-validation.mjs',
           'evaluation/test-augmentation-verification.mjs']


def export(root, issue):
    case = root / 'cases' / issue
    summary = json.loads((case / 'summary.json').read_text())
    selected, seen = set(), set()
    for row in summary['candidates']:
        key = tuple(row[k] for k in ('input_sha256', 'script_sha256', 'oracle_sha256'))
        if key not in seen:
            seen.add(key)
            selected.add(row['test_id'])
    out = case / 'standard-suite'
    if out.exists():
        raise ValueError('candidate suite already exists')
    out.mkdir()
    shared = out / 'shared'
    shutil.copytree(case / 'candidate-assets', shared)
    checker = out / 'portable/web/scripts/experiments/benchmark_augmenter/check_candidate.mjs'
    checker.parent.mkdir(parents=True)
    shutil.copy2(PROJECT / 'scripts/experiments/benchmark_augmenter/check_candidate.mjs', checker)
    versions = json.loads((root / 'dependencies.json').read_text())
    for rel in HELPERS:
        src = KF / 'src' / rel
        if hashlib.sha256(src.read_bytes()).hexdigest() != versions[str(src)]:
            raise ValueError('Kernforge helper changed: ' + str(src))
        target = out / 'portable/kernforge/src' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    shutil.copy2(PROJECT / 'scripts/experiments/benchmark_augmenter/standard_engine.py', out / 'engine.py')
    material = json.loads((case / 'source-job/manifest.json').read_text())['task']
    checkpoints = []
    for sample in sorted(selected):
        source = case / 'candidates' / sample
        target = out / 'cases' / sample
        shutil.copytree(source, target, ignore=shutil.ignore_patterns('independent-*'))
        bundle = json.loads((target / 'test-bundle.json').read_text())
        test = bundle['test']
        if test.get('cpp'):
            source = target / 'tests' / Path(test['cpp']).name
            cpp = source.read_text()
            if '/workspace/' in cpp:
                raise ValueError('C++ candidate contains a workspace-specific path: ' + sample)
            original = json.loads((shared / 'public/assets/public-original/manifest.json').read_text())
            records = [record for record in original['checkpoints'] if record.get('runner') == 'cpp_case_v1']
            if len(records) != 1:
                raise ValueError('expected one public C++ original: ' + issue)
            record = records[0]
            checkpoints.append({'id': 'augment-' + sample, 'issue_id': issue, 'category': 'neighborhood',
                'visibility': 'hidden', 'runner': 'cpp_case_v1', 'oracle': 'stdout_contains_v1',
                'case': source.relative_to(out).as_posix(), 'timeout_seconds': 180, 'required': True,
                'runner_options': {'libraries': record['libraries'],
                    'inputs': [(shared / 'public/assets/public-original/cases' / item).relative_to(out).as_posix()
                               for item in record['inputs']],
                    'stdout_contains': ['KF_CPP_COMPLETE'], 'observations': test['observations']}})
            continue
        script = target / 'tests' / Path(test.get('script') or test['plan']).name
        if test.get('script'):
            tcl = script.read_text()
        else:
            validator = shared / 'tools/validate-draw.py'
            spec = importlib.util.spec_from_file_location('candidate_validator', validator)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            setup, operation, _ = module.compile_case(json.loads(script.read_text()), shared / 'public/assets')
            tcl = setup + operation
        (target / 'case.tcl').write_text(tcl)
        manifest = {'checker': checker.relative_to(out).as_posix(), 'candidate': target.relative_to(out).as_posix(),
                    'public': (shared / 'public').relative_to(out).as_posix(), 'tools': shared.relative_to(out).as_posix(),
                    'case_sha256': hashlib.sha256((target / 'case.tcl').read_bytes()).hexdigest(),
                    'bundle_sha256': hashlib.sha256((target / 'test-bundle.json').read_bytes()).hexdigest()}
        (target / 'case.json').write_text(json.dumps(manifest, indent=2) + '\n')
        checkpoints.append({'id': 'augment-' + sample, 'issue_id': issue, 'category': 'neighborhood',
                            'visibility': 'hidden', 'runner': 'draw_case_v1', 'oracle': 'draw_test_done_v1',
                            'case': (target / 'case.tcl').relative_to(out).as_posix(),
                            'timeout_seconds': 180, 'required': True})
    suite = {'schema_version': 1, 'id': 'augmentation-' + issue, 'version': '1',
             'title': 'Candidate neighborhood tests for ' + issue,
             'source_ids': [material['source']['source_id']], 'group_ids': [material['group_id']],
             'checkpoints': checkpoints,
             'support_files': [p.relative_to(out).as_posix() for p in sorted(out.rglob('*'))
                               if p.is_file() and p.name != 'case.tcl']}
    (out / 'suite.json').write_text(json.dumps(suite, indent=2) + '\n')
    return suite


if __name__ == '__main__':
    print(json.dumps(export(Path(sys.argv[1]).resolve(), sys.argv[2])))
