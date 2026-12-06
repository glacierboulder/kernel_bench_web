import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class PublicDrawNestedLimits(unittest.TestCase):
    def test_nested_launch_respects_inherited_limits(self):
        program = r"""
import json, resource, subprocess, sys
from backend.runtime.public_draw import limit_child
caps = {resource.RLIMIT_AS: 256*1024**2, resource.RLIMIT_CPU: 4,
        resource.RLIMIT_FSIZE: 1024**2, resource.RLIMIT_NOFILE: 64}
for key, value in caps.items(): resource.setrlimit(key, (value, value))
child = subprocess.run([sys.executable, '-c',
    'import json,resource; print(json.dumps([resource.getrlimit(k) for k in [resource.RLIMIT_AS,resource.RLIMIT_CPU,resource.RLIMIT_FSIZE,resource.RLIMIT_NOFILE]]))'],
    capture_output=True, text=True, check=True,
    preexec_fn=lambda: limit_child(100, 4*1024**3))
print(child.stdout)
"""
        proc = subprocess.run([sys.executable, '-c', program], cwd=ROOT,
                              capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [[256*1024**2]*2, [4]*2, [1024**2]*2, [64]*2])

class PublicDrawContainment(unittest.TestCase):
    def test_python38_rejects_outside_scripts_and_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);case=root/'case';case.mkdir();build=root/'build';build.mkdir()
            outside=root/'outside.tcl';outside.write_text('puts forbidden')
            (case/'link.tcl').symlink_to(outside)
            for script in ['../outside.tcl','link.tcl',str(outside)]:
                proc=subprocess.run(['/usr/bin/python3',str(ROOT/'backend/runtime/public_draw.py'),
                    '--case-dir',str(case),'--build-dir',str(build),'--resource-dir',str(root),
                    '--script',script],capture_output=True,text=True,timeout=10)
                self.assertEqual(proc.returncode,0,proc.stderr)
                result=json.loads(proc.stdout)
                self.assertFalse(result['passed'])
                self.assertIn('contained in case-dir',result['error'])

if __name__ == '__main__': unittest.main()
