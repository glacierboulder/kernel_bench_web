"""Promote audited direct-script replays into hidden, required single-issue cases."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.catalog import resolve_relative
from backend.dataset import build, read, unique
from scripts.recover_draw import reviewed_case

PROJECT = Path(__file__).resolve().parents[1]
BENCH = PROJECT / "benchmarks/occt"
RUNNER = (PROJECT / "augmenter/runner.tcl").read_text()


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


def bind_draw_files(body, files, sample, directory, filename, add):
    """Carry frozen generator inputs into the native suite under this sample's directory."""
    if "/workspace/" not in body:
        return body, []
    base = f"cases/{sample}/"
    bundle = json.loads(files[base + "test-bundle.json"])
    declared = unique(bundle["files"], "path")
    settings = []
    for mount, source, variable, folder in (
            ("/workspace/tests/", base + "tests/", "aug_tests", "tests"),
            ("/workspace/input/assets/", "shared/public/assets/", "aug_public", "public")):
        names = set(re.findall(re.escape(mount) + r"([A-Za-z0-9_./-]+)", body))
        if not names:
            continue
        settings.append(f"set ::{variable} [file join [file dirname [info script]] {filename} {folder}]")
        for name in sorted(names, key=lambda text: (-len(text), text)):
            require(all(part not in ("", ".", "..") for part in name.split("/")), sample)
            data = files[source + name]
            if folder == "tests":
                require(sha(data) == declared[name]["asset"]["sha256"], sample)
            add(f"{directory}/{filename}/{folder}/{name}", data)
            # A braced filename suppresses Tcl variable substitution.
            body = body.replace("{" + mount + name + "}", f"[file join $::{variable} {name}]")
            body = body.replace(mount + name, f"$::{variable}/{name}")
    require("/workspace/" not in body, "unsupported dynamic workspace path: " + sample)
    return body, settings


def bind_544_child(body, key):
    """Adapt the archived child script while keeping its geometry commands intact."""
    result = "u" if "puts $fh {bsave u $out}" in body else "res"
    solver = "bfuse r p body" if result == "u" else "bclearobjects"
    start = "puts $fh {pload TOPTEST}"
    ready = "puts $fh {" + solver + "}"
    save = "puts $fh {bsave " + result + " $out}"
    done = "puts $fh {puts CHILD_DONE}"
    run = "  set rc [catch {exec timeout 4 [info nameofexecutable] -b -f $child > $log 2> $err} msg]"
    require(all(body.count(line) == 1 for line in (start, ready, save, done, run)), key)
    body = body.replace(start, start + "\naug_child_start $fh")
    body = body.replace(ready, """puts $fh {if {![isdraw body] || ![isdraw p]} {error CHILD_INPUT_MISSING}}
puts $fh {puts CHILD_INPUT_READY}
""" + ready)
    body = body[:body.index(save)] + "aug_child_finish $fh " + result + body[body.index(done) + len(done):]
    return body.replace(run, "  aug_run_child $child $log $err")


