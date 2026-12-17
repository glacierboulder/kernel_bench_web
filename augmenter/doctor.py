"""Local prerequisites for building and running the standalone augmenter."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from backend.dataset import build_problem
from .prepare import BENCH, DEFAULT_REPO, ROOT
from .progress import read


def probe(argv):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=20,
                                env={k: v for k, v in os.environ.items() if k != 'DEEPSEEK_API_KEY'})
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if result.returncode:
        return (result.stderr or result.stdout or f'exit {result.returncode}').strip()[-500:]


def dsh_problem():
    dsh = ROOT / 'runtime/dsh'
    package = dsh / 'node_modules/@deepseek-ai/dsh'
    expected = read(dsh / 'package-lock.json')['packages']['node_modules/@deepseek-ai/dsh']['version']
    if not (package / 'lib/bin.js').is_file() or read(package / 'package.json', {}).get('version') != expected:
        return f'DSH {expected} required, run npm ci --prefix runtime/dsh'


def doctor(args):
    errors = {}
    prefix = Path(os.environ.get('CONDA_PREFIX', sys.prefix)).resolve()
    if sys.platform != 'linux' or sys.version_info < (3, 10):
        errors['platform'] = 'Linux and Python 3.10+ required'
    if not os.environ.get('CONDA_PREFIX') or prefix != Path(sys.prefix).resolve():
        errors['CONDA_PREFIX'] = 'activate the build environment and use its python'
    for tool in ('git', 'patch', 'tar', 'xz', 'make', 'cmake', 'node', '/usr/bin/python3', '/usr/bin/bwrap'):
        if not shutil.which(tool):
            errors[tool] = 'missing executable'
    node = shutil.which('node')
    if node:
        if not Path(node).resolve().is_relative_to(prefix) and not Path(node).resolve().is_relative_to('/usr'):
            errors['node'] = 'Node must be visible in the sandbox (environment prefix or /usr)'
        failure = probe([node, '--input-type=module', '-e',
                         "import {glob} from 'node:fs/promises'; if(+process.versions.node.split('.')[0]<22)process.exit(1);"
                         "await import(process.argv[1])", (ROOT / 'augmenter/runtime/test-augmenter.mjs').as_uri()])
        if failure:
            errors['Node runtime'] = failure
    sandbox = probe(['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--ro-bind', '/usr', '/usr',
                     '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64', '--proc', '/proc', '--dev', '/dev',
                     '/usr/bin/python3', '-I', '-c', 'import ctypes; ctypes.CDLL("libseccomp.so.2")'])
    if sandbox:
        errors['sandbox'] = sandbox
    repositories = args.repository or [DEFAULT_REPO]
    partial = []
    for path in repositories:
        failure = probe(['git', '-C', str(path), 'rev-parse', '--git-dir'])
        if failure:
            errors[str(path)] = failure
        elif not probe(['git', '-C', str(path), 'config', '--get-regexp', r'^remote\..*\.partialclonefilter$']):
            partial.append(str(path.resolve()))
    if problem := dsh_problem():
        errors['DSH'] = problem
    singles = read(BENCH / 'singles.lock.json')['singles']
    issues = args.issue or singles.keys()
    checked = set()
    for issue in issues:
        if issue not in singles:
            raise ValueError(f'unknown issue: {issue}')
        profile = read(BENCH / singles[issue]['toolchain'])
        tools = dict(profile['executables'])
        # Per-issue builders are staged as task assets in the sandbox.
        if tools['cmake'] == 'cmake-occt32578':
            tools['cmake'] = 'cmake'
        key = (tuple(sorted(tools.items())), profile['tcl_version'])
        if key not in checked:
            checked.add(key)
            reason = build_problem({**profile, 'executables': tools}, prefix)
            if reason:
                errors[singles[issue]['toolchain']] = reason
    if args.for_generation and not os.environ.get('DEEPSEEK_API_KEY', '').strip():
        errors['credentials'] = 'DEEPSEEK_API_KEY is not set'
    print(json.dumps({'ok': not errors, 'prefix': str(prefix), 'toolchain_probes': len(checked),
                      'repositories': [str(p.resolve()) for p in repositories],
                      'partial_clones': partial,
                      'project_disk_free_gib': round(shutil.disk_usage(ROOT).free / 1024**3, 1),
                      'errors': errors}, ensure_ascii=False, indent=2))
    return int(bool(errors))
