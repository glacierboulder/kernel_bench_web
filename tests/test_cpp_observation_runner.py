import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import os
import subprocess

from backend.suite_driver import _execute, _resolve_build_path, checkpoint_status


class CppObservationRunnerTest(unittest.TestCase):
    def test_observation_protocol_survives_verbose_kernel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'include/opencascade').mkdir(parents=True)
            (root / 'lin64/gcc/lib').mkdir(parents=True)
            cp = {'id': 'verbose', 'runner': 'cpp_case_v1', 'case': 'case.cpp', 'timeout_seconds': 30,
                  'runner_options': {'libraries': [], 'inputs': [], 'stdout_contains': ['KF_CPP_COMPLETE'],
                                     'observations': [{'name': 'edges', 'expected': 1}]}}
            for before, value, expected in [
                    ('KF_CPP_INPUT_VALID true', 1, 'geometry_pass'),
                    ('KF_CPP_INPUT_VALID true', 2, 'geometry_fail'),
                    ('', 1, 'oracle_incomplete'),
                    ('KF_CPP_INPUT_VALID false\\nKF_CPP_INPUT_VALID true', 1, 'oracle_incomplete'),
                    ('KF_CPP_INPUT_VALID true\\nKF_CPP_OBSERVATION edges 2', 1, 'oracle_incomplete'),
                    ('KF_CPP_INPUT_VALID true\\nKF_CPP_INPUT_VALID true', 1, 'oracle_incomplete')]:
                with self.subTest(before=before, value=value):
                    (root / 'case.cpp').write_text(
                        '#include <cstdio>\nint main(){'
                        f'puts("{before}");'
                        'for(int i=0;i<600000;i++) putchar(120);'
                        'puts("KF_CPP_INPUT_VALID true");'
                        f'puts("KF_CPP_OBSERVATION edges {value}");puts("KF_CPP_COMPLETE");for(int i=0;i<16000;i++) putchar(120);}}')
                    with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'gcc'}):
                        result = _execute(cp, case_root=root, build=root, source=root,
                                          work=root, draw_runner=root)['result']
                    self.assertEqual(result['status'], expected)
                    self.assertLessEqual(len(result['output_tail']), 12000)
                    self.assertLess(len(result['observation_log']), 512)

    def test_generated_header_with_license_resolves_sandbox_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build, source = root / 'build', root / 'source'
            (build / 'include/opencascade').mkdir(parents=True)
            (build / 'lin64/gcc/lib').mkdir(parents=True)
            source.mkdir()
            (source / 'actual.hxx').write_text('inline int value() { return 2; }\n')
            (build / 'include/opencascade/Standard.hxx').write_text('// license\n#include "/workspace/source/actual.hxx"\n')
            (root / 'case.cpp').write_text('#include <Standard.hxx>\n#include <cstdio>\nint main(){std::puts("KF_CPP_INPUT_VALID true");std::printf("KF_CPP_OBSERVATION edges %d\\n",value());std::puts("KF_CPP_COMPLETE");}\n')
            checkpoint = {'id': 'candidate', 'runner': 'cpp_case_v1', 'case': 'case.cpp', 'timeout_seconds': 30,
                          'runner_options': {'libraries': [], 'inputs': [], 'stdout_contains': ['KF_CPP_COMPLETE'],
                                             'observations': [{'name': 'edges', 'expected': 1}]}}
            with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'gcc'}):
                result = _execute(checkpoint, case_root=root, build=build, source=source, work=root, draw_runner=root)
            self.assertEqual(checkpoint_status(result), 'failed')
            self.assertEqual(result['result']['assertions'][0]['observed'], 2)

    def test_sandbox_build_header_links_work_in_host_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build = root / 'build'
            (build / 'include/opencascade').mkdir(parents=True)
            (build / 'lin64/gcc/lib').mkdir(parents=True)
            (build / 'gen').mkdir()
            (root / 'src').mkdir()
            (root / 'src/Standard.hxx').write_text('inline int value() { return 2; }\n')
            (build / 'gen/Standard.hxx').symlink_to('/workspace/source/src/Standard.hxx')
            (build / 'include/opencascade/Standard.hxx').symlink_to('/workspace/build/gen/Standard.hxx')
            (root / 'case.cpp').write_text('#include <Standard.hxx>\n#include <cstdio>\nint main(){std::puts("KF_CPP_INPUT_VALID true");std::printf("KF_CPP_OBSERVATION edges %d\\n",value());std::puts("KF_CPP_COMPLETE");}\n')
            checkpoint = {'id': 'candidate', 'runner': 'cpp_case_v1', 'case': 'case.cpp', 'timeout_seconds': 30,
                          'runner_options': {'libraries': [], 'inputs': [], 'stdout_contains': ['KF_CPP_COMPLETE'],
                                             'observations': [{'name': 'edges', 'expected': 1}]}}
            with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'gcc'}):
                result = _execute(checkpoint, case_root=root, build=build, source=root, work=root, draw_runner=root)
            self.assertEqual(checkpoint_status(result), 'failed')
            self.assertEqual(result['result']['assertions'][0]['observed'], 2)

    def test_build_link_rejects_escape_and_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build, source = root / 'build', root / 'source'
            build.mkdir(); source.mkdir()
            (build / 'escape').symlink_to('/etc/passwd')
            with self.assertRaisesRegex(ValueError, 'escapes'):
                _resolve_build_path(build / 'escape', build, source)
            (build / 'system-header').symlink_to('/usr/include/locale.h')
            self.assertEqual(_resolve_build_path(build / 'system-header', build, source, system_headers=True), Path('/usr/include/locale.h'))
            with self.assertRaisesRegex(ValueError, 'escapes'):
                _resolve_build_path(build / 'system-header', build, source)
            (build / 'first').symlink_to('/workspace/build/second')
            (build / 'second').symlink_to('/workspace/build/first')
            with self.assertRaisesRegex(ValueError, 'too many'):
                _resolve_build_path(build / 'first', build, source)

    def test_sandbox_library_links_work_in_host_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build = root / 'build'
            (build / 'include/opencascade').mkdir(parents=True)
            (build / 'lin64/gcc/lib').mkdir(parents=True)
            (build / 'real').mkdir()
            implementation = root / 'lib.cpp'
            implementation.write_text('extern "C" int value() { return 2; }\n')
            subprocess.run(['/usr/bin/g++', '-shared', '-fPIC', str(implementation), '-o',
                            str(build / 'real/libTKBO.so')], check=True)
            (build / 'lin64/gcc/lib/libTKBO.so').symlink_to('/workspace/build/real/libTKBO.so')
            (root / 'case.cpp').write_text('#include <cstdio>\nextern "C" int value();\nint main(){std::puts("KF_CPP_INPUT_VALID true");std::printf("KF_CPP_OBSERVATION edges %d\\n",value());std::puts("KF_CPP_COMPLETE");}\n')
            checkpoint = {'id': 'candidate', 'runner': 'cpp_case_v1', 'case': 'case.cpp', 'timeout_seconds': 30,
                          'runner_options': {'libraries': ['TKBO'], 'inputs': [], 'stdout_contains': ['KF_CPP_COMPLETE'],
                                             'observations': [{'name': 'edges', 'expected': 1}]}}
            with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'gcc'}):
                result = _execute(checkpoint, case_root=root, build=build, source=root, work=root, draw_runner=root)
            self.assertEqual(checkpoint_status(result), 'failed')
            self.assertEqual(result['result']['assertions'][0]['observed'], 2)

    def test_real_compilation_and_paired_measurements(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'case.cpp'
            source.write_text('#include <cstdio>\nextern "C" int edge_count();\n'
                              'int main() { std::puts("KF_CPP_INPUT_VALID true");'
                              ' std::printf("KF_CPP_OBSERVATION edges %d\\n", edge_count());'
                              ' std::puts("KF_CPP_COMPLETE"); return 0; }\n')
            checkpoint = {'id': 'candidate', 'runner': 'cpp_case_v1', 'case': 'case.cpp',
                          'timeout_seconds': 30, 'runner_options': {'libraries': ['TKBO'], 'inputs': [],
                          'stdout_contains': ['KF_CPP_COMPLETE'],
                          'observations': [{'name': 'edges', 'expected': 1}]}}
            statuses = []
            for name, count in [('baseline', 2), ('patched', 1)]:
                build = root / name
                (build / 'include/opencascade').mkdir(parents=True)
                library = build / 'lin64/clang/lib'
                library.mkdir(parents=True)
                implementation = root / (name + '.cpp')
                implementation.write_text(f'extern "C" int edge_count() {{ return {count}; }}\n')
                subprocess.run(['/usr/bin/g++', '-shared', '-fPIC', str(implementation),
                                '-o', str(library / 'libTKBO.so')], check=True)
                with patch.dict(os.environ, {'BENCH_CXX': '/usr/bin/g++', 'BENCH_TOOLCHAIN_NAME': 'clang'}):
                    result = _execute(checkpoint, case_root=root, build=build, source=root, work=root, draw_runner=root)
                statuses.append(checkpoint_status(result))
            self.assertEqual(statuses, ['failed', 'passed'])

    def test_geometry_failure_is_distinct_from_incomplete_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'case.cpp').write_text('int main() {}')
            checkpoint = {'id': 'candidate', 'runner': 'cpp_case_v1', 'case': 'case.cpp',
                          'timeout_seconds': 30, 'runner_options': {
                              'libraries': ['TKBO'], 'inputs': [], 'stdout_contains': ['KF_CPP_COMPLETE'],
                              'observations': [{'name': 'edges', 'expected': 1, 'tolerance': 0}]}}
            success = {'return_code': 0, 'timed_out': False, 'output_tail': 'compiled'}
            measured = {'return_code': 0, 'timed_out': False,
                        'output_tail': 'KF_CPP_INPUT_VALID true\nKF_CPP_OBSERVATION edges 2\nKF_CPP_COMPLETE\n'}
            with patch('backend.suite_driver._run', side_effect=[success, measured]):
                result = _execute(checkpoint, case_root=root, build=root, source=root, work=root, draw_runner=root)
            self.assertEqual(checkpoint_status(result), 'failed')
            self.assertEqual(result['result']['assertions'][0]['observed'], 2)
            measured['output_tail'] = 'KF_CPP_INPUT_VALID true\nKF_CPP_COMPLETE\n'
            with patch('backend.suite_driver._run', side_effect=[success, measured]):
                result = _execute(checkpoint, case_root=root, build=root, source=root, work=root, draw_runner=root)
            self.assertEqual(checkpoint_status(result), 'error')


if __name__ == '__main__':
    unittest.main()
