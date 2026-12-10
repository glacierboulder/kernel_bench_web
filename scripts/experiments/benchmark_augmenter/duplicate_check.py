#!/usr/bin/env python3
"""Compare frozen candidate inputs and assertions with registered checkpoints."""
import hashlib
import json
import math
import re
from pathlib import Path
import sys
import tarfile
from collections import Counter

PROJECT = Path(__file__).resolve().parents[3]
BENCH = PROJECT / 'benchmarks/occt'


def recorded_workload(pair):
    """Fingerprint what was recorded, preserving operand order and operation boundaries."""
    baseline, fixed = pair.get('baseline', {}), pair.get('patched', {})
    identities = ('input_sha256', 'script_sha256', 'validator_sha256')
    if baseline.get('input_status') != 'pass' or fixed.get('input_status') != 'pass' or fixed.get('execution_status') != 'exited':
        return None
    if not all(re.fullmatch(r'[a-f0-9]{64}', fixed.get(key) or '') and baseline.get(key) == fixed[key]
               for key in identities):
        return None
    trace = fixed.get('operations', [])
    operations = [item['detail'].strip() for item in trace if item['event'] == 'operation']
    starts = [item['detail'] for item in trace if item['event'] == 'started']
    ends = [item['detail'] for item in trace if item['event'] == 'completed']
    operands = [(item.get('operation_index') or (1 if len(operations) == 1 else None),
                 item['name'], item.get('comparison_sha256') or item['sha256'])
                for item in fixed.get('operands', [])]
    # A Tcl block can launch work that is absent from the trace. Use its full execution identity.
    if (operations and len(operations) == len(starts) and starts == ends and 'script' not in starts
            and operands and all(index and re.fullmatch(r'[a-f0-9]{64}', digest) for index, _, digest in operands)):
        return 'draw_trace', operations, operands, fixed['validator_sha256'], fixed.get('performance_policy')
    return ('frozen_execution', *(fixed[key] for key in identities))


def compare_workloads(records, replays):
    """Compare candidates within one issue. A match is a review lead, never proof of redundancy."""
    seen = {}
    for row in records:
        sample = row['sample_id']
        if row['status'] == 'same_candidate_input_review_assertions':
            row['status'] = 'needs_comparison'
            row['reason'] = 'no proven relation to a registered input or assertions'
        workload = None if row['status'] == 'replay_incomplete' else recorded_workload(replays.get(sample, {}))
        if workload is None:
            row['recorded_workload'] = {'status': 'unavailable'}
            continue
        digest = hashlib.sha256(json.dumps(workload, sort_keys=True).encode()).hexdigest()
        other = seen.setdefault(digest, sample)
        row['recorded_workload'] = {'status': 'first_in_group' if sample == other else 'matches_candidate',
                                    'basis': workload[0], 'sha256': digest, 'representative': other}
        if sample != other and row['status'] == 'needs_comparison':
            row['status'] = 'same_candidate_input_review_assertions'
            row['reason'] = f'same recorded workload as {other}; compare assertions and any unrecorded setup'
    groups = Counter(row['recorded_workload'].get('sha256') for row in records)
    for row in records:
        evidence = row['recorded_workload']
        if evidence['status'] != 'unavailable':
            evidence['group_size'] = groups[evidence['sha256']]
            if evidence['group_size'] == 1:
                evidence['status'] = 'no_candidate_match'


