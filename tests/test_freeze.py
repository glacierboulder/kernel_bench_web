import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from backend.catalog import public_task,validate_bundle
from backend.evaluator import _prepare_control
from backend.freeze import freeze_catalog_task,verify_snapshot
from backend.settings import SETTINGS


class FreezeTests(unittest.TestCase):
    def test_oce_named_checks_keep_locked_builders(self):
        bundle = validate_bundle(SETTINGS.benchmark_root)
        group = bundle["groups"][("occt-single-29028", "1")]
        cached = SETTINGS.cache_dir / "sources" / group["source_id"]
        if not (cached / "source.json").is_file():
            self.skipTest("verified OCE source cache has not been prepared")
        tc = json.loads((bundle["root"] / "toolchains/oce013-gcc13-tcl86-v1.json").read_bytes())
        shell = bundle["root"] / "tools" / tc["tools_directory"] / "build.sh"
        builder = bundle["root"] / tc["evaluator_directory"] / "run_eval.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            freeze_catalog_task(public_task(bundle, group), root)
            snapshot = root / "benchmark-snapshot"
            verify_snapshot(snapshot)
            self.assertEqual((snapshot / "tools/build.sh").read_bytes(), shell.read_bytes())
            self.assertFalse((snapshot / "tools/public_build.py").exists())
            frozen = json.loads((snapshot / "suite.json").read_bytes())
            for version in (snapshot, None):
                location = root / ("frozen" if version else "direct")
                location.mkdir()
                control, _ = _prepare_control(location, None, [frozen], "single", group["source_id"], version)
                self.assertEqual((control / "private/evaluators/run_eval.py").read_bytes(), builder.read_bytes())
                contract = json.loads((control / "private/evaluator_assets/unified_runtime/contract.json").read_bytes())
                route = contract["checkpoints"]["original"]
                self.assertIn("section_length", route["expected_assertion_ids"])
                self.assertEqual(route["engine"]["kind"], "assertions")
                self.assertEqual((control / "scripts/run_draw_case.py").read_bytes(),
                                 (Path(__file__).parents[1] / "backend/runtime/occt_adapter.py").read_bytes())

    def test_catalog_task_freezes_public_and_supervisor_materials(self):
        bundle=validate_bundle(SETTINGS.benchmark_root)
        group=bundle["groups"][("occt_boolean_single_544_v2","1")]
        task=public_task(bundle,group)
        cached=SETTINGS.cache_dir/"sources"/group["source_id"]
        if not (cached/"source.json").is_file():
            self.skipTest("verified local source cache has not been prepared")
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            result=freeze_catalog_task(task,root)
            snapshot=root/"benchmark-snapshot"
            self.assertTrue(result["frozen"])
            self.assertTrue((snapshot/"visible/issue_544/reproduce.tcl").is_file())
            self.assertTrue((snapshot/"supervisor/legacy/run_eval.py").is_file())
            self.assertFalse((snapshot/"visible/hidden_issue_506").exists())
            verify_snapshot(snapshot)

    def test_suite_version_can_advance_without_changing_the_group_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/"bundle"
            shutil.copytree(SETTINGS.benchmark_root,root)
            catalog_path=root/"catalog.json"
            catalog=json.loads(catalog_path.read_text(encoding="utf-8"))
            original=next(item for item in catalog["evaluation_suites"]
                          if item["id"]=="occt-single-544" and item["version"]=="2")
            suite=json.loads((root/original["path"]).read_text(encoding="utf-8"))
            version_three={**suite,"version":"3","checkpoints":[
                *suite["checkpoints"],
                {**suite["checkpoints"][0],"id":"neighborhood-fixture",
                 "category":"neighborhood","required":False},
            ]}
            target=Path("issues/occt-544/1/suite3.json")
            (root/target).parent.mkdir(parents=True,exist_ok=True)
            (root/target).write_text(json.dumps(version_three,indent=2)+"\n",encoding="utf-8")
            catalog["evaluation_suites"].append({"id":"occt-single-544","version":"3","path":target.as_posix()})
            catalog_path.write_text(json.dumps(catalog,indent=2)+"\n",encoding="utf-8")

            # Suite selection is independent of any installed OCCT cache.
            from backend.source_cache import tree_sha256
            source_id = "occt-3e80fad1779e"
            cache = Path(directory) / "cache"
            entry = cache / "sources" / source_id
            (entry / "source").mkdir(parents=True)
            (entry / "source/fixture").write_text("fixture")
            lock = json.loads((root / "sources.lock.json").read_text())
            source = next(s for s in lock["sources"] if s["source_id"] == source_id)
            source["materialized_tree_sha256"] = tree_sha256(entry / "source")
            (root / "sources.lock.json").write_text(json.dumps(lock))
            (entry / "source.json").write_text(json.dumps({
                "commit": source["commit"], "tree_sha256": source["materialized_tree_sha256"],
                "verification_status": "verified_git"}))
            bundle=validate_bundle(root)
            group=bundle["groups"][("occt_boolean_single_544_v2","1")]
            task=public_task(bundle,group)
            with patch("backend.freeze.SETTINGS",replace(SETTINGS,benchmark_root=root,cache_dir=cache)):
                result=freeze_catalog_task(task,Path(directory)/"run",
                    suite_override={"id":"occt-single-544","version":"3"})
            snapshot=Path(directory)/"run/benchmark-snapshot"
            frozen=json.loads((snapshot/"suite.json").read_text(encoding="utf-8"))
            self.assertEqual(result["suite_version"],"3")
            self.assertEqual(frozen["version"],"3")
            self.assertEqual(frozen["checkpoints"][-1]["category"],"neighborhood")
            self.assertEqual(bundle["groups"][(group["id"],group["version"])]["evaluation_suite"]["version"],"2")
            self.assertEqual(json.loads((root/original["path"]).read_text())["version"],"2")

    def test_mantis_catalog_paths_alias_to_locked_dispatch_routes(self):
        bundle=validate_bundle(SETTINGS.benchmark_root)
        group=bundle["groups"].get(("NG-04R-v2","1"))
        if group is None:
            self.skipTest("five-group OCCT bundle has not been merged")
        cached=SETTINGS.cache_dir/"sources"/group["source_id"]
        if not (cached/"source.json").is_file():
            self.skipTest("verified NG-04R source cache has not been prepared")
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            result=freeze_catalog_task(public_task(bundle,group),root)
            snapshot=root/"benchmark-snapshot"
            frozen=json.loads((snapshot/"suite.json").read_text(encoding="utf-8"))
            manifest=json.loads((snapshot/"snapshot.json").read_text(encoding="utf-8"))
            aliases=manifest["case_path_aliases"]
            self.assertEqual(len(aliases),3)
            self.assertTrue(all(item["catalog_case"].startswith("issues/occt-") and
                                item["evaluator_case"].startswith("issues/mantis-")
                                for item in aliases))

            case_root=snapshot/"supervisor"/"cases"/"bundle"
            lock=json.loads((snapshot/"supervisor"/"evaluator_assets"/
                             "five_group_execution"/"dispatch_lock.json").read_text(encoding="utf-8"))
            adapter_path=snapshot/"supervisor"/"legacy"/"scripts"/"run_draw_case.py"
            with patch("sys.dont_write_bytecode",True):
                spec=importlib.util.spec_from_file_location("frozen_five_group_draw_adapter",adapter_path)
                adapter=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(adapter)
            for checkpoint in frozen["checkpoints"]:
                case=checkpoint["case"]
                route=lock["checkpoint_routes"][case]
                self.assertEqual(route["checkpoint_id"],checkpoint["id"])
                self.assertEqual(route["group_id"],group["id"])
                self.assertEqual(route["suite"],f'{frozen["id"]}@{frozen["version"]}')
                target=case_root/case
                self.assertTrue(target.is_file(),case)
                with patch.dict("os.environ", {"BENCH_FROZEN_CASE_ROOT":str(case_root)}):
                    selected=adapter._route(target,adapter._contract())
                self.assertEqual(selected["checkpoint_id"],checkpoint["id"])
                self.assertEqual(selected["engine"]["path"],lock["runner_routes"][route["origin"]]["path"])
                self.assertTrue(adapter._asset(selected["engine"]).is_file())
            self.assertEqual(result["case_path_aliases"],aliases)
            verify_snapshot(snapshot)

    def test_non_snapshot_manifest_runtime_keeps_dispatch_assets_available(self):
        bundle=validate_bundle(SETTINGS.benchmark_root)
        group=bundle["groups"].get(("NG-04R-v2","1"))
        if group is None:
            self.skipTest("five-group OCCT bundle has not been merged")
        cached=SETTINGS.cache_dir/"sources"/group["source_id"]
        if not (cached/"source.json").is_file():
            self.skipTest("verified NG-04R source cache has not been prepared")
        suite_ref=group["evaluation_suite"]
        suite=bundle["suites"][(suite_ref["id"],suite_ref["version"])]
        with tempfile.TemporaryDirectory() as directory:
            control,source_dir=_prepare_control(Path(directory),None,[suite],"group",
                                                group["source_id"])
            self.assertEqual(source_dir,cached/"source")
            self.assertTrue((control/"private"/"evaluator_assets"/
                             "five_group_execution"/"dispatch_lock.json").is_file())
            frozen=json.loads((control/"suite.json").read_text(encoding="utf-8"))
            case_root=control/"cases"/"bundle"
            lock=json.loads((control/"private"/"evaluator_assets"/
                             "five_group_execution"/"dispatch_lock.json").read_text(encoding="utf-8"))
            adapter_path=control/"scripts"/"run_draw_case.py"
            with patch("sys.dont_write_bytecode",True):
                spec=importlib.util.spec_from_file_location("live_five_group_draw_adapter",adapter_path)
                adapter=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(adapter)
            for checkpoint in frozen["checkpoints"]:
                case=checkpoint["case"]
                route=lock["checkpoint_routes"][case]
                self.assertEqual(route["checkpoint_id"],checkpoint["id"])
                self.assertEqual(route["group_id"],group["id"])
                target=case_root/case
                self.assertTrue(target.is_file(),case)
                with patch.dict("os.environ", {"BENCH_FROZEN_CASE_ROOT":str(case_root)}):
                    selected=adapter._route(target,adapter._contract())
                self.assertEqual(selected["checkpoint_id"],checkpoint["id"])
                self.assertEqual(selected["engine"]["path"],lock["runner_routes"][route["origin"]]["path"])
                self.assertTrue(adapter._asset(selected["engine"]).is_file())

    def test_snapshot_hash_detects_changes_after_enqueue(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);payload=root/"issue/statement.md"
            payload.parent.mkdir();payload.write_text("frozen public statement")
            digest=hashlib.sha256()
            digest.update(b"issue/statement.md\0"+hashlib.sha256(payload.read_bytes()).digest())
            (root/"snapshot.json").write_text(json.dumps({"snapshot_sha256":digest.hexdigest()}))
            self.assertEqual(verify_snapshot(root)["snapshot_sha256"],digest.hexdigest())
            payload.write_text("changed after queue")
            with self.assertRaisesRegex(ValueError,"changed after queueing"):
                verify_snapshot(root)


if __name__=="__main__":
    unittest.main()
