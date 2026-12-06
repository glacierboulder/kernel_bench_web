#!/usr/bin/env python3
"""Freeze additional preflight-compatible issues after the original eight."""
import hashlib
import json
import shutil
import sys
from pathlib import Path


def main(root, staging):
    path = root / 'preflight.json'
    original = json.loads(path.read_text())
    staged = json.loads((staging / 'preflight.json').read_text())
    initial = original['selected']
    assert [x['group'] for x in staged['selected'][:len(initial)]] == [x['group'] for x in initial]
    prior = {x['group'] for x in original['decisions']}
    reserves = []
    for row in staged['decisions']:
        if row['group'] in prior:
            continue
        if row['status'] == 'selected':
            issue = row['issue']
            shutil.copytree(staging / 'public' / issue, root / 'public' / issue)
            patch = root / 'references' / (issue + '.patch')
            shutil.copy2(row['reference'], patch)
            task = json.loads(Path(row['task_file']).read_text())
            for asset in task['public_assets']:
                old = Path(asset['source'])
                asset['source'] = str(root / old.relative_to(staging))
            task_file = root / 'tasks' / (issue + '.json')
            task_file.write_text(json.dumps(task, indent=2, ensure_ascii=False) + '\n')
            row.update(status='reserve', task_file=str(task_file), reference=str(patch),
                       task_sha256=hashlib.sha256(task_file.read_bytes()).hexdigest())
            reserves.append(row)
        original['decisions'].append(row)
    original['reserves'] = reserves
    path.write_text(json.dumps(original, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'initial': len(initial), 'reserves': len(reserves)}))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