def audit_examples(index_path):
    """Refresh the archive entries using their immutable B/F and audit receipts."""
    index = json.loads(index_path.read_text())
    duplicates, workloads = Counter(), Counter()
    for issue in index['issues']:
        if 'archive' not in issue:
            continue
        path = index_path.parent / issue['archive']
        if hashlib.sha256(path.read_bytes()).hexdigest() != issue['archive_sha256']:
            raise ValueError(f'example archive hash changed: {path}')
        prefix = f"cases/{issue['issue_id']}/"
        audit, replays = None, {}
        with tarfile.open(path, 'r|xz') as archive:
            for member in archive:
                if member.name == prefix + 'duplicate-audit.json':
                    audit = json.load(archive.extractfile(member))
                elif member.name.startswith(prefix + 'evidence/independent/'):
                    replays[Path(member.name).stem] = json.load(archive.extractfile(member))
        candidates = {row['id']: row for row in issue['candidates']}
        if audit is None or set(candidates) != set(replays) or set(candidates) != {row['sample_id'] for row in audit['records']}:
            raise ValueError(f'example evidence does not match its index: {path}')
        compare_workloads(audit['records'], replays)
        for row in audit['records']:
            candidate = candidates[row['sample_id']]
            candidate['duplicate_review'] = row['status']
            candidate['duplicate_reason'] = row['reason']
            candidate['recorded_workload'] = row['recorded_workload']
            duplicates[row['status']] += 1
            workloads[row['recorded_workload']['status']] += 1
    index['duplicate_review_counts'] = dict(duplicates)
    index['recorded_workload_counts'] = dict(workloads)
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + '\n')
    return {'duplicates': dict(duplicates), 'recorded_workloads': dict(workloads)}


def match_existing(issue, params, script, old):
    """Return only comparisons supported by the actual registered Tcl and script."""
    mode = params.get('mode') or params.get('case') or params.get('id')
    if issue == 'occt-30092' and _same_30092_geometry(params, script, old):
        cases = {'original': '30092-original', 'alternate_half_0p21': '30092-alternate',
                 'rigid_translate_all': '30092-translated'}
        if mode in cases:
            return cases[mode], 'equivalent inputs at 1e-8 coordinate precision; compare assertions'
    if issue == 'occt-31655':
        if not {'scale', 'depth', 'half_face', 'edge_tolerance', 'x_offset', 'y_offset', 'z_offset'} <= params.keys():
            return None
        common = (params.get('scale') == 10 and params.get('half_face') == 20 and
                  params.get('edge_tolerance') == 0.01 and params.get('y_offset') == 0 and
                  params.get('z_offset') == 0 and 'settolerance e 0.01' in script and
                  'mkface f p -20.0 20.0 -20.0 20.0' in script and
                  'beziercurve parab 3 -10 0 $outer 0 0 $inner 10 0 $outer' in old)
        pairs = {(0.005, 0): ('31655-original', '0.995', '-1.005'),
                 (0.005, 3): ('31655-translated', '0.995', '-1.005'),
                 (0.001, 0): ('31655-alternate', '0.999', '-1.001')}
        key = (params.get('depth'), params.get('x_offset'))
        if common and key in pairs:
            cp, outer, inner = pairs[key]
            curve = f'beziercurve parab 3 -10.0 0 {outer} 0 0 {inner} 10.0 0 {outer}'
            offset = f'ttranslate e {float(key[1])} 0.0 0.0'
            if curve in script and offset in script:
                return cp, 'same curve and plane; compare coordinate tolerances'
    if issue == 'occt-28492' and 'a350.brep' in script and 'b350.brep' in script:
        tests = {
            'original': ('28492-original', 'bsection sec a b', 'bsection sec f1 f2'),
            'translated': ('28492-translated', 'ttranslate a b 1 -2 3', 'ttranslate f1 f2 1 -2 3'),
            'rot_z15': ('28492-alternate', 'trotate a b 0 0 0 0 0 1 15', 'trotate f1 f2 0 0 0 0 0 1 15'),
        }
        if mode in tests:
            cp, candidate, existing = tests[mode]
            transforms = re.findall(r'(?m)^\s*((?:ttranslate|trotate|tscale)\s+[^\n]+)', script)
            expected_transforms = [] if mode == 'original' else [candidate]
            if candidate in script and existing in old and transforms == expected_transforms and 'bsection sec a b' in script:
                return cp, 'same input and topology, length and validity checks'
    if issue == 'occt-26841' and 'GEN758_nofog.rle' in script:
        tests = {
            'original': ('26841-original', 'bsection result left right', 'bsection result left right'),
            'swapped': ('26841-swapped', 'bsection result right left', 'copy a_2 left; copy a_1 right'),
            'translate_2_-3_1': ('26841-translated', 'ttranslate left right 2 -3 1', 'ttranslate left right 2 -3 1'),
        }
        if mode in tests:
            cp, candidate, existing = tests[mode]
            transforms = re.findall(r'(?m)^\s*((?:ttranslate|trotate|tscale)\s+[^\n]+)', script)
            expected_transforms = ['ttranslate left right 2 -3 1'] if mode == 'translate_2_-3_1' else []
            if candidate in script and existing in old and transforms == expected_transforms:
                return cp, 'same input and section topology, length and validity checks'
    if issue == 'occt-30354' and 'bug30354_Face_14.brep' in script and 'bug30354_vol_neg.brep' in script:
        tests = {
            'original': ('30354-original', 'bbop', 'bbop result 4'),
            'surface_x_p1e4': ('30354-translated', 'ttranslate f 0.0001 0 0', 'ttranslate f 0.0001 0 0'),
            'scale_up_1p25': ('30354-alternate', 'tscale f 0 0 0 1.25', 'set scale 1.25'),
        }
        if mode in tests:
            cp, candidate, existing = tests[mode]
            transforms = re.findall(r'(?m)^\s*((?:ttranslate|trotate|tscale)\s+[^\n]+)', script)
            expected_transforms = {'original': [], 'surface_x_p1e4': ['ttranslate f 0.0001 0 0'],
                                   'scale_up_1p25': ['tscale f 0 0 0 1.25', 'tscale g 0 0 0 1.25']}
            if candidate in script and existing in old and transforms == expected_transforms[mode] and 'baddobjects f' in script and 'baddtools g' in script:
                return cp, 'same input and section topology, length and validity checks'
    return None