def promote(item, row, outputs, bench=BENCH):
    issue = item["issue_id"]
    suite_path = bench / row["suite"]
    suite = read(suite_path)
    group = read(bench / row["group"])
    require(group["source_id"] == item["source_id"] and row["commit"] == item["baseline_commit"], issue)
    prefix = f"cases/{issue}/standard-suite/"
    archive = (bench / "evaluation" / item["archive"]).resolve()
    require(archive.is_relative_to(bench) and sha(archive.read_bytes()) == item["archive_sha256"], issue)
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
    review = None
    if "revalidation" in item:
        receipt = resolve_relative(bench, item["revalidation"]["file"])
        require(sha(receipt.read_bytes()) == item["revalidation"]["sha256"], issue)
        review = read(receipt)
        require(review["samples"].keys() == standard.keys(), issue)
    for candidate in item["candidates"]:
        key = candidate["id"]
        cp = standard["augment-" + key]
        if review:
            test, source = reviewed_case(item, candidate, files, cp, review)
        else:
            test = evidence(item, candidate, files, cp)
            source = files[cp["case"]]
        if isinstance(test, str):
            require(cp["id"] not in existing, key)
            candidate["admission"] = test
            continue
        filename = sha(key.encode())[:24]
        if "cpp" in test:
            options = cp["runner_options"]
            require(test["observations"] == options["observations"], key)
            inputs = []
            for path in options["inputs"]:
                name = path.removeprefix("shared/public/assets/public-original/cases/")
                require(resolve_relative(bench, name).read_bytes() == files[path], key)
                inputs.append(name)
            # These archived programs also searched the generator workspace.
            # The native evaluator supplies the same solid explicitly via argv.
            if issue == "occt-28366" and not inputs:
                material = "evaluation/cases/occt-28366/fuselage-derived.brep"
                require(resolve_relative(bench, material).read_bytes() ==
                        files["shared/public/assets/public-original/cases/" + material], key)
                inputs.append(material)
            options["inputs"] = inputs
            cp["case"] = f"{directory}/{filename}.cpp"
        else:
            assertions = "evaluation/cases/single20/assertions.tcl"
            if assertions not in support:
                support.append(assertions)
            runner = RUNNER
            if 'plan' in test:
                runner = runner.replace('    kf_record_original $event $value',
                    '    if {$event eq "boolean_arguments" && ![string match {*seem(s) to be valid for BOP*} $value]} {error "invalid BOP arguments"}\n    kf_record_original $event $value')
            if issue == "occt-544":
                runner += (PROJECT / "augmenter/occt-544-child.tcl").read_text()
            add(directory + "/runner.tcl", runner.encode())
            add(directory + "/draw-checks.tcl", files["shared/tools/draw-checks.tcl"])
            body = source.decode()
            public = f"/workspace/input/assets/members/{issue}/"
            if public in body:
                issue_root = Path(row["issue"]).parent
                for asset in read(bench / row["issue"])["public_materials"]:
                    path = f"shared/public/assets/members/{issue}/{asset}"
                    if path not in files or (not asset.lower().endswith(".brep") and
                                             (item["phase"] != "standalone" or public + asset not in body)):
                        continue
                    material = (issue_root / asset).as_posix()
                    require(resolve_relative(bench, material).read_bytes() == files[path], key)
                    if material not in support:
                        support.append(material)
                body = re.sub(r"\{" + re.escape(public) + r"([A-Za-z0-9_.\-/]+)\}", r"[file join $::aug_inputs \1]", body)
                body = body.replace(public, "$::aug_inputs/")
            if issue == "occt-544":
                body = bind_544_child(body, key)
            body, bindings = bind_draw_files(body, files, key, directory, filename, add)
            # Preserve the exact historical wrapper in already frozen cases.
            parts = (Path(row["issue"]).parent.parts if item["phase"] == "standalone" else
                     ("issues", issue, group["members"][0]["issue_version"]))
            require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in parts), key)
            inputs_dir = " ".join(parts)
            lines = [f'set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) {inputs_dir}]',
                     'source [file join [file dirname [info script]] runner.tcl]']
            lines.extend(bindings)
            for check in test["observations"]:
                value = check["expected"]
                kind = "bool" if type(value) is bool else "number"
                lines.append(f'set ::expected({check["name"]}) {{{str(value).lower()} {check.get("tolerance", 0)} {kind}}}')
            source = ("\n".join(lines + [body, "::single20::finish", ""])).encode()
            cp["case"] = f"{directory}/{filename}.tcl"
            cp["runner_options"] = {"case_timeout_seconds": 150,
                                    "expected_assertion_ids": [i["name"] for i in test["observations"]]}
            if issue == "occt-544":
                cp["runner_options"].update(qualification_policy="cpu_limit_regression_v1",
                                            expected_baseline_signals=[24])
            if test.get("performance_checkpoint_id"):
                original = existing[test["performance_checkpoint_id"]]
                cp["runner_options"].update({k: original["runner_options"][k] for k in
                    ("case_timeout_seconds", "qualification_policy", "expected_baseline_signals")})
        if review:
            require(sha(source) == review["samples"][cp["id"]]["native_sha256"], key)
        # Preserve the original replay digest above. Apply only the reviewed
        # repairs to the native wrapper, never to the archived candidate.
        if candidate.get("admission") == "excluded":
            require(cp["id"] == candidate["excluded_checkpoint_id"] and
                    cp["id"] not in existing and sha(source) == candidate["excluded_case_sha256"], key)
            continue
        if issue == "occt-26796":
            source = source.replace(b"$observed_volumes expected $expected_volumes",
                                    b"$observed_volumes expected_volume $expected_volumes")
            source = source.replace(b"abs($actual-$expected) > 1e-4",
                                    b"abs($actual-$expected_volume) > 1e-4")
        if issue == "occt-27227":
            snippet = (PROJECT / "augmenter/occt-27227-distance.tcl").read_text().splitlines()
            body, count = re.subn(
                r"(?m)^([ ]*)distmini distance point_witness result\n\1set value \[dval distance_val\]$",
                lambda m: "\n".join(m[1] + line for line in snippet), source.decode())
            require(count == 1, key)
            source = body.encode()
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


