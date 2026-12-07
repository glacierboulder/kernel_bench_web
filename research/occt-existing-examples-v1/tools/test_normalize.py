import json
import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from normalize import Bundle, anchored_checks, collect_inputs, pack, serialized, compare_outputs


ROOT = Path(__file__).resolve().parents[1]
SCOPE = json.loads((ROOT / "scope.json").read_text(encoding="utf-8"))


class FormatTests(unittest.TestCase):
    def test_links_the_actual_comparison_not_a_fake_reading(self):
        source = "input ready\nif count != 2: reject\n"
        checks = anchored_checks([{"id": "edges", "label": "Edges", "expected": 2,
                                   "anchor": "if count != 2"}], source)
        self.assertEqual(checks[0]["evidence_lines"], [2])
        self.assertEqual(checks[0]["expected"], 2)
        self.assertIsNone(checks[0]["actual"])
        self.assertIsNone(checks[0]["tolerance"])

    def test_missing_source_and_duplicate_ids_do_not_silently_pass(self):
        c = {"id": "edges", "label": "Edges", "expected": 2, "anchor": "if count"}
        with self.assertRaises(ValueError):
            anchored_checks([c], "unrelated")
        with self.assertRaises(ValueError):
            anchored_checks([c, c], "if count")

    def test_each_part_of_a_composite_citation_is_required(self):
        row = {"id": "distance", "label": "distance", "expected": "0..1",
               "anchor": "above limit", "extra_anchors": ["missing distance"]}
        c, = anchored_checks([row], "if missing distance: reject\nif above limit: reject")
        self.assertEqual(c["evidence_lines"], [1, 2])
        for incomplete in ("if missing distance: reject", "if above limit: reject"):
            with self.subTest(source=incomplete), self.assertRaises(ValueError):
                anchored_checks([row], incomplete)

    def test_tolerances_have_one_shape_without_changing_boundary(self):
        base = {"id": "distance", "label": "distance", "expected": 4, "anchor": "distance"}
        cases = [(0.01, "absolute_error", "<="),
                 ({"kind": "absolute", "operator": "<", "value": 0.01}, "absolute_error", "<"),
                 ({"metric": "euclidean_distance", "comparison": "<=", "value": 0.01}, "euclidean_distance", "<=")]
        for data, metric, sign in cases:
            c, = anchored_checks([dict(base, tolerance=data)], "distance")
            self.assertEqual(c["tolerance"], {"metric": metric, "comparison": sign, "value": 0.01})

    def test_rejects_modified_unlisted_or_missing_outputs(self):
        with TemporaryDirectory() as d:
            dest = Path(d)
            (dest / "cases").mkdir()
            wanted = {"cases/one.json": b"one", "index.json": b"index"}
            (dest / "cases/one.json").write_bytes(b"other")
            (dest / "cases/unlisted.json").write_bytes(b"extra")
            errors = compare_outputs(dest, wanted)
            self.assertEqual(len(errors), 3)

    def test_read_only_reads_and_checks_relative_fixture(self):
        with TemporaryDirectory() as d:
            src = Path(d)
            (src / "catalog.json").write_bytes(b"{}")
            (src / "cases").mkdir()
            (src / "cases/demo.brep").write_bytes(b"fixture")
            cp = {"runner": "draw_case_v1", "case": "cases/example.tcl", "runner_options": {}}
            with Bundle(src) as b:
                args, data = collect_inputs(b, cp, [], "restore [file join $here demo.brep] body")
                self.assertEqual(args, [])
                self.assertEqual([x["path"] for x in data], ["cases/demo.brep"])
                with self.assertRaises(ValueError):
                    b.ref("../elsewhere")
                with self.assertRaises(ValueError):
                    collect_inputs(b, cp, [], "restore [file join $here missing.brep] body")


@unittest.skipUnless(os.environ.get("OCCT_FORMAT_SOURCE"), "source ZIP not supplied")
class OriginalBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Bundle(Path(os.environ["OCCT_FORMAT_SOURCE"])) as b:
            cls.outputs = pack(b, SCOPE)
        cls.cases = {p["issue"]["id"]: p for name, p in cls.outputs.items() if name.startswith("cases/")}

    def test_scope_and_categories_are_exact(self):
        from collections import Counter
        self.assertEqual(set(self.cases), {r["issue"] for r in SCOPE["issues"]})
        self.assertEqual(len(self.cases), 40)
        examples = [x for p in self.cases.values() for x in p["examples"]]
        self.assertEqual(Counter(x["category"] for x in examples),
                         {"original": 40, "neighborhood": 74, "regression": 45})
        for x in examples:
            self.assertEqual(x["run_status"], "not_run")
            self.assertTrue(all(c["actual"] is None for c in x["checks"]))

    def test_support_distance_cites_both_source_guards(self):
        issues = ("occt-25385", "occt-25890-section", "occt-25952-bopcurves", "occt-29028")
        checked = 0
        with Bundle(Path(os.environ["OCCT_FORMAT_SOURCE"])) as b:
            for issue in issues:
                for ex in self.cases[issue]["examples"]:
                    rows = [c for c in ex["checks"] if c["id"] == "max_support_distance"]
                    if ex["category"] == "regression":
                        self.assertEqual(rows, [])
                        continue
                    checked += 1
                    with self.subTest(issue=issue, example=ex["id"]):
                        source = b.read(ex["input"]["program"]["path"]).decode("utf-8-sig").splitlines()
                        lo, = [i for i, s in enumerate(source, 1)
                               if re.match(r"\s*if\s*\{\$\w+\s*<\s*0\}\s*\{error", s)]
                        hi, = [i for i, s in enumerate(source, 1)
                               if re.match(r"\s*if\s*\{\$worst\s*>\s*[0-9.eE+-]+\}\s*\{error", s)]
                        row, = rows
                        self.assertEqual(row["evidence_lines"], [lo, hi])
        self.assertEqual(checked, 13)

    def test_box_areas_preserve_the_reject_if_greater_guard(self):
        ex, = [e for e in self.cases["occt-28366"]["examples"] if e["id"] == "box"]
        rows = {c["id"]: c for c in ex["checks"]}
        for name, target in (("z_15_area", 200), ("z_40_area", 0)):
            self.assertEqual(rows[name]["expected"], target)
            self.assertEqual(rows[name]["tolerance"],
                             {"metric": "absolute_error", "comparison": "reject_if_gt", "value": 1e-8})
        self.assertEqual(self.outputs["样例明细.md"].count("仅在绝对误差 > 1e-08 时拒绝"), 2)

    def test_legacy_marker_is_not_a_geometry_assertion(self):
        x = self.cases["occt-544"]["examples"][0]
        self.assertEqual(x["checks"], [])
        self.assertEqual(x["spec_status"], "no_geometry_oracle")
        self.assertTrue(any(f["path"].endswith("/solid.brep") for f in x["input"]["fixtures"]))

    def test_cpp_arguments_and_order_are_preserved(self):
        x = next(q for q in self.cases["occt-23214"]["examples"] if q["category"] == "original")
        arguments = x["input"]["argument_files"]
        self.assertEqual([a["path"] for a in arguments], x["runner"]["options"]["inputs"])
        self.assertEqual(len(arguments), 2)
        self.assertTrue(all(len(a["sha256"]) == 64 for a in arguments))

    def test_index_links_are_content_hashes_not_run_evidence(self):
        import hashlib
        for i in self.outputs["index.json"]["issues"]:
            self.assertEqual(i["manifest_sha256"], hashlib.sha256(serialized(self.outputs[i["file"]])).hexdigest())


if __name__ == "__main__":
    unittest.main()
