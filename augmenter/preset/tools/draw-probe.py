"""DRAW transport only. Copy into tests/ before importing from a replay test.

CLI: python draw-probe.py case.tcl --build /workspace/build
Writes raw logs and JSON observations; never declares geometric correctness.
"""
import argparse
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import secrets
import signal
import subprocess
import tempfile
import time


NUMBER = r'[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?'


def measured(pattern, value):
    match = re.search(pattern, value, re.IGNORECASE | re.MULTILINE)
    return float(match[1]) if match and math.isfinite(float(match[1])) else None


def mass_resolution(token):
    mass = Decimal(token)
    if mass:
        # DRAW's default stream prints six significant digits.
        return float(Decimal(1).scaleb(min(mass.as_tuple().exponent, mass.adjusted() - 5)))
    return None


def precondition(check, value):
    kind = check['kind']
    if value is None:
        return 'unknown'
    if kind in ('surface', 'curve2d', 'curve_or_surface'):
        type_match = re.search(r'\bis a\s*(.*?)\s*$', value, re.I)
        if not type_match:
            return 'unknown'
        object_type = type_match[1]
        surface = bool(re.search(r'\bsurface\b|\bplane\b', object_type, re.I))
        curve2d = bool(re.search(r'\b(?:2d\s*curve|curve\s*2d)\b', object_type, re.I))
        curve3d = bool(re.search(r'\bcurve\b', object_type, re.I)) and not curve2d
        passed = {'surface': surface, 'curve2d': curve2d, 'curve_or_surface': surface or curve3d}
        return 'pass' if passed[kind] else 'precondition_fail'
    if kind == 'brep_valid':
        if 'This shape seems to be valid' in value:
            return 'pass'
        if re.search(r'faulty|invalid|defect|not valid', value, re.I):
            return 'precondition_fail'
    if kind == 'boolean_arguments':
        if re.search(r'unexpected test break|operation aborted|aborted\s*:\s*YES|can not be checked|error|exception', value, re.I):
            return 'unknown'
        passed = 'seem(s) to be valid for BOP' in value
        # Continuity, small edges and merge warnings may describe legitimate inputs.
        hard_failure = bool(re.search(r'(?:Self[- ]Inter(?:ference|section)s?|Shapes are not (?:supported|suppotrted) by BOP|Bad faces|Invalid Curve on Surface)\s*:\s*YES', value, re.I))
        if passed or hard_failure:
            return 'pass' if passed == (check.get('expect','pass') == 'pass') else 'precondition_fail'
    if kind == 'sphere_intersection_point':
        match = re.fullmatch(r'([01]) ('+NUMBER+r') ('+NUMBER+r')', value)
        if match:
            exists, left, right = match.groups()
            return 'pass' if exists == '1' and max(float(left),float(right)) <= check['tolerance'] else 'precondition_fail'
    if kind in ('separated', 'within_distance'):
        distance = measured(r'(?:minimal distance|distance)\s*[:=]\s*('+NUMBER+')', value)
        if distance is not None:
            ok = distance > check['threshold'] if kind == 'separated' else distance <= check['threshold']
            return 'pass' if ok else 'precondition_fail'
    return 'unknown'


def operand_hashes(data):
    raw = hashlib.sha256(data).hexdigest()
    v1 = b'DBRep_DrawableShape\n\nCASCADE Topology V1, (c) Matra-Datavision\n'
    v3 = b'DBRep_DrawableShape\n\nCASCADE Topology V3, (c) Open Cascade\n'
    if data.startswith(v3):
        data = v1 + data[len(v3):]
    if data.startswith(v1):
        # DRAW's bsave appends a drawable trailer after the BRep root reference.
        data = re.sub(rb'(\n[+-]\d+ \d+ )\n0\n\n\Z', rb'\1', data)
    return raw, hashlib.sha256(data).hexdigest()


