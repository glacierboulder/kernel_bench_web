import json
import tempfile
import unittest
from pathlib import Path

from backend.freeze import normalize_suite_case_material


ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "occt"
ISSUES = {
    "occt-github-" + suffix for suffix in (
        "1177", "1371", "1501", "1550", "1587", "1601", "1610",
        "1634-singularity", "1644-offset-plane", "1644-offset2d",
        "1644-offset3d", "1701", "1702", "1738",
    )
}


def read(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


class GithubCppHandoffTests(unittest.TestCase):
    def test_pinned_and_supplementary_suites_freeze_explicit_cpp_contracts(self):
        catalog = read("catalog.json")
        issues = {(r["id"], r["version"]): read(r["path"])
                  for r in catalog["issues"] if r["id"] in ISSUES}
        bundle = {"root": ROOT, "issues": issues}
        pinned = {}
        for ref in catalog["groups"]:
            group = read(ref["path"])
            if group["kind"] == "single" and group["members"][0]["issue_id"] in ISSUES:
                suite = group["evaluation_suite"]
                pinned[(suite["id"], suite["version"])] = group["members"][0]["issue_id"]
        seen = set()
        for ref in catalog["evaluation_suites"]:
            suite = read(ref["path"])
            if not any(c["issue_id"] in ISSUES for c in suite["checkpoints"]):
                continue
            key = ref["id"], ref["version"]
            if key in pinned:
                seen.add(pinned[key])
            with tempfile.TemporaryDirectory() as tmp:
                frozen, _ = normalize_suite_case_material(bundle, catalog, suite, tmp)
                for src, dest in zip(suite["checkpoints"], frozen["checkpoints"]):
                    with self.subTest(suite=key, checkpoint=src["id"]):
                        self.assertEqual(src["runner"], "cpp_case_v1")
                        self.assertEqual(src["oracle"], "stdout_contains_v1")
                        options = src["runner_options"]
                        self.assertTrue(options["libraries"])
                        self.assertTrue(options["stdout_contains"])
                        self.assertIsInstance(options.get("inputs"), list)
                        entry = Path(tmp) / dest["case"]
                        self.assertIn(entry.suffix, {".cxx", ".cpp"})
                        for line in entry.read_text(encoding="utf-8").splitlines():
                            if line.startswith('#include "'):
                                sibling = entry.parent / line.split('"')[1]
                                self.assertTrue(sibling.is_file(), sibling)
                        paths = [src["case"], *options["inputs"]]
                        frozen_paths = [dest["case"], *dest["runner_options"]["inputs"]]
                        self.assertEqual(len(paths), len(frozen_paths))
                        for a, b in zip(paths, frozen_paths):
                            self.assertEqual((ROOT / a).read_bytes(), (Path(tmp) / b).read_bytes())
        self.assertEqual(seen, ISSUES)
