#!/usr/bin/env python3
"""Find applicable upstream deltas; every candidate still requires B/F qualification."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from backend import catalog


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    repo = args.repository.resolve()
    git = ['git', '--no-replace-objects', '-C', str(repo)]
    bundle = catalog.validate_bundle(ROOT / 'benchmarks/occt')
    groups = [g for g in bundle['groups'].values() if g['kind'] == 'single']
    targets = {g['members'][0]['issue_id']: bundle['sources'][g['source_id']]['commit'] for g in groups}
    ids = {issue: str(int(re.search(r'\d+', issue).group())) for issue in targets}
    numbers = set(ids.values())
    history = subprocess.check_output([*git, 'log', '--all', '--format=%H%x09%P%x09%s'], text=True)
    commits = {number: [] for number in numbers}
    for line in history.splitlines():
        fields = line.split('\t', 2)
        if len(fields) != 3:
            continue
        for number in {str(int(value)) for value in re.findall(r'(?<!\d)\d{3,8}(?!\d)', fields[2])} & numbers:
            commits[number].append(fields)
    candidates = {}
    with tempfile.TemporaryDirectory(prefix='upstream-discovery-') as folder:
        env = {**os.environ, 'GIT_INDEX_FILE': str(Path(folder) / 'index')}
        for issue, baseline in sorted(targets.items()):
            if subprocess.run([*git, 'cat-file', '-e', baseline + '^{commit}'], capture_output=True).returncode:
                continue
            rows = []
            for commit, parent_text, subject in commits[ids[issue]]:
                parents = parent_text.split()
                if len(parents) != 1 or commit == baseline:
                    continue
                delta = subprocess.run([*git, 'diff', '--no-ext-diff', '--no-textconv', '--no-renames',
                                        '--binary', parents[0], commit, '--'], capture_output=True, check=True).stdout
                if not delta or b'\nGIT binary patch\n' in delta:
                    continue
                subprocess.run([*git, 'read-tree', baseline], env=env, check=True, capture_output=True)
                applies = subprocess.run([*git, 'apply', '--cached', '--check'], input=delta,
                                         env=env, capture_output=True).returncode == 0
                if applies:
                    rows.append({'baseline': baseline, 'commit': commit, 'parents': parents, 'subject': subject,
                                 'apply_check': 'applies', 'baseline_is_parent': parents[0] == baseline})
            if rows:
                candidates[issue] = rows
    args.output.write_text(json.dumps({'candidates': candidates}, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'issues_with_candidates': len(candidates), 'output': str(args.output)}), flush=True)


if __name__ == '__main__':
    main()