def find_draw(build):
    hits = set()
    for pattern in ('bin/DRAWEXE', 'lin64/*/bin/DRAWEXE', '*/bin/DRAWEXE','*/lin64/*/bin/DRAWEXE'):
        hits.update(p.resolve() for p in build.glob(pattern) if p.is_file() and os.access(p, os.X_OK))
    if len(hits) != 1:
        raise ValueError('expected one DRAWEXE in build; pass --draw explicitly if missing/ambiguous')
    return hits.pop()


def run_draw(script, build, source, output, *, draw=None, timeout=60, cpu_limit=None, memory_mib=4096, log_mib=4):
    if not math.isfinite(timeout) or timeout <= 0 or memory_mib < 1 or log_mib < 1:
        raise ValueError('positive finite resource limits required')
    if cpu_limit is None:
        cpu_limit = math.ceil(timeout)
    if not isinstance(cpu_limit, int) or cpu_limit < 1 or cpu_limit > math.ceil(timeout):
        raise ValueError('CPU limit must be a positive integer within the wall limit')
    script, build, source = (Path(p).resolve() for p in (script, build, source))
    resources = next((root for root in (source/'src', source/'resources') if (root/'DrawResources').is_dir()), None)
    if not script.is_file() or not build.is_dir() or resources is None:
        raise ValueError('existing script, build and OCCT source with DrawResources required')
    draw = Path(draw).resolve() if draw else find_draw(build)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='draw-probe-', dir=output))
    marker = 'KERNFORGE_DONE_' + secrets.token_hex(16)
    wrapper = folder / 'wrapper.tcl'
    wrapper.write_text('if {[catch {\n  pload TOPTEST\n  source $::env(KERNFORGE_CHECKS)\n  source $::env(KERNFORGE_SCRIPT)\n} msg]} {\n'
                       '  puts stderr "KERNFORGE_TCL_ERROR: $msg"\n  exit 3\n}\n'
                       'puts $::env(KERNFORGE_DONE_MARKER)\nexit 0\n')
    libdirs = [p for p in (build / 'lin64').glob('*/lib') if p.is_dir()]
    if len(libdirs) > 1:
        raise ValueError('ambiguous OCCT library directory')
    lib = libdirs[0] if libdirs else draw.parent.parent / 'lib'
    env = dict(os.environ)
    env.pop('DISPLAY', None)
    env.update(CASROOT=str(source), DRAWHOME=str(resources/'DrawResources'),
               DRAWDEFAULT=str(resources/'DrawResources/DrawDefault'),
               CSF_OCCTResourcePath=str(resources), CSF_DrawPluginDefaults=str(resources/'DrawResources'),
               LD_LIBRARY_PATH=str(lib) + ':' + env.get('LD_LIBRARY_PATH', ''),
               KERNFORGE_DRAW_OUTPUT=str(folder), KERNFORGE_CHECKS=str(Path(__file__).with_name('draw-checks.tcl').resolve()), KERNFORGE_SCRIPT=str(script), KERNFORGE_DONE_MARKER=marker)

    def limits():
        resource.setrlimit(resource.RLIMIT_AS, (memory_mib * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (log_mib * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    started = time.monotonic()
    stdout, stderr = folder / 'stdout.log', folder / 'stderr.log'
    status, code, error = 'runner_error', None, None
    with stdout.open('wb') as out, stderr.open('wb') as err:
        try:
            proc = subprocess.Popen([str(draw), '-b', '-f', str(wrapper)], cwd=build, env=env,
                                    stdout=out, stderr=err, start_new_session=True, preexec_fn=limits)
            try:
                code = proc.wait(timeout=timeout)
                status = 'exited'
            except subprocess.TimeoutExpired:
                status = 'timeout'
            finally:
                # Includes descendants still alive after their parent exited.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
        except (OSError, subprocess.SubprocessError) as exc:
            error = str(exc)
    raw = stdout.read_text(errors='replace')
    diagnostic = stderr.read_text(errors='replace')[-1000:]
    complete = code == 0 and raw.splitlines().count(marker) == 1
    if status == 'exited' and code == -signal.SIGXCPU:
        status = 'resource_limit'
    elif status == 'exited' and not complete:
        status = 'script_error' if code or 'KERNFORGE_TCL_ERROR:' in diagnostic else 'incomplete'
    # Only explicitly structured observations; no generic geometry-text regex.
    observations, observation_errors = [], []
    operation_index = 1
    for line in raw.splitlines():
        if line.startswith('KERNFORGE_OBSERVATION '):
            try:
                value = json.loads(line[len('KERNFORGE_OBSERVATION '):],
                                   parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
                if not isinstance(value, dict):
                    raise ValueError('observation must be a JSON object')
                observations.append(value)
            except (ValueError, TypeError) as exc:
                observation_errors.append(str(exc))
    checks, operations, operands, bound_observations, resolutions, observation_sources = [], [], [], [], {}, {}
    operation = None
    for line in raw.splitlines():
        match = re.fullmatch(r'KF_CHECK ([a-z0-9_]+) ([0-9a-f]*)', line)
        if not match:
            continue
        kind, encoded = match.groups()
        value = bytes.fromhex(encoded).decode(errors='replace')
        if kind in ('operation', 'operation_error', 'started', 'completed'):
            operations.append(dict(event=kind, detail=value))
            if kind == 'started':
                operation_index += 1
            if kind == 'operation':
                operation = value
        elif kind == 'bound_observation':
            name, _, token = value.partition(' ')
            bound_observations.append(name)
            observation_sources.setdefault(name, []).append(operation)
            if token and re.fullmatch(NUMBER, token):
                resolutions[name] = mass_resolution(token)
        elif kind == 'operand':
            name, _, filename = value.partition('\n')
            if re.fullmatch(r'operand-\d+\.draw', filename):
                target = folder / filename
                if target.is_file() and not target.is_symlink():
                    raw_hash, comparison_hash = operand_hashes(target.read_bytes())
                    operands.append(dict(name=name, file=str(target),
                                         operation_index=operation_index, sha256=raw_hash,
                                         comparison_sha256=comparison_hash))
        else:
            command, _, reading = value.partition('\n')
            status_check = {'unsupported': 'unsupported', 'missing_operand': 'precondition_fail'}.get(kind)
            if status_check is None:
                status_check = precondition({'kind': kind}, reading)
            checks.append(dict(kind=kind, command=command, observed=reading[:1000], status=status_check))
    if status in ('script_error', 'exited', 'incomplete') and any(row['event'] == 'operation_error' for row in operations):
        status = 'operation_error'
    elif not complete and status == 'script_error' and operations and operations[-1]['event'] == 'started':
        status = 'operation_error'
    record = dict(schema_version='kernforge.draw-observation.v1', status=status, exit_code=code,
                  reason='cpu_limit' if status == 'resource_limit' else 'wall_timeout' if status == 'timeout' else None,
                  script_complete=complete, geometry_status='unknown', observations=observations, checks=checks, operations=operations, operands=operands,
                  bound_observations=bound_observations, resolutions=resolutions, observation_sources=observation_sources,
                  observation_errors=observation_errors, error=error or (diagnostic if not complete else None), duration_seconds=round(time.monotonic()-started, 3),
                  script=str(script), build=str(build), source=str(source), draw=str(draw),
                  draw_version=draw.name.partition('-')[2] or None,
                  stdout=str(stdout), stderr=str(stderr),
                  limits=dict(wall_seconds=timeout, cpu_seconds=cpu_limit, memory_mib=memory_mib, log_mib_per_stream=log_mib))
    (folder / 'observation.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script')
    parser.add_argument('--build', default='/workspace/build')
    parser.add_argument('--source', default='/workspace/source')
    parser.add_argument('--output', default='/workspace/output')
    parser.add_argument('--draw')
    parser.add_argument('--timeout', type=float, default=60)
    parser.add_argument('--cpu-limit', type=int)
    parser.add_argument('--memory-mib', type=int, default=4096)
    parser.add_argument('--log-mib', type=int, default=4)
    args = vars(parser.parse_args())
    try:
        result = run_draw(**args)
    except (OSError, ValueError) as exc:
        result = dict(status='runner_error', geometry_status='unknown', error=str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0  # The JSON receipt carries DRAW failures and partial readings.


if __name__ == '__main__':
    raise SystemExit(main())
