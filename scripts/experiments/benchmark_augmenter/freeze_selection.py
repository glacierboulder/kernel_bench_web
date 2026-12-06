#!/usr/bin/env python3
"""Freeze a reproducible ordering of the catalog's single-issue groups."""
import argparse
import hashlib
import json
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / 'benchmarks/occt/catalog.json'


def selection(catalog, benchmark_root, seed):
    candidates = []
    for entry in catalog['groups']:
        raw = (benchmark_root / entry['path']).read_bytes()
        group = json.loads(raw)
        if group['kind'] == 'single' and len(group['members']) == 1:
            candidates.append({'id': group['id'], 'version': group['version'],
                               'issue_id': group['members'][0]['issue_id'], 'path': entry['path'],
                               'sha256': hashlib.sha256(raw).hexdigest()})
    candidates.sort(key=lambda row: (row['id'], row['version']))
    ordering = candidates.copy()
    random.Random(seed).shuffle(ordering)
    return candidates, ordering


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = CATALOG.read_bytes()
    candidates, ordering = selection(json.loads(raw), CATALOG.parent, args.seed)
    receipt = {'seed': args.seed, 'catalog_sha256': hashlib.sha256(raw).hexdigest(),
               'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
               'candidates': candidates, 'random_order': ordering}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as out:
        json.dump(receipt, out, indent=2, ensure_ascii=False)
        out.write('\n')


if __name__ == '__main__':
    main()