def distinct_input(issue, params, script, old):
    if issue == 'occt-25111':
        support = BENCH / 'evaluation/cases/single20/occt-25111/1/bug25111_s2.draw'
        # shortcut: this proof applies to the measured frozen support only; remeasure if it changes.
        if (support.is_file() and hashlib.sha256(support.read_bytes()).hexdigest() == '41d3d546f01b56b93c6b278a5dbe32b7eb7e390bd4009f17bddf3b57ec15a1b4' and
            'mkface second second_support' in old and
            'mkface second s2 0 6.28318530717959 0 6.28318530717959' in script):
            return 'explicit torus trim differs from existing default trim (measured surface areas 3948.9 and 3947.84)'
    if issue == 'occt-30092' and _same_30092_geometry(params, script, old):
        if params.get('case') in {'half_0p15', 'half_0p25', 'half_0p30', 'tolerance_0p02', 'tolerance_0p05', 'tolerance_0p08_topology_3v2e', 'shift_along_line_0p10'}:
            return 'different edge bounds, tolerance or shift'
    if issue == 'occt-26841' and 'GEN758_nofog.rle' in script:
        transforms = {'translate_100_50_-25': 'ttranslate left right 100 50 -25',
                      'translate_z_40': 'ttranslate left right 0 0 40',
                      'rotate_x_23': 'trotate left right 0 0 0 1 0 0 23',
                      'rotate_x_-30': 'trotate left right 0 0 0 1 0 0 -30',
                      'rotate_y_61': 'trotate left right 0 0 0 0 1 0 61',
                      'rotate_axis_111_30': 'trotate left right 0 0 0 1 1 1 30',
                      'translate_then_rotate': 'ttranslate left right 12 -7 4\ntrotate left right 12 -7 4 1 1 0 48'}
        transform = transforms.get(params.get('case'))
        if transform and transform in script and 'ttranslate left right 2 -3 1' in old and 'trotate' not in old:
            return 'different input transformation: ' + transform
    if issue == 'occt-30354' and all(x in script for x in ('bug30354_Face_14.brep', 'bug30354_vol_neg.brep')):
        case = params.get('id')
        different = {'surface_x_p1e3', 'surface_y_p1e4', 'rigid_xy_1e3', 'rigid_z90', 'rigid_arbitrary', 'scale_down_0p8'}
        if case in different and params.get('setup') and params['setup'] in script and 'ttranslate f 0.0001 0 0' in old and 'set scale 1.25' in old:
            return 'different input transformation: ' + params['setup']
        if case == 'swap_operands' and params.get('swap') and 'baddobjects g' in script and 'baddtools f' in script:
            return 'different operand order'
    if issue == 'occt-31655':
        if not {'scale', 'depth', 'half_face', 'edge_tolerance', 'x_offset', 'y_offset', 'z_offset'} <= params.keys():
            return None
        if not all(s in old for s in ('set depth 0.005', 'set depth 0.001', 'set depth 0.05', 'set xOffset 3', 'settolerance e 0.01', 'mkface f p -20 20 -20 20')):
            return None
        curve = re.search(r'beziercurve parab 3 (\S+) 0 (\S+) 0 0 (\S+) (\S+) 0 (\S+)', script)
        face = re.search(r'mkface f p (\S+) (\S+) (\S+) (\S+)', script)
        tol = re.search(r'settolerance e (\S+)', script)
        trans = re.search(r'ttranslate e (\S+) (\S+) (\S+)', script)
        if not all((curve, face, tol, trans)):
            return None
        scale, depth, half = params['scale'], params['depth'], params['half_face']
        if (scale, half, params['edge_tolerance'], params['y_offset'], params['z_offset']) == (10, 20, 0.01, 0, 0) and (depth, params['x_offset']) in {(0.005, 0), (0.005, 3), (0.001, 0), (0.05, 0)}:
            return None
        values = list(map(float, curve.groups()))
        if not (values == [-scale, 1-depth, -1-depth, scale, 1-depth] and
                list(map(float, face.groups())) == [-half, half, -half, half] and
                float(tol.group(1)) == params['edge_tolerance'] and
                list(map(float, trans.groups())) == [params['x_offset'], params['y_offset'], params['z_offset']]):
            return None
        return 'different curve, face, tolerance or translation parameters'
    if issue == 'occt-28492' and all(x in script for x in ('a350.brep', 'b350.brep')):
        if not all(x in old for x in ('ttranslate f1 f2 1 -2 3', 'trotate f1 f2 0 0 0 0 0 1 15')):
            return None
        mode = params.get('mode')
        if mode in {'rot_x15','rot_y15','rot_z37','rot_arbitrary','scale2','scalehalf'}:
            transform = params.get('transform', '')
            if transform and transform in script:
                return 'new input transformation: ' + transform
        if mode == 'swap_operands' and 'bsection sec b a' in script:
            return 'new operand order'
        return None
    if issue != 'occt-32578' or not all(x in script for x in ('bug32578_face.brep', 'bug32578_edges.brep')):
        return None
    if not all(x in old for x in ('ttranslate f 12 -8 4', 'ttranslate ce 12 -8 4', 'lreverse $tools')):
        return None
    variant = params.get('variant')
    transforms = {'rotate_z_37':'trotate face 36 5.75 0 0 0 1 37',
                  'rotate_x_30':'trotate face 36 5.75 0 1 0 0 30',
                  'mirror_yz':'tmirror face 0 0 0 1 0 0',
                  'scale_1p2':'tscale face 36 5.75 0 1.2'}
    if variant in transforms and transforms[variant] in script and transforms[variant].split()[0] not in old:
        return 'new geometric transformation: ' + transforms[variant]
    orders = {'edge_order_shift_100':'concat [lrange $e 100 end] [lrange $e 0 99]',
              'edge_order_even_odd':'foreach {a b} $e {lappend tools $b $a}',
              'subset_first_500':'lrange [explode edges] 0 499'}
    if variant in orders and orders[variant] in script and orders[variant] not in old:
        return 'new edge selection or ordering: ' + orders[variant]
    return None


