"""Keep generated C++ and native suite execution inside a disposable mount namespace."""
import json
import os
from pathlib import Path
import subprocess
import sys


def execute(checkpoint, suite, build, source, *, supervisor=None):
    # Import the same suite driver in the guest. No agent log, key, home or
    # writable host directory is visible to the test or to its compiler.
    prefix = Path(sys.prefix).resolve()
    if prefix == Path('/'):
        raise ValueError('invalid compiler prefix')
    args = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
            '--cap-drop', 'ALL', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp']
    mounts = [(Path(p), p) for p in ['/usr', '/bin', '/lib', '/lib64', '/etc/ld.so.cache'] if Path(p).exists()]
    if not prefix.is_relative_to('/usr'):
        mounts.append((prefix, str(prefix)))
    mounts += [(suite, '/workspace/cases'), (source, '/workspace/source'), (build, '/workspace/build'),
               (Path(__file__).resolve().parents[1] / 'backend/suite_driver.py', '/driver.py')]
    if checkpoint.get('id') == 'M27310_2_d308':
        backend = Path(__file__).resolve().parents[1] / 'backend'
        mounts.extend((backend / name, '/' + name) for name in ('d308.py', 'd308_probe.cxx'))
    if supervisor is not None:
        mounts.append((supervisor, '/evaluation'))
    for host, guest in mounts:
        args += ['--ro-bind', str(host.resolve(strict=True)), guest]
    env = {'HOME': '/tmp', 'LANG': 'C.UTF-8', 'PATH': f'{prefix}/bin:/usr/bin:/bin',
           'CONDA_PREFIX': str(prefix), 'LD_LIBRARY_PATH': f'{prefix}/lib'}
    args += ['--chdir', '/tmp', sys.executable, '-I', '-B', '-c', '''
import sys, json, runpy
from pathlib import Path
driver = runpy.run_path('/driver.py')
work = Path('/tmp')
cases = Path('/workspace/cases')
supervisor = Path('/evaluation')
draw = None
if supervisor.is_dir():
    cases = driver['_writable_case_root'](cases, work, supervisor / 'evaluator_assets')
    draw = supervisor / 'legacy/scripts/run_draw_case.py'
result = driver['_execute'](json.load(sys.stdin), case_root=cases, build=Path('/workspace/build'),
                 source=Path('/workspace/source'), work=work, draw_runner=draw)
print(json.dumps(result))
''']
    proc = subprocess.run(args, env=env, input=json.dumps(checkpoint), capture_output=True,
                          text=True, timeout=max(400 if checkpoint['runner'] == 'draw_case_v1' else 0, 150 + checkpoint['timeout_seconds']))
    if proc.returncode:
        raise RuntimeError('sandbox replay failed: ' + proc.stderr[-1200:])
    return json.loads(proc.stdout)
