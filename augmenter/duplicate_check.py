#!/usr/bin/env python3
"""Screen similar candidates within each issue."""
import hashlib
import json
import re
from pathlib import Path
import sys
import tarfile
from collections import Counter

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
    """Retain one candidate per recorded workload and assertion set."""
    workloads, contracts = {}, {}
    for row in records:
        sample = row['sample_id']
        row.pop('duplicate_of', None)
        row['recorded_workload'] = {'status': 'unavailable'}
        if row['status'] in {'replay_incomplete', 'duplicate_candidate'}:
            continue
        row['status'] = 'candidate_retained'
        row['reason'] = 'no matching candidate established'
        workload = recorded_workload(replays.get(sample, {}))
        if workload is None:
            continue
        digest = hashlib.sha256(json.dumps(workload, sort_keys=True).encode()).hexdigest()
        representative = workloads.setdefault(digest, sample)
        row['recorded_workload'] = {
            'status': 'first_in_group' if sample == representative else 'matches_candidate',
            'basis': workload[0], 'sha256': digest, 'representative': representative,
        }
        assertions = row.get('assertions')
        if assertions:
            contract = tuple(sorted(json.dumps(
                {key: value for key, value in assertion.items() if key not in {'observed', 'status'}},
                sort_keys=True,
            ) for assertion in assertions))
            other = contracts.setdefault((digest, contract), sample)
            if sample != other:
                row['status'] = 'similar_candidate'
                row['duplicate_of'] = other
                row['reason'] = f'same recorded workload and assertions as {other}'
                continue
        if sample != representative:
            row['reason'] = 'same recorded workload; assertion equivalence not established'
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


def analyze(root, issue):
    case = root / 'cases' / issue
    summary = json.loads((case / 'summary.json').read_text())
    standard_file = case / 'standard-validation.json'
    standard = json.loads(standard_file.read_text()) if standard_file.exists() else {'results': []}
    passed = {row['id'].removeprefix('augment-') for row in standard['results'] if row['matches']}
    records, seen, replays = [], {}, {}
    for row in summary['candidates']:
        sample = row['test_id']
        identity = tuple(row.get(key) for key in ('input_sha256', 'script_sha256', 'oracle_sha256'))
        status, reason = 'candidate_retained', 'no matching candidate established'
        if sample not in passed:
            status, reason = 'replay_incomplete', 'standard B/F replay did not pass'
        elif all(identity) and identity in seen:
            status, reason = 'duplicate_candidate', 'identical input, script and oracle: ' + seen[identity]
        else:
            if all(identity):
                seen[identity] = sample
            replay = case / 'candidates' / sample / 'independent-replay.json'
            if replay.is_file():
                replays[sample] = json.loads(replay.read_text())
        records.append({
            'sample_id': sample, 'status': status, 'reason': reason,
            'parameters': row.get('parameters', {}), 'assertions': row.get('assertions', []),
            'script_sha256': row.get('script_sha256'),
        })
    compare_workloads(records, replays)
    result = {'issue': issue, 'records': records}
    (case / 'duplicate-audit.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    return result


if __name__ == '__main__':
    if sys.argv[1] == '--examples':
        print(json.dumps(audit_examples(Path(sys.argv[2]).resolve()), ensure_ascii=False))
    else:
        result = analyze(Path(sys.argv[1]).resolve(), sys.argv[2])
        counts = Counter(row['status'] for row in result['records'])
        print(json.dumps({'issue': result['issue'], 'counts': counts}, ensure_ascii=False))
