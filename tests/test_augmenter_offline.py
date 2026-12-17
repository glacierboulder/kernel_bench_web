"""Cross the actual Python, Node, Git, compiler and sandbox boundaries without an API."""
import asyncio
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from augmenter import archives, batch, prebuild
from augmenter.__main__ import execute, parser
from augmenter.freeze_implementation import freeze, sha
from augmenter.prepare import prepare_tools
from augmenter.progress import controller, read, status, write
from augmenter.public.public_original import _original_closure


class PublicFilesTest(unittest.TestCase):
    def test_reject_mismatched_dsh_before_scheduling_paid_work(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            dsh = root / 'runtime/dsh'
            package = dsh / 'node_modules/@deepseek-ai/dsh'
            (package / 'lib').mkdir(parents=True)
            (package / 'lib/bin.js').touch()
            write(package / 'package.json', {'version': 'old'})
            write(dsh / 'package-lock.json', {'packages': {'node_modules/@deepseek-ai/dsh': {'version': 'locked'}}})
            command = parser().parse_args(['generate', str(root)])
            with patch.dict(os.environ, DEEPSEEK_API_KEY='offline-test'), patch('augmenter.doctor.ROOT', root), \
                    patch.object(prebuild, 'resume', AsyncMock()) as resume:
                with self.assertRaisesRegex(ValueError, 'DSH locked required'):
                    asyncio.run(execute(command, root))
                resume.assert_not_awaited()

    def test_same_content_aliases_are_stable_and_different_content_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            paths = ['z/box.brep', 'a/box.brep']
            for path in paths:
                (root / path).parent.mkdir()
                (root / path).write_bytes(b'original')
            (root / 'case.tcl').write_text('restore [locate_data_file box.brep] b')
            cp = {'category': 'original', 'case': 'case.tcl'}
            opts = {'bundle_root': root, 'issue_root': root, 'issue': {}, 'checkpoint': cp,
                    'suite': {'checkpoints': [cp], 'support_files': paths}}
            self.assertEqual(_original_closure(**opts)[0]['box.brep'], root / 'a/box.brep')
            (root / paths[0]).write_bytes(b'other')
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                _original_closure(**opts)


@unittest.skipUnless(os.environ.get('CONDA_PREFIX') and shutil.which('node') and shutil.which('bwrap'),
                     'requires the OCCT build environment and bubblewrap')
class StandaloneBuildTest(unittest.TestCase):
    def fixture(self, root):
        repo = root / 'upstream'
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()

        git('init', '-q')
        (repo / 'kernel.cpp').write_text('int edges(){ return 2; }\n')
        git('add', 'kernel.cpp')
        git('-c', 'user.email=fixture@example.invalid', '-c', 'user.name=fixture', 'commit', '-qm', 'baseline')
        (repo / 'kernel.cpp').write_text('int edges(){ return 1; }\n')
        reference = root / 'reference.patch'
        reference.write_text(git('diff') + '\n')
        manifest, source = root / 'manifest.json', root / 'original.cpp'
        source.write_text('#define HAVE_LIMITS_H\nint main(){}\n')
        write(manifest, {'issue_id': 'fixture', 'case_files': {'cases/original.cpp': sha(source)},
            'checkpoints': [{'runner': 'cpp_case_v1', 'script': source.name, 'libraries': ['TKMock'], 'inputs': []}]})
        assets = {'public-original/manifest.json': manifest, 'public-original/cases/original.cpp': source}
        task = root / 'task.json'
        write(task, {'issue_id': 'fixture', 'group_id': 'fixture-single', 'source': {'commit': git('rev-parse', 'HEAD'),
            'source_id': 'test', 'repository': str(repo)},
            'public_assets': [{'destination': dest, 'source': str(file)} for dest, file in assets.items()],
            'commands': {'regression': [], 'build': [{
                'id': 'build', 'timeout_ms': 20000, 'cwd': 'build', 'argv': ['bash', '-ec', '''
mkdir -p include/opencascade lin64/gcc/lib
printf '%s\\n' '#ifndef HAVE_LIMITS_H' '#error Missing WOK feature macro' '#endif' > include/opencascade/Standard.hxx
g++ -c /workspace/source/kernel.cpp -o kernel.o
ar rcs lin64/gcc/lib/libTKMock.a kernel.o
''']}]}})
        row = {'issue': 'fixture', 'status': 'selected', 'task_file': str(task), 'task_sha256': sha(task),
               'reference': str(reference), 'reference_sha256': sha(reference),
               'public_assets': {dest: sha(path) for dest, path in assets.items()}}
        write(root / 'preflight.json', {'target': 1, 'selected': [row], 'reserves': [], 'decisions': [row],
                                        'conda_prefix': str(Path(os.environ['CONDA_PREFIX']).resolve())})
        write(root / 'bundle-sha256.json', {'sha256': prepare_tools(root / 'augmenter-bundle')})
        freeze(root)

    def check_handoff(self, root, case):
        bench = root / 'fixture-benchmark'
        (bench / 'evaluation').mkdir(parents=True)
        group = {'id': 'fixture-single', 'version': '1', 'path': 'issues/fixture/1/group.json'}
        source = read(root / 'task.json')['source']
        lock = {'group': group['path'], 'issue': 'issues/fixture/1/issue.json',
                'commit': source['commit'], 'source_id': source['source_id']}
        write(bench / 'catalog.json', {'groups': [group]})
        write(bench / 'singles.lock.json', {'singles': {'fixture': lock}})
        with patch.object(archives, 'BENCH', bench):
            for action in ('verify', 'package'):
                asyncio.run(execute(parser().parse_args([action, str(root), 'fixture']), root))
            review = root / 'review/fixture'
            entry = read(review / 'entry.json')
            self.assertEqual(entry['candidate_count'], 1)
            archives.inspect_review(review / 'verified.tar.xz', entry)
            recorded = (bench / 'evaluation' / entry['archive']).resolve()
            recorded.parent.mkdir(parents=True)
            shutil.copy2(review / 'verified.tar.xz', recorded)
            write(bench / 'evaluation/augmentations.json', {'issues': [entry]})
            asyncio.run(execute(parser().parse_args(['replay', str(root), 'fixture']), root))
            self.assertTrue(read(case / 'archive-replay.json')['all_same_status'])

    def test_offline_handoff_and_missing_library_prevents_billing(self):
        with tempfile.TemporaryDirectory() as name, patch.object(batch, 'check_space'):
            root = Path(name).resolve()
            self.fixture(root)
            with controller(root, 'build'):
                try:
                    asyncio.run(prebuild.build(root, 1))
                except Exception:
                    for log in (root / 'cases/fixture').glob('*.log'):
                        print(log.read_text()[-1000:])
                    raise
            self.assertEqual(read(root / 'ready.json')['issues'], ['fixture'])
            self.assertEqual(status(root)['requests_admitted'], 0)
            fixture = Path(__file__).parent / 'fixtures/augmenter_candidate.mjs'
            subprocess.run(['node', str(fixture), str(root)], check=True,
                           env={k: v for k, v in os.environ.items() if k != 'DEEPSEEK_API_KEY'})
            case = root / 'cases/fixture'
            self.check_handoff(root, case)
            self.assertEqual(read(case / 'duplicate-audit.json')['records'][0]['status'], 'candidate_retained')
            self.assertEqual(status(root)['verified_issues'], ['fixture'])
            build = root / 'cases/fixture/build-patched/build'
            (build / 'lin64/gcc/lib/libTKMock.a').unlink()
            command = parser().parse_args(['generate', str(root)])
            with patch.dict(os.environ, DEEPSEEK_API_KEY='offline-test'), \
                    patch.object(batch, 'generate', AsyncMock()) as generate:
                with self.assertRaisesRegex(RuntimeError, 'final build verification failed'):
                    asyncio.run(execute(command, root))
                generate.assert_not_awaited()
            self.assertFalse((root / 'cases/fixture/ledger').exists())
