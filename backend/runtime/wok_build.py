"""Build a locked CDL-era kernel using its public, frozen WOK SDK."""
import os
import importlib.util
from pathlib import Path
import sys


def _public_builder():
    path = Path(__file__).with_name('public_build.py')
    spec = importlib.util.spec_from_file_location('occt_public_build_for_wok', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_patch(source, patch_arg):
    return _public_builder().apply_patch(source, patch_arg)


def run(command, cwd, timeout):
    """Allow the supervisor to apply the same limits and logs as CMake."""
    return _public_builder().run(command, cwd, timeout)


def configure_and_build(source, build):
    if os.environ.get('BENCH_PUBLIC_BUILD'):
        public = Path(os.environ['BENCH_PUBLIC_BUILD'])
    else:
        candidates = list(Path('/evaluation/cases/bundle/issues').glob('*/*/public/public-build.sh'))
        if len(candidates) != 1:
            raise ValueError('frozen WOK public build script is unavailable or ambiguous')
        public = candidates[0]
    prefix = Path(os.environ.get('CONDA_PREFIX', sys.prefix))
    build = Path(build).resolve()
    build.mkdir(parents=True, exist_ok=True)
    command = ['/usr/bin/env', f'CPLUS_INCLUDE_PATH={prefix / "include"}',
               'bash', str(public.resolve(strict=True)), str(Path(source).resolve()), str(build)]
    result = run(command, build, 3600)
    return {'configure': result, 'build': result}
