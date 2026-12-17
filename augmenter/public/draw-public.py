#!/usr/bin/env python3
"""Public DRAW transport; validates execution completion, never claims a geometry oracle."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import sys

p = argparse.ArgumentParser()
p.add_argument('--script', required=True)
p.add_argument('--source', default='/workspace/source')
p.add_argument('--build', default='/workspace/build')
p.add_argument('--timeout', type=int, default=120)
a = p.parse_args()
source, build, script = Path(a.source), Path(a.build), Path(a.script).resolve(strict=True)
binaries = sorted(build.glob('lin64/*/bin/DRAWEXE')) + sorted(build.glob('out/bin/DRAWEXE'))
if not binaries:
    raise SystemExit('DRAWEXE not found: build the task first')
binary = binaries[0]
lib = binary.parent.parent / 'lib'
resources = source / 'src'
draw = resources / 'DrawResources'
env = dict(os.environ)
env.update(CASROOT=str(source), DRAWDEFAULT=str(draw / 'DrawDefault'), DRAWHOME=str(draw),
           CSF_OCCTResourcePath=str(resources), CSF_OCCTLibPath=str(lib),
           CSF_OCCTBinPath=str(binary.parent), CSF_DrawPluginDefaults=str(draw),
           CSF_TestDataPath=str(script.parent), CSF_LANGUAGE='us', MMGT_CLEAR='1',
           LD_LIBRARY_PATH=str(lib) + ':' + env.get('LD_LIBRARY_PATH', ''))
with tempfile.TemporaryDirectory(prefix='kernforge-draw-') as tmp:
    wrapper = Path(tmp) / 'run.tcl'
    # argv passed through env, avoiding Tcl interpolation of paths.
    env['KERNFORGE_SCRIPT'] = str(script)
    wrapper.write_text('''pload TOPTEST
if {[catch {source $::env(KERNFORGE_SCRIPT)} message options]} {
  puts stderr "KERNFORGE_TCL_ERROR: $message"
  puts stderr [dict get $options -errorinfo]
  exit 3
}
puts {KERNFORGE_SCRIPT_DONE}
exit 0
''')
    try:
        result = subprocess.run([str(binary), '-b', '-f', str(wrapper)], cwd='/workspace/build',
                                env=env, text=True, capture_output=True, timeout=a.timeout)
    except subprocess.TimeoutExpired as e:
        print(e.stdout or '', file=sys.stdout)
        print('KERNFORGE_DRAW_TIMEOUT', file=sys.stderr)
        raise SystemExit(124)
    print(result.stdout, end='')
    print(result.stderr, end='', file=sys.stderr)
    if result.returncode or result.stdout.splitlines().count('KERNFORGE_SCRIPT_DONE') != 1:
        raise SystemExit(result.returncode or 4)
