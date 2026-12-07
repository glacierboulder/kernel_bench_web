"""Static checks only; OCCT_FORMAT_SOURCE may point at the read-only source ZIP."""

import importlib.util
import json
import os
import re
import unittest
import zipfile


ROOT = "kernel_bench_web-main/benchmarks/occt/"
ISSUES = (
    "1163", "1177", "1371", "1501", "1550", "1587", "1601", "1610",
    "1634-singularity", "1644-offset-plane", "1644-offset2d", "1644-offset3d",
    "1701", "1702", "1738",
)


class StaticGithubProfiles(unittest.TestCase):
    def test_profile_entry_exists(self):
        self.assertIsNotNone(importlib.util.find_spec("profiles_github"))

    @unittest.skipUnless(os.environ.get("OCCT_FORMAT_SOURCE"), "source ZIP not supplied")
    def test_all_archived_checkpoints(self):
        from profiles_github import describe

        specs = {}
        with zipfile.ZipFile(os.environ["OCCT_FORMAT_SOURCE"]) as archive:
            names = set(archive.namelist())
            for suffix in ISSUES:
                issue = "occt-github-" + suffix
                paths = [ROOT + "evaluation/suites/" + s + "/1.json"
                         for s in ("single/" + issue, issue + "-suite")]
                suite = json.loads(archive.read(next(p for p in paths if p in names)))
                for cp in suite["checkpoints"]:
                    with self.subTest(issue=issue, checkpoint=cp["id"]):
                        source = archive.read(ROOT + cp["case"]).decode("utf-8-sig")
                        profile = describe(issue, cp, source)
                        self.assertEqual(set(profile), {"parameters", "checks", "notes"})
                        self.assertTrue(profile["checks"])
                        self.assertTrue(profile["parameters"])
                        ids = [check["id"] for check in profile["checks"]]
                        self.assertEqual(len(set(ids)), len(ids))
                        active = source
                        fn = profile["parameters"].get("entrypoint")
                        if fn:
                            start = re.search(r"^TEST\([^\n]*?,\s*" + re.escape(fn)
                                              + r"\)", source, re.MULTILINE).end()
                            active = re.split(r"^TEST\(|^int main", source[start:],
                                              maxsplit=1, flags=re.MULTILINE)[0]
                        for item in profile["checks"]:
                            self.assertRegex(item["id"], r"^[a-z][a-z0-9_]*$")
                            self.assertRegex(item["label"], r"[\u3400-\u9fff]")
                            self.assertTrue(any(item["anchor"] in l for l in active.splitlines()),
                                            (cp["id"], item["id"], item["anchor"]))
                        json.dumps(profile, allow_nan=False)
                        params = profile["parameters"]
                        if suffix == "1163":
                            role = cp["id"].removeprefix("1163-")
                            variant = {"original": "原例", "translate": "整体平移", "rotate": "整体旋转",
                                       "copy": "拓扑副本", "box": "普通盒体健康对照"}[role]
                            expected = {"输入": "沿用原封存样例", "变体": variant}
                            if role == "box":
                                expected["实际被测形体"] = "先读入封存源文件，实际被测的是替换后的健康盒体。"
                            self.assertEqual(params, expected)
                        elif suffix in ("1177", "1371", "1701", "1702", "1738"):
                            inputs = cp["runner_options"]["inputs"]
                            spec = next(n for n in inputs if n.endswith(".txt"))
                            fields = archive.read(ROOT + spec).decode("utf-8-sig").split()
                            if suffix == "1177":
                                self.assertEqual(params["顺序对应半径"], list(map(float, fields)))
                            elif suffix == "1371":
                                self.assertEqual(params["圆角半径"], float(fields[0]))
                            else:
                                self.assertEqual(cp["id"], fields[0] + "-" + fields[1])
                                self.assertEqual(params["半径"], float(fields[2]))
                                self.assertEqual(params["索引边"], [int(x) for x in fields[3:] if int(x)])
                        specs[suffix, cp["id"]] = profile
        self.assertEqual(len(specs), 61)

        def predicates(issue, cp):
            return {x["id"]: x for x in specs[issue, cp]["checks"]}

        self.assertEqual(predicates("1610", "separate")["overlap_removed"]["expected"], 0)
        self.assertNotIn("overlap_removed", predicates("1610", "thick_solid"))
        self.assertEqual(predicates("1177", "1177-gap")["remaining_planes"]["expected"], 1)
        self.assertEqual(predicates("1177", "1177-original")["remaining_planes"]["expected"], 0)
        self.assertEqual(predicates("1601", "original-0")["gk_centroid"]["expected"],
                         [1.5, 2, 1.5])
        self.assertEqual(predicates("1587", "neighborhood-1")["mass"]["expected"], 30)
        self.assertEqual(predicates("1587", "original-0")["i_yy"]["expected"], 26)
        self.assertEqual(predicates("1601", "regression-3")["gk_centroid"]["expected"],
                         [1.5, 2, 0.5])
        self.assertEqual(predicates("1644-offset2d", "neighborhood-1")["domain_first"]["expected"], -7.75)
        self.assertEqual(predicates("1644-offset3d", "regression-3")["third_call_d_two_x"]["expected"], -2.25)
        self.assertEqual(predicates("1634-singularity", "regression-3")["uv_hint"]["expected"], [0.375, 0.25])
        self.assertNotIn("interference_empty", predicates("1702", "1702-original"))
        self.assertIn("interference_empty", predicates("1738", "1738-original"))
        self.assertEqual(predicates("1163", "1163-copy")["controlled_refusal"]["expected"], False)
        self.assertEqual(predicates("1163", "1163-original")["controlled_refusal"]["expected"], True)
        for issue in ("1701", "1702", "1738"):
            for (suffix, cp_id), profile in specs.items():
                if suffix == issue:
                    check = predicates(suffix, cp_id)["controlled_refusal"]
                    self.assertEqual(check["expected"], issue != "1738" and cp_id.endswith("-original"))


if __name__ == "__main__":
    unittest.main()
