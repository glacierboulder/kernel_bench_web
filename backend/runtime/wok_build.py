"""Build a locked CDL-era kernel using its public, frozen WOK SDK."""
import os
import importlib.util
from pathlib import Path
import subprocess
import sys
import time


def apply_patch(source, patch_arg):
    path = Path(__file__).with_name('public_build.py')
    spec = importlib.util.spec_from_file_location('occt_public_build_for_wok', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.apply_patch(source, patch_arg)


def configure_and_build(source, build):
    if os.environ.get('BENCH_PUBLIC_BUILD'):
        public = Path(os.environ['BENCH_PUBLIC_BUILD'])
    else:
        candidates = list(Path('/evaluation/cases/bundle/issues').glob('*/*/public/public-build.sh'))
        if len(candidates) != 1:
            raise ValueError('frozen WOK public build script is unavailable or ambiguous')
        public = candidates[0]
    prefix = Path(os.environ.get('CONDA_PREFIX', sys.prefix))
    environment = dict(os.environ, CPLUS_INCLUDE_PATH=str(prefix / 'include'))
    started = time.monotonic()
    try:
        process = subprocess.run(['bash', str(public), str(source), str(build)], env=environment,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=3600)
        result = {'return_code': process.returncode, 'timed_out': False,
                  'elapsed_seconds': round(time.monotonic()-started, 3), 'output_tail': process.stdout[-12000:]}
    except subprocess.TimeoutExpired as error:
        output = error.stdout or ''
        if isinstance(output, bytes):
            output = output.decode(errors='replace')
        result = {'return_code': None, 'timed_out': True,
                  'elapsed_seconds': round(time.monotonic()-started, 3), 'output_tail': output[-12000:]}
    return {'configure': result, 'build': result}
