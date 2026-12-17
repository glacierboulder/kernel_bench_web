#!/usr/bin/env python3
"""Summarize durable case receipts without treating missing usage as zero."""
import json
from pathlib import Path
import sys


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def summarize(root):
    preflight = read(root / 'preflight.json')
    selected = list(preflight['selected'])
    started = set((read(root / 'effective-selection.json', {}) or {}).get('started', []))
    finished = {row['issue'] for row in (read(root / 'batch-summary.json', {}) or {}).get('results', [])}
    selected.extend(row for row in preflight.get('reserves', []) if row['issue'] in started | finished)
    rows = []
    for choice in selected:
        issue = choice['issue']
        case = root / 'cases' / issue
        summary = read(case / 'summary.json', {})
        standard = read(case / 'standard-validation.json')
        proposed = summary.get('candidates', [])
        verified = ({r['id'].removeprefix('augment-') for r in standard['results'] if r['matches']}
                    if standard else set())
        candidates = [r for r in proposed if r['test_id'] in verified]
        count = (len(candidates) if standard else 0 if summary.get('candidate_count') == 0 else None)
        build = [read(case / ('build-' + side + '.json'), {}) for side in ('baseline', 'patched')]
        build_logs = [p for side in ('baseline', 'patched') for p in (case / ('build-' + side) / 'logs').glob('build-build.json*')]
        attempts = [read(p, {}) for p in build_logs]
        usage = [read(file) for file in sorted((case / 'ledger/usage').glob('*.json'))]
        incomplete = sum(any(not isinstance(u.get(k), int) for k in
                             ('input_tokens', 'output_tokens', 'cache_read_input_tokens')) for u in usage)
        incomplete += max(0, (summary.get('requests') or 0) - len(usage))
        tokens = {key: sum((u.get(key) or 0) for u in usage) for key in (
            'input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')}
        # Published Flash rates differ by time and Chinese public holidays. Report
        # a range rather than guessing the actual tariff for each request.
        miss = tokens['input_tokens'] + tokens['cache_creation_input_tokens']
        low = (miss * .15 + tokens['cache_read_input_tokens'] * .003 + tokens['output_tokens'] * .60) / 1e6
        rows.append({'issue': issue, 'candidate_count': count,
                     'agent_status': summary.get('status'), 'requests': summary.get('requests'),
                     'candidates': [{'id': r.get('test_id'), 'parameters': r.get('parameters'),
                                     'expected_behavior': r.get('expected_behavior'), 'oracle_rationale': r.get('oracle_rationale')}
                                    for r in candidates],
                     'elapsed_ms': summary.get('elapsed_ms'), 'build_count': sum(bool(x) for x in build),
                     'build_attempts': len(attempts), 'build_ms': sum(x.get('duration_ms', 0) for x in attempts), 'tokens': tokens,
                     'usage_records_incomplete': incomplete,
                     'estimated_usd_range': [low, low * 2] if usage and not incomplete else None})
    return {'pricing_source': 'https://api-docs.deepseek.com/quick_start/pricing/',
            'pricing_note': 'Flash rates checked 2026-12-04; range reflects off-peak and peak, not an invoice',
            'cases': rows, 'issues_with_candidates': sum((row['candidate_count'] or 0) > 0 for row in rows),
            'total_candidates': sum(row['candidate_count'] or 0 for row in rows),
            'model_requests': sum(row['requests'] or 0 for row in rows),
            'build_count': sum(row['build_count'] for row in rows), 'build_ms': sum(row['build_ms'] for row in rows)}


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    result = summarize(root)
    (root / 'experiment-summary.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(result, ensure_ascii=False))
