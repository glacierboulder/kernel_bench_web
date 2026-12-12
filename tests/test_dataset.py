import unittest
from unittest.mock import patch

from backend.dataset import ROOT, archive_tests, build, build_problem, read, source_problem


class DatasetTests(unittest.TestCase):
    def test_release_matches_real_freezer_and_archive_inventory(self):
        self.assertEqual(build(), read(ROOT / "singles.lock.json"))

    def test_archive_digest_fails_before_use(self):
        row = next(x for x in read(ROOT / "evaluation/augmentations.json")["issues"] if "archive" in x)
        with self.assertRaisesRegex(ValueError, "archive hash mismatch"):
            archive_tests(ROOT, {**row, "archive_sha256": "0" * 64})

    def test_partial_clone_is_not_ready(self):
        with patch("backend.dataset.subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"abc\n?def\n"
            with patch("pathlib.Path.is_file", return_value=True):
                self.assertEqual(source_problem(ROOT, "a" * 40), "missing 1 Git objects")

    def test_wok_uses_bundled_tcl(self):
        profile = read(ROOT / "toolchains/occt65-wok23214-gcc13.json")
        with patch("backend.dataset.shutil.which", return_value="/bin/tool"):
            self.assertIsNone(build_problem(profile, ROOT))
