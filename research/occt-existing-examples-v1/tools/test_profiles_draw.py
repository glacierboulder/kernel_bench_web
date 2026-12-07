"""Verify DRAW profiles against archive text only. Set OCCT_FORMAT_SOURCE."""

import importlib
import json
import os
import unittest
from zipfile import ZipFile


ROOT = "kernel_bench_web-main/benchmarks/occt/"
SUITES = {
    **{f"occt-{n}": f"single/occt-{n}" for n in (
        "24161", "24811", "25242", "25385", "25781", "25890-section",
        "25952-bopcurves", "29028",
    )},
    "occt-31850-default": "occt-31850-default",
    "occt-544": "legacy/occt-single-544",
}


@unittest.skipUnless(os.environ.get("OCCT_FORMAT_SOURCE"), "no source ZIP configured")
class DrawProfilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {}
        with ZipFile(os.environ["OCCT_FORMAT_SOURCE"]) as z:
            for issue, suite in SUITES.items():
                manifest = json.loads(z.read(f"{ROOT}evaluation/suites/{suite}/1.json"))
                for cp in manifest["checkpoints"]:
                    source = z.read(ROOT + cp["case"]).decode("utf-8-sig")
                    cls.cases[issue, cp["id"]] = cp, source

    def profile(self, issue, checkpoint):
        try:
            module = importlib.import_module("profiles_draw")
        except ModuleNotFoundError as e:
            self.fail(f"DRAW specification reader unavailable: {e}")
        return module.describe(issue, *self.cases[issue, checkpoint])

    def metrics(self, issue, checkpoint):
        return {row["id"]: row for row in self.profile(issue, checkpoint)["checks"]}

    def test_every_metric_points_to_its_declared_comparison_lines(self):
        self.assertEqual(len(self.cases), 38)
        for (issue, checkpoint), (_, source) in self.cases.items():
            with self.subTest(issue=issue, checkpoint=checkpoint):
                result = self.profile(issue, checkpoint)
                self.assertEqual(set(result), {"parameters", "checks", "notes"})
                json.dumps(result, allow_nan=False)
                checks = result["checks"]
                self.assertEqual(bool(checks), issue != "occt-544")
                self.assertEqual(len(checks), len({r["id"] for r in checks}))
                lines = [line for line in source.splitlines() if line.strip().startswith("if ")]
                for row in checks:
                    self.assertRegex(row["id"], "^[a-z][a-z0-9_]*$")
                    self.assertTrue(row["label"])
                    for anchor in (row["anchor"], *row.get("extra_anchors", ())):
                        self.assertTrue(anchor)
                        self.assertTrue(any(anchor in line for line in lines), row)
                    self.assertIn("expected", row)

    def test_difference_measures_volume_and_signed_position_independently(self):
        for checkpoint, volume, x in (
            ("mirror", 1000, -15), ("original", 1000, 25),
            ("overlap", 500, 12.5), ("shift", 1000, 125),
        ):
            with self.subTest(checkpoint=checkpoint):
                m = self.metrics("occt-25242", checkpoint)
                self.assertEqual((m["volume"]["expected"], m["centroid_x"]["expected"]), (volume, x))
                self.assertEqual(m["volume"]["tolerance"], 0.001)
                self.assertEqual(m["centroid_x"]["tolerance"], 0.001)

    def test_similar_section_controls_have_distinct_tolerances(self):
        for issue, tol in (
            ("occt-25385", 1e-6), ("occt-25890-section", 0.001), ("occt-29028", 1e-6),
        ):
            with self.subTest(issue=issue):
                m = self.metrics(issue, "regression")
                self.assertEqual(m["length"]["expected"], 40)
                self.assertEqual(m["length"]["tolerance"], tol)
                self.assertEqual("valid" in m, issue == "occt-25890-section")

    def test_each_of_six_face_pairs_has_its_own_length_and_count(self):
        m = self.metrics("occt-25952-bopcurves", "regression")
        for pair, length in (
            ("a2_b3", 7), ("a2_b5", 8), ("a4_b1", 7),
            ("a4_b5", 5), ("a6_b1", 8), ("a6_b3", 5),
        ):
            self.assertEqual(m[pair + "_curve_count"]["expected"], 1)
            self.assertEqual(m[pair + "_length"]["expected"], length)
            self.assertEqual(m[pair + "_length"]["tolerance"], 1e-7)
        self.assertEqual(len(m), 12)

    def test_default_result_r4_is_a_length_and_control_checks_only_three_volumes(self):
        m = self.metrics("occt-31850-default", "default-options")
        self.assertEqual(len(m), 13)
        self.assertEqual(m["r4_length"]["expected"], 203.491)
        self.assertNotIn("r4_volume", m)
        self.assertEqual(m["rgf_volume"]["expected"], 37939.8)
        self.assertEqual(m["rgf_solid_count"]["expected"], 3)
        r = self.metrics("occt-31850-default", "regression")
        self.assertEqual(len(r), 6)
        self.assertEqual(r["union_volume"]["expected"], 1500)
        self.assertEqual(r["remainder_volume"]["tolerance"], 0.001)

    def test_execution_only_marker_is_not_a_geometric_predicate(self):
        p = self.profile("occt-544", "visible_issue_544")
        self.assertEqual(p["checks"], [])
        self.assertIn("TEST_DONE", " ".join(p["notes"]))


if __name__ == "__main__":
    unittest.main()
