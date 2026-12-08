#!/usr/bin/env python3
"""Register verified, distinct candidates as native checkpoints."""
import json
from pathlib import Path
import shutil
import sys

PROJECT = Path(__file__).resolve().parents[3]
BENCH = PROJECT / 'benchmarks/occt'


def integrate(root, number):
    issue = "occt-" + number
    case = root / "cases" / issue
    audit = json.loads((case / 'duplicate-audit.json').read_text())
    selected = [row for row in audit['records'] if row['status'] == 'different_input']
    if not selected:
        raise ValueError('no distinct candidates')
    suite_path = BENCH / (f'evaluation/suites/new/{issue}/1.json' if number == '25111' else f'evaluation/suites/{issue}-suite/1.json')
    suite = json.loads(suite_path.read_text())
    ids = {row['id'] for row in suite['checkpoints']}
    selected = [row for row in selected if number + '-aug-' + row['sample_id'][:16] not in ids]
    if not selected:
        return 0
    directory = BENCH / f'evaluation/cases/occt{number}/augmented'
    directory.mkdir(exist_ok=True, parents=True)
    shutil.copy2(root / 'augmenter-bundle/tools/draw-checks.tcl', directory / 'draw-checks.tcl')
    runner = '''pload TOPTEST
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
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
    if {$kind eq "bool"} {
        set ok [expr {$value eq $expected}]
    } else {
        if {![::single20::finite $value]} {error "invalid numeric observation: $name $value"}
        set ok [expr {abs(double($value)-$expected) <= $tolerance}]
    }
    ::single20::assert $name $ok "$name=$value expected=$expected tolerance=$tolerance" numeric
}
'''
    runner_path = directory / 'runner.tcl'
    if runner_path.exists() and runner_path.read_text() != runner:
        raise ValueError('existing runner has a different assertion contract: ' + str(runner_path))
    runner_path.write_text(runner)
    for row in selected:
        sample = row['sample_id']
        candidate = case / 'candidates' / sample
        test = json.loads((candidate / 'test-bundle.json').read_text())['test']
        observations = test['observations']
        names = [item['name'] for item in observations]
        if len(set(names)) != len(names) or any(not isinstance(item['expected'], (int, float)) for item in observations):
            raise ValueError('unexpected observation contract: ' + sample)
        source = (candidate / 'tests' / Path(test['script']).name).read_text()
        source = source.replace(f'/workspace/input/assets/members/{issue}/public/', '$::augmenter_assets/')
        if '/workspace/' in source:
            raise ValueError('unresolved workspace input: ' + sample)
        def entry(item):
            value = item['expected']
            kind = 'bool' if isinstance(value, bool) else 'number'
            value = str(value).lower() if kind == 'bool' else value
            return f"set ::expected({item['name']}) {{{value} {item.get('tolerance', 0)} {kind}}}"
        expected = '\n'.join(entry(item) for item in observations)
        target = directory / ('aug-' + sample[:16] + '.tcl')
        assets = '.. .. single20 occt-25111 1' if number == '25111' else '.. assets'
        target.write_text(f'set ::augmenter_assets [file join [file dirname [info script]] {assets}]\nsource [file join [file dirname [info script]] runner.tcl]\n' + expected + '\n' + source + '\n::single20::finish\n')
        suite['checkpoints'].append({'id': number + '-aug-' + sample[:16], 'issue_id': issue,
            'category': 'neighborhood', 'visibility': 'hidden', 'runner': 'draw_case_v1',
            'oracle': 'draw_test_done_v1', 'case': target.relative_to(BENCH).as_posix(),
            'timeout_seconds': 120, 'required': True,
            'runner_options': {'expected_assertion_ids': names, 'case_timeout_seconds': 120}})
    for name in ('runner.tcl', 'draw-checks.tcl'):
        path = (directory / name).relative_to(BENCH).as_posix()
        if path not in suite['support_files']:
            suite['support_files'].append(path)
    suite_path.write_text(json.dumps(suite, indent=2, ensure_ascii=False) + '\n')
    return len(selected)


if __name__ == '__main__':
    print(integrate(Path(sys.argv[1]).resolve(), sys.argv[2]))
