#!/usr/bin/env python3
"""Materialize the checked, distinct 32578 cases as native DRAW checkpoints."""
import json
from pathlib import Path
import shutil
import sys

PROJECT = Path(__file__).resolve().parents[3]
BENCH = PROJECT / 'benchmarks/occt'


def integrate(root):
    issue = 'occt-32578'
    case = root / 'cases' / issue
    audit = json.loads((case / 'duplicate-audit.json').read_text())
    selected = [x for x in audit['records'] if x['status'] == 'different_input']
    if not selected:
        raise ValueError('no proved distinct samples')
    suite_path = BENCH / 'evaluation/suites/occt-32578-suite/1.json'
    suite = json.loads(suite_path.read_text())
    directory = BENCH / 'evaluation/cases/occt32578/augmented'
    if directory.exists():
        raise ValueError('augmentation destination already exists')
    directory.mkdir(parents=True)
    shutil.copy2(root / 'augmenter-bundle/tools/draw-checks.tcl', directory / 'draw-checks.tcl')
    helper = directory / 'runner.tcl'
    helper.write_text('''pload TOPTEST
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
    if {$name ne "result_exists" || $value ni {true false}} {error "unexpected observation"}
    ::single20::assert result_exists [expr {$value eq "true"}] "result_exists=$value" numeric
}
''')
    existing = {cp['id'] for cp in suite['checkpoints']}
    for row in selected:
        sample = row['sample_id']
        candidate = case / 'candidates' / sample
        bundle = json.loads((candidate / 'test-bundle.json').read_text())
        test = bundle['test']
        if test.get('observations') != [{'name':'result_exists', 'expected':True}]:
            raise ValueError('unexpected assertion contract: ' + sample)
        original = (candidate / 'tests' / Path(test['script']).name).read_text()
        original = original.replace('/workspace/input/assets/members/occt-32578/public/', '$::augmenter_assets/')
        if '/workspace/' in original:
            raise ValueError('unresolved workspace input in ' + sample)
        name = 'aug-' + sample[:16] + '.tcl'
        target = directory / name
        target.write_text('set ::augmenter_assets [file join [file dirname [info script]] .. assets]\n'
                          'source [file join [file dirname [info script]] runner.tcl]\n'
                          + original + '\n::single20::finish\n')
        checkpoint_id = '32578-aug-' + sample[:16]
        if checkpoint_id in existing:
            raise ValueError('checkpoint already registered: ' + checkpoint_id)
        suite['checkpoints'].append({'id':checkpoint_id, 'issue_id':issue, 'category':'neighborhood',
            'visibility':'hidden', 'runner':'draw_case_v1', 'oracle':'draw_test_done_v1',
            'case':target.relative_to(BENCH).as_posix(), 'timeout_seconds':180, 'required':True,
            'runner_options':{'expected_assertion_ids':['result_exists'], 'case_timeout_seconds':180}})
    for file in (helper, directory / 'draw-checks.tcl'):
        suite['support_files'].append(file.relative_to(BENCH).as_posix())
    suite_path.write_text(json.dumps(suite, indent=2, ensure_ascii=False) + '\n')
    return len(selected)


if __name__ == '__main__':
    print('integrated', integrate(Path(sys.argv[1]).resolve()))
