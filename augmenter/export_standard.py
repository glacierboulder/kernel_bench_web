#!/usr/bin/env python3
"""Export replayed samples as a standalone candidate DRAW or C++ suite."""
import hashlib
import runpy
import json
import shutil
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
HELPERS = ['io.mjs', 'workspace.mjs', 'checks.mjs', 'sandbox.mjs', 'evidence.mjs',
           'draw-validation.mjs', 'test-augmentation-verification.mjs', 'check_candidate.mjs']


def install_checker(root, out):
    checker = out / 'portable/check_candidate.mjs'
    checker.parent.mkdir(parents=True)
    versions = json.loads((root / 'dependencies.json').read_text())
    for name in HELPERS:
        src = HERE / 'runtime' / name
        frozen = [value for key, value in versions.items() if Path(key).parts[-2:] == ('runtime', name)]
        if frozen != [hashlib.sha256(src.read_bytes()).hexdigest()]:
            raise ValueError('replay helper changed: ' + str(src))
        shutil.copy2(src, checker.parent / name)
    shutil.copy2(HERE / 'standard_engine.py', out / 'engine.py')
    return checker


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
        if (out / 'suite.json').exists():
            raise ValueError('candidate suite already exists')
        # A killed export must not leave an unrecoverable, half-written suite.
        import time
        out.rename(case / f'incomplete-suite-{time.time_ns()}')
    out.mkdir()
    shared = out / 'shared'
    shutil.copytree(case / 'candidate-assets', shared)
    checker = install_checker(root, out)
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
            trusted = root / 'augmenter-bundle/tools/validate-draw.py'
            if validator.read_bytes() != trusted.read_bytes():
                raise ValueError('validator differs from staged tools')
            compile_case = runpy.run_path(str(trusted))['compile_case']
            setup, operation, _ = compile_case(json.loads(script.read_text()), shared / 'public/assets')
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
