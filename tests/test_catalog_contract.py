import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from backend.catalog import CatalogError,public_task,validate_bundle


ROOT=Path(__file__).resolve().parents[1]
BUNDLE=ROOT/"benchmarks"/"occt"


class CatalogContractTests(unittest.TestCase):
    def test_archive_is_separate_and_only_public_issue_material_is_exposed(self):
        bundle=validate_bundle(BUNDLE)
        self.assertEqual(bundle["counts"],{"issues":110,"groups":110,"evaluation_suites":170})
        self.assertTrue(all(g["kind"] == "single" for g in bundle["groups"].values()))
        archive = validate_bundle(BUNDLE, archive=True)
        self.assertEqual(len(archive["groups"]), 11)
        self.assertIn(("NG-04R-v2","1"),archive["groups"])
        task=public_task(bundle,bundle["groups"][("occt_boolean_single_544_v2","1")])
        self.assertEqual(task["evaluation_suite"],{"id":"occt-single-544","version":"2"})
        serialized=json.dumps(task,ensure_ascii=False).lower()
        self.assertNotIn("hidden_issue_506",serialized)
        self.assertNotIn("evaluator_path",serialized)
        self.assertEqual(len(task["issues"]),1)

    def test_current_suite_checkpoint_inventory(self):
        bundle=validate_bundle(BUNDLE)
        suites=bundle["suites"]
        referenced={(group["evaluation_suite"]["id"],group["evaluation_suite"]["version"])
                    for group in bundle["groups"].values()}
        self.assertEqual(set(suites)-referenced,{
            ("occt-boolean-regression-1511c7e9","1"),
            ("occt-544-samedomain-regression","1"),
            ("occt-26243-version-regression","1"),
            ("mantis-32942-version-regression","1"),
            ("mantis-31470-version-regression","1"),
            ("occt-33570-version-regression","1"),
            ("occt-github-1371-version-regression","1"),
            ("mantis-29972-version-regression","1"),
            ("mantis-30703-version-regression","1"),
            ("occt-27227-version-regression","1"),
            ("occt-31835-version-regression","1"),
            ("occt-23612-version-regression","1"),
            ("occt-24313-version-regression","1"),
            ("occt-25818-version-regression","1"),
            ("occt-25818-support-coverage-version-regression","1"),
            ("occt-33615-box-location-version-regression","1"),
            ("occt-31404-contained-sphere-location-version-regression","1"),
            ("occt-32470-cap-location-version-regression","1"),
            ("occt-32502-disjoint-fuse-location-version-regression","1"),
            ("occt-32721-cone-clip-location-version-regression","1"),
            ("occt-33244-plane-line-support-version-regression","1"),
            ("occt-26796-version-regression","1"),
            ("occt-27780-version-regression","1"),
            ("occt-github-1163-version-regression","1"),
            ("occt-25237-valid-disjoint-arcs-version-regression","1"),
            ("occt-github-1163-copy-box-version-regression","1"),
            ("occt-30082-version-regression","1"),
            ("occt-github-1702-version-regression","1"),
            ("occt-github-1701-version-regression","1"),
            ("occt-32929-version-regression","1"),
            ("occt-github-1177-version-regression","1"),
            ("occt-github-1501-version-regression","1"),
            ("occt-github-1550-tangents-version-regression","1"),
            ("occt-github-1738-edge8-version-regression","1"),
            ("occt-27469-bounded-edges-version-regression","1"),
            ("occt-29322-bounded-edges-version-regression","1"),
            ("occt-32578-partition-location-version-regression","1"),
            ("occt-29400-edge-graph-version-regression","1"),
            ("occt-24905-annular-material-version-regression","1"),
            ("occt-32701-section-loop-version-regression","1"),
            ("occt-27274-cylinder-pieces-version-regression","1"),
            ("occt-30760-disjoint-pieces-version-regression","1"),
            ("occt-29843-box-overlap-version-regression","1"),
            ("occt-31655-edge-face-roots-version-regression","1"),
            ("occt-28486-face-partitions-version-regression","1"),
            ("occt-30354-finite-section-version-regression","1"),
            ("occt-23178-finite-cylinder-section-version-regression","1"),
            ("occt-27032-box-section-version-regression","1"),
            ("occt-27431-circle-uv-version-regression","1"),
            ("occt-28492-bounded-section-version-regression","1"),
            ("occt-28690-section-extra-edge-version-regression","1"),
            ("occt-30092-shared-vertex-section-version-regression","1"),
            ("occt-single20-28195-checks","2"),
            ("occt-single20-25542-checks","2"),
            ("occt-25237-suite","2"), ("occt-28366-suite","2"),
            ("occt-25237-suite","3"), ("occt-28366-suite","3"),
            ("occt-25237-suite","4"), ("occt-28366-suite","4")})
        checkpoints=[checkpoint for suite in suites.values() for checkpoint in suite["checkpoints"]]
        self.assertEqual(len(checkpoints),1321)
        self.assertTrue(all(checkpoint["required"] for checkpoint in checkpoints))
        self.assertEqual({category:sum(cp["category"]==category for cp in checkpoints)
                          for category in ("original","neighborhood","regression")},
                         {"original":122,"neighborhood":1017,"regression":182})
        self.assertEqual(sum(len(suites[key]["checkpoints"]) for key in referenced),1224)

    def test_extended_common_suites_are_opt_in_and_preserve_v1(self):
        bundle = validate_bundle(BUNDLE)
        for issue, neighborhood, regression in (
            ("28195", "28195-neighborhood_axis31", "28195-regression_z90"),
            ("25542", "25542-neighborhood_down", "25542-regression_up"),
            ("25237", "tilted_edges", "overlapping_subarcs"),
            ("28366", "placed_section", "offset_section"),
        ):
            with self.subTest(issue=issue):
                suite_id = (f"occt-single20-{issue}-checks" if issue in ("25542","28195")
                            else f"occt-{issue}-suite")
                group_id, = bundle["suites"][(suite_id, "1")]["group_ids"]
                group = bundle["groups"][(group_id, "1")]
                self.assertEqual(group["evaluation_suite"], {"id": suite_id, "version": "1"})
                old = bundle["suites"][(suite_id, "1")]
                new = bundle["suites"][(suite_id, "2")]
                # 25237 v1 later gained explicit BREP inputs and a registered
                # augmentation. The opt-in v2 retains the original four routes.
                base = [json.loads(json.dumps(c)) for c in old["checkpoints"] if not c["id"].startswith("augment-")]
                if issue == "25237":
                    self.assertEqual(base.pop()["id"], "scaled-arcs")
                    self.assertEqual(base[0]["runner_options"].pop("inputs"),
                                     [p for p in old["support_files"] if p.endswith(".brep")])
                self.assertEqual(new["checkpoints"][:4], base)
                self.assertTrue({x for x in old["support_files"] if "/augmented/" not in x}.issubset(new["support_files"]))
                self.assertEqual([(c["id"], c["category"], c["visibility"], c["required"])
                                  for c in new["checkpoints"][4:]], [
                    (neighborhood, "neighborhood", "public", True),
                    (regression, "regression", "public", True),
                ])

    def test_boolean_regression_reuses_the_single_qualified_z90_checkpoint(self):
        bundle = validate_bundle(BUNDLE)
        suite = bundle["suites"][("occt-boolean-regression-1511c7e9", "1")]
        original = bundle["suites"][("occt-single20-28195-checks", "2")]
        checkpoint, = suite["checkpoints"]
        self.assertEqual(checkpoint, next(c for c in original["checkpoints"] if c["id"] == "28195-regression_z90"))
        self.assertEqual(suite["source_ids"], ["occt-single20-1511c7e90f1a"])
        self.assertEqual(suite["group_ids"], ["occt-single20-28195"])
        self.assertEqual({Path(p).name for p in suite["support_files"]},
                         {"bug28195_solidsKO.brep", "rotated_common.tcl", "z90.points", "assertions.tcl", "solid_checks.tcl"})

    def _copy_bundle(self):
        temporary=tempfile.TemporaryDirectory()
        target=Path(temporary.name)/"bundle"
        shutil.copytree(BUNDLE,target)
        self.addCleanup(temporary.cleanup)
        return target

    def test_duplicate_group_member_is_rejected(self):
        root=self._copy_bundle();path=root/"issues/occt-544/1/group.json"
        value=json.loads(path.read_text());value["kind"]="group";value["members"].append(dict(value["members"][0]))
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(CatalogError,"duplicate"):
            validate_bundle(root)

    def test_group_update_requires_a_new_id(self):
        root=self._copy_bundle()
        catalog_path=root/"catalog.json"
        catalog=json.loads(catalog_path.read_text())
        catalog["groups"].append({
            "id":"occt_boolean_single_544_v2","version":"2",
            "path":"issues/occt-544/1/group2.json"
        })
        second=root/"issues/occt-544/1/group2.json"
        value=json.loads((root/"issues/occt-544/1/group.json").read_text())
        value["version"]="2"
        second.write_text(json.dumps(value))
        catalog_path.write_text(json.dumps(catalog))
        with self.assertRaisesRegex(CatalogError,"group updates require a new group id"):
            validate_bundle(root)

    def test_draw_case_is_the_only_script_setting(self):
        root=self._copy_bundle()
        suite_path=root/"issues/occt-544/1/suite.json"
        suite=json.loads(suite_path.read_text())
        suite["checkpoints"][0].setdefault("runner_options",{})["script"]="other.tcl"
        suite_path.write_text(json.dumps(suite))
        with self.assertRaisesRegex(CatalogError,"case is the only DRAW script path"):
            validate_bundle(root)

    def test_expected_baseline_signal_is_limited_to_draw_completion_oracles(self):
        root=self._copy_bundle()
        suite_path=root/"issues/occt-544/1/suite.json"
        suite=json.loads(suite_path.read_text())
        suite["checkpoints"][0].setdefault("runner_options",{})["expected_baseline_signals"]=[24]
        suite_path.write_text(json.dumps(suite))
        self.assertIn(("occt-single-544","2"),validate_bundle(root)["suites"])
        suite["checkpoints"][0]["runner_options"]["expected_baseline_signals"]=[0]
        suite_path.write_text(json.dumps(suite))
        with self.assertRaisesRegex(CatalogError,"expected_baseline_signals"):
            validate_bundle(root)

    def test_escaping_public_material_is_rejected(self):
        root=self._copy_bundle();path=root/"issues/occt-544/1/issue.json"
        value=json.loads(path.read_text());value["public_materials"][0]="../../../../etc/passwd"
        path.write_text(json.dumps(value))
        with self.assertRaises(CatalogError):
            validate_bundle(root)

    def test_bad_budget_and_untrusted_runner_are_rejected(self):
        root=self._copy_bundle();path=root/"issues/occt-544/1/group.json"
        value=json.loads(path.read_text());value["budget"]["wall_seconds"]=0
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(CatalogError,"budget"):
            validate_bundle(root)
        root=self._copy_bundle();path=root/"issues/occt-544/1/suite.json"
        value=json.loads(path.read_text());value["checkpoints"][0]["runner"]="arbitrary-shell"
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(CatalogError,"runner/oracle"):
            validate_bundle(root)

    def test_conflicting_catalog_content_cannot_reuse_an_existing_version(self):
        root=self._copy_bundle()
        with tempfile.TemporaryDirectory() as data_dir:
            env=dict(os.environ,BENCH_DATA_DIR=data_dir,BENCHMARK_ROOT=str(root))
            env.pop("BENCH_CONFIG",None)
            env.pop("BENCH_PROTO_ROOT",None)
            imported=subprocess.run([sys.executable,"-m","backend.import_proto"],cwd=ROOT,
                                    env=env,capture_output=True,text=True)
            self.assertEqual(imported.returncode,0,imported.stderr)
            connection=sqlite3.connect(Path(data_dir)/"bench.sqlite3")
            try:
                original_payload=connection.execute("select payload from tasks where id=? and version=?",
                    ("occt_boolean_single_544_v2","1")).fetchone()[0]
            finally:
                connection.close()

            group_path=root/"issues/occt-544/1/group.json"
            value=json.loads(group_path.read_text(encoding="utf-8"))
            value["title"] += " changed"
            group_path.write_text(json.dumps(value),encoding="utf-8")
            conflict=subprocess.run([sys.executable,"-m","backend.import_proto"],cwd=ROOT,
                                    env=env,capture_output=True,text=True)
            self.assertNotEqual(conflict.returncode,0)
            self.assertIn("题目版本已存在且内容不同",conflict.stderr)
            connection=sqlite3.connect(Path(data_dir)/"bench.sqlite3")
            try:
                row=connection.execute("select payload from tasks where id=? and version=?",
                                       ("occt_boolean_single_544_v2","1")).fetchone()
            finally:
                connection.close()
            self.assertIsNotNone(row)
            self.assertEqual(row[0],original_payload)


if __name__=="__main__":
    unittest.main()
