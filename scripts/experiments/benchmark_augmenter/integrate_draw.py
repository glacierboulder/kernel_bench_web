#!/usr/bin/env python3
"""Register reviewed, B/F-verified DRAW candidates in their source suite."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[3]
BENCH = PROJECT / 'benchmarks/occt'
sys.path.insert(0, str(PROJECT))
from backend.catalog import validate_bundle

RUNNER = '''pload TOPTEST
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
set ::env(KERNFORGE_DRAW_OUTPUT) [pwd]
source [file join [file dirname [info script]] draw-checks.tcl]
rename kf_record kf_record_original
proc kf_record {event value} {
    if {$event eq "brep_valid" && ![string match {*This shape seems to be valid*} $value]} {error "invalid input: $value"}
    if {$event in {check_error missing_operand snapshot_error unsupported operation_error}} {error "operation or input error: $value"}
    kf_record_original $event $value
}
rename kf_observe kf_observe_original
proc kf_observe {name object value {token {}}} {
    kf_observe_original $name $object $value $token
    if {![info exists ::expected($name)]} {return}
    lassign $::expected($name) expected tolerance kind
    if {$kind eq "bool"} {set ok [expr {$value eq $expected}]} else {
        if {![::single20::finite $value]} {error "invalid numeric observation: $name $value"}
        set ok [expr {abs(double($value)-$expected) <= $tolerance}]
    }
    ::single20::assert $name $ok "$name=$value expected=$expected tolerance=$tolerance" numeric
}
'''


def integrate(root, issue):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', issue):
        raise ValueError('invalid issue identity')
    case = root / 'cases' / issue
    audit = json.loads((case / 'duplicate-audit.json').read_text())
    validation = json.loads((case / 'standard-validation.json').read_text())
    verified = {row['id'] for row in validation['results'] if row['matches']}
    samples = [row['sample_id'] for row in audit['records'] if row['status'] == 'different_input']
    if not samples or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', x) for x in samples):
        raise ValueError('no valid reviewed distinct candidates')
    if len(set(samples)) != len(samples) or any('augment-' + sample not in verified for sample in samples):
        raise ValueError('candidate has not passed standard B/F verification')
    bundle = validate_bundle(BENCH)
    groups = [g for g in bundle['groups'].values() if g['kind'] == 'single' and len(g['members']) == 1
              and g['members'][0]['issue_id'] == issue]
    if len(groups) != 1:
        raise ValueError('issue does not identify exactly one single-issue group')
    ref = groups[0]['evaluation_suite']
    entries = json.loads((BENCH / 'catalog.json').read_text())['evaluation_suites']
    suite_path = BENCH / next(e['path'] for e in entries if e['id'] == ref['id'] and e['version'] == ref['version'])
    suite = json.loads(suite_path.read_text())
    existing = {row['id'] for row in suite['checkpoints']}
    destination = BENCH / 'evaluation/cases/augmented' / issue
    destination.mkdir(parents=True, exist_ok=True)
    installed = []
    count = 0
    for sample in samples:
        target_id = issue + '-aug-' + sample[:16]
        if target_id in existing:
            continue
        candidate = case / 'candidates' / sample
        test = json.loads((candidate / 'test-bundle.json').read_text())['test']
        script_name = Path(test.get('script', '')).name
        if not script_name or test['script'] != '/workspace/tests/' + script_name:
            raise ValueError('candidate is not a direct DRAW script')
        observations = test.get('observations', [])
        if not observations or len({x['name'] for x in observations}) != len(observations):
            raise ValueError('missing or duplicate observations')
        lines = []
        for item in observations:
            name, value, tolerance = item['name'], item['expected'], item.get('tolerance', 0)
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', name) or type(value) not in (bool, int, float) or type(tolerance) not in (int, float) or not math.isfinite(value) or not math.isfinite(tolerance) or tolerance < 0:
                raise ValueError('invalid observation')
            kind = 'bool' if type(value) is bool else 'number'
            rendered = str(value).lower() if kind == 'bool' else str(value)
            lines.append(f'set ::expected({name}) {{{rendered} {tolerance} {kind}}}')
        source = (candidate / 'tests' / script_name).read_text()
        final = destination / sample
        if final.exists():
            raise ValueError('candidate destination already exists')
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=destination) as tmp:
            stage = Path(tmp) / 'candidate'
            stage.mkdir()
            shutil.copytree(candidate / 'tests', stage / 'tests')
            shutil.copy2(root / 'augmenter-bundle/tools/draw-checks.tcl', stage / 'draw-checks.tcl')
            (stage / 'runner.tcl').write_text(RUNNER)
            public_root = (case / 'candidate-assets/public/assets').resolve(strict=True)
            for rel in set(re.findall(r'/workspace/input/assets/([A-Za-z0-9_./-]+)', source)):
                src = (public_root / rel).resolve(strict=True)
                if not src.is_relative_to(public_root) or not src.is_file():
                    raise ValueError('public asset escapes task')
                dst = stage / 'public' / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            source = source.replace('/workspace/tests/', '$::augmenter_tests/')
            source = source.replace('/workspace/input/assets/', '$::augmenter_public/')
            if '/workspace/' in source:
                raise ValueError('unresolved workspace path in candidate')
            header = ('set ::augmenter_tests [file join [file dirname [info script]] tests]\n'
                      'set ::augmenter_public [file join [file dirname [info script]] public]\n'
                      'source [file join [file dirname [info script]] runner.tcl]\n')
            (stage / 'case.tcl').write_text(header + '\n'.join(lines) + '\n' + source + '\n::single20::finish\n')
            os.rename(stage, final)
        suite['checkpoints'].append({'id': target_id, 'issue_id': issue, 'category': 'neighborhood',
            'visibility': 'hidden', 'runner': 'draw_case_v1', 'oracle': 'draw_test_done_v1',
            'case': (final / 'case.tcl').relative_to(BENCH).as_posix(), 'timeout_seconds': 180, 'required': True,
            'runner_options': {'expected_assertion_ids': [x['name'] for x in observations], 'case_timeout_seconds': 150}})
        installed.extend(p.relative_to(BENCH).as_posix() for p in final.rglob('*') if p.is_file() and p.name != 'case.tcl')
        count += 1
    suite.setdefault('support_files', [])
    for support in ['evaluation/cases/single20/assertions.tcl', *installed]:
        if support not in suite['support_files']:
            suite['support_files'].append(support)
    with tempfile.NamedTemporaryFile('w', dir=suite_path.parent, encoding='utf-8', delete=False) as out:
        json.dump(suite, out, indent=2, ensure_ascii=False)
        out.write('\n')
        temporary = out.name
    os.replace(temporary, suite_path)
    return count


if __name__ == '__main__':
    print(integrate(Path(sys.argv[1]).resolve(), sys.argv[2]))
