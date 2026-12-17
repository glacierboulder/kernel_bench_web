import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from augmenter import archives
from augmenter.freeze_implementation import bundle_digest, sha
from augmenter.progress import read, write
from scripts.integrate_verified import bind_draw_files, review_changes


class ReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.issue = 'occt-25385'
        self.case = self.root / 'cases' / self.issue
        index = read(archives.BENCH / 'evaluation/augmentations.json')
        self.record = next(r for r in index['issues'] if r['issue_id'] == self.issue)

    def historical_case(self):
        # Reconstruct just the indexed, archived receipts in a disposable run.
        archive = (archives.BENCH / 'evaluation' / self.record['archive']).resolve()
        self.assertEqual(sha(archive), self.record['archive_sha256'])
        suite = self.case / 'standard-suite'
        results = archives.unpack_suite(archive, self.issue, suite)
        with tarfile.open(archive) as tar:
            prefix = 'cases/' + self.issue + '/'
            for candidate in self.record['candidates']:
                sample = candidate['id']
                path = self.case / 'candidates' / sample
                path.mkdir(parents=True)
                replay = tar.extractfile(prefix + 'evidence/independent/' + sample + '.json')
                write(path / 'independent-replay.json', json.load(replay))
            duplicate = json.load(tar.extractfile(prefix + 'duplicate-audit.json'))
        for row in duplicate['records']:
            match = next(c for c in self.record['candidates'] if c['id'] == row['sample_id'])
            row.update(status=match['duplicate_review'], reason=match['duplicate_reason'],
                       recorded_workload=match['recorded_workload'])
        write(self.case / 'duplicate-audit.json', duplicate)
        write(self.case / 'standard-validation.json', {'suite_sha256': bundle_digest(suite),
              'issue': self.issue, 'results': list(results.values()), 'all_match': True})
        for side, build in self.record['builds'].items():
            write(self.case / f'build-{side}.json', build)
        task = self.root / 'task.json'
        write(task, {'source': {'source_id': self.record['source_id'], 'commit': self.record['baseline_commit']}})
        write(self.root / 'preflight.json', {'selected': [{'issue': self.issue, 'task_file': str(task),
              'reference_sha256': self.record['reference_sha256']}]})
        write(self.root / 'implementation-identity.json', {'identity_sha256': self.record['implementation_identity']})

    def test_review_round_trip_and_duplicate_publication(self):
        self.historical_case()
        archives.package(self.root, self.issue)
        review = self.root / 'review' / self.issue
        item = read(review / 'entry.json')
        self.assertEqual(sha(review / 'verified.tar.xz'), item['archive_sha256'])
        self.assertEqual(item['candidate_count'], self.record['candidate_count'])
        archives.inspect_review(review / 'verified.tar.xz', item)
        with self.assertRaisesRegex(ValueError, 'already has an augmentation record'):
            review_changes(archives.BENCH, review)
        item['candidates'][0]['fixed'] = 'geometry_fail'
        with self.assertRaisesRegex(ValueError, 'inventory differs'):
            archives.inspect_review(review / 'verified.tar.xz', item)

    def test_reject_drift_and_unverified_input(self):
        self.historical_case()
        sample = self.record['candidates'][0]['id']
        path = self.case / 'candidates' / sample / 'independent-replay.json'
        pair = read(path)
        pair['baseline']['input_status'] = 'unknown'
        write(path, pair)
        with self.assertRaisesRegex(ValueError, 'unverified input'):
            archives.package(self.root, self.issue)
        (self.case / 'standard-suite/extra').write_text('unreviewed')
        with self.assertRaisesRegex(ValueError, 'suite changed'):
            archives.package(self.root, self.issue)
        self.assertFalse((self.root / 'review').exists())

    def test_untrusted_archive_paths_and_links(self):
        for path, kind in [('../escape', tarfile.REGTYPE), ('shared/link', tarfile.SYMTYPE)]:
            with self.subTest(path=path):
                source = self.root / 'test.tar.xz'
                with tarfile.open(source, 'w:xz') as tar:
                    info = tarfile.TarInfo(f'cases/{self.issue}/standard-suite/{path}')
                    info.type = kind
                    info.linkname = '../../escape'
                    tar.addfile(info, io.BytesIO())
                with self.assertRaisesRegex(ValueError, 'invalid archive member'):
                    archives.unpack_suite(source, self.issue, self.root / 'sandbox')
                self.assertFalse((self.root / 'escape').exists())

    def test_recorded_draw_inputs_follow_native_case(self):
        content = b'locked input'
        bundle = {'files': [{'path': 'operand.brep', 'asset': {'sha256': hashlib.sha256(content).hexdigest()}}]}
        files = {'cases/k/tests/operand.brep': content, 'cases/k/test-bundle.json': json.dumps(bundle).encode(),
                 'shared/public/assets/public-original/cases/b.brep': content}
        outputs = {}
        body, settings = bind_draw_files('restore {/workspace/tests/operand.brep} a\n'
            'restore /workspace/input/assets/public-original/cases/b.brep b',
            files, 'k', 'suite', 'sample', outputs.__setitem__)
        self.assertEqual(len(settings), 2)
        self.assertNotIn('/workspace/', body)
        self.assertEqual(outputs['suite/sample/tests/operand.brep'], content)
        self.assertEqual(outputs['suite/sample/public/public-original/cases/b.brep'], content)
        for name in ('../escape', 'operand.brep'):
            files['cases/k/tests/operand.brep'] = b'changed'
            with self.assertRaises(ValueError):
                bind_draw_files('restore /workspace/tests/' + name, files, 'k', 'suite', 'sample', outputs.__setitem__)
