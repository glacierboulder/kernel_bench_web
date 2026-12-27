"""Record only the controller, exported task code and runtime used by the experiment."""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundle_digest(root):
    """Match runtime/io.mjs inventory, including ordering and executable bits."""
    entries = []

    def visit(directory):
        for path in sorted(directory.iterdir()):
            if path.is_symlink():
                raise ValueError(f'link in staged tools: {path}')
            if path.is_dir():
                visit(path)
            elif path.is_file():
                entries.append({'path': path.relative_to(root).as_posix(), 'sha256': sha(path),
                                'executable': bool(path.stat().st_mode & 0o111)})
            else:
                raise ValueError(f'invalid tool: {path}')

    visit(root)
    return hashlib.sha256(json.dumps(entries, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def store(path, value):
    with path.open('x', encoding='utf-8') as output:
        json.dump(value, output, indent=2)
        output.write('\n')


def freeze(root):
    # Inputs produced by prepare are frozen separately. Documentation, source
    # discovery, reporting, and other downstream consumers may evolve mid-run.
    scripts = [HERE / name for name in ('freeze_implementation.py', 'prebuild.py', 'batch.py', 'progress.py',
               'export_standard.py', 'standard_engine.py', 'verify_standard.py', 'sandbox_replay.py',
               'duplicate_check.py')]
    dependencies = [*sorted((HERE / 'runtime').glob('*.mjs')), HERE / 'runtime/extension-worker.py',
                    PROJECT / 'runtime/dsh/package-lock.json', PROJECT / 'backend/sandbox_entry.py',
                    PROJECT / 'backend/suite_driver.py', PROJECT / 'backend/d308.py',
                    PROJECT / 'backend/d308_probe.cxx']
    for name, files in [('implementation', scripts), ('dependencies', dependencies)]:
        store(root / (name + '.json'), {str(f): sha(f) for f in files})
    identity = {'implementation_sha256': sha(root / 'implementation.json'),
                'dependencies_sha256': sha(root / 'dependencies.json'),
                'bundle_sha256': json.loads((root / 'bundle-sha256.json').read_text())['sha256'],
                'preflight_sha256': sha(root / 'preflight.json')}
    identity['identity_sha256'] = hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()
    store(root / 'implementation-identity.json', identity)


def check_snapshot(root):
    identity = json.loads((root / 'implementation-identity.json').read_text())
    expected = identity.pop('identity_sha256')
    if hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest() != expected:
        raise ValueError('experiment implementation identity changed')
    for name in ('implementation', 'dependencies', 'preflight'):
        path = root / (name + '.json')
        if sha(path) != identity[name + '_sha256']:
            raise ValueError(f'frozen {name} changed')
        receipt = json.loads(path.read_text())
        if name == 'preflight':
            prefix = receipt.get('conda_prefix')
            if prefix and Path(os.environ.get('CONDA_PREFIX', '')).resolve() != Path(prefix):
                raise ValueError(f'build environment changed, activate {prefix}')
        else:
            for filename, digest in receipt.items():
                if sha(Path(filename)) != digest:
                    raise ValueError(f'experiment dependency changed: {filename}')
    if (json.loads((root / 'bundle-sha256.json').read_text())['sha256'] != identity['bundle_sha256']
            or bundle_digest(root / 'augmenter-bundle') != identity['bundle_sha256']):
        raise ValueError('experiment tool bundle changed')
    return expected