def _same_30092_geometry(params, script, old):
    if not {'half', 'shift', 'tol'} <= params.keys():
        return False
    candidate = re.search(r'^line l (.+)$', script, re.M)
    existing = re.search(r'^\s*line l (.+)$', old, re.M)
    edge = re.search(r'^mkedge e l (\S+) (\S+)$', script, re.M)
    tolerance = re.search(r'^settolerance e (\S+)$', script, re.M)
    if not (candidate and existing and edge and tolerance and 'bug26795_c.brep' in script):
        return False
    a, b = list(map(float, candidate.group(1).split())), list(map(float, existing.group(1).split()))
    half, shift = params['half'], params['shift']
    shifted = [b[i] + shift*b[i+3] for i in range(3)] + b[3:] if len(b) == 6 else []
    return (len(a) == len(shifted) == 6 and all(abs(x-y) <= 1e-8 for x, y in zip(a, shifted)) and
            list(map(float, edge.groups())) == [-half, half] and
            float(tolerance.group(1)) == params['tol'] and 'settolerance e 0.04' in old and
            ('ttranslate c_1 c_2 e 4.0 -2.0 1.0' in script if params.get('move') else 'ttranslate c_1 c_2 e' not in script))


def assertions_covered(issue, assertions, script, old):
    rows = {row.get('name'): row for row in assertions}
    def same(name, value, tolerance=0):
        row = rows.get(name, {})
        return row.get('expected') == value and row.get('tolerance', 0) == tolerance
    if issue == 'occt-28492':
        old_reference = re.search(r'set reference \{([^}]+)\}', old[old.find('} else {'):])
        new_reference = re.search(r'set reference \{([^}]+)\}', script)
        return (set(rows) == {'edges','vertices','valid','lengths_ok'} and
                same('edges',18) and same('vertices',16) and same('valid',True) and same('lengths_ok',True) and
                'abs($actual-$expected)>0.001' in old and '> 0.001 * $scale' in script and
                'set scale 1.0' in script and 'set vertices 16' in old and old_reference is not None and
                new_reference is not None and old_reference.group(1).split() == new_reference.group(1).split())
    if issue == 'occt-26841':
        return (set(rows) == {'edges','vertices','length','valid'} and
                same('edges',2) and same('vertices',3) and same('length',22.2575,0.001) and same('valid',True) and
                '$e==2 && $v==3 && abs($length-22.2575)<=0.001' in old)
    if issue == 'occt-30354':
        length = rows.get('length', {})
        scale = 1.25 if 'tscale f 0 0 0 1.25' in script else 1.0
        return (set(rows) == {'exists', 'edges', 'vertices', 'length', 'valid'} and
                same('exists', True) and same('edges', 1) and same('vertices', 2) and same('valid', True) and
                abs(length.get('expected', 0) - scale * 0.0067028841369758101) < 1e-15 and
                length.get('tolerance') == 1e-7 and '$edges == 1 && $vertices == 2' in old and
                'abs($measured-$target) < 1.e-7' in old)
    return False


