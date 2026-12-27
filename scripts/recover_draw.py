"""Convert archived two-operand DRAW plans into native named checks."""
import hashlib
import json
import re
from pathlib import Path


def plan_case(files, test, body):
    # Retain the original setup, including the type guards for every step.
    key = test['id']
    name = Path(test['plan']).name
    raw = files[f'cases/{key}/tests/{name}']
    bundle = json.loads(files[f'cases/{key}/test-bundle.json'])
    declared = [f['asset']['sha256'] for f in bundle['files'] if f['path'] == name]
    if declared != [hashlib.sha256(raw).hexdigest()]:
        raise ValueError('plan asset differs from manifest')
    plan = json.loads(raw)
    op = plan['operation']
    flag = {'bcommon': '-O', 'bsection': '-S', 'bcut': '-C', 'bfuse': '-F'}[op['command']]
    out, (a, b) = op['out'], op['args']
    if not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', v) for v in (out, a, b)):
        raise ValueError('invalid operand name')
    before, sep, rest = body.partition('kfObserve precondition 0 ')
    if (not sep or before.count('kfObserve object ') != len(plan['steps'])
            or [p['kind'] for p in plan['preconditions']] != ['brep_valid','brep_valid','boolean_arguments']
            or {p['object'] for p in plan['preconditions'][:2]} != {a,b}):
        raise ValueError('unrecognized construction or precondition')
    # kf_run checks both shapes and BOP arguments before the operation.
    expected = [f"kfObserve precondition {i} {{checkshape {p['object']}}}"
                for i, p in enumerate(plan['preconditions'][:2])]
    expected.extend([f'kfObserve precondition 2 {{bopargcheck {a} {b} {flag} #F}}',
                     'kfMark operation 0 {started}', f"{op['command']} {out} {a} {b}",
                     f'kfObserve result 0 {{kfType {out}}}'])
    lines = [before, f"kf_run {op['command']} {out} {a} {b}"]
    observations = []
    for i, check in enumerate(plan['assertions']):
        kind = check['kind']
        name = f'{kind}_{i}'
        command = {'count':f'nbshapes {out}', 'length':f'lprops {out}', 'area':f'sprops {out}',
                   'volume':f'vprops {out} 0.0000001 c', 'valid_shape':f'checkshape {out}'}[kind]
        expected.append(f'kfObserve assertion {i} {{{command}}}')
        if kind == 'volume':
            lines.extend([f'set props [{command}]',
                          r'if {![regexp -nocase {Mass\s*:\s*([-+0-9.eE]+)} $props match mass]} {error "volume missing"}',
                          f'kf_observe {name} {out} $mass $mass'])
        elif kind == 'count':
            if check['entity'] not in ('vertex','face','solid','edge'):
                raise ValueError('unsupported entity')
            lines.append(f"kf_measure {name} count {out} {check['entity']}")
        else:
            lines.append(f'kf_measure {name} {kind} {out}')
        observations.append(dict(name=name, expected=True if kind=='valid_shape' else check['expected'],
                                 tolerance=check.get('tolerance',0)))
    if (sep+rest).splitlines() != expected:
        raise ValueError('plan does not describe the archived operation and assertions')
    return dict(test, observations=observations), '\n'.join(lines)


def reviewed_case(item, candidate, files, cp, review):
    """Rebuild only the archived script and assertions bound to the signed-off replay."""
    key = candidate['id']
    record = review['samples'][cp['id']]
    bundle = files[f'cases/{key}/test-bundle.json']
    test = json.loads(bundle)['test']
    script = files[cp['case']]
    if not (cp['issue_id'] == item['issue_id'] and test['id'] == key
            and cp['runner'] == candidate['runner'] == 'draw_case_v1'
            and cp['visibility'] == 'hidden' and cp['required'] and cp['category'] == 'neighborhood'
            and candidate['duplicate_review'] == 'candidate_retained'
            and review['archive_sha256'] == item['archive_sha256']
            and review['reference_sha256'] == item['reference_sha256']
            and record['script_sha256'] == hashlib.sha256(script).hexdigest()
            and record['bundle_sha256'] == hashlib.sha256(bundle).hexdigest()
            and record['baseline'] == candidate['baseline'] in ('geometry_fail', 'cpu_limit')
            and record['patched'] == candidate['fixed'] == 'geometry_pass'
            and bool(test.get('performance_checkpoint_id')) == (record['baseline'] == 'cpu_limit')):
        raise ValueError('review identity differs: ' + key)
    body = script.decode()
    if 'plan' in test:
        test, body = plan_case(files, test, body)
    checks = test['observations']
    if not checks or len(checks) != len(record['assertions']):
        raise ValueError('missing assertions: ' + key)
    for check, result in zip(checks, record['assertions']):
        expected = True if result['kind'] == 'valid_shape' and result['expected'] == 'valid' else result['expected']
        if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', check['name'])
                or type(expected) not in (bool, int, float)
                or check['expected'] != expected or check.get('tolerance', 0) != result['tolerance']):
            raise ValueError('assertion differs from review: ' + key)
    return test, body.encode()
