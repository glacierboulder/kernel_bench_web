"""Independent read-only audit of the files delivered on disk, not of a rebuild."""
import hashlib
import json
import os
from pathlib import Path
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("OCCT_FORMAT_SOURCE"), "source ZIP not supplied")
class DeliveryAudit(unittest.TestCase):
    def test_all_original_checkpoints_and_files_against_the_zip(self):
        index = json.loads((ROOT / "index.json").read_bytes())
        scope = json.loads((ROOT / "scope.json").read_bytes())
        handoff = {x["issue"]: x for x in scope["issues"]}
        self.assertEqual(len(index["issues"]), len(handoff))
        self.assertEqual(set(handoff), {x["id"] for x in index["issues"]})
        totals = {"original": 0, "neighborhood": 0, "regression": 0}
        manifests = set()
        geometries = 0
        assets = {}
        with zipfile.ZipFile(os.environ["OCCT_FORMAT_SOURCE"]) as z:
            root = "kernel_bench_web-main/benchmarks/occt/"

            def asset(entry):
                name = entry["path"]
                if name not in assets:
                    contents = z.read(root + name)
                    assets[name] = (len(contents), hashlib.sha256(contents).hexdigest())
                self.assertEqual(assets[name], (entry["bytes"], entry["sha256"]), name)

            for entry in index["issues"]:
                issue = entry["id"]
                f = ROOT / entry["file"]
                manifests.add(f.resolve())
                self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), entry["manifest_sha256"])
                spec = json.loads(f.read_bytes())
                self.assertEqual(spec["issue"]["id"], issue)
                self.assertEqual(spec["suite"]["manifest"]["path"], handoff[issue]["suite"])
                for ref in (spec["issue"]["manifest"], spec["suite"]["manifest"],
                            spec["task"]["manifest"], spec["source"]["toolchain_manifest"]):
                    asset(ref)
                suite = json.loads(z.read(root + handoff[issue]["suite"]))
                self.assertEqual([x["path"] for x in spec["suite"]["support_files"]], suite.get("support_files", []))
                for ref in spec["suite"]["support_files"]:
                    asset(ref)
                old = suite["checkpoints"]
                new = spec["examples"]
                self.assertEqual([o["id"] for o in old], [e["id"] for e in new], issue)
                for o, e in zip(old, new):
                    with self.subTest(issue=issue, checkpoint=o["id"]):
                        for k in ("category", "visibility", "required"):
                            self.assertEqual(o[k], e[k])
                        totals[e["category"]] += 1
                        self.assertEqual((o["runner"], o["oracle"], o["timeout_seconds"], o["runner_options"]),
                                         tuple(e["runner"][k] for k in ("id", "oracle", "timeout_seconds", "options")))
                        inp = e["input"]
                        self.assertEqual(inp["program"]["path"], o["case"])
                        self.assertEqual([a["path"] for a in inp["argument_files"]], o["runner_options"].get("inputs", []))
                        for ref in [inp["program"]] + inp["argument_files"] + inp["fixtures"]:
                            asset(ref)
                        source = z.read(root + o["case"]).decode("utf-8-sig").splitlines()
                        self.assertEqual("not_run", e["run_status"])
                        self.assertEqual(len(e["checks"]), len({c["id"] for c in e["checks"]}))
                        if e["checks"]:
                            geometries += 1
                        else:
                            self.assertEqual((issue, e["spec_status"]), ("occt-544", "no_geometry_oracle"))
                        for c in e["checks"]:
                            self.assertIsNone(c["actual"])
                            self.assertIsNotNone(c["expected"])
                            self.assertTrue(c["evidence_lines"] and all(1 <= i <= len(source) for i in c["evidence_lines"]))
                            if c["tolerance"] is not None:
                                self.assertEqual(set(c["tolerance"]), {"metric", "comparison", "value"})
        self.assertEqual(manifests, {f.resolve() for f in (ROOT / "cases").glob("*.json")})
        self.assertEqual(totals, {"original": 40, "neighborhood": 74, "regression": 45})
        self.assertEqual(geometries, 158)  # includes the original cases that allow a controlled refusal


if __name__ == "__main__":
    unittest.main()
