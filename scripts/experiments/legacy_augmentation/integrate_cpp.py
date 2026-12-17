#!/usr/bin/env python3
"""Register independently verified, reviewed C++ candidates in their source suite."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[3]
BENCH = PROJECT / 'benchmarks/occt'
sys.path.insert(0, str(PROJECT))
from backend.catalog import validate_bundle


def integrate(root, issue):
    case = root / 'cases' / issue
    audit = json.loads((case / 'duplicate-audit.json').read_text())
    validation = json.loads((case / 'standard-validation.json').read_text())
    verified = {row['id'] for row in validation['results'] if row['matches']}
    samples = [row['sample_id'] for row in audit['records'] if row['status'] == 'different_input']
    if not samples:
        raise ValueError('no reviewed distinct C++ candidates')
    if any('augment-' + sample not in verified for sample in samples):
        raise ValueError('candidate has not passed standard B/F verification')
    bundle = validate_bundle(BENCH)
    groups = [g for g in bundle['groups'].values()
              if g['kind'] == 'single' and len(g['members']) == 1 and g['members'][0]['issue_id'] == issue]
    if len(groups) != 1:
        raise ValueError('issue does not identify exactly one single-issue group')
    group = groups[0]
    ref = group['evaluation_suite']
    catalog = json.loads((BENCH / 'catalog.json').read_text())
    entry = next(row for row in catalog['evaluation_suites'] if row['id'] == ref['id'] and row['version'] == ref['version'])
    suite_path = BENCH / entry['path']
    suite = json.loads(suite_path.read_text())
    existing = {row['id'] for row in suite['checkpoints']}
    standard_root = case / 'standard-suite'
    standard = json.loads((standard_root / 'suite.json').read_text())
    additions = [row for row in standard['checkpoints'] if row['id'].removeprefix('augment-') in samples]
    if len(additions) != len(samples) or any(row['runner'] != 'cpp_case_v1' for row in additions):
        raise ValueError('reviewed candidates do not match the C++ standard suite')
    destination = BENCH / 'evaluation/cases/augmented' / issue
    destination.mkdir(parents=True, exist_ok=True)
    installed = []
    for checkpoint in additions:
        sample = checkpoint['id'].removeprefix('augment-')
        target_id = issue + '-aug-' + sample[:16]
        if target_id in existing:
            continue
        source = (standard_root / checkpoint['case']).resolve(strict=True)
        if not source.is_relative_to(standard_root.resolve()):
            raise ValueError('candidate source escapes standard suite')
        final = destination / sample
        if final.exists():
            raise ValueError('candidate destination already exists: ' + str(final))
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=destination) as tmp:
            stage = Path(tmp) / 'candidate'
            shutil.copytree(source.parent, stage)
            inputs = []
            for index, item in enumerate(checkpoint['runner_options']['inputs']):
                original = (standard_root / item).resolve(strict=True)
                if not original.is_relative_to(standard_root.resolve()) or not original.is_file():
                    raise ValueError('candidate input escapes standard suite')
                copied = stage / 'inputs' / str(index) / original.name
                copied.parent.mkdir(parents=True)
                shutil.copy2(original, copied)
                inputs.append((final / copied.relative_to(stage)).relative_to(BENCH).as_posix())
            os.rename(stage, final)
        row = dict(checkpoint)
        row['id'] = target_id
        row['case'] = (final / source.name).relative_to(BENCH).as_posix()
        row['runner_options'] = {**checkpoint['runner_options'], 'inputs': inputs}
        suite['checkpoints'].append(row)
        installed.extend(path.relative_to(BENCH).as_posix() for path in final.rglob('*')
                         if path.is_file() and path != final / source.name)
    suite.setdefault('support_files', [])
    suite['support_files'].extend(path for path in installed if path not in suite['support_files'])
    with tempfile.NamedTemporaryFile('w', dir=suite_path.parent, encoding='utf-8', delete=False) as output:
        json.dump(suite, output, indent=2, ensure_ascii=False)
        output.write('\n')
        temporary = output.name
    os.replace(temporary, suite_path)
    return len(additions)


if __name__ == '__main__':
    print(integrate(Path(sys.argv[1]).resolve(), sys.argv[2]))
