"""Public original-only contracts for legacy DRAW logs. No hidden predicates."""
import math
import re


def _result(status, **evidence):
    return {'status': status, 'passed': status == 'geometry_pass', **evidence}


def _number(text, name):
    match = re.search(r'^BF_VAR_' + re.escape(name) + r'=(.*)$', text, re.M)
    if not match: raise ValueError('missing original measurement: ' + name)
    value = float(match.group(1).strip())
    if not math.isfinite(value): raise ValueError('nonfinite original measurement: ' + name)
    return value


def _classify_native(base, record):
    text = str(base.get('stdout_tail', '')) + '\n' + str(base.get('stderr_tail', ''))
    kind = record.get('native_kind')
    case = record.get('native_id')
    if base.get('timed_out'): return _result('timeout')
    if base.get('return_code') != 0: return _result('runner_error')
    # Preserve the precise original no-curve BOP outcome; missing NbCurv after
    # that outcome is part of the known negative reproduction, not a pass.
    empty27252 = (kind == 'g2' and case == 'M27252' and 'has no 3d curves' in text
                  and 'has no 3d points' in text and 'BF_HARNESS_COMPLETED=1' in text
                  and re.findall(r'^BF_SOURCE_ERROR=(.*)$', text, re.M) == ['can\'t read \"NbCurv\": no such variable'])
    unexpected_runtime = re.search(r'invalid command name|couldn.t (?:open|load)|no such file|wrong # args', text, re.I)
    if unexpected_runtime: return _result('runner_error')
    if kind == 'part1':
        # A deliberate bench_finish failure has no positive completion summary.
        # Preserve its own complete negative summary rather than reporting an
        # infrastructure error merely because the Tcl wrapper caught it.
        failed_summary = re.findall(r'^BENCH_ORACLE_FAILED assertions=(\d+) failures=(\d+)\s*$', text, re.M)
        if (base.get('expected_oracle_error') and not base.get('infrastructure_tcl_error')
                and len(failed_summary) == 1
                and tuple(map(int, failed_summary[0])) == (base.get('assertions'), base.get('failed_assertions'))
                and base.get('assertions', 0) >= base.get('failed_assertions', 0) > 0):
            return _result('geometry_fail', reason='public assertions failed', failed_assertions=base['failed_assertions'])
        # An OCCT exception during an already-running original geometry check
        # violates normal completion. Missing commands/libraries were rejected
        # above. Do not classify arbitrary Tcl errors or loader failures here.
        kernel_exception = re.search(r'^BENCH_TCL_ERROR: An exception was caught[^\n]*$', text, re.M)
        if kernel_exception and base.get('occt_error_detected') and base.get('assertions', 0) > 0:
            return _result('geometry_fail', reason='kernel exception during public geometry check', diagnostic=kernel_exception.group(0))
        if base.get('tcl_error_detected') or base.get('infrastructure_tcl_error'):
            return _result('runner_error')
        if not base.get('oracle_summary_found') or base.get('assertions', 0) <= 0:
            return _result('oracle_incomplete')
        if base.get('passed'): return _result('geometry_pass')
        if base.get('failed_assertions', 0) > 0: return _result('geometry_fail')
        return _result('oracle_incomplete')
    if (base.get('tcl_error_detected') or base.get('infrastructure_tcl_error')) and not empty27252:
        return _result('runner_error')
    if kind == 'g1':
        verdicts = re.findall(r'^BF_CASE_ORACLE=(pass|fail)$', text, re.M)
        if len(verdicts) != 1 or text.splitlines().count('BF_TEST_SOURCE_RETURNED=1') != 1:
            return _result('oracle_incomplete')
        rc = re.findall(r'^BF_SOURCE_RC=(\d+)$', text, re.M)
        errors = re.findall(r'^BF_WRAPPER_ERROR_COUNT=(\d+)$', text, re.M)
        if len(rc) != 1 or len(errors) != 1: return _result('oracle_incomplete')
        if verdicts == ['pass'] and rc == ['0'] and errors == ['0'] and text.splitlines().count('TEST_DONE') == 1:
            return _result('geometry_pass')
        if rc != ['0']: return _result('runner_error')
        if verdicts == ['fail']: return _result('geometry_fail')
        return _result('oracle_incomplete')
    if kind not in ('g2', 'g3'): return _result('oracle_incomplete', reason='unsupported native original contract')
    if text.splitlines().count('BF_HARNESS_COMPLETED=1') != 1 or f'BF_HARNESS_CASE={case}' not in text:
        return _result('oracle_incomplete')
    if re.search(r'^BF_REQUIRED_COMMANDS_MISSING=.+$', text, re.M): return _result('runner_error')
    if empty27252: return _result('geometry_fail', measured_curve_count=0)
    if 'BF_SOURCE_RC=0' not in text.splitlines(): return _result('runner_error')
    try:
        if kind == 'g3' and case == 'M27780_original':
            dot = _number(text, 'dot')
            return _result('geometry_pass' if dot >= 0 else 'geometry_fail', dot=dot, minimum_dot=0)
        if kind == 'g2' and case == 'M27310_1':
            count, tolerance = _number(text, 'NbCurv'), _number(text, 'Toler')
            passed = count == 2 and abs(tolerance - 1e-7) <= 0.1 * 1e-7
            return _result('geometry_pass' if passed else 'geometry_fail', curve_count=count, tolerance=tolerance,
                           expected_curve_count=2, expected_tolerance=1e-7, relative_tolerance=0.1)
        if kind == 'g2' and case == 'M27252':
            block = re.search(r'^BF_OFFICIAL_BOP_LOG_BEGIN\n(.*?)\nBF_OFFICIAL_BOP_LOG_END$', text, re.M | re.S)
            if not block: raise ValueError('missing original BOP log')
            tol = re.search(r'Tolerance Reached=([-+0-9.eE]+)', block.group(1));count = re.search(r'(\d+) curve\(s\) found', block.group(1))
            if not tol or not count: raise ValueError('missing original BOP measurements')
            tolerance = float(tol.group(1));curves = int(count.group(1))
            if not math.isfinite(tolerance): raise ValueError('nonfinite tolerance')
            return _result('geometry_pass' if curves == 1 and tolerance <= 1e-7 else 'geometry_fail', curve_count=curves, tolerance=tolerance)
        if kind == 'g2' and case == 'M27773':
            if 'number of VERTEX entities in shape "result" is 0' in text:
                return _result('geometry_fail', measured_vertices=0, expected_vertices=2)
            block = re.search(r'BF_VERTEX_COORDS_BEGIN\n(.*?)\nBF_VERTEX_COORDS_END', text, re.S)
            if not block: raise ValueError('missing original section vertices')
            values = [float(v) for v in re.findall(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', block.group(1))]
            if len(values) != 6 or not all(math.isfinite(v) for v in values): raise ValueError('invalid section vertices')
            coords = [values[:3], values[3:]];y = math.sqrt(30**2 - 1);expected = [(0, y, 0), (0, -y, 0)]
            error = min(max(math.dist(coords[0], expected[0]), math.dist(coords[1], expected[1])),
                        max(math.dist(coords[0], expected[1]), math.dist(coords[1], expected[0])))
            good = error <= 1e-6 and 'OK :  is GOOD because number of VERTEX entities' in text
            return _result('geometry_pass' if good else 'geometry_fail', root_error=error, expected_vertices=2)
    except (ValueError, OverflowError) as error:
        return _result('oracle_incomplete', reason=str(error))
    return _result('oracle_incomplete', reason='unsupported native original case')


def classify_native(base, record):
    result = _classify_native(base, record)
    if result['passed'] and base.get('occt_error_detected'):
        return _result('oracle_incomplete', reason='unexpected DRAW diagnostic alongside positive original measurements')
    return result
