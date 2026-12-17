#!/usr/bin/env python3
"""Compile and measure one generated C++ candidate in the existing sandbox."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('script', type=Path)
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    script = args.script.resolve(strict=True)
    tests = Path('/workspace/tests').resolve(strict=True)
    if script.parent != tests or script.suffix not in ('.cpp', '.cxx'):
        raise ValueError('candidate must be a C++ file directly under /workspace/tests')
    manifest = json.loads(args.manifest.read_text())
    originals = [x for x in manifest['checkpoints'] if x.get('runner') == 'cpp_case_v1']
    if len(originals) != 1:
        raise ValueError('expected exactly one public C++ original')
    record = originals[0]
    candidates = [Path('/workspace/build/occt-build'), Path('/workspace/build/build/occt-build'),
                  Path('/workspace/build')]
    build = next((p for p in candidates if (p / 'include/opencascade').is_dir()), None)
    if build is None:
        raise FileNotFoundError('OCCT headers unavailable')
    libdirs = [p for p in (build / 'lin64').glob('*/lib') if p.is_dir()]
    if len(libdirs) != 1:
        raise ValueError('expected exactly one OCCT library directory')
    libdir = libdirs[0]
    with tempfile.TemporaryDirectory(prefix='cpp-probe-') as tmp:
        exe = Path(tmp) / 'candidate'
        compiler = 'g++' if libdir.parent.name == 'gcc' else 'clang++-10'
        compile_cmd = [os.environ.get('BENCH_CXX', compiler), '-std=c++17',
                       '-I', str(build / 'include/opencascade'), '-L', str(libdir),
                       '-Wl,-rpath,' + str(libdir), '-Wl,-rpath-link,' + str(libdir), str(script),
                       *('-l' + lib for lib in record['libraries']), '-pthread', '-o', str(exe)]
        compiled = subprocess.run(compile_cmd, capture_output=True, text=True, timeout=120)
        if compiled.returncode:
            raise ValueError('C++ compilation failed: ' + compiled.stderr[-4000:])
        original = args.manifest.parent / 'cases'
        inputs = [(original / p).resolve(strict=True) for p in record['inputs']]
        if any(not p.is_relative_to(original.resolve()) for p in inputs):
            raise ValueError('input outside public original')
        result = subprocess.run([str(exe), *map(str, inputs)], capture_output=True, text=True, timeout=120)
    if result.returncode or result.stdout.splitlines().count('KF_CPP_COMPLETE') != 1:
        raise ValueError('candidate did not complete: ' + (result.stdout + result.stderr)[-4000:])
    readings = []
    for line in result.stdout.splitlines():
        m = re.fullmatch(r'KF_CPP_OBSERVATION ([A-Za-z][A-Za-z0-9_]{0,63}) (true|false|[-+0-9.eE]+)', line)
        if m:
            name, raw = m.groups()
            value = raw == 'true' if raw in ('true', 'false') else float(raw)
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError('nonfinite observation')
            readings.append({name: value})
    if len({next(iter(r)) for r in readings}) != len(readings):
        raise ValueError('duplicate observation')
    if result.stdout.splitlines().count('KF_CPP_INPUT_VALID true') != 1:
        raise ValueError('candidate input validity was not established')
    print(json.dumps({'schema_version':'kernforge.cpp-observation.v1', 'observations':readings,
                      'stdout':result.stdout[-12000:], 'stderr':result.stderr[-12000:]}))


if __name__ == '__main__':
    main()
