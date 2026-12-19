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
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        resource.setrlimit(resource.RLIMIT_CPU,(cpu,cpu+2))
        resource.setrlimit(resource.RLIMIT_AS,(memory_gib*1024**3,memory_gib*1024**3))
    return apply


def _run(argv: list[str], *, cwd: Path, timeout: int, cpu: int, memory_gib: int, env=None, output_limit=12000) -> dict:
    started=time.monotonic()
    try:
        proc=subprocess.run(argv,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            text=True,timeout=timeout,check=False,env=env,
                            preexec_fn=_limits(cpu,memory_gib))
        output=proc.stdout[-output_limit:]
        return {"return_code":proc.returncode,"elapsed_seconds":round(time.monotonic()-started,3),
                "output_tail":output,"timed_out":False}
    except subprocess.TimeoutExpired as exc:
        value=exc.stdout or ""
        if isinstance(value,bytes): value=value.decode("utf-8",errors="replace")
        return {"return_code":None,"elapsed_seconds":round(time.monotonic()-started,3),
                "output_tail":str(value)[-12000:],"timed_out":True}


def _execute(checkpoint: dict, *, case_root: Path, build: Path, source: Path,
             work: Path, draw_runner: Path, environment: dict | None = None) -> dict:
    runner=checkpoint["runner"]
    options=checkpoint.get("runner_options",{})
    case=_resolve(case_root,checkpoint["case"])
    timeout=int(options.get("case_timeout_seconds",checkpoint["timeout_seconds"]))
    if runner=="draw_case_v1":
        # DRAW startup and OCCT operations can exceed short legacy per-case
        # defaults under the shared CPU limit. Apply one runner-wide floor.
        timeout=max(timeout,360)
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
                 "--timeout-seconds",str(timeout),"--cpu-limit-seconds",str(max(1,timeout-3))]
        if checkpoint.get('oracle') == 'draw_test_done_v1' and not options.get('expected_assertion_ids'):
            command.append('--completion-only')
        env = os.environ.copy() if environment is None else environment.copy()
        env["CASROOT"] = str(source)
        # Trusted writable copy of the frozen suite; never supplied by the agent.
        env["BENCH_FROZEN_CASE_ROOT"] = str(case_root.resolve())
        detail=_run(command,cwd=case.parent,timeout=timeout+12,cpu=timeout+5,memory_gib=4,env=env,output_limit=2*1024*1024)
        output=detail["output_tail"]
        try:
            payload=json.loads(output)
        except json.JSONDecodeError:
            payload=None
        if payload is not None:
            if payload.get("schema_version") in {"bf-group2-staged-run-v1", "bf-group3-staged-run-v1"}:
                # These locked runners report the geometry oracle verdict in
                # a staged record, rather than the legacy TEST_DONE envelope.
                payload = {"return_code": payload.get("process_return_code"),
                           "test_done_marker": payload.get("oracle", {}).get("status") == "geometry_pass",
                           "timed_out": payload.get("process_return_code") == 3,
                           "elapsed_seconds": payload.get("duration_seconds"),
                           "runner_record": payload}
            detail=payload
        passed=(detail.get("return_code")==0 and bool(detail.get("test_done_marker"))
                and not detail.get("timed_out"))
        return {"passed":passed,"result":detail}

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
    if compiled["return_code"]!=0:
        return {"passed":False,"phase":"compile","result":compiled}
    runtime_env=None
    if legacy_layout or library_dir.is_dir():
        runtime_env=os.environ.copy()
        runtime_env["LD_LIBRARY_PATH"]=os.pathsep.join(part for part in (
            str(library_dir), runtime_env.get("BENCH_EXTRA_LIBRARY_PATH"), runtime_env.get("LD_LIBRARY_PATH")
        ) if part)
    tested=_run([str(executable),*(str(item) for item in inputs)],cwd=case.parent,
                timeout=timeout,cpu=max(2,timeout-3),memory_gib=2,env=runtime_env)
    markers=options.get("stdout_contains",["TEST_DONE"])
    passed=(tested["return_code"]==0 and not tested["timed_out"]
            and all(marker in tested["output_tail"] for marker in markers))
    if "observations" in options:
        output=tested["output_tail"]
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
        completed=(passed and output.splitlines().count("KF_CPP_INPUT_VALID true")==1 and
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
    status = ("timeout" if tested["timed_out"] else "geometry_pass" if passed
              else "geometry_fail" if explicit_failure else "oracle_incomplete")
    tested.update(protocol="occt-checkpoint-v1", status=status, passed=passed,
                  oracle_ran=status in {"geometry_pass", "geometry_fail"})
    return {"passed":passed,"compile":compiled,"result":tested}


def checkpoint_status(result: dict) -> str:
    """Keep completed geometric rejection separate from execution failures."""
    detail=result.get('result',{})
    if detail.get('protocol')=='occt-checkpoint-v1':
        if result.get('passed') is True and detail.get('oracle_ran') is True: return 'passed'
        status=detail.get('status')
        if detail.get('timed_out') or status=='timeout': return 'timeout'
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
                    row={"id":checkpoint["id"],"status":status,"passed":status=="passed",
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
