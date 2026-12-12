"""Resolve the research single-issue pool and verify its frozen evaluation inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from .catalog import public_task, resolve_relative, validate_bundle
from .freeze import freeze_evaluation

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/occt"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def unique(rows, key):
    result = {}
    for row in rows:
        identity = row[key]
        if identity in result:
            raise ValueError(f"duplicate {key}: {identity}")
        result[identity] = row
    return result


def archive_tests(root, row):
    """Read the signed-off test definitions without extracting or executing files."""
    relative = row["archive"]
    if not relative.startswith(("../issues/", "cases/")):
        raise ValueError(f"unexpected archive path: {relative}")
    path = resolve_relative(root, relative[3:] if relative.startswith("../") else "evaluation/" + relative)
    if digest(path) != row["archive_sha256"]:
        raise ValueError(f"archive hash mismatch: {relative}")
    expected = unique(row["candidates"], "id")
    tests = {}
    with tarfile.open(path, "r|xz") as archive:
        for member in archive:
            if not member.name.endswith("/test-bundle.json"):
                continue
            if not member.isfile():
                raise ValueError(f"invalid test bundle: {member.name}")
            test = json.load(archive.extractfile(member))["test"]
            key = test["id"]
            if key in tests or key != Path(member.name).parent.name:
                raise ValueError(f"invalid archived identity: {member.name}")
            if not test.get("observations") and not test.get("plan"):
                raise ValueError(f"missing archived assertions: {member.name}")
            tests[key] = {"member": member.name, "test": test}
    if tests.keys() != expected.keys() or len(tests) != row["candidate_count"]:
        raise ValueError(f"archive inventory mismatch: {relative}")
    return tests


def resolve_single(bundle, catalog, paths, group, augmentation):
    root = bundle["root"]
    member, = group["members"]
    issue = member["issue_id"]
    source = bundle["sources"][group["source_id"]]
    ref = group["evaluation_suite"]
    key = ref["id"], ref["version"]
    suite = bundle["suites"][key]
    suite_path = paths["evaluation_suites"][key]
    directory = Path(paths["issues"][issue, member["issue_version"]]).parent
    if (Path(suite_path) != directory / "suite.json" or
            Path(paths["groups"][group["id"], group["version"]]) != directory / "group.json"):
        raise ValueError("single-issue manifests must share the issue directory")
    profile = f"toolchains/{source['toolchain']}.json"
    toolchain = read(resolve_relative(root, profile))
    checkpoints = unique(suite["checkpoints"], "id")
    originals = {c["case"] for c in checkpoints.values() if c["category"] == "original"}
    if not originals or any(c["case"] in originals for c in checkpoints.values()
                            if c["category"] != "original"):
        raise ValueError("missing original or shared original/private entry point")
    registered = augmentation.get("registered_checkpoints", [])
    if "registered_checkpoints" in augmentation:
        if (augmentation["suite"] != suite_path or
                len(unique(registered, "id")) != augmentation["checkpoint_count"] or
                any(checkpoints.get(c["id"], {}).get("case") != c["case"] for c in registered)):
            raise ValueError("registered augmentation differs from selected suite")
    tests = {}
    if not registered and "archive" not in augmentation and augmentation:
        raise ValueError("empty augmentation")
    if "archive" in augmentation:
        if (augmentation["group"] != paths["refs"][group["id"], group["version"]] or
                augmentation["source_id"] != source["source_id"] or
                augmentation["baseline_commit"] != source["commit"]):
            raise ValueError("augmentation group or source mismatch")
        tests = archive_tests(root, augmentation)

    promoted = set()
    for candidate in augmentation.get("candidates", []):
        if candidate.get("admission") == "registered":
            identity = "augment-" + candidate["id"]
            cp = checkpoints.get(identity)
            if not cp or cp["runner"] != candidate["runner"] or candidate["checkpoint_id"] != identity:
                raise ValueError(f"missing promoted candidate {identity}")
            promoted.add(identity)
    if promoted != {name for name in checkpoints if name.startswith("augment-")}:
        raise ValueError("untracked promoted checkpoint")
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder)
        aliases, contract = freeze_evaluation(bundle, catalog, suite, source, toolchain, snapshot)
        if not contract or contract["source_id"] != source["source_id"]:
            raise ValueError("missing or incompatible runtime")
        frozen = read(snapshot / "suite.json")
        cases = snapshot / "supervisor/cases/bundle"
        for cp in frozen["checkpoints"]:
            for name in [cp["case"], *cp.get("runner_options", {}).get("inputs", [])]:
                resolve_relative(cases, name)
        for name in frozen.get("support_files", []):
            resolve_relative(cases, name)
        files = {p.relative_to(snapshot).as_posix(): digest(p) for p in snapshot.rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts}
    identity = {"files": files, "public": public_task(bundle, group)["source_hash"],
                "augmentation": augmentation}
    fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    record = dict(group=paths["groups"][group["id"], group["version"]],
                  issue=paths["issues"][issue, member["issue_version"]], suite=suite_path,
                  source_id=source["source_id"], commit=source["commit"], toolchain=profile,
                  checkpoints=len(checkpoints), registered=len(registered) + len(promoted), promoted=len(promoted), archived=len(tests),
                  sha256=fingerprint)
    if source["provenance"].startswith("sources/NG-"):
        record["external_bundle"] = Path(read(root / source["provenance"])["self_contained_git_bundle"]).name
    return record, dict(source=source, toolchain=toolchain, suite=suite, runtime=contract,
                        aliases=aliases, augmentation=augmentation, archived_tests=tests)


def build(root=ROOT, issue=None):
    bundle = validate_bundle(root)
    catalog = read(root / "catalog.json")
    paths = {kind: {(r["id"], r["version"]): r["path"] for r in catalog[kind]}
             for kind in ("groups", "issues", "evaluation_suites")}
    paths["refs"] = {(r["id"], r["version"]): r for r in catalog["groups"]}
    index = read(root / "evaluation/augmentations.json")
    augmentations = unique(index["issues"], "issue_id")
    if (len(augmentations) != index["issue_count"] or
            sum(len(x.get("candidates", [])) for x in augmentations.values()) != index["candidate_count"]):
        raise ValueError("augmentation totals mismatch")
    singles = {}
    canonical = set()
    for group in bundle["groups"].values():
        if group["kind"] != "single":
            raise ValueError(f"non-single task in current pool: {group['id']}")
        member, = group["members"]
        key = member["issue_id"]
        identity = re.sub(r"^(?:occt|mantis)-(\d+)$", r"mantis:\1", key, flags=re.I)
        if identity in canonical:
            raise ValueError(f"duplicate single issue: {key}")
        canonical.add(identity)
        singles[key] = group
    if augmentations.keys() - singles.keys():
        raise ValueError(f"unknown augmented issues: {augmentations.keys() - singles.keys()}")
    if issue and issue not in singles:
        raise ValueError(f"unknown single issue: {issue}")
    records = {}
    for key in ([issue] if issue else sorted(singles)):
        try:
            record, detail = resolve_single(bundle, catalog, paths, singles[key], augmentations.get(key, {}))
        except (ValueError, KeyError, OSError, tarfile.TarError) as exc:
            raise ValueError(f"{key}: {exc}") from exc
        if issue:
            return {**record, "resolved": detail}
        records[key] = record
    return {"schema_version": 1, "singles": records}


def source_problem(repo, commit):
    if not ((repo / "HEAD").is_file() or (repo / ".git").exists()):
        return "missing repository"
    # A partial clone can contain the exact commit but lack its source blobs.
    cmd = ["git", "--no-replace-objects", "-c", "protocol.allow=never", "-C", str(repo)]
    result = subprocess.run(cmd + ["rev-list", "--objects", "--missing=print",
                                   "--no-object-names", commit + "^{tree}"], capture_output=True)
    if result.returncode:
        return "missing commit/tree or unreadable repository"
    missing = sum(line.startswith(b"?") for line in result.stdout.splitlines())
    return f"missing {missing} Git objects" if missing else None


def build_problem(profile, prefix):
    tools = profile["executables"]
    for name in tools.values():
        if not shutil.which(name):
            return f"missing executable {name}"
    version = profile["tcl_version"]
    if version == "8.5 (generator)":
        # WOK ships its own Tcl interpreter in the issue SDK.
        for tool in ("ninja", "tar", "xz", "bash"):
            if not shutil.which(tool):
                return f"missing executable {tool}"
        return None
    library = prefix / "lib" / f"libtcl{version}.so"
    header = prefix / "include/tcl.h"
    if not library.is_file() or not header.is_file():
        return f"missing Tcl {version} headers or library under {prefix}"
    with tempfile.TemporaryDirectory() as folder:
        cmd = [tools["cxx_compiler"], "-I" + str(header.parent), "-x", "c++", "-",
               "-x", "none", str(library), "-o", str(Path(folder) / "probe")]
        probe = subprocess.run(cmd, input=b'#include <tcl.h>\nint main(){Tcl_Finalize();}\n',
                               capture_output=True)
        if probe.returncode:
            return "Tcl link failed: " + probe.stderr.decode(errors="replace")[-400:]
    return None


def preflight(rows, args):
    ready, sources, builds = [], {}, {}
    for key, row in rows.items():
        problems = []
        sid = row["source_id"]
        if args.repository:
            if sid not in sources:
                problem = source_problem(args.repository, row["commit"])
                if problem and not problem.endswith("Git objects") and args.source_cache and (args.source_cache / sid).is_dir():
                    problem = source_problem(args.source_cache / sid, row["commit"])
                sources[sid] = problem
            if sources[sid]:
                problems.append(sources[sid] + " " + row.get("external_bundle", ""))
        if args.prefix:
            profile = read(ROOT / row["toolchain"])
            signature = (tuple(sorted(profile["executables"].items())), profile["tcl_version"])
            if signature not in builds:
                builds[signature] = build_problem(profile, args.prefix.resolve())
            if builds[signature]:
                problems.append(builds[signature])
        if problems:
            print(key, sid, ", ".join(problems))
        else:
            ready.append(key)
    print(f"preflight passed: {len(ready)}/{len(rows)}")
    if args.selection:
        args.selection.write_text(json.dumps({"issues": ready}, indent=2) + "\n")
    if len(ready) != len(rows):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="regenerate singles.lock.json")
    action.add_argument("--issue", help="show resolved supervisor inputs")
    parser.add_argument("--prefix", type=Path, help="check PATH and link C++ with Tcl from this prefix")
    parser.add_argument("--repository", type=Path, help="check locked commits in this Git repository")
    parser.add_argument("--source-cache", type=Path, help="also check kf per-source repositories")
    parser.add_argument("--selection", type=Path, help="write kf selection of available issues")
    args = parser.parse_args()
    if (args.selection or args.source_cache) and not args.repository:
        parser.error("--selection and --source-cache require --repository")
    if args.issue and (args.repository or args.prefix):
        parser.error("--repository checks the entire pool")
    data = build(issue=args.issue)
    if args.issue:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    lock = ROOT / "singles.lock.json"
    rows = data["singles"]
    if args.write:
        lock.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        old = read(lock)
        if old != data:
            previous = old["singles"]
            changed = [k for k in sorted(rows.keys() | previous.keys()) if rows.get(k) != previous.get(k)]
            raise SystemExit(f"singles.lock.json drift: {changed}")
    print(json.dumps({"singles": len(rows), "sources": len({r["source_id"] for r in rows.values()}),
                      **{k: sum(r[k] for r in rows.values()) for k in ("checkpoints", "registered", "promoted", "archived")}}))
    if args.repository or args.prefix:
        preflight(rows, args)


if __name__ == "__main__":
    main()
