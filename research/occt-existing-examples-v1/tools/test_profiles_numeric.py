"""Static checks only. OCCT_FORMAT_SOURCE points to the original benchmark ZIP."""

import importlib.util
import json
import os
from pathlib import Path
import re
import unittest
import zipfile


IDS = (23214, 23612, 23738, 24060, 24286, 25163, 25199, 25237,
       25450, 25715, 25820, 25828, 25982, 28366, 33570)


@unittest.skipUnless(os.environ.get("OCCT_FORMAT_SOURCE"), "set OCCT_FORMAT_SOURCE for the static archive checks")
class NumericSpecs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {}
        with zipfile.ZipFile(os.environ["OCCT_FORMAT_SOURCE"]) as z:
            suffix = "evaluation/suites/occt-23214-suite/1.json"
            prefix, = [name[:-len(suffix)] for name in z.namelist() if name.endswith(suffix)]
            for number in IDS:
                issue = f"occt-{number}"
                suite = json.loads(z.read(f"{prefix}evaluation/suites/{issue}-suite/1.json"))
                for cp in suite["checkpoints"]:
                    source = z.read(prefix + cp["case"]).decode("utf-8-sig")
                    cls.cases[number, cp["id"]] = (issue, cp, source)

    def profile(self, number, checkpoint):
        path = Path(__file__).with_name("profiles_numeric.py")
        self.assertTrue(path.is_file(), "numeric checkpoint profiles not implemented")
        modspec = importlib.util.spec_from_file_location("profiles_numeric", path)
        profiles = importlib.util.module_from_spec(modspec)
        modspec.loader.exec_module(profiles)
        return profiles.describe(*self.cases[number, checkpoint])

    def checks(self, number, checkpoint):
        return {c["id"]: c for c in self.profile(number, checkpoint)["checks"]}

    def test_every_metric_traces_to_its_own_checkpoint(self):
        self.assertEqual(len(self.cases), 60)
        for (number, checkpoint), (_, _, source) in self.cases.items():
            with self.subTest(checkpoint=checkpoint, issue=number):
                result = self.profile(number, checkpoint)
                self.assertEqual(set(result), {"parameters", "checks", "notes"})
                self.assertTrue(result["parameters"] and result["checks"] and result["notes"])
                ids = [row["id"] for row in result["checks"]]
                self.assertEqual(len(ids), len(set(ids)))
                for row in result["checks"]:
                    self.assertRegex(row["id"], r"^[a-z][a-z0-9_]*$")
                    self.assertTrue(re.search(r"[\u3400-\u9fff]", row["label"]))
                    self.assertIn("expected", row)
                    self.assertTrue(row["anchor"].strip())
                    self.assertTrue(any(row["anchor"] in line for line in source.splitlines()))
                json.dumps(result, allow_nan=False)

    def test_strict_and_inclusive_length_boundaries_stay_distinct(self):
        for cp, op, target in (("23214-original", "<", 2.94086),
                               ("23214-swapped", "<=", 2.94086), ("23214-normal", "<=", 3.0)):
            row = self.checks(23214, cp)["total_length"]
            self.assertEqual((row["expected"], row["tolerance"]["operator"]), (target, op))

    def test_nonbinding_diagnostics_do_not_become_formal_checks(self):
        self.assertEqual(set(self.checks(25450, "25450-object_box")), {"surface_area", "area_finite"})
        self.assertNotIn("edge_count", self.checks(25828, "25828-translated"))
        self.assertEqual(self.checks(25828, "25828-control")["edge_count"]["expected"], 2)
        self.assertNotIn("vertex_count", self.checks(23738, "23738-normal"))
        self.assertIn("minimum_edge_count", self.checks(25199, "25199-original"))
        self.assertNotIn("minimum_edge_count", self.checks(25199, "25199-rotated"))

    def test_disjoint_common_is_not_a_missing_result(self):
        checks = self.checks(25237, "disjoint")
        for swap in (0, 1):
            self.assertEqual(checks[f"swap_{swap}_edge_count"]["expected"], 0)
            self.assertEqual(checks[f"swap_{swap}_length"]["expected"], 0)
        box = self.checks(28366, "box")
        self.assertEqual(box["z_15_area"]["expected"], 200)
        self.assertEqual(box["z_40_area"]["expected"], 0)

    def test_scaled_and_separated_sphere_cases_differ(self):
        self.assertEqual(self.checks(33570, "neighborhood-2")["volume"]["tolerance"]["value"], 8e-5)
        self.assertEqual(self.checks(33570, "regression-3")["vertex_count"]["expected"], 2)


if __name__ == "__main__":
    unittest.main()
