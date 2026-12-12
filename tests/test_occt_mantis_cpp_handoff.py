import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from backend.catalog import validate_bundle
from backend.freeze import normalize_suite_case_material


ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "occt"
ISSUES = (23214, 23612, 23738, 24060, 24286, 25163, 25199, 25237, 25450,
          25715, 25820, 25828, 25982, 28366, 33570)


class MantisCppHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = validate_bundle(ROOT)
        cls.catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))

    def test_selected_suites_freeze_compilation_and_runtime_inputs(self):
        selections = [(f"occt-{issue}-suite", "3" if issue in (25237, 28366) else "1") for issue in ISSUES]
        selections += [(f"occt-{issue}-suite", "4") for issue in (25237, 28366)]
        selections += [(f"occt-{issue}-version-regression", "1") for issue in (23612, 33570)]
        for key in selections:
            suite = self.bundle["suites"][key]
            with self.subTest(selection=key), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                frozen, _ = normalize_suite_case_material(self.bundle, self.catalog, suite, root)
                for cp in frozen["checkpoints"]:
                    self.assertEqual(cp["runner"], "cpp_case_v1")
                    self.assertEqual(cp["oracle"], "stdout_contains_v1")
                    entry = root / cp["case"]
                    self.assertTrue(entry.is_file())
                    self.assertIn(entry.suffix, {".cxx", ".cpp"})
                    options = cp["runner_options"]
                    self.assertTrue(options["libraries"])
                    self.assertTrue(options["stdout_contains"])
                    for arg in options["inputs"]:
                        self.assertTrue((root / arg).is_file(), arg)
                for support in suite.get("support_files", []):
                    self.assertTrue((root / support).is_file(), support)

    def test_opt_in_entries_include_sealed_geometry_and_keep_default_predicates(self):
        for issue, original, handoff in ((25237, "1", "3"), (28366, "1", "3"),
                                          (25237, "2", "4"), (28366, "2", "4")):
            suite_id = f"occt-{issue}-suite"
            old = self.bundle["suites"][suite_id, original]
            new = self.bundle["suites"][suite_id, handoff]
            with self.subTest(issue=issue, version=handoff):
                expected = deepcopy(old)
                expected["version"] = handoff
                expected["checkpoints"] = [cp for cp in expected["checkpoints"]
                                           if not cp["id"].startswith("augment-") and cp["id"] != "scaled-arcs"]
                # The opt-in wrappers predate the explicit failure-code annotation.
                self.assertEqual(expected["checkpoints"][0]["runner_options"].pop("failure_exit_codes"), [1])
                if issue == 25237 and original == "1":
                    expected["support_files"].remove("evaluation/cases/occt-25237/arc_v2.hxx")
                for cp in expected["checkpoints"]:
                    source = Path(cp["case"])
                    expected["support_files"].append(cp["case"])
                    cp["case"] = source.with_suffix(".cxx").as_posix()
                    cp["runner_options"]["inputs"] = []
                    wrapper = (ROOT / cp["case"]).read_text(encoding="utf-8")
                    self.assertEqual(wrapper.strip(), f'#include "{source.name}"')
                self.assertEqual(new, expected)
