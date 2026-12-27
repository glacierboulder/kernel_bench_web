"""Run a frozen versioned suite using registered, data-only runner contracts."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import resource
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time


def _resolve(root: Path, value: str) -> Path:
    rel=PurePosixPath(value)
    if not value or rel.is_absolute() or "\\" in value or any(x in {"", ".", ".."} for x in rel.parts):
        raise ValueError("unsafe case material path")
    target=root.joinpath(*rel.parts).resolve(strict=True)
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        raise ValueError("case material is missing or escapes the frozen case root")
    return target


def _resolve_build_path(path: Path, build: Path, source: Path, *, system_headers: bool = False) -> Path:
    """Resolve sandbox-created links against the corresponding local roots."""
    roots = {build.resolve(), source.resolve()}
    if system_headers:
        roots.update((Path('/usr/include').resolve(), (Path(sys.prefix) / 'include').resolve()))
    roots = sorted(roots, key=lambda p: len(p.parts), reverse=True)
    current = Path(os.path.abspath(path))
    for _ in range(41):
        root = next((r for r in roots if current.is_relative_to(r)), None)
        if root is None:
            raise ValueError('build link escapes locked build and source')
        parts = current.relative_to(root).parts
        cursor = root
        for index, part in enumerate(parts):
            cursor /= part
            if not cursor.is_symlink():
                continue
            target = Path(os.readlink(cursor))
            for mount, actual in (('/workspace/build', build), ('/workspace/source', source)):
                if target.is_absolute() and target.is_relative_to(mount):
                    target = actual.resolve() / target.relative_to(mount)
                    break
            current = Path(os.path.abspath((target if target.is_absolute() else cursor.parent / target).joinpath(*parts[index + 1:])))
            break
        else:
            if not current.is_file():
                raise FileNotFoundError(current)
            return current
    raise ValueError('too many build symlinks')


def _host_build_directory(directory: Path, build: Path, source: Path, work: Path, *, headers: bool) -> Path:
    if not directory.is_dir():
        return directory
    entries = list(directory.iterdir())
    virtual_links = any(p.is_symlink() and (os.readlink(p).startswith(('/workspace/build/', '/workspace/source/'))
                                           or not p.exists()) for p in entries)
    header = directory / 'Standard.hxx'
    include_pattern = re.compile(rb'(^\s*#\s*include\s*")/workspace/(source|build)/', re.M)
    virtual_include = headers and header.is_file() and bool(include_pattern.search(header.read_bytes()))
    if not virtual_links and not virtual_include:
        return directory
    mapped = Path(tempfile.mkdtemp(prefix='occt-includes-' if headers else 'occt-libraries-', dir=work))
    for entry in entries:
        try:
            target = _resolve_build_path(entry, build, source, system_headers=headers) if entry.is_symlink() else entry
        except FileNotFoundError:
            continue
        if not target.is_file():
            continue
        destination = mapped / entry.name
        if headers:
            contents = target.read_bytes()
            mounts = {b'source': str(source.resolve()).encode(), b'build': str(build.resolve()).encode()}
            contents = include_pattern.sub(lambda match: match.group(1) + mounts[match.group(2)] + b'/', contents)
            destination.write_bytes(contents)
        else:
            destination.symlink_to(target)
    return mapped


def _limits(cpu: int, memory_gib: int):
    def apply():
        for key, soft, hard in (
            (resource.RLIMIT_CORE, 0, 0),
            (resource.RLIMIT_CPU, cpu, cpu + 2),
            (resource.RLIMIT_AS, memory_gib * 1024**3, memory_gib * 1024**3),
        ):
            inherited_soft, inherited_hard = resource.getrlimit(key)
            if inherited_hard != resource.RLIM_INFINITY:
                hard = min(hard, inherited_hard)
            if inherited_soft != resource.RLIM_INFINITY:
                soft = min(soft, inherited_soft)
            resource.setrlimit(key, (min(soft, hard), hard))
    return apply


def _cpp_protocol(stream):
    """Collect whole protocol lines even when diagnostic chatter fills the tail."""
    stream.seek(0)
    evidence = bytearray()
    while True:
        line = stream.readline(8192)
        if not line:
            break
        protocol = line.startswith(b"KF_CPP_")
        if protocol:
            if len(line) == 8192 or len(evidence) + len(line) > 65536:
                return None  # Never score an incomplete or oversized protocol.
            evidence.extend(line)
        while line and not line.endswith(b"\n"):
            line = stream.readline(8192)
    return evidence.decode("utf-8", errors="replace")


def _run(argv: list[str], *, cwd: Path, timeout: int, cpu: int, memory_gib: int, env=None, output_limit=12000, cpp_observations=False) -> dict:
    protocol = None
    started = time.monotonic()
    # Compiler drivers spawn subprocesses. Bound the whole group on timeout
    # and read only the requested tail, including partial binary diagnostics.
    try:
        with tempfile.TemporaryFile() as stream:
            proc = subprocess.Popen(argv, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT,
                                    env=env, start_new_session=True, preexec_fn=_limits(cpu, memory_gib))
            try:
                code = proc.wait(timeout=timeout)
                reason = "cpu_limit" if code == -signal.SIGXCPU else "signal" if code < 0 else None
            except subprocess.TimeoutExpired:
                reason = "wall_timeout"
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                code = proc.wait()
            if cpp_observations and not reason:
                protocol = _cpp_protocol(stream)
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - output_limit))
            output = stream.read(output_limit).decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        code, reason, output = None, "launch_error", str(exc)
    result = {"return_code": None if reason == "wall_timeout" else code,
              "elapsed_seconds": round(time.monotonic() - started, 3), "output_tail": output,
              "timed_out": reason in {"wall_timeout", "cpu_limit"}}
    if cpp_observations:
        result["observation_log"] = protocol
    if reason:
        result.update(reason=reason, process_return_code=code)
    return result


def _execution_error(detail, message):
    return dict(detail, protocol="occt-checkpoint-v1", passed=False, oracle_ran=False,
                status="timeout" if detail.get("timed_out") else "runner_error", error=message)


def _draw_result(process, checkpoint_id):
    # Read the runner's verdict only after checking its own exit.
    code = process["return_code"]
    if process["timed_out"] or code not in (0, 1, 2, 3):
        return _execution_error(process, "DRAW runner did not exit normally")
    try:
        payload = json.loads(process["output_tail"])
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        return _execution_error(process, "invalid DRAW runner JSON")
    if payload.get("checkpoint_id", checkpoint_id) != checkpoint_id:
        return _execution_error(process, "DRAW checkpoint identity mismatch")
    if payload.get("schema_version") in {"bf-group2-staged-run-v1", "bf-group3-staged-run-v1"}:
        inner = payload.get("process_return_code")
        oracle, execution = payload.get("oracle"), payload.get("execution", {})
        if not isinstance(oracle, dict) or not isinstance(execution, dict):
            return _execution_error(process, "invalid staged DRAW record")
        status = oracle.get("status")
        if inner == 3 or payload.get("timed_out") or execution.get("timed_out"):
            return _execution_error(dict(process, timed_out=True), "staged DRAW timeout")
        measured = status in ("geometry_pass", "geometry_fail")
        if (inner != code or not isinstance(status, str)
                or measured and (code != int(status == "geometry_fail")
                    or execution.get("oracle_ran", True) is not True
                    or payload.get("draw_process_return_code", 0) != 0)):
            return _execution_error(process, "staged DRAW verdict conflicts with execution")
        passed = status == "geometry_pass"
        return dict(protocol="occt-checkpoint-v1", checkpoint_id=checkpoint_id, status=status,
                    return_code=inner, driver_process_return_code=code, passed=passed,
                    oracle_ran=measured, test_done_marker=passed, timed_out=False,
                    elapsed_seconds=payload.get("duration_seconds"), runner_record=payload)
    if not isinstance(payload.get("test_done_marker"), bool):
        return _execution_error(process, "DRAW verdict missing completion flag")
    if payload.get("timed_out"):
        # Keep inner CPU and input evidence for paired replay. Never let an
        # inner record turn a timeout into a completed geometric result.
        if (payload.get("protocol") == "occt-checkpoint-v1" and payload.get("status") == "timeout"
                and payload.get("passed") is False and payload.get("test_done_marker") is False
                and payload.get("oracle_ran") is False and code in (0, 1)):
            return dict(payload, driver_process_return_code=code)
        return _execution_error(dict(process, timed_out=True), "DRAW timeout")
    if not isinstance(payload.get("return_code"), int) or payload["return_code"] < 0:
        return _execution_error(process, "invalid DRAW exit state")
    if payload.get("test_done_marker") is True:
        if code != 0 or payload["return_code"] != 0:
            return _execution_error(process, "DRAW completion conflicts with exit state")
        if payload.get("protocol") == "occt-checkpoint-v1" and not (
                payload.get("status") == "geometry_pass" and payload.get("passed") is True
                and payload.get("oracle_ran") is True):
            return _execution_error(process, "DRAW completion conflicts with oracle")
    elif payload.get("status") == "geometry_pass" or payload.get("passed") is True:
        return _execution_error(process, "DRAW verdict missing completion")
    payload["driver_process_return_code"] = code
    return payload


def strict_tolerance_rejection(result):
    """Narrow supplement only for these two locked wrappers and their completed output."""
    from collections import Counter
    import math
    hashes={'original_M31835_1':'c593a09ba82b7762743b7f8039fd41cff15518bcef47dfc92216c5d04bf4377f',
            'original_M31835_2':'dccb364115a708890f459d349f5840f238a039bb3f34db1d6cfea6fa0702041f'}
    raw=result.get('raw_result') or {}
    key=result.get('checkpoint_id')
    if (key not in hashes or result.get('case_sha256')!=hashes[key] or result.get('protocol')!='occt-checkpoint-v1'
        or result.get('status')!='oracle_incomplete' or result.get('oracle_ran') is not False
        or result.get('passed') is not False or result.get('timed_out') is not False
        or result.get('runner_process_return_code')!=0 or result.get('pending_requirements')
        or result.get('runner_stderr_tail') or raw.get('return_code')!=0 or raw.get('timed_out') is not False
        or raw.get('test_done_marker') is not False or raw.get('stderr_tail') or raw.get('error')
        or not str(raw.get('script','')).endswith('/occt-31835/1/public/harness_bug31835_'+key[-1]+'.tcl')):
        return None
    text=raw.get('stdout_tail') or ''
    lines=text.splitlines()
    if re.search(r'(?im)^\s*(?:Error\b|BF_SOURCE_ERROR=|An exception|\*\* Exception|TEST_DONE|BF_REQUIRED_HIDDEN_ORACLE_MARKER=0)',text):
        return None
    expected={'BF_REQUIRED_COMMANDS_MISSING':'','BF_REQUIRED_HELPERS_MISSING':'','BF_TEST_SOURCE_RETURNED':'1',
              'BF_SOURCE_RC':'0','BF_WRAPPER_ERROR_COUNT':'0','BF_CASE_ORACLE':'fail'}
    if any([line for line in lines if line.startswith(k+'=')]!=[k+'='+v] for k,v in expected.items()):
        return None
    shapes=Counter(re.findall(r'^OK :  is GOOD because number of ([A-Z]+) entities is equal to number of expected \1 entities$',text,re.M))
    if shapes!=Counter(VERTEX=1,EDGE=1,WIRE=3,FACE=3,SHELL=3,SOLID=3,COMPSOLID=1,COMPOUND=1,SHAPE=1):
        return None
    values=re.findall(r'^Check of Max tolerance OK: value = ([-+.0-9eE]+), expected = 2\.e-7$',text,re.M)
    if len(values)!=3 or text.count('Check of Max tolerance')!=3:
        return None
    try: values=list(map(float,values))
    except ValueError: return None
    if all(math.isfinite(v) and v>=0 for v in values) and max(values)>2e-7:
        return values
    return None

def candidate_timeout(detail):
    """Only resource exhaustion during actual case execution is a scored timeout."""
    raw = detail.get("result", {})
    if (raw.get("protocol") != "occt-checkpoint-v1" or raw.get("status") != "timeout"
            or raw.get("timed_out") is not True or raw.get("passed") is not False
            or detail.get("passed") is not False or raw.get("oracle_ran") is not False):
        return False
    if detail.get("phase") == "run":
        execution = raw
    elif detail.get("phase") is None:
        execution = (raw.get("raw_result") or {}).get("base_runner") or {}
    else:
        return False
    return execution.get("timed_out") is True and (
        (execution.get("reason") == "cpu_limit" and execution.get("return_code") == -signal.SIGXCPU)
        or execution.get("reason") == "wall_timeout")


def _complete_draw(detail, checkpoint, case_root, build, work):
    if (checkpoint["id"] == "M27310_2_d308" and checkpoint.get("issue_id") == "occt-27310"
            and detail.get("status") == "inconclusive"):
        # This module belongs to the sealed supervisor, outside the candidate build.
        import importlib.util
        spec = importlib.util.spec_from_file_location("coverage_d308", Path(__file__).with_name("d308.py"))
        coverage = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(coverage)
        return coverage.resolve(detail, case_root, build, work, _run)
    if (checkpoint.get("issue_id") == "occt-31835" and detail.get("checkpoint_id") == checkpoint["id"]
            and strict_tolerance_rejection(detail)):
        return dict(detail, status="geometry_fail", oracle_ran=True, passed=False,
                    normalization="completed_tolerance_wrapper_rejection")
    return detail


def _execute(checkpoint: dict, *, case_root: Path, build: Path, source: Path,
             work: Path, draw_runner: Path, environment: dict | None = None) -> dict:
    runner=checkpoint["runner"]
    options=checkpoint.get("runner_options",{})
    case=_resolve(case_root,checkpoint["case"])
    timeout=int(options.get("case_timeout_seconds",checkpoint["timeout_seconds"]))
    if runner=="draw_case_v1":
        # DRAW startup and OCCT operations can exceed short legacy per-case
        # defaults under the shared CPU limit. Apply one runner-wide floor.
        if options.get("qualification_policy") != "cpu_limit_regression_v1":
            timeout=max(timeout,360)
        # Preserve the qualification CPU threshold. Scheduling delays consume
        # wall time only, so use the enclosing checkpoint watchdog for these cases.
        cpu_seconds = max(1, timeout - 3)
        if options.get("qualification_policy") == "cpu_limit_regression_v1":
            timeout = int(checkpoint["timeout_seconds"])
        resources = source / "src" if (source / "src" / "DrawResources").is_dir() else source / "resources"
        # A WOK/OCE build exported from /workspace may contain absolute
        # links. Relocate the view in scratch space, never mutate the cache.
        for flavor in (build / "lin64").glob("*"):
            executable = flavor / "bin/DRAWEXE"
            if (executable.is_symlink() and not executable.exists()
                    and os.readlink(executable).startswith("/workspace/build/")):
                mapped = Path(tempfile.mkdtemp(prefix="draw-", dir=work))
                view = mapped / "lin64" / flavor.name
                (view / "bin").mkdir(parents=True)
                (view / "bin/DRAWEXE").symlink_to(_resolve_build_path(executable, build, source))
                libs = _host_build_directory(flavor / "lib", build, source, work, headers=False)
                (view / "lib").symlink_to(libs)
                build = mapped
                break
        command=[sys.executable,str(draw_runner),"--build-dir",str(build),
                 "--resource-dir",str(resources),"--case-dir",str(case.parent),
                 "--script",case.name,
                 "--timeout-seconds",str(timeout),"--cpu-limit-seconds",str(cpu_seconds)]
        if checkpoint.get('oracle') == 'draw_test_done_v1' and not options.get('expected_assertion_ids'):
            command.append('--completion-only')
        env = os.environ.copy() if environment is None else environment.copy()
        env["CASROOT"] = str(source)
        # Trusted writable copy of the frozen suite; never supplied by the agent.
        env["BENCH_FROZEN_CASE_ROOT"] = str(case_root.resolve())
        detail=_run(command,cwd=case.parent,timeout=timeout+12,cpu=timeout+5,memory_gib=4,env=env,output_limit=2*1024*1024)
        detail = _draw_result(detail, checkpoint["id"])
        detail = _complete_draw(detail, checkpoint, case_root, build, work)
        return {"passed": detail.get("test_done_marker") is True, "result": detail}

    if runner!="cpp_case_v1":
        raise ValueError("runner is not registered")
    if case.stat().st_size>10*1024**2:
        raise ValueError("C++ case exceeds 10 MiB")
    libraries=options.get("libraries",[])
    inputs=[_resolve(case_root,item) for item in options.get("inputs",[])]
    legacy_layout=options.get("legacy_clang_layout",False)
    available=[p for p in (build/"lin64").glob("*/lib") if p.is_dir()]
    detected=available[0].parent.name if len(available)==1 else "clang"
    flavor="clang" if legacy_layout else os.environ.get("BENCH_TOOLCHAIN_NAME",detected)
    compiler=os.environ.get("BENCH_CXX","g++" if flavor=="gcc" else "clang++-10")
    library_dir=build/"lin64"/flavor/"lib"
    include_dir=build/"include"/"opencascade"
    if legacy_layout and not include_dir.is_dir() and (build/"inc").is_dir():
        include_dir=build/"inc"
    include_dir=_host_build_directory(include_dir,build,source,work,headers=True)
    library_dir=_host_build_directory(library_dir,build,source,work,headers=False)
    executable=work/(str(checkpoint["id"])+".exe")
    compile_argv=[compiler,"-std=c++17","-I",str(include_dir),"-L",str(library_dir),
                  f"-Wl,-rpath,{library_dir}",f"-Wl,-rpath-link,{library_dir}",str(case),*("-l"+name for name in libraries),
                  "-pthread","-o",str(executable)]
    compiled=_run(compile_argv,cwd=work,timeout=120,cpu=110,memory_gib=4)
    if compiled["return_code"] != 0 or compiled.get("timed_out"):
        return {"passed": False, "phase": "compile", "result": _execution_error(compiled, "C++ compilation failed")}
    runtime_env=None
    if legacy_layout or library_dir.is_dir():
        runtime_env=os.environ.copy()
        runtime_env["LD_LIBRARY_PATH"]=os.pathsep.join(part for part in (
            str(library_dir), runtime_env.get("BENCH_EXTRA_LIBRARY_PATH"), runtime_env.get("LD_LIBRARY_PATH")
        ) if part)
    tested=_run([str(executable),*(str(item) for item in inputs)],cwd=case.parent,
                timeout=timeout,cpu=max(2,timeout-3),memory_gib=2,env=runtime_env,
                cpp_observations="observations" in options)
    if tested["timed_out"] or tested["return_code"] is None or tested["return_code"] < 0:
        return {"passed": False, "phase": "run", "compile": compiled,
                "result": _execution_error(tested, "C++ test did not exit normally")}
    markers=options.get("stdout_contains",["TEST_DONE"])
    output=tested.get("observation_log", tested["output_tail"]) or ""
    passed=(tested["return_code"]==0 and not tested["timed_out"]
            and all(marker in (output if marker.startswith("KF_CPP_") else tested["output_tail"])
                    for marker in markers))
    if "observations" in options:
        matches=re.findall(r'^KF_CPP_OBSERVATION ([A-Za-z][A-Za-z0-9_]{0,63}) (true|false|[-+0-9.eE]+)$',output,re.M)
        values={}
        for name,raw in matches:
            try:
                value=(raw=="true") if raw in ("true","false") else float(raw)
            except ValueError:
                continue
            if name in values or (type(value)==float and not math.isfinite(value)):
                values[name]=None
            else:
                values[name]=value
        assertions=[]
        for item in options["observations"]:
            value=values.get(item["name"])
            expected=item["expected"]
            valid=(type(value)==bool if type(expected)==bool else type(value)==float)
            matched=(value==expected if type(expected)==bool else abs(value-expected)<=item.get("tolerance",0)) if valid else False
            assertions.append({"name":item["name"],"status":"pass" if matched else "fail" if valid else "unknown","observed":value})
        inputs_seen = [line for line in output.splitlines() if line.startswith("KF_CPP_INPUT_VALID ")]
        completed=(passed and inputs_seen==["KF_CPP_INPUT_VALID true"] and
                   output.splitlines().count("KF_CPP_COMPLETE")==1 and
                   all(item["status"]!="unknown" for item in assertions))
        status=("geometry_pass" if all(item["status"]=="pass" for item in assertions) else "geometry_fail") if completed else "oracle_incomplete"
        passed=status=="geometry_pass"
        tested.update(protocol="occt-checkpoint-v1",status=status,passed=passed,oracle_ran=completed,assertions=assertions)
        return {"passed":passed,"compile":compiled,"result":tested}
    explicit_failure = (
        tested["return_code"] in options.get("failure_exit_codes", [])
        or (tested["return_code"] == 1 and "pass=1" in markers
            and all(marker in tested["output_tail"] for marker in markers if marker != "pass=1")
            and re.search(r"(?:^|\s)pass=0(?:\s|$)", tested["output_tail"]))
        or (len(markers) == 1 and markers[0].lower() == "verdict=pass"
            and tested["return_code"] == 1
            and re.search(r"(?:^|\s)verdict=(?:geometry_)?fail(?:\s|$)", tested["output_tail"], re.I))
    )
    status = "geometry_pass" if passed else "geometry_fail" if explicit_failure else "oracle_incomplete"
    tested.update(protocol="occt-checkpoint-v1", status=status, passed=passed,
                  oracle_ran=status in {"geometry_pass", "geometry_fail"})
    return {"passed":passed,"compile":compiled,"result":tested}


def cpu_regression(checkpoint, detail):
    """Only accept declared B CPU exhaustion after the checked DRAW operands."""
    opts = checkpoint.get('runner_options', {})
    raw = detail.get('raw_result', {})
    base = raw.get('base_runner', raw)
    lines = base.get('stdout_tail', '').splitlines()
    category = checkpoint['category']
    if category == 'original' or (category == 'neighborhood' and checkpoint.get('issue_id') == 'occt-24161'
                                  and checkpoint['id'] in ('rotate', 'shift')):
        started = lines.count('BENCH_VALIDATED_INPUTS_START_OPERATION') == 1 and 'BENCH_OPERATION_DONE' not in lines
    elif category == 'neighborhood':
        started = (sum(line.startswith('KF_CHECK brep_valid ') for line in lines) >= 2
                   and sum(line.startswith('KF_CHECK started ') for line in lines) == 1
                   and not any(line.startswith('KF_CHECK completed ') for line in lines))
    else:
        return False
    cpu_limit = (base.get('reason') == 'cpu_limit' and base.get('return_code') == -24
              and base.get('timed_out') is True)
    # GNU timeout may report the child's terminating signal on stderr. No
    # solver error, wall timeout or unrelated child output qualifies.
    child_exits = [line for line in lines if line.startswith('AUG_CHILD exit=')]
    child_output = [line for line in lines if line.startswith('AUG_CHILD stdout=')]
    child_errors = [line for line in lines if line.startswith('AUG_CHILD stderr=')]
    if checkpoint.get('issue_id') == 'occt-544' and category == 'neighborhood':
        cpu_limit = (base.get('return_code') == 0 and base.get('timed_out') is False
             and lines.count('AUG_CHILD_CPU_LIMIT') == 1 and 'AUG_CHILD_TIMEOUT' not in lines
             and len(child_exits) == 1 and bool(re.match(r'^AUG_CHILD exit=CHILDKILLED [0-9]+ SIGXCPU ', child_exits[0]))
             and child_output == [r'AUG_CHILD stdout=DRAW is running in batch mode\nCHILD_INPUT_READY\n']
             and child_errors in (['AUG_CHILD stderr='],
                                  [r'AUG_CHILD stderr=timeout: the monitored command dumped core\n']))
    return (started and cpu_limit and detail.get('protocol') == 'occt-checkpoint-v1'
            and detail.get('status') == 'timeout' and detail.get('timed_out') is True
            and detail.get('passed') is False and detail.get('oracle_ran') is False
            and checkpoint['runner'] == 'draw_case_v1'
            and opts.get('qualification_policy') == 'cpu_limit_regression_v1'
            and opts.get('expected_baseline_signals') == [24]
            and detail.get('driver_process_return_code') == 1 and detail.get('runner_process_return_code') == 0
            and base.get('test_done_marker') is False
            and all(base.get(k) is False for k in ('infrastructure_tcl_error','occt_error_detected','tcl_error_detected'))
            and not base.get('full_log_failure_detected'))


def checkpoint_status(result: dict) -> str:
    """Keep completed geometric rejection separate from execution failures."""
    detail=result.get('result',{})
    if detail.get('protocol')=='occt-checkpoint-v1':
        status=detail.get('status')
        if detail.get('timed_out') or status=='timeout': return 'timeout'
        if status == 'geometry_pass' and detail.get('oracle_ran') is True and detail.get('passed') is True and result.get('passed') is True:
            return 'passed'
        if status=='geometry_fail' and detail.get('oracle_ran') is True: return 'failed'
        if status=='inconclusive': return 'inconclusive'
        if status=='not_run': return 'not_run'
        return 'error'
    return 'passed' if result.get('passed') else 'timeout' if detail.get('timed_out') else 'failed'


def _writable_case_root(case_root: Path, work: Path, assets: Path) -> Path:
    target = work / "bundle"
    shutil.copytree(case_root, target)
    if assets.is_dir():
        shutil.copytree(assets, target / "evaluation" / "cases" / "evaluator_assets", dirs_exist_ok=True)
    return target


def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--suite",required=True,type=Path)
    parser.add_argument("--case-root",required=True,type=Path)
    parser.add_argument("--patch",required=True)
    parser.add_argument("--report",required=True)
    parser.add_argument("--allow-missing-report",action="store_true")
    args=parser.parse_args()
    suite=json.loads(args.suite.read_text(encoding="utf-8"))
    out={"protocol":"manifest-suite-v1","suite":{"id":suite["id"],"version":suite["version"]},
         "tests":[],"checkpoints":[],"limitations":["Checks are only those declared in this frozen suite; this is not the full upstream test suite."]}
    started=time.monotonic()
    try:
        report=Path(args.report)
        if not report.is_file() or report.stat().st_size==0:
            if not args.allow_missing_report:
                raise ValueError("report missing or empty")
            out["report"]={"provided":False}
        else:
            out["report"]={"provided":True}
        source_snapshot=Path(os.environ.get("BENCH_EVALUATION_SOURCE","/evaluation/private/common_base_source"))
        with tempfile.TemporaryDirectory(prefix="manifest-suite-") as temporary:
            temp=Path(temporary);source=temp/"source";build=temp/"build";work=build/"evaluator"
            shutil.copytree(source_snapshot,source)
            import importlib.util
            evaluator=Path("/evaluation/private/evaluators/run_eval.py")
            spec=importlib.util.spec_from_file_location("trusted_legacy_helpers",evaluator)
            helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
            out["patch_bytes"]=helpers.apply_patch(source,args.patch)
            out["build"]=helpers.configure_and_build(source,build)
            if not out["build"].get("build") or out["build"]["build"].get("return_code")!=0:
                out["failure_stage"]="build"
                out["tests"]=[{"test":row["id"],"passed":False,
                    "result":{"status":"not_run","reason":"build failed"}} for row in suite["checkpoints"]]
            else:
                work.mkdir(parents=True,exist_ok=True)
                # Harnesses create images/logs beside their inputs. Preserve the
                # frozen materials and run an evaluator-only writable copy.
                # Hidden harnesses resolve their trusted Tcl helpers relative
                # to the original bundle layout, not the private Python loader.
                case_root = _writable_case_root(args.case_root, work, Path("/evaluation/private/evaluator_assets"))
                draw_runner=Path("/evaluation/scripts/run_draw_case.py")
                for checkpoint in suite["checkpoints"]:
                    try:
                        result=_execute(checkpoint,case_root=case_root,build=build,source=source,
                                        work=work,draw_runner=draw_runner)
                        status=checkpoint_status(result)
                    except (OSError,ValueError,KeyError) as exc:
                        result={"passed":False,"reason":str(exc)};status="error"
                    charged = False
                    if status == "timeout":
                        if checkpoint.get("runner_options", {}).get("qualification_policy") == "cpu_limit_regression_v1":
                            charged = cpu_regression(checkpoint, result["result"])
                        else:
                            charged = candidate_timeout(result)
                    row={"id":checkpoint["id"],"status":status,"candidate_timeout":charged,"passed":status=="passed",
                         "result":result,"category":checkpoint["category"],
                         "visibility":checkpoint["visibility"],"issue_id":checkpoint.get("issue_id"),
                         "elapsed_seconds":result.get("result",{}).get("elapsed_seconds")}
                    out["checkpoints"].append(row);out["tests"].append({"test":checkpoint["id"],**row})
    except ValueError as exc:
        out["failure_stage"]="submission";out["error"]=str(exc)
    except (OSError,json.JSONDecodeError,KeyError) as exc:
        out["failure_stage"]="infrastructure";out["error"]=str(exc)
    out["elapsed_seconds"]=round(time.monotonic()-started,3)
    out["passed"]=bool(out["tests"]) and all(item.get("passed") is True for item in out["tests"]) and not out.get("failure_stage")
    print(json.dumps(out,ensure_ascii=False,indent=2))
    return 0 if out["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
