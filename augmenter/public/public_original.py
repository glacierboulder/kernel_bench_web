#!/usr/bin/env python3
"""Export and run the explicitly public original issue checks.

The exporter copies only original-category test files and their audited local
Tcl dependencies. The runtime entrypoint runs one frozen public check against
a previously built source tree and reports geometry outcome separately from
process completion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath

MARKER_RE = re.compile(r"^BENCH_ASSERT_(PASS|FAIL)\s+(\S+)\b.*\bkind=(expression|numeric)\b", re.M)
SUMMARY_RE = re.compile(r"^BENCH_ORACLE_OK assertions=(\d+) numeric_assertions=(\d+)\s*$", re.M)
DONE_RE = re.compile(r"^TEST_DONE assertions=(\d+) numeric_assertions=(\d+)\s*$", re.M)
ERROR_RE = re.compile(r"^\s*(?:Error\b|An exception was caught\b|\*\* Exception\b)", re.I)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _safe_rel(value: str) -> PurePosixPath:
    rel = PurePosixPath(value)
    if not value or rel.is_absolute() or "\\" in value or any(p in {"", ".", ".."} for p in rel.parts):
        raise ValueError(f"unsafe public original path: {value!r}")
    return rel


def _is_under(target: Path, root: Path) -> bool:
    # Path.is_relative_to is unavailable in the system Python 3.8 sandbox.
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def _under(root: Path, value: str) -> Path:
    root = root.resolve(strict=True)
    candidate = root / Path(*_safe_rel(value).parts)
    for component in (candidate, *candidate.parents):
        if component == root: break
        if component.is_symlink(): raise ValueError('public original material has a symlink component')
    target = candidate.resolve(strict=True)
    if not target.is_file() or not _is_under(target, root):
        raise ValueError(f"public original material escapes its root: {value}")
    if (root / Path(*_safe_rel(value).parts)).is_symlink():
        raise ValueError(f"public original material is a symlink: {value}")
    return target


# Only deterministic same-directory includes and public issue input files are
# accepted. Dynamic Tcl sourcing is ambiguous and intentionally fails closed.
_SOURCE_PATTERNS = (
    re.compile(r"\bsource\s+\[\s*file\s+join\b[^\]\n]*?\s+([A-Za-z0-9_.-]+)\s*\]"),
    re.compile(r"\bsource\s+[\"']([^\"']+)[\"']"),
)
_LOCATE_PATTERN = re.compile(r"\[\s*locate_data_file\s+([A-Za-z0-9_.-]+)\s*\]")


def _references(text):
    text = text.replace("\\\n", " ")
    sources = []
    # Inspect command positions, not prose, comments or `[info script]`.
    for match in re.finditer(r"(?:^|[;{])\s*source[ \t]+([^\n]+)", text, re.M):
        command = match.group(1)
        if ("DrawResources" in command or re.search(r"tests\s+bugs\s+\w+\s+(?:begin|end)", command)) and ("v4_casroot" in command or "CASROOT" in command):
            continue
        target = re.search(r"([A-Za-z0-9_./-]+\.tcl)[\"}\s]*\]", command)
        if not target:
            target = re.match(r'[\"{]?([A-Za-z0-9_./-]+\.tcl)', command)
        if not target:
            raise ValueError('unsupported dynamic Tcl source: ' + command)
        name = target.group(1)
        if '[file join $root ' in command:
            suffix = re.search(r'\[file join \$root ([A-Za-z0-9_./ -]+)\]', command)
            if not suffix: raise ValueError('unsupported root include')
            name = '@bundle/' + '/'.join(suffix.group(1).split())
        elif '..' in command:
            # Keep literal directory components between the script directory and filename.
            suffix = re.search(r'((?:\.\.\s+)+(?:[A-Za-z0-9_.-]+\s+)*[A-Za-z0-9_.-]+\.tcl)\s*\]$', command)
            if not suffix:
                raise ValueError('unsupported relative Tcl source: ' + command)
            name = '/'.join(suffix.group(1).split())
        sources.append(name)
    return sources, list(dict.fromkeys(_LOCATE_PATTERN.findall(text) + re.findall(r'\brestore\s+\[file join\b[^\n]*?\s+([A-Za-z0-9_.-]+\.(?:brep|rle|bin|draw))\s*\]', text)))


def _original_closure(*, bundle_root, issue_root, issue, suite, checkpoint):
    root = bundle_root.resolve(strict=True)
    case = _under(root, checkpoint['case'])
    registered = set(suite.get('support_files', [])) | {cp['case'] for cp in suite['checkpoints'] if cp['category'] == 'original'}
    registered |= {issue_root.relative_to(root).as_posix() + '/' + value for value in issue.get('public_materials', [])}
    forbidden = {cp['case'] for cp in suite['checkpoints'] if cp['category'] != 'original'}
    found = {}; visited = set(); queue = [case]
    while queue:
        file = queue.pop(0)
        rel = file.relative_to(root).as_posix()
        if rel in visited: continue
        visited.add(rel)
        if rel in forbidden or re.match(r'(?:neighborhood|regression|negative|hidden)', Path(rel).name, re.I):
            raise ValueError('original dependency includes non-original check: ' + rel)
        if rel not in registered:
            raise ValueError('original dependency is not registered support/public material: ' + rel)
        found[rel] = file
        sources, inputs = _references(file.read_text())
        for name in sources:
            candidate = (root / name[len('@bundle/'):]) if name.startswith('@bundle/') else (file.parent / name)
            dependency = _under(root, os.path.relpath(os.path.normpath(candidate), root))
            if not _is_under(dependency, root): raise ValueError('Tcl include escapes bundle')
            queue.append(dependency)
        for name in inputs:
            candidates = [_under(root, relpath) for relpath in sorted(registered) if Path(relpath).name == name and relpath not in forbidden]
            # Prefer a literal sibling/inputs dependency; otherwise require
            # identical bytes for aliases of the original registered fixture.
            preferred = [candidate for candidate in candidates if candidate.parent in (file.parent, file.parent / 'inputs')]
            candidates = preferred or candidates
            if not candidates or len({_sha(candidate) for candidate in candidates}) != 1:
                raise ValueError('missing or ambiguous original input: ' + name)
            material = candidates[0]
            rel_input = (file.parent.relative_to(root) / name).as_posix()
            # locate_data_file helpers in legacy cases use an inputs folder.
            if 'bf_data_dir' in file.read_text() or (file.parent / 'inputs').is_dir():
                rel_input = (file.parent.relative_to(root) / 'inputs' / name).as_posix()
            found[rel_input] = material
            found[material.relative_to(root).as_posix()] = material
    # Legacy helpers may receive the literal sibling assets directory from the original script.
    if re.search(r'\[\s*file\s+join\s+\$here\s+assets\s*\]', case.read_text()):
        names = set()
        for rel, file in found.items():
            if file.suffix == '.tcl' and file.parent == case.parent:
                names.update(re.findall(r'\[\s*file\s+join\s+\$assets\s+([A-Za-z0-9_.-]+)\s*\]', file.read_text()))
        for name in sorted(names):
            matches = [file for file in found.values() if file.name == name]
            if not matches or len({_sha(file) for file in matches}) != 1:
                raise ValueError('missing or ambiguous original input: ' + name)
            found[(case.parent.relative_to(root) / 'assets' / name).as_posix()] = matches[0]
    return found, checkpoint['case']


def _asset(source: Path, destination: str) -> dict:
    return {"source": str(source.resolve()), "destination": destination}


def export_public_original(*, bundle_root: Path, framework_root: Path, issue: dict,
                           issue_ref: dict, suite: dict, runtime_config: dict | None,
                           public_root: Path) -> dict:
    """Freeze each original-category checkpoint and return task assets/commands.

    `runtime_config` may contain contracts for all suite categories. Only route
    records whose IDs are original-category checkpoints are projected into the
    public manifest. No suite-wide runtime/config/evaluator file is copied.
    """
    bundle_root = Path(bundle_root).resolve(strict=True)
    framework_root = Path(framework_root).resolve(strict=True)
    public_root = Path(public_root).resolve()
    issue_json_path = _under(bundle_root, issue_ref["path"])
    issue_root = issue_json_path.parent
    original = [cp for cp in suite.get("checkpoints", []) if cp.get("category") == "original"]
    if not original:
        raise ValueError(f"suite {suite.get('id')} has no original issue checkpoint")
    support = set(suite.get("support_files", []))
    non_original = {cp.get("case") for cp in suite.get("checkpoints", []) if cp.get("category") != "original"}
    cases_root = public_root / "public-original" / "cases"
    case_records = []
    all_assets: dict[str, Path] = {}
    for checkpoint in original:
        if checkpoint.get("runner") == "cpp_case_v1":
            if not checkpoint.get("required", True):
                raise ValueError("optional original checkpoint requires an explicit public policy")
            registered = set(suite.get("support_files", [])) | {
                issue_root.relative_to(bundle_root).as_posix() + '/' + value
                for value in issue.get("public_materials", [])}
            public_hashes = {_sha(_under(bundle_root, name)) for name in registered
                             if name.startswith(issue_root.relative_to(bundle_root).as_posix() + '/')}
            registered.add(checkpoint["case"])
            forbidden = {cp["case"] for cp in suite.get("checkpoints", []) if cp.get("category") != "original"}
            options = checkpoint.get("runner_options", {})
            registered.update(options.get("inputs", []))
            queue = [checkpoint["case"], *options.get("inputs", [])]
            visited = set()
            while queue:
                name = queue.pop()
                if name in visited:
                    continue
                if name not in registered:
                    raise ValueError("C++ original dependency is not public: " + name)
                source = _under(bundle_root, name)
                if name in forbidden and _sha(source) not in public_hashes:
                    wrapper = re.fullmatch(r'\s*#\s*include\s*"([^"]+)"\s*', source.read_text())
                    included = os.path.normpath(str(PurePosixPath(name).parent / wrapper.group(1))) if wrapper else None
                    if not included or included not in registered or _sha(_under(bundle_root, included)) not in public_hashes:
                        raise ValueError("C++ original shares a non-public checkpoint dependency: " + name)
                visited.add(name)
                all_assets["public-original/cases/" + name] = source
                if source.suffix.lower() in (".cxx", ".cpp", ".h", ".hxx", ".hpp"):
                    for include in re.findall(r'^\s*#\s*include\s*"([^"]+)"', source.read_text(), re.M):
                        relative = os.path.normpath(str(PurePosixPath(name).parent / include))
                        _safe_rel(relative)
                        queue.append(relative)
            case_records.append({"checkpoint_id": checkpoint["id"], "category": "original",
                "runner": "cpp_case_v1", "script": checkpoint["case"],
                "inputs": options.get("inputs", []), "libraries": options.get("libraries", []),
                "stdout_contains": options.get("stdout_contains", ["TEST_DONE"]),
                "failure_exit_codes": options.get("failure_exit_codes", []),
                "timeout_seconds": min(int(options.get("case_timeout_seconds", checkpoint.get("timeout_seconds", 180))), 3600),
                "expected_assertion_ids": []})
            continue
        if checkpoint.get("runner") != "draw_case_v1":
            raise ValueError(f"unsupported original checkpoint runner: {checkpoint.get('runner')}")
        if not checkpoint.get("required", True):
            raise ValueError("optional original checkpoint requires an explicit public policy")
        closure, case_rel = _original_closure(bundle_root=bundle_root, issue_root=issue_root,
            issue=issue, suite=suite, checkpoint=checkpoint)
        route = (runtime_config or {}).get("checkpoints", {}).get(checkpoint.get("id"), {})
        if route:
            if route.get("category") != "original":
                raise ValueError(f"original runtime route mismatch: {checkpoint.get('id')}")
        options = checkpoint.get("runner_options", {})
        expected = route.get("expected_assertion_ids", options.get("expected_assertion_ids"))
        expected_failures = route.get("expected_failure_lines", options.get("expected_failure_lines", []))
        if expected is not None and (not isinstance(expected, list) or not all(isinstance(x, str) and x for x in expected)):
            raise ValueError(f"invalid public original assertions: {checkpoint.get('id')}")
        if not isinstance(expected_failures, list) or not all(isinstance(x, str) and x for x in expected_failures):
            raise ValueError(f"invalid public original geometry signatures: {checkpoint.get('id')}")
        if not expected and not expected_failures:
            # Preserve an executable reproduction but mark the result as
            # completion-only; never claim a geometry oracle without criteria.
            result_level = "completion_only"
        else:
            result_level = "assertions" if expected else "expected_failure_only"
        directory = ""
        prefix = "public-original/cases"
        for name, source in closure.items():
            target_rel = f"{prefix}/{name}"
            prior = all_assets.get(target_rel)
            if prior is not None and _sha(prior) != _sha(source):
                raise ValueError(f"multiple original checks collide on public material: {target_rel}")
            all_assets[target_rel] = source
        native_kind = None
        engine_path = route.get('engine', {}).get('path', '')
        if route.get('engine', {}).get('kind') == 'legacy':
            native_kind = PurePosixPath(engine_path).parent.name
            if native_kind not in ('part1', 'g1', 'g2', 'g3'): raise ValueError('unsupported original engine')
            result_level = 'native_original'
        case_id_match = re.search(r'^# BF_CASE_ID: ([A-Za-z0-9_.-]+)$', _under(bundle_root, checkpoint['case']).read_text(), re.M)
        case_records.append({"checkpoint_id": checkpoint["id"], "category": "original",
            "script": case_rel, "native_kind": native_kind, "native_id": case_id_match.group(1) if case_id_match else None, "expected_assertion_ids": expected or [],
            "expected_failure_lines": expected_failures, "result_level": result_level,
            **({"qualification_policy": options["qualification_policy"]} if "qualification_policy" in options else {}),
            "expected_baseline_signals": options.get("expected_baseline_signals", []),
            "timeout_seconds": min(int(options.get("case_timeout_seconds", checkpoint.get("timeout_seconds", 180))), 3600),
            "assertion_ids_authorized": sorted(expected or [])})
    # Copy only fixed, public runtime helpers; no evaluator bundle or dispatch lock.
    checker_source = Path(__file__).resolve()
    draw_source = framework_root / "backend/runtime/public_draw.py"
    if not draw_source.is_file():
        raise ValueError("framework public DRAW runner is unavailable")
    helper_files = {
        "public-original/public_original.py": checker_source,
        "public-original/public_draw.py": draw_source,
        "public-original/public_original_native.py": Path(__file__).with_name("public_original_native.py"),
    }
    for dest, source in {**all_assets, **helper_files}.items():
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"public original source must be an ordinary file: {source}")
        target = public_root / Path(*_safe_rel(dest).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    manifest = {"schema_version": "kernforge.public-original.v1",
        "issue_id": issue.get("id"), "suite_id": suite.get("id"), "suite_version": suite.get("version"),
        "case_files": {dest[len("public-original/"):]: _sha(public_root / dest)
                       for dest in all_assets},
        "checkpoints": case_records}
    manifest_path = public_root / "public-original" / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assets = [_asset(public_root / dest, dest) for dest in sorted([*all_assets, *helper_files])]
    assets.append(_asset(manifest_path, "public-original/manifest.json"))
    commands = []
    for record in case_records:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "-", record["checkpoint_id"])
        argv = ["python", "/workspace/input/assets/public-original/public_original.py", "--check",
            "--manifest", "/workspace/input/assets/public-original/manifest.json",
            "--checkpoint", record["checkpoint_id"], "--source", "/workspace/source", "--build", "/workspace/build"]
        commands.append({"id": "public-original-" + safe, "argv": argv, "cwd": "build",
            "timeout_ms": record["timeout_seconds"] * 1000 + 15000})
    return {"assets": assets, "regression": commands,
        "description": "The original issue reproduction and its basic public checks are in `/workspace/input/assets/public-original/`. Run the matching `public-original-*` regression command after building. These checks cover the original report only; they do not include hidden neighborhood, extra regression, or B-generated checks." + '\n' + '\n'.join('- ' + c['id'] + ': checkpoint ' + record['checkpoint_id'] + ', script public-original/cases/' + record['script'] for c, record in zip(commands, case_records))}


def _classification(base: dict, record: dict) -> dict:
    if record.get("native_kind"):
        from public_original_native import classify_native
        return classify_native(base, record)
    stdout = str(base.get("stdout_tail", ""))
    stderr = str(base.get("stderr_tail", ""))
    joined = stdout + "\n" + stderr
    if base.get("timed_out"):
        return {"status": "timeout", "passed": False}
    if base.get("tcl_error_detected") or base.get("infrastructure_tcl_error"):
        return {"status": "runner_error", "passed": False}
    if record.get('result_level') == 'completion_only':
        completed = (base.get('return_code') == 0 and not base.get('occt_error_detected')
                     and not base.get('full_log_failure_detected')
                     and re.search(r'^TEST_DONE(?:\s|$)', stdout, re.M))
        return {'status': 'execution_completed_unadjudicated' if completed else 'oracle_incomplete',
                'passed': bool(completed), 'result_level': 'completion_only'}
    expected = record["expected_assertion_ids"]
    events = MARKER_RE.findall(joined)
    actual = [item[1] for item in events]
    missing = sorted(set(expected) - set(actual))
    unexpected = sorted(set(actual) - set(expected)) if expected else []
    duplicates = sorted(item for item in set(actual) if actual.count(item) > 1)
    summary = list(SUMMARY_RE.finditer(joined))
    done = list(DONE_RE.finditer(joined))
    sentinel_count = sum(line == "__BENCH_ORACLE_COMPLETE__" for line in joined.splitlines())
    if expected:
        complete = (not missing and not unexpected and not duplicates and len(events) == len(expected)
                    and sentinel_count == 1 and len(summary) == 1 and len(done) == 1
                    and summary[0].groups() == done[0].groups()
                    and int(summary[0].group(1)) == len(expected)
                    and int(summary[0].group(2)) == sum(k == "numeric" for _, _, k in events))
        if not complete:
            return {"status": "oracle_incomplete", "passed": False, "missing_assertions": missing,
                    "unexpected_assertions": unexpected, "duplicate_assertions": duplicates}
        assertion_failure = any(status == "FAIL" for status, _, _ in events)
    else:
        complete = (base.get("return_code") == 0 and bool(summary or done or sentinel_count)
                    and (not summary or not done or summary[0].groups() == done[0].groups()))
        if not complete:
            return {"status": "oracle_incomplete", "passed": False,
                    "reason": "public script did not emit a complete execution summary"}
        assertion_failure = False
    errors = [line.strip() for line in joined.splitlines() if ERROR_RE.match(line)]
    expected_failures = record["expected_failure_lines"]
    matched = [signature for signature in expected_failures if signature in joined]
    unexpected_errors = [line for line in errors if not any(sig in line for sig in expected_failures)]
    if assertion_failure or matched:
        return {"status": "geometry_fail", "passed": False, "assertion_failure": assertion_failure,
                "expected_failure_signatures_seen": matched, "diagnostics": errors}
    if unexpected_errors or not base.get("passed"):
        return {"status": "oracle_incomplete", "passed": False, "diagnostics": errors,
                "reason": "unattributed geometry or runtime diagnostic"}
    return {"status": "geometry_pass" if expected else "execution_completed_unadjudicated",
            "passed": bool(expected), "result_level": record["result_level"]}


def _runtime_identity():
    return {"python_version": sys.version.split()[0], "checker_sha256": _sha(Path(__file__))}


def _run_check(manifest_path: Path, checkpoint_id: str, source: Path, build: Path) -> int:
    manifest_path = manifest_path.resolve(strict=True)
    manifest_root = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "kernforge.public-original.v1":
        raise ValueError("unsupported public original manifest")
    record = next((x for x in manifest.get("checkpoints", []) if x.get("checkpoint_id") == checkpoint_id), None)
    if record is None or record.get("category") != "original":
        raise ValueError("checkpoint is not an exported original issue check")
    for rel, digest in manifest.get("case_files", {}).items():
        file = _under(manifest_root, rel)
        if _sha(file) != digest:
            raise ValueError(f"public original asset hash mismatch: {rel}")
    if record.get("runner") == "cpp_case_v1":
        case_root = manifest_root / "cases"
        script = _under(case_root, record["script"])
        inputs = [str(_under(case_root, item)) for item in record["inputs"]]
        candidates = [build.resolve(strict=True) / "occt-build",
                      build.resolve(strict=True) / "build" / "occt-build", build.resolve(strict=True)]
        selected = next((p for p in candidates if (p / "include" / "opencascade").is_dir()), None)
        if selected is None:
            raise FileNotFoundError("OCCT build headers not found")
        libdirs = [p for p in (selected / "lin64").glob("*/lib") if p.is_dir()]
        if len(libdirs) != 1:
            raise ValueError("expected exactly one OCCT library directory")
        library_dir = libdirs[0]
        with tempfile.TemporaryDirectory(prefix="kernforge-public-cpp-") as tmp:
            executable = Path(tmp) / "check"
            compiler = "g++" if library_dir.parent.name == "gcc" else "clang++-10"
            argv = [os.environ.get("BENCH_CXX", compiler), "-std=c++17",
                    "-I", str(selected / "include" / "opencascade"), "-L", str(library_dir),
                    "-Wl,-rpath," + str(library_dir), "-Wl,-rpath-link," + str(library_dir), str(script),
                    *("-l" + lib for lib in record["libraries"]), "-pthread", "-o", str(executable)]
            try:
                compile_result = subprocess.run(argv, text=True, capture_output=True, timeout=120)
            except subprocess.TimeoutExpired:
                verdict = {"status": "timeout", "passed": False, "phase": "compile", "reason": "compile_wall_timeout"}
            else:
                if compile_result.returncode:
                    verdict = {"status": "runner_error", "passed": False, "phase": "compile",
                               "diagnostic": compile_result.stderr[-12000:]}
                else:
                    started = time.monotonic()
                    try:
                        result = subprocess.run([str(executable), *inputs], cwd=script.parent,
                                                text=True, capture_output=True, timeout=record["timeout_seconds"])
                    except subprocess.TimeoutExpired as error:
                        output = b'\n'.join(value if isinstance(value, bytes) else (value or '').encode()
                                            for value in (error.stdout, error.stderr)).decode(errors='replace')
                        verdict = {"status": "timeout", "passed": False, "phase": "execution",
                                   "reason": "wall_timeout", "elapsed_seconds": time.monotonic() - started,
                                   "output_tail": output[-12000:]}
                    else:
                        elapsed = time.monotonic() - started
                        output = result.stdout + "\n" + result.stderr
                        passed = result.returncode == 0 and all(marker in result.stdout for marker in record["stdout_contains"])
                        explicit_fail = (result.returncode in record.get('failure_exit_codes', []) or
                                         (len(record["stdout_contains"]) == 1
                                         and record["stdout_contains"][0].lower() == "verdict=pass"
                                         and result.returncode == 1
                                         and re.search(r"(?:^|\s)verdict=(?:geometry_)?fail(?:\s|$)", result.stdout, re.IGNORECASE) is not None))
                        status = "geometry_pass" if passed else "geometry_fail" if explicit_fail else "oracle_incomplete"
                        verdict = {"status": status, "passed": passed, "phase": "execution", "elapsed_seconds": elapsed,
                                   "return_code": result.returncode, "assertion_failure": explicit_fail, "output_tail": output[-12000:]}
        print(json.dumps({"schema_version": "kernforge.public-original-result.v1",
                          "issue_id": manifest["issue_id"], "checkpoint_id": checkpoint_id,
                          "status": verdict["status"], "passed": verdict["passed"],
                          "public_only": True, "verdict": verdict}, ensure_ascii=False))
        return {"geometry_pass": 0, "geometry_fail": 1}.get(verdict["status"], 2)
    public_draw = manifest_root / "public_draw.py"
    script = _under(manifest_root / "cases", record["script"])
    candidates = [build.resolve(strict=True) / "occt-build",
                  build.resolve(strict=True) / "build" / "occt-build", build.resolve(strict=True)]
    selected_build = next((x for x in candidates if x.is_dir() and any(x.rglob("DRAWEXE*"))), None)
    if selected_build is None:
        raise FileNotFoundError("DRAWEXE not found in /workspace/build or its OCCT build subdirectories")
    source_root = source.resolve(strict=True)
    resource_dir = source_root / "src" if (source_root / "src" / "DrawResources").is_dir() else source_root / "resources"
    with tempfile.TemporaryDirectory(prefix="kernforge-public-original-") as tmp:
        work = Path(tmp) / 'cases'
        shutil.copytree(manifest_root / 'cases', work)
        script_in_work = work / record['script']
        args = [sys.executable, str(public_draw), "--build-dir", str(selected_build),
                "--resource-dir", str(resource_dir), "--case-dir", str(script_in_work.parent),
                "--script", script_in_work.name, "--timeout-seconds", str(record["timeout_seconds"]),
                "--cpu-limit-seconds", str(max(1, record["timeout_seconds"] - 3))]
        proc = subprocess.run(args, text=True, capture_output=True, timeout=record["timeout_seconds"] + 15,
                              env={**os.environ, "BENCH_TOOLCHAIN_NAME": os.environ.get("BENCH_TOOLCHAIN_NAME", "clang")})
    try:
        base = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("public DRAW runner returned invalid JSON (exit=" + str(proc.returncode) + "); stdout=" + proc.stdout[-2000:] + "; stderr=" + proc.stderr[-2000:]) from exc
    verdict = _classification(base, record)
    print(json.dumps({"schema_version": "kernforge.public-original-result.v1",
        "issue_id": manifest["issue_id"], "checkpoint_id": checkpoint_id,
        "status": verdict["status"], "passed": verdict["passed"], "public_only": True,
        "runtime": {**_runtime_identity(), "draw_runner_sha256": _sha(public_draw)},
        "expected_assertion_ids": record["expected_assertion_ids"],
        "verdict": verdict, "execution": base}, ensure_ascii=False))
    # Complete geometry failures are ordinary results; incomplete execution is
    # nonzero so the outer controller can preserve it as infrastructure/unknown.
    return 0 if verdict["passed"] else (1 if verdict["status"] == "geometry_fail" else 2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--build", type=Path)
    args = parser.parse_args(argv)
    if not args.check or not all((args.manifest, args.checkpoint, args.source, args.build)):
        parser.error("--check requires --manifest --checkpoint --source --build")
    try:
        return _run_check(args.manifest, args.checkpoint, args.source, args.build)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print(json.dumps({"schema_version": "kernforge.public-original-result.v1", "status": "runner_error",
                          "passed": False, "runtime": _runtime_identity(), "error": str(exc)}, ensure_ascii=False))
        return 2



if __name__ == "__main__":
    raise SystemExit(main())
