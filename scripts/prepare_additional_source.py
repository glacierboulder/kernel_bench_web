"""Reconstruct recorded non-single20 source repositories without network access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'benchmarks/occt'


def prepare_shared_reference(destination, bundle_name='occt75-reference-source.bundle',
                             commit='9dd2d67c21767c7198a7e0b474f6c464fcd39b15'):
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    research = ROOT / 'research/occt-authoring-20261114'
    record = json.loads((research / 'source-bundle-parts.json').read_text())[bundle_name]
    with tempfile.TemporaryDirectory(prefix='.reference-', dir=destination.parent) as folder:
        folder = Path(folder)
        bundle, repo = folder / 'reference.bundle', folder / 'repo.git'
        with bundle.open('wb') as out:
            for part in record['parts']:
                with (research / part).open('rb') as src:
                    shutil.copyfileobj(src, out)
        digest = hashlib.sha256()
        with bundle.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() != record['sha256']:
            raise ValueError('reference source bundle hash mismatch')
        command('git', 'init', '--quiet', '--bare', str(repo))
        command('git', '-C', str(repo), 'bundle', 'unbundle', str(bundle))
        command('git', '-C', str(repo), 'update-ref', 'refs/heads/locked', commit)
        if command('git', '-C', str(repo), 'rev-parse', '--verify', commit + '^{commit}') != commit:
            raise ValueError('shared reference commit mismatch')
        os.rename(repo, destination)
    return destination


def command(*args, env=None, data=None):
    return subprocess.check_output(args, env=env, input=data).decode().strip()


def prepare(source_id, upstream, destination):
    entries = json.loads((BENCH / 'sources.lock.json').read_text())['sources']
    entry = next(x for x in entries if x['source_id'] == source_id)
    commit = entry['commit']
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.source-', dir=destination.parent) as tmp:
        tmp = Path(tmp)
        repo = tmp / 'repo.git'
        if source_id.startswith('occt-ng04'):
            provenance = json.loads((BENCH / entry['provenance']).read_text())
            bundle = BENCH / provenance['self_contained_git_bundle']
            if os.environ.get('BENCH_SOURCE_BUNDLES'):
                bundle = Path(os.environ['BENCH_SOURCE_BUNDLES']).resolve() / bundle.name
            if not bundle.is_file():
                raise FileNotFoundError(f'{source_id} requires {bundle.name} in BENCH_SOURCE_BUNDLES')
            with bundle.open('rb') as stream:
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
            if digest.hexdigest() != provenance['self_contained_git_bundle_sha256']:
                raise ValueError(f'{source_id} source bundle hash mismatch')
            command('git', 'init', '--quiet', '--bare', str(repo))
            command('git', '-C', str(repo), 'bundle', 'unbundle', str(bundle))
            command('git', '-C', str(repo), 'update-ref', 'refs/heads/locked', commit)
        elif source_id.startswith(('occt23612-derived-', 'occt33570-derived-')):
            command('git', 'clone', '--quiet', '--bare', '--shared', str(upstream), str(repo))
            env = {**os.environ, 'GIT_INDEX_FILE': str(tmp / 'index')}
            base = 'b8f597c677811d1f9f4d8a97f5ae2825c0353a42'
            command('git', '-C', str(repo), 'read-tree', base, env=env)
            if source_id.startswith('occt23612-'):
                folder = BENCH / 'evaluation/provenance/geometry-928'
                command('git', '-C', str(repo), 'apply', '--cached', str(folder / 'baseline.patch'), env=env)
                tree = command('git', '-C', str(repo), 'write-tree', env=env)
                contents = (folder / 'baseline-commit.txt').read_bytes()
                if not contents.startswith(('tree ' + tree + '\n').encode()):
                    raise ValueError('derived tree does not match recorded commit')
                actual = command('git', '-C', str(repo), 'hash-object', '-t', 'commit', '-w', '--stdin', data=contents)
            else:
                patch = BENCH / 'evaluation/provenance/geometry-33570/reference.patch'
                command('git', '-C', str(repo), 'apply', '--cached', '--reverse', str(patch), env=env)
                tree = command('git', '-C', str(repo), 'write-tree', env=env)
                env.update(GIT_AUTHOR_NAME='OCCT Benchmark Authoring', GIT_COMMITTER_NAME='OCCT Benchmark Authoring',
                           GIT_AUTHOR_EMAIL='benchmark@example.invalid', GIT_COMMITTER_EMAIL='benchmark@example.invalid',
                           GIT_AUTHOR_DATE='2026-11-15T00:00:00Z', GIT_COMMITTER_DATE='2026-11-15T00:00:00Z')
                actual = command('git', '-C', str(repo), 'commit-tree', tree, '-p', base,
                                 '-m', 'Derive OCCT 33570 baseline by reverting the sphere projection condition', env=env)
            if actual != commit:
                raise ValueError('derived commit identity mismatch')
            command('git', '-C', str(repo), 'update-ref', 'refs/heads/locked', commit)
        elif source_id.startswith(('oce013-authoring-b-', 'occt801-1163-b-', 'occt75-32929-b-')):
            research = ROOT / 'research/occt-authoring-20261114'
            if source_id.startswith('oce013-'):
                bundle = research / 'mantis-31850/oce013-source.bundle'
            else:
                is_1163 = source_id.startswith('occt801-')
                parts = sorted((research / 'github-1163').glob('occt1163-source.bundle.part*') if is_1163
                               else research.glob('occt32929-source.bundle.part*'))
                if len(parts) != 4:
                    raise ValueError('incomplete OCCT 1163 source bundle')
                bundle = tmp / 'source.bundle'
                with bundle.open('wb') as out:
                    for part in parts:
                        with part.open('rb') as src:
                            shutil.copyfileobj(src, out)
                provenance = json.loads((BENCH / 'evaluation/provenance/authoring-fillet-20261112' /
                                         ('occt-github-1163' if is_1163 else 'occt-32929') / 'source.json').read_text())
                if hashlib.sha256(bundle.read_bytes()).hexdigest() != provenance['bundle_sha256' if is_1163 else 'git_bundle_sha256']:
                    raise ValueError('source bundle hash mismatch')
            command('git', 'init', '--quiet', '--bare', str(repo))
            command('git', '-C', str(repo), 'bundle', 'unbundle', str(bundle))
            command('git', '-C', str(repo), 'update-ref', 'refs/heads/locked', commit)
            if source_id.startswith('occt801-'):
                (repo / 'shallow').write_text('b8f597c677811d1f9f4d8a97f5ae2825c0353a42\n')
        else:
            raise ValueError('no recorded reconstruction for ' + source_id)
        actual = command('git', '-C', str(repo), 'rev-parse', '--verify', commit + '^{commit}')
        if actual != commit:
            raise ValueError('reconstructed source commit mismatch')
        os.rename(repo, destination)
    return {'source_id': source_id, 'commit': commit, 'repository': str(destination), 'verified': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source_id')
    parser.add_argument('--upstream-repo', required=True, type=Path)
    parser.add_argument('--destination', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source_id, args.upstream_repo, args.destination)))
