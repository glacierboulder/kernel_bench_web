#!/usr/bin/env python3
"""Replay an exported candidate suite through the benchmark suite driver."""
import json
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT))
from backend.suite_driver import _execute, checkpoint_status


def verify(root, issue):
    case = root / 'cases' / issue
    suite_root = case / 'standard-suite'
    suite = json.loads((suite_root / 'suite.json').read_text())
    source = json.loads((case / 'source-job/manifest.json').read_text())['prepared']['baseline']
    sources = {'baseline': Path(source), 'patched': case / 'source-job/repairer-source'}
    results = []
    for checkpoint in suite['checkpoints']:
        pair = {}
        for side in ('baseline', 'patched'):
            build = json.loads((case / ('build-' + side + '.json')).read_text())['directory']
            with tempfile.TemporaryDirectory(prefix='standard-check-') as tmp:
                result = _execute(checkpoint, case_root=suite_root, build=Path(build), source=sources[side],
                                  work=Path(tmp), draw_runner=suite_root / 'engine.py')
            pair[side] = {'status': checkpoint_status(result), 'result': result}
        pair['matches'] = pair['baseline']['status'] == 'failed' and pair['patched']['status'] == 'passed'
        results.append({'id': checkpoint['id'], **pair})
    output = {'issue': issue, 'results': results, 'all_match': bool(results) and all(r['matches'] for r in results)}
    (case / 'standard-validation.json').write_text(json.dumps(output, indent=2, ensure_ascii=False) + '\n')
    return output


if __name__ == '__main__':
    result = verify(Path(sys.argv[1]).resolve(), sys.argv[2])
    print(json.dumps({'issue': result['issue'], 'count': len(result['results']), 'all_match': result['all_match']}))
    sys.exit(0 if result['all_match'] else 1)
