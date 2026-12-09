import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class OceBuilderRetryTest(unittest.TestCase):
    def test_wok_builder_retries_only_internal_compiler_error(self):
        root = Path(__file__).resolve().parents[1]
        builder = root / 'benchmarks/occt/issues/occt-23214/1/public/public-build.sh'
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source, build, tools = tmp / 'source', tmp / 'build', tmp / 'tools'
            source.mkdir()
            tools.mkdir()
            tar = tools / 'tar'
            tar.write_text('#!/usr/bin/env bash\nprintf "#!/bin/sh\\nexit 0\\n" > "$4/configure.sh"\n')
            tar.chmod(0o755)
            ninja = tools / 'ninja'
            ninja.write_text('''#!/usr/bin/env bash
dir=$2
if [[ "${TEST_NORMAL_FAILURE:-}" == 1 ]]; then echo "ordinary compile failure"; exit 1; fi
if [[ ! -f "$dir/attempt" ]]; then touch "$dir/attempt"; echo "internal compiler error: Segmentation fault"; exit 1; fi
''')
            ninja.chmod(0o755)
            env = {**os.environ, 'PATH': str(tools) + os.pathsep + os.environ['PATH']}
            subprocess.run(['bash', str(builder), str(source), str(build)], check=True, env=env, capture_output=True)
            self.assertTrue((build / 'attempt').is_file())
            failed = subprocess.run(['bash', str(builder), str(source), str(tmp / 'failed')],
                                    env={**env, 'TEST_NORMAL_FAILURE': '1'}, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(failed.stdout.count('ordinary compile failure'), 1)

    def test_retries_only_compiler_internal_error_and_finds_modern_draw(self):
        root = Path(__file__).resolve().parents[1]
        builder = root / 'benchmarks/occt/tools/oce013-gcc13-tcl86-v1/build.sh'
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source, build, tools = tmp / 'source', tmp / 'build', tmp / 'tools'
            (source / 'src/BOPTools').mkdir(parents=True)
            (source / 'src/BOPTools/BOPTools_AlgoTools.cxx').write_text('fsqrt\n')
            tools.mkdir()
            cmake = tools / 'cmake'
            cmake.write_text('''#!/usr/bin/env bash
if [[ "$1" != --build ]]; then exit 0; fi
dir=$2
if [[ "${TEST_NORMAL_FAILURE:-}" == 1 ]]; then echo "ordinary compile failure"; exit 1; fi
if [[ ! -f "$dir/attempt" ]]; then
 mkdir -p "$dir"; touch "$dir/attempt"
 echo "internal compiler error: Segmentation fault"; exit 1
fi
mkdir -p "$dir/lin64/gcc/bin" "$dir/lin64/gcc/lib"
printf '#!/bin/sh\\nexit 0\\n' > "$dir/lin64/gcc/bin/DRAWEXE"
chmod +x "$dir/lin64/gcc/bin/DRAWEXE"
''')
            cmake.chmod(0o755)
            subprocess.run(['bash', str(builder), str(source), str(build)], check=True,
                           env={**os.environ, 'PATH': str(tools) + os.pathsep + os.environ['PATH']},
                           capture_output=True, text=True)
            self.assertTrue((build / 'lin64/gcc/bin/DRAWEXE').is_file())
            self.assertTrue((build / 'oce-compat/build/attempt').is_file())
            failed = subprocess.run(['bash', str(builder), str(source), str(tmp / 'failed')],
                                    env={**os.environ, 'PATH': str(tools) + os.pathsep + os.environ['PATH'],
                                         'TEST_NORMAL_FAILURE': '1'}, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(failed.stdout.count('ordinary compile failure'), 1)


if __name__ == '__main__':
    unittest.main()
