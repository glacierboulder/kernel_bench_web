"""Promote audited direct-script replays into hidden, required single-issue cases."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import tarfile

from experiments.benchmark_augmenter.integrate_draw import BENCH, RUNNER
from backend.catalog import resolve_relative
from backend.dataset import read, unique


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, key):
    if not condition:
        raise ValueError(f"archive contract mismatch: {key}")


def evidence(item, candidate, files, cp):
    key = candidate["id"]
    base = f"cases/{key}/"
    if candidate["duplicate_review"] != "candidate_retained":
        return "similar_candidate"
    if candidate["baseline"] != "geometry_fail":
        return "baseline_" + candidate["baseline"]
    if base + "paired-replay.json" not in files:
        return "missing_paired_replay"
    raw = files[base + "test-bundle.json"]
    test = json.loads(raw)["test"]
    if "plan" in test:
        return "requires_plan_interpreter"
    before = json.loads(files[base + "paired-replay.json"])
    after = before["patched"]
    require(before["test_id"] == test["id"] == key and
            before["test_bundle_asset"] == "sha256:" + sha(raw) and
            cp["runner"] == candidate["runner"] and cp["issue_id"] == item["issue_id"] and
            cp["visibility"] == "hidden" and cp["required"] and cp["category"] == "neighborhood", key)
    script = files[cp["case"]]
    require(sha(script) == before["script_sha256"] and
            all(before[k] and before[k] == after[k] for k in ("script_sha256", "input_sha256", "oracle_sha256")), key)
    require(before["geometry_status"] == "geometry_fail" and
            after["geometry_status"] == candidate["fixed"] == "geometry_pass", key)
    for result, role in ((before, "baseline"), (after, "patched")):
        require(result["build_identity"] == item["builds"][role]["identity"] and
                result["source_commit"] == item["baseline_commit"] and
                result["input_status"] == "pass" and result["execution_status"] == "exited", key)
    expected = unique(test["observations"], "name")
    require(expected and any(a["status"] == "fail" for a in before["assertions"]), key)
    actual = unique(after["assertions"], "name")
    require(expected.keys() == actual.keys(), key)
    for name, check in expected.items():
        value, tol = check["expected"], check.get("tolerance", 0)
        a = actual[name]
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", name) and
                type(value) in (bool, int, float) and math.isfinite(value) and
                type(tol) in (int, float) and math.isfinite(tol) and tol >= 0 and
                a["status"] == "pass" and a["expected"] == value and a.get("tolerance", 0) == tol, key)
    return test


def promote(item, row, outputs):
    issue = item["issue_id"]
    suite_path = BENCH / row["suite"]
    suite = read(suite_path)
    group = read(BENCH / row["group"])
    require(group["source_id"] == item["source_id"] and row["commit"] == item["baseline_commit"], issue)
    prefix = f"cases/{issue}/standard-suite/"
    archive = (BENCH / "evaluation" / item["archive"]).resolve()
    require(archive.is_relative_to(BENCH) and sha(archive.read_bytes()) == item["archive_sha256"], issue)
    with tarfile.open(archive) as tar:
        files = {m.name[len(prefix):]: tar.extractfile(m).read() for m in tar
                 if m.isfile() and m.name.startswith(prefix)}
    standard = unique(json.loads(files["suite.json"])["checkpoints"], "id")
    support = suite.setdefault("support_files", [])
    existing = unique(suite["checkpoints"], "id")
    directory = f"evaluation/cases/augmented/{issue}"
    def add(path, data):
        if outputs.setdefault(path, data) != data:
            raise ValueError(f"conflicting generated asset {path}")
        if path not in support:
            support.append(path)
    for candidate in item["candidates"]:
        key = candidate["id"]
        cp = standard["augment-" + key]
        test = evidence(item, candidate, files, cp)
        if isinstance(test, str):
            require(cp["id"] not in existing, key)
            candidate["admission"] = test
            continue
        filename = sha(key.encode())[:24]
        source = files[cp["case"]]
        if "cpp" in test:
            options = cp["runner_options"]
            require(test["observations"] == options["observations"], key)
            inputs = []
            for path in options["inputs"]:
                name = path.removeprefix("shared/public/assets/public-original/cases/")
                require(resolve_relative(BENCH, name).read_bytes() == files[path], key)
                inputs.append(name)
            options["inputs"] = inputs
            cp["case"] = f"{directory}/{filename}.cpp"
        else:
            assertions = "evaluation/cases/single20/assertions.tcl"
            if assertions not in support:
                support.append(assertions)
            add(directory + "/runner.tcl", RUNNER.encode())
            add(directory + "/draw-checks.tcl", files["shared/tools/draw-checks.tcl"])
            body = source.decode()
            public = f"/workspace/input/assets/members/{issue}/"
            if public in body:
                issue_root = Path(row["issue"]).parent
                for asset in read(BENCH / row["issue"])["public_materials"]:
                    path = f"shared/public/assets/members/{issue}/{asset}"
                    if path not in files or not asset.lower().endswith(".brep"):
                        continue
                    material = (issue_root / asset).as_posix()
                    require(resolve_relative(BENCH, material).read_bytes() == files[path], key)
                    if material not in support:
                        support.append(material)
                body = body.replace(public, "$::aug_inputs/")
            require("/workspace/" not in body, key)
            member = group["members"][0]
            lines = [f'set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues {issue} {member["issue_version"]}]',
                     'source [file join [file dirname [info script]] runner.tcl]']
            for check in test["observations"]:
                value = check["expected"]
                kind = "bool" if type(value) is bool else "number"
                lines.append(f'set ::expected({check["name"]}) {{{str(value).lower()} {check.get("tolerance", 0)} {kind}}}')
            source = ("\n".join(lines + [body, "::single20::finish", ""])).encode()
            cp["case"] = f"{directory}/{filename}.tcl"
            cp["runner_options"] = {"case_timeout_seconds": 150,
                                    "expected_assertion_ids": [i["name"] for i in test["observations"]]}
        outputs[cp["case"]] = source
        if cp["id"] in existing:
            require(existing[cp["id"]] == cp, key)
        else:
            suite["checkpoints"].append(cp)
        candidate["admission"] = "registered"
        candidate["checkpoint_id"] = cp["id"]
    if len(suite["checkpoints"]) > len(existing):
        group["has_hidden_checks"] = True
        outputs[row["suite"]] = encode(suite)
        outputs[row["group"]] = encode(group)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="publish new verified cases")
    args = parser.parse_args()
    rows = read(BENCH / "singles.lock.json")["singles"]
    index = read(BENCH / "evaluation/augmentations.json")
    outputs = {}
    for item in index["issues"]:
        if "archive" in item:
            promote(item, rows[item["issue_id"]], outputs)
    outputs["evaluation/augmentations.json"] = encode(index)
    for name, contents in outputs.items():
        path = BENCH / name
        if path.is_file() and path.read_bytes() == contents:
            continue
        if not args.write:
            raise SystemExit(f"archive-derived material differs: {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