def update_counts(index):
    rows = index["issues"]
    candidates = [c for row in rows for c in row.get("candidates", [])]
    index["issue_count"] = len(rows)
    index["candidate_count"] = len(candidates)
    index["newly_validated_issues_by_phase"] = dict(Counter(row["phase"] for row in rows))
    for field, key in (("runner_counts", "runner"), ("baseline_outcomes", "baseline"),
                       ("duplicate_review_counts", "duplicate_review")):
        index[field] = dict(Counter(c[key] for c in candidates))
    index["recorded_workload_counts"] = dict(Counter(c["recorded_workload"]["status"] for c in candidates))


def review_changes(bench, review):
    """Prepare an isolated dataset and return only the files of the reviewed addition."""
    from augmenter.archives import inspect_review

    item = read(resolve_relative(review, "entry.json"))
    issue = item["issue_id"]
    lock = read(bench / "singles.lock.json")
    row = lock["singles"][issue]
    index = read(bench / "evaluation/augmentations.json")
    if issue in unique(index["issues"], "issue_id"):
        raise ValueError(f"{issue} already has an augmentation record, review revisions separately")
    archive = resolve_relative(review, "verified.tar.xz")
    name = (Path(row["issue"]).parent / "augmented/verified.tar.xz").as_posix()
    require(item["archive"] == "../" + name and item["phase"] == "standalone", issue)
    require(sha(archive.read_bytes()) == item["archive_sha256"], issue)
    require(all(re.fullmatch("[a-f0-9]{64}", item[key]) for key in
                ("reference_sha256", "implementation_identity")), issue)
    require(not resolve_relative(bench, name, must_exist=False).exists(), "existing archive")
    outputs = {}
    with tempfile.TemporaryDirectory(prefix="occt-admission-") as tmp:
        stage = Path(tmp) / "occt"
        shutil.copytree(bench, stage)
        destination = stage / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive, destination)
        inspect_review(destination, item)
        promote(item, row, outputs, stage)
        index["issues"].append(item)
        update_counts(index)
        outputs["evaluation/augmentations.json"] = encode(index)
        for path, data in outputs.items():
            target = resolve_relative(stage, path, must_exist=False)
            if target.exists() and path not in (row["group"], row["suite"], "evaluation/augmentations.json"):
                require(target.read_bytes() == data, "existing case " + path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        # Check the exact post-import dataset before exposing any generated files.
        new_lock = build(stage)
        for key in lock["singles"].keys() | new_lock["singles"].keys():
            if key != issue:
                require(lock["singles"].get(key) == new_lock["singles"].get(key), "unrelated lock drift " + key)
        outputs[name] = destination.read_bytes()
        outputs["singles.lock.json"] = encode(new_lock)
    return item, outputs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="publish verified material")
    parser.add_argument("--review", type=Path, help="preview one new review/<issue> package before publishing")
    args = parser.parse_args(argv)
    if args.review:
        item, outputs = review_changes(BENCH, args.review.resolve(strict=True))
        print(json.dumps({"issue": item["issue_id"], "write": args.write,
                          "admission": dict(Counter(c["admission"] for c in item["candidates"])),
                          "files": sorted(outputs)}, indent=2))
        if not args.write:
            return
    else:
        rows = read(BENCH / "singles.lock.json")["singles"]
        index = read(BENCH / "evaluation/augmentations.json")
        outputs = {}
        for item in index["issues"]:
            if "archive" in item:
                promote(item, rows[item["issue_id"]], outputs)
        outputs["evaluation/augmentations.json"] = encode(index)
    for name, contents in outputs.items():
        path = resolve_relative(BENCH, name, must_exist=False)
        if path.is_file() and path.read_bytes() == contents:
            continue
        if not args.write:
            raise SystemExit(f"archive-derived material differs: {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            output.write(contents)
        staged = Path(output.name)
        staged.chmod(0o644)
        staged.replace(path)


if __name__ == "__main__":
    main()