def assertions_merged(issue, assertions, params, old):
    rows = {item.get('name'): item for item in assertions}
    if issue == 'occt-30092':
        target = 1250.46 if params.get('case') == 'alternate_half_0p21' else 1250.44
        return (set(rows) == {'vertices', 'edges', 'length', 'valid'} and
                rows['vertices'].get('expected') == 5 and rows['edges'].get('expected') == 4 and
                rows['valid'].get('expected') is True and rows['length'].get('expected') == target and
                rows['length'].get('tolerance') == 0.02 and 'set lengthTolerance 0.02' in old and
                '{5 4 1250.46} : {5 4 1250.44}' in old)
    if issue == 'occt-31655':
        names = {'vertices', 'interference_points', 'x_min', 'x_max', 'y_min', 'y_max', 'z_min', 'z_max'}
        if set(rows) != names or 'set coordinateTolerance [expr {$mode eq "control" ? 1e-6 : 1e-9}]' not in old:
            return False
        root = 10 * math.sqrt(params['depth'])
        values = {'x_min': params['x_offset']-root, 'x_max': params['x_offset']+root,
                  'y_min': 0, 'y_max': 0, 'z_min': 0, 'z_max': 0}
        return (rows['vertices'].get('expected') == 2 and rows['interference_points'].get('expected') == 2 and
                all(abs(rows[name].get('expected', float('inf')) - expected) < 1e-12 and
                    rows[name].get('tolerance') == 1e-9 for name, expected in values.items()))
    return False


