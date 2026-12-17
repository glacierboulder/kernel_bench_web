"""Validate a declarative DRAW case without executing model-authored Tcl."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import tempfile

NAME = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}')
ASSET = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*')
TYPES = {'shape', 'solid', 'face', 'edge', 'wire', 'shell', 'compound', 'vertex', 'curve', 'surface'}
BOP = {'bsection': '-S', 'bcut': '-C', 'bcommon': '-O', 'bfuse': '-F'}
STRATEGIES = {'shrink_gap', 'move_trigger_away', 'rigid_transform', 'swap_operands', 'vary_scale', 'vary_trim', 'preserve_trigger_in_proxy'}


probe_file = Path(__file__).with_name('draw-probe.py')
spec = importlib.util.spec_from_file_location('draw_probe',probe_file)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
precondition = probe.precondition
measured = probe.measured
NUMBER = probe.NUMBER


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(record, required, optional=()):
    require(isinstance(record, dict) and set(required) <= record.keys() <= set(required) | set(optional),
            f'expected fields {required}, optional {optional}')


def num(value, positive=False):
    require(type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e12 and
            (not positive or value > 0), 'invalid finite numeric parameter')
    return str(value)


def identifier(value):
    require(isinstance(value, str) and NAME.fullmatch(value), 'invalid DRAW object name')
    return value


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compile_case(plan, assets):
    fields(plan, ('schema_version', 'seed', 'steps', 'operation', 'preconditions', 'assertions', 'coverage'),
           ('purpose','revision_reason','parameter_strategy'))
    require(isinstance(plan.get('parameter_strategy',''),str) and
            ('parameter_strategy' not in plan or plan['parameter_strategy'] in STRATEGIES),
            'invalid public parameter strategy')
    require(plan['schema_version'] == 'kernforge.draw-case.v1', 'unknown case schema')
    require(isinstance(plan['coverage'], str) and 0<len(plan['coverage'].strip())<=2000, 'coverage rationale required')
    require(isinstance(plan.get('revision_reason',''),str) and len(plan.get('revision_reason',''))<=1000, 'invalid revision reason')
    require(plan.get('purpose', 'regression') in ('regression', 'reproduction', 'protection', 'invalid_input'),
            'unknown test purpose')
    require(isinstance(plan['steps'], list) and 0 < len(plan['steps']) <= 48, '1–48 construction steps required')
    require(isinstance(plan['preconditions'], list) and 0 < len(plan['preconditions']) <= 12,
            '1–12 input preconditions required')
    require(isinstance(plan['assertions'], list) and 0 < len(plan['assertions']) <= 12,
            '1–12 geometry assertions required')
    seed = plan['seed']
    fields(seed, ('kind','id'))
    require(seed['kind'] in ('analytic','public_asset','public_original') and isinstance(seed['id'],str)
            and all(ASSET.fullmatch(part) for part in seed['id'].split('/')), 'identify a public seed or an analytic template')
    objects = {}
    spheres = {}
    used_assets = {}
    if seed['kind'] != 'analytic':
        seed_path=assets/seed['id']
        require(assets.resolve() in seed_path.resolve().parents and seed_path.is_file(), 'public seed not found')
        used_assets[seed['id']]=sha(seed_path.read_bytes())
    lines = [
        'proc kfType {name} { return [string toupper [string range [whatis $name] [string length $name] end]] }',
        'proc kfMark {kind index text} { puts "KF_CASE ${kind} ${index} [binary encode hex [encoding convertto utf-8 $text]]" }',
        'proc kfDistance {name a b} { uplevel #0 [list distmini $name $a $b]; return "distance: [uplevel #0 [list dval ${name}_val]]" }',
        'proc kfObserve {kind index command} {',
        '  if {[catch {uplevel #0 $command} value]} { kfMark ${kind}_error $index $value } else { kfMark $kind $index $value }',
        '}',
    ]

    def reference(name):
        name = identifier(name)
        require(name in objects, f'object used before definition: {name}')
        return name

    def observe(kind, index, command):
        lines.append(f'kfObserve {kind} {index} {{{command}}}')

    for index, step in enumerate(plan['steps']):
        fields(step, ('command', 'out', 'type', 'args'))
        cmd, out, object_type, args = step['command'], identifier(step['out']), step['type'], step['args']
        require(object_type in TYPES and isinstance(args, list), 'invalid construction type or arguments')
        if cmd not in ('translate','ttranslate'):
            require(out not in objects, f'duplicate output object: {out}')
        if cmd == 'restore':
            require(len(args) == 1 and isinstance(args[0], str) and ASSET.fullmatch(args[0]), 'public asset alias required')
            file = assets / args[0]
            require(assets.resolve() in file.resolve().parents and file.is_file(), 'public asset does not exist')
            used_assets[args[0]] = sha(file.read_bytes())
            syntax = f'restore /workspace/input/assets/{args[0]} {out}'
        elif cmd == 'compound_child':
            require(len(args) == 2 and objects.get(reference(args[0])) == 'compound' and
                    type(args[1]) is int and 1 <= args[1] <= 48,
                    'compound_child requires a declared compound and a one-based child index')
            temporary = f'_kf_compound_{index}'
            syntax = f'copy {args[0]} {temporary}\nexplode {temporary}\ncopy {temporary}_{args[1]} {out}'
        elif cmd in ('box', 'psphere', 'pcylinder', 'plane'):
            arities = {'box': (3, 6), 'psphere': (1,2), 'pcylinder': (2,3), 'plane': (3,6,9)}
            require(len(args) in arities[cmd], f'wrong {cmd} arity')
            dimensions = {'box': 3, 'psphere': 1, 'pcylinder': 2, 'plane': 0}[cmd]
            if (cmd == 'pcylinder' and len(args) == 3) or (cmd == 'psphere' and len(args) == 2):
                require(objects[reference(args[0])] == 'surface', 'primitive axis must be a declared plane')
                argv = [args[0], *[num(x, positive=True) for x in args[1:]]]
            else:
                argv = [num(x, dimensions > 0 and i >= len(args)-dimensions) for i,x in enumerate(args)]
            require(cmd != 'plane' or len(args) < 6 or any(float(x) != 0 for x in argv[3:6]), 'zero plane normal')
            syntax = ' '.join([cmd, out, *argv])
        elif cmd == 'mkface':
            require(len(args) == 5 and objects.get(reference(args[0])) == 'surface', 'mkface requires surface and UV bounds')
            bounds = [num(x) for x in args[1:]]
            require(float(bounds[0]) < float(bounds[1]) and float(bounds[2]) < float(bounds[3]), 'invalid face bounds')
            syntax = ' '.join([cmd, out, args[0], *bounds])
        elif cmd in ('translate','ttranslate'):
            require(len(args) == 3 and objects.get(reference(out)) == object_type, 'translate requires existing object and three coordinates')
            require(object_type not in ('curve','surface'), 'translate accepts topological shapes only')
            syntax = ' '.join([cmd, out, *map(num, args)])
        else:
            raise ValueError(f'unsupported construction command: {cmd}')
        if cmd == 'psphere' and len(args) == 1:
            spheres[out] = ((0, 0, 0), args[0])
        elif cmd in ('translate', 'ttranslate') and out in spheres:
            center, radius = spheres[out]
            spheres[out] = (tuple(a+b for a,b in zip(center,args)), radius)
        objects[out] = object_type
        lines += [f'kfMark constructing {index} {{{cmd}}}', syntax]
        observe('object', index, f'kfType {out}')
        lines.append(f'if {{![regexp {{\\m{type_pattern(object_type)}\\M}} [kfType {out}]]}} {{return}}')

    op = plan['operation']
    fields(op, ('command', 'out', 'args'), ('type',))
    cmd, out, args = op['command'], identifier(op['out']), op['args']
    require(out not in objects and isinstance(args, list), 'invalid operation output or arguments')
    operation_type = op.get('type', 'shape')
    require(operation_type in TYPES, 'invalid operation result type')
    if cmd in BOP:
        require(len(args) == 2, 'Boolean operation requires two operands')
        operands = list(map(reference, args))
        require(all(objects[item] not in ('curve','surface') for item in operands), 'Boolean operands must be topological shapes')
        syntax = ' '.join([cmd, out, *operands])
    elif cmd == 'mkface':
        require(len(args) == 5 and objects.get(reference(args[0])) == 'surface', 'mkface requires a surface and UV bounds')
        syntax = ' '.join([cmd, out, args[0], *map(num, args[1:])])
    elif cmd == 'restore':
        require(len(args) == 1 and isinstance(args[0], str) and ASSET.fullmatch(args[0]), 'public asset alias required')
        asset = assets / args[0]
        require(assets.resolve() in asset.resolve().parents and asset.is_file(), 'public asset does not exist')
        used_assets[args[0]] = sha(asset.read_bytes())
        syntax = f'restore /workspace/input/assets/{args[0]} {out}'
    else:
        raise ValueError('unsupported operation')

    for index, check in enumerate(plan['preconditions']):
        require(isinstance(check, dict), 'invalid precondition')
        kind = check.get('kind')
        if kind == 'brep_valid':
            fields(check, ('kind', 'object'))
            obj = reference(check['object'])
            require(objects[obj] not in ('curve','surface'), 'checkshape requires a B-Rep')
            observe('precondition', index, f'checkshape {obj}')
        elif kind == 'boolean_arguments':
            fields(check, ('kind',), ('expect','diagnostic'))
            require(cmd in BOP and check.get('expect','pass') in ('pass','fail'), 'invalid Boolean precondition')
            require('diagnostic' not in check or (cmd == 'bsection' and check['diagnostic'] is True and
                    plan['seed']['kind'] == 'public_original' and plan.get('purpose') != 'invalid_input' and
                    check.get('expect','pass') == 'pass'),
                    'Boolean diagnostics apply only to public section constructions')
            observe('precondition', index, f'bopargcheck {" ".join(operands)} {BOP[cmd]} #F')
        elif kind == 'sphere_intersection_point':
            fields(check, ('kind','objects','point','tolerance'))
            names, point = check['objects'], check['point']
            require(isinstance(names,list) and len(names)==2, 'two sphere objects required')
            require(isinstance(point,list) and len(point)==3, 'three point coordinates required')
            for coordinate in point:
                num(coordinate)
            num(check['tolerance'], positive=True)
            left, right = map(reference,names)
            if left in spheres and right in spheres:
                a, r = spheres[left]
                b, s = spheres[right]
                d = math.dist(a,b)
                residuals = [abs(math.dist(point,center)-radius) for center,radius in ((a,r),(b,s))]
                circle_exists = abs(r-s) < d < r+s
                values = ' '.join(map(str,[int(circle_exists), *residuals]))
                lines.append(f'kfMark precondition {index} {{{values}}}')
        elif kind in ('separated', 'within_distance'):
            fields(check, ('kind', 'objects', 'threshold'))
            require(isinstance(check['objects'], list) and len(check['objects']) == 2, 'distance requires two objects')
            for obj in check['objects']:
                require(objects[reference(obj)] not in ('surface','curve'), 'distmini requires B-Rep shapes')
            num(check['threshold'], positive=True)
            observe('precondition', index, f'kfDistance kf_distance_{index} {" ".join(check["objects"])}')
        else:
            raise ValueError('unsupported precondition')
    intended_failures = sum(check.get('expect') == 'fail' for check in plan['preconditions'])
    require((plan.get('purpose') == 'invalid_input') == bool(intended_failures),
            'intentional invalid input requires an explicit failing precondition')

    setup = '\n'.join(lines)+'\n'
    lines = ['kfMark operation 0 {started}', syntax]
    observe('result', 0, f'kfType {out}')
    for index, check in enumerate(plan['assertions']):
        require(isinstance(check, dict), 'invalid assertion')
        kind = check.get('kind')
        require(isinstance(check.get('basis'), str) and check['basis'].strip(), 'independent assertion basis required')
        if kind == 'empty':
            fields(check, ('kind', 'basis'))
            observe('assertion', index, f'nbshapes {out}')
        elif kind == 'rejected':
            fields(check, ('kind', 'basis'))
            require(plan.get('purpose') == 'invalid_input', 'rejection requires intentional invalid input')
        elif kind == 'valid_shape':
            fields(check, ('kind','basis'))
            observe('assertion',index,f'checkshape {out}')
        elif kind == 'count':
            fields(check, ('kind', 'basis', 'entity', 'expected'))
            require(check['entity'] in TYPES-{'curve','surface'} and type(check['expected']) is int and
                    0 <= check['expected'] <= 1000000, 'invalid topology count assertion')
            observe('assertion', index, f'nbshapes {out}')
        elif kind in ('length', 'area', 'volume'):
            fields(check, ('kind', 'basis', 'expected', 'tolerance'))
            num(check['expected'])
            num(check['tolerance'], positive=True)
            require(check['expected'] >= 0, 'expected measure cannot be negative')
            prop = {'length':'lprops','area':'sprops','volume':'vprops'}[kind]
            observe('assertion', index, f'{prop} {out}'+(' 0.0000001 c' if kind == 'volume' else ''))
        else:
            raise ValueError('unsupported geometry assertion')
    if cmd in BOP:
        required = {check.get('object') for check in plan['preconditions'] if check['kind']=='brep_valid'}
        require(set(operands) <= required and any(check['kind']=='boolean_arguments' for check in plan['preconditions']),
                'Boolean operation requires B-Rep and Boolean preconditions')
    return setup, '\n'.join(lines)+'\n', used_assets


def type_pattern(kind):
    return {'shape':'(?:SOLID|FACE|EDGE|WIRE|SHELL|COMPOUND|COMPSOLID|VERTEX)',
            'curve':'(?:CURVE|LINE|CIRCLE|ELLIPSE|BSPLINECURVE)',
            'surface':'(?:SURFACE|PLANE|SPHERE|CYLINDER|BSPLINESURFACE)'}.get(kind, kind.upper())


def numeric_assertion_status(observed, expected, tolerance, resolution=None):
    if observed is None:
        return 'unknown'
    error = abs(observed-expected)
    if resolution and max(0, error-resolution/2) <= tolerance < error+resolution/2:
        return 'unknown'
    return 'pass' if error <= tolerance else 'fail'


def public_seed_scope(plan, assets, setup, operation, hashes):
    seed = plan['seed']
    if seed['kind'] != 'public_original':
        return {'status': 'unverified'}
    asset = seed['id']
    scope = {'status': 'proxy', 'source': asset, 'sha256': hashes[asset]}
    if not asset.endswith('.tcl'):
        return scope
    # shortcut: recognize literal construction and count checks; extend only for commands with known effects.
    def tokens(line):
        return re.sub(r'(?<=\d),(?=\s)', '', line).split()

    source_text = (assets/asset).read_text(errors='replace')
    if '\\\n' in source_text:
        return scope
    source = [line for line in source_text.split('\n') if line.strip() and not line.lstrip().startswith('#')]
    lines = setup.splitlines()
    construction = [tokens(lines[i+1]) for i, line in enumerate(lines) if line.startswith('kfMark constructing ')]
    sequence = construction+[tokens(operation.splitlines()[1])]
    first = next((i for i,line in enumerate(source) if tokens(line)==sequence[0]),len(source))
    prefix = source[:first]
    literal_head = all(re.fullmatch(r'puts "[^$\[\]";]*"|pload [A-Za-z]+', line) for line in prefix)
    if not literal_head or [tokens(line) for line in source[first:first+len(sequence)]] != sequence:
        return scope
    out = plan['operation']['out']
    checks = []
    for line in source[first+len(sequence):]:
        if not re.fullmatch(r'[ \t]*checknbshapes[ \t]+[A-Za-z][A-Za-z0-9_]*'
                            r'(?:[ \t]+-(?:vertex|edge|wire|face|shell|solid|compsolid|compound|shape)[ \t]+[0-9]+)+[ \t]*',
                            line):
            break
        check = tokens(line)
        flags = check[2::2]
        if len(set(flags)) != len(flags):
            break
        if check[1] == out:
            checks.append(check)
    matched = []
    for i, check in enumerate(plan['assertions']):
        if check['kind'] != 'count':
            continue
        target = ['-'+check['entity'].lower(), str(check['expected'])]
        if any(line[j:j+2] == target for line in checks for j in range(2, len(line), 2)):
            matched.append(i)
    return {**scope, 'status':'construction_aligned', 'matched_assertions':matched}


def validate(plan, draw, source, build, output, assets):
    setup, operation, asset_hashes = compile_case(plan, assets)
    identity = dict(input_sha256=sha(json.dumps({'steps':plan['steps'],'operation':plan['operation'],
                    'preconditions':plan['preconditions'],'seed':plan['seed'],'assets':asset_hashes}, sort_keys=True).encode()),
                    script_sha256=sha((setup+operation).encode()), oracle_sha256=sha(json.dumps(plan['assertions'],sort_keys=True).encode()))
    output.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix='draw-case-', dir=output))
    receipt = dict(schema_version='kernforge.draw-validation.v1', **identity,
                   execution_status='unknown', input_status='unknown', geometry_status='unknown',
                   coverage=plan['coverage'],parameter_strategy=plan.get('parameter_strategy'),purpose=plan.get('purpose','regression'),revision_reason=plan.get('revision_reason'),
                   preconditions=[], assertions=[])
    receipt['seed_scope'] = public_seed_scope(plan, assets, setup, operation, asset_hashes)
    receipt['validator_sha256'] = sha(Path(__file__).read_bytes()+probe_file.read_bytes())

    def run(script):
        file = scratch/'case.tcl'
        file.write_text(script)
        record = probe.run_draw(file, build, source, scratch, draw=draw,timeout=45)
        events = {}
        for line in Path(record['stdout']).read_text(errors='replace').splitlines():
            match = re.fullmatch(r'KF_CASE ([a-z_]+) (\d+) ([0-9a-f]*)\s*',line)
            if match:
                events[(match[1],int(match[2]))] = bytes.fromhex(match[3]).decode(errors='replace')
        return record, events

    record, events = run(setup+operation)
    receipt['execution_status'] = record['status']
    receipt['draw_sha256'] = sha(Path(record['draw']).read_bytes())
    receipt['draw_version'] = record.get('draw_version')
    if not record['script_complete']:
        receipt['diagnostic'] = Path(record['stderr']).read_text(errors='replace')[-1500:]
    receipt['construction'] = [dict(index=i, command=step['command'], object=step['out'],
        status=('pass' if re.search(r'\b'+type_pattern(step['type'])+r'\b', events.get(('object',i),''))
                else 'precondition_fail' if ('object',i) in events else 'unknown'),
        observed=events.get(('object',i),'')[:300]) for i,step in enumerate(plan['steps'])]
    for idx, check in enumerate(plan['preconditions']):
        value = events.get(('precondition',idx))
        observation = dict(index=idx, kind=check['kind'], status=precondition(check,value),
                           observed=(value or events.get(('precondition_error',idx),''))[:1000])
        if check.get('diagnostic'):
            observation['diagnostic'] = True
        receipt['preconditions'].append(observation)
    flags = [row['status'] for row in receipt['construction']+receipt['preconditions'] if not row.get('diagnostic')]
    receipt['operation_reached'] = ('operation',0) in events
    receipt['input_status'] = 'precondition_fail' if 'precondition_fail' in flags else (
        'pass' if receipt['operation_reached'] and all(s == 'pass' for s in flags) else 'unknown')
    if record['status']=='script_error' and receipt['operation_reached'] and ('result',0) not in events:
        receipt['execution_status']='operation_error'
    if receipt['input_status'] != 'pass':
        return receipt

    result_type = events.get(('result',0),'')
    output_exists = bool(re.search(r'\b'+type_pattern(plan['operation'].get('type','shape'))+r'\b',result_type))
    for idx, check in enumerate(plan['assertions']):
        value = events.get(('assertion',idx),'')
        kind = check['kind']
        observed = None
        resolution = None
        if record['script_complete'] and kind == 'rejected':
            observed = 'accepted' if output_exists else 'rejected' if re.search(r'\bis a\s*$',result_type,re.I) else None
            expected, tolerance = 'rejected', 0
        elif record['script_complete'] and kind == 'empty':
            observed = measured(r'^\s*SHAPE\s*:\s*(\d+)',value)
            expected, tolerance = (1 if output_exists else 0), 0
            if observed == 1 and not re.search(r'\bCOMPOUND\b',result_type):
                observed = None
        elif record['script_complete'] and output_exists and kind == 'valid_shape':
            validity=precondition({'kind':'brep_valid'},value)
            observed={'pass':'valid','precondition_fail':'invalid'}.get(validity)
            expected,tolerance='valid',0
        elif record['script_complete'] and output_exists and kind == 'count':
            observed = measured(r'^\s*'+check['entity']+r'\s*:\s*(\d+)',value)
            expected, tolerance = check['expected'], 0
        elif record['script_complete'] and output_exists and kind in ('length','area','volume'):
            observed = measured(r'\bMass\s*:\s*('+NUMBER+')',value)
            expected, tolerance = check['expected'], check['tolerance']
            token = re.search(r'\bMass\s*:\s*('+NUMBER+')',value,re.I)
            if observed is not None and token:
                resolution = probe.mass_resolution(token[1])
        else:
            expected, tolerance = check.get('expected'), check.get('tolerance')
        if kind in ('rejected','valid_shape'):
            status = 'unknown' if observed is None else 'pass' if observed == expected else 'fail'
        else:
            status = numeric_assertion_status(observed,expected,tolerance,resolution)
        receipt['assertions'].append(dict(index=idx, kind=kind, status=status, observed=observed,
                                          expected=expected, tolerance=tolerance, basis=check['basis'],
                                          basis_status='author_supplied', resolution=resolution))
    scope = receipt['seed_scope']
    observed_checks = [receipt['assertions'][index] for index in scope.get('matched_assertions', [])
                       if receipt['assertions'][index]['observed'] is not None]
    if observed_checks:
        scope.update(status='public_check_aligned', observed_checks=observed_checks)
    statuses = [row['status'] for row in receipt['assertions']]
    if 'unknown' not in statuses:
        receipt['geometry_status'] = 'geometry_fail' if 'fail' in statuses else 'geometry_pass'
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--output', type=Path, default=Path('/workspace/output'))
    args = parser.parse_args()
    try:
        require(args.plan.stat().st_size <= 65536, 'case manifest exceeds 64 KiB')
        raw = args.plan.read_bytes()
        plan = json.loads(raw)
        receipt = validate(plan, None, Path('/workspace/source'), Path('/workspace/build'),
                           args.output, Path('/workspace/input/assets'))
        receipt['manifest_sha256'] = sha(raw)
    except (KeyError, TypeError, ValueError, OSError, OverflowError) as error:
        receipt = dict(schema_version='kernforge.draw-validation.v1', execution_status='validation_error',
                       input_status='unknown',geometry_status='unknown', error=str(error))
    print('KF_DRAW_VALIDATION '+json.dumps(receipt, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