def analyze(root, issue):
    case = root / 'cases' / issue
    summary = json.loads((case / 'summary.json').read_text())
    standard_file = case / 'standard-validation.json'
    standard = json.loads(standard_file.read_text()) if standard_file.exists() else {'results': []}
    passed = {x['id'].removeprefix('augment-') for x in standard['results'] if x['matches']}
    old_path = (BENCH / 'evaluation/cases/single20/occt-25111/1/cone_torus_section.tcl' if issue == 'occt-25111' else
                BENCH / 'evaluation/cases' / issue.replace('occt-', 'occt') / ('geometry.tcl' if issue == 'occt-26841' else 'body.tcl'))
    old = old_path.read_text() if old_path.exists() else ''
    records, seen, replays = [], {}, {}
    for row in summary['candidates']:
        sample = row['test_id']
        directory = case / 'candidates' / sample
        bundle = json.loads((directory / 'test-bundle.json').read_text())
        test = bundle['test']
        source = directory / 'tests' / Path(test.get('script') or test.get('cpp') or test['plan']).name
        script = source.read_text()
        identity = tuple(row.get(key) for key in ('input_sha256','script_sha256','oracle_sha256'))
        found = match_existing(issue, row.get('parameters', {}), script, old)
        different = distinct_input(issue, row.get('parameters', {}), script, old)
        assets = re.findall(r'/workspace/input/assets/members/' + re.escape(issue) + r'/public/([\w.\-]+)', script)
        original_assets = (BENCH / 'evaluation/cases/single20/occt-25111/1' if issue == 'occt-25111' else
                           BENCH / 'evaluation/cases' / issue.replace('occt-', 'occt') / 'assets')
        for name in assets:
            proposed = case / 'candidate-assets/public/assets/members' / issue / 'public' / name
            existing = original_assets / name
            if not proposed.is_file() or not existing.is_file() or hashlib.sha256(proposed.read_bytes()).digest() != hashlib.sha256(existing.read_bytes()).digest():
                found = different = None
                break
        if sample not in passed:
            status, reason = 'replay_incomplete', 'standard B/F replay did not pass'
        elif all(identity) and identity in seen:
            status, reason = 'duplicate_candidate', 'identical input, script and oracle: ' + seen[identity]
        elif found:
            if assertions_covered(issue, row.get('assertions', []), script, old):
                status, reason = 'duplicate', found[1]
            elif assertions_merged(issue, row.get('assertions', []), row.get('parameters', {}), old):
                status, reason = 'assertions_merged', 'stronger candidate assertions merged into ' + found[0]
            else:
                status, reason = 'same_input_review_assertions', found[1]
        elif different:
            status, reason = 'different_input', different
        else:
            status, reason = 'needs_comparison', 'no proven identical registered input; inspect parameters and assertions'
        if sample in passed:
            seen.setdefault(identity, sample)
            replay = directory / 'independent-replay.json'
            if replay.is_file():
                replays[sample] = json.loads(replay.read_text())
        records.append({'sample_id': sample, 'status': status, 'reason': reason,
                        'existing_checkpoint': found[0] if found else None,
                        'parameters': row.get('parameters', {}),
                        'assertions': row.get('assertions', []),
                        'script_sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
    compare_workloads(records, replays)
    result = {'issue': issue, 'existing_source': str(old_path.relative_to(PROJECT)) if old else None,
              'existing_source_sha256': hashlib.sha256(old.encode()).hexdigest() if old else None,
              'records': records}
    (case / 'duplicate-audit.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    return result


if __name__ == '__main__':
    if sys.argv[1] == '--examples':
        print(json.dumps(audit_examples(Path(sys.argv[2]).resolve()), ensure_ascii=False))
    else:
        result = analyze(Path(sys.argv[1]).resolve(), sys.argv[2])
        counts = Counter(row['status'] for row in result['records'])
        print(json.dumps({'issue': result['issue'], 'counts': counts}, ensure_ascii=False))
