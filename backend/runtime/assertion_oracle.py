"""V4 assertion semantics, extracted without changing geometric predicates."""
import re

MARKER_RE=re.compile(r'^BENCH_ASSERT_(PASS|FAIL)\s+(\S+)\b.*\bkind=(expression|numeric)\b',re.M)
SUMMARY_RE=re.compile(r'^BENCH_ORACLE_OK assertions=(\d+) numeric_assertions=(\d+)\s*$',re.M)
DONE_RE=re.compile(r'^TEST_DONE assertions=(\d+) numeric_assertions=(\d+)\s*$',re.M)

def validate_base_result(base:dict, route:dict)->dict:
    """Require the exact locked assertion IDs plus framework summary/error checks."""
    stdout=str(base.get('stdout_tail','')); stderr=str(base.get('stderr_tail','')); joined=stdout+'\n'+stderr
    events=MARKER_RE.findall(joined)
    expected=route.get('expected_assertion_ids',[])
    ids=[event[1] for event in events]
    summary=list(SUMMARY_RE.finditer(joined)); done=list(DONE_RE.finditer(joined))
    sentinel=sum(1 for line in joined.splitlines() if line=='__BENCH_ORACLE_COMPLETE__')
    missing=sorted(set(expected)-set(ids)); unexpected=sorted(set(ids)-set(expected))
    duplicates=sorted(item for item in set(ids) if ids.count(item)!=1)
    summary_pair=bool(len(summary)==1 and len(done)==1 and summary[0].groups()==done[0].groups()
                      and int(summary[0].group(1))==len(expected)
                      and int(summary[0].group(2))==sum(1 for _,_,kind in events if kind=='numeric'))
    contract_valid=(sentinel==1 and summary_pair and len(events)==len(expected)
                    and not missing and not unexpected and not duplicates)
    assertions_pass=all(status=='PASS' for status,_id,_kind in events)
    base_clean=(base.get('return_code')==0 and not base.get('timed_out')
                and not base.get('tcl_error_detected') and not base.get('occt_error_detected'))
    structural=contract_valid and assertions_pass
    passed=contract_valid and assertions_pass and base_clean and bool(base.get('passed'))
    expected_errors=route.get('expected_failure_lines',[])
    expected_error_seen=any(signature and signature in joined for signature in expected_errors)
    if passed: status='geometry_pass'
    elif (contract_valid and base.get('return_code')==0 and not base.get('timed_out')
          and not base.get('tcl_error_detected') and base.get('occt_error_detected') and expected_error_seen):
        status='geometry_fail'
    elif base.get('timed_out') or any(line in ('AUG_CHILD_TIMEOUT', 'AUG_CHILD_CPU_LIMIT') for line in stdout.splitlines()): status='timeout_unmeasured'
    elif base.get('tcl_error_detected'): status='runner_error'
    elif base.get('occt_error_detected'): status='runtime_error'
    elif not structural: status='oracle_incomplete'
    else: status='runner_error'
    return {'passed':passed,'status':status,'checkpoint_id':route.get('checkpoint_id'),
            'category':route.get('category'),'expected_assertion_ids':expected,
            'observed_assertion_events':[{'status':s,'id':i,'kind':k} for s,i,k in events],
            'missing_assertions':missing,'unexpected_assertions':unexpected,'duplicate_assertions':duplicates,
            'completion_sentinel_count':sentinel,'summary_pair_valid':summary_pair,
            'expected_geometry_failure_signature_seen':expected_error_seen,
            'base_runner':base}

# CheckCommands reports failed geometry by printing diagnostics and returning
# normally. These are exact diagnostic forms, not a general Error allow-list.
_GEOMETRY_DIAGNOSTICS = [
    re.compile(r'^Error\s*:\s*.* is WRONG because number of (?:VERTEX|EDGE|WIRE|FACE|SHELL|SOLID) entities in shape ".*" is \d+\s*$'),
    re.compile(r'^Error\s*:\s*The (?:area|volume) of result shape is [-+0-9.eE]+, expected [-+0-9.eE]+\s*$'),
    re.compile(r'^Error\s*:\s*The command is not valid\. The (?:area|volume) is 0\.\s*$'),
    re.compile(r'^Error\s*:\s*(?:bad tolerance of result|\S+ has bad tolerance|the \S+ is a self-interfering shape)\s*$'),
    re.compile(r'^ERROR\. Intersection is wrong\s*$'),
    re.compile(r'^ERROR: reversed (?:scaled|transformed) cone intersection is not exactly two curves\s*$'),
]


def completed_failure_status(result: dict, expected_failure_lines=()) -> str:
    """Normalize failure attribution without changing a pass/fail predicate."""
    base=result.get('base_runner',{})
    complete=(result.get('summary_pair_valid') and result.get('completion_sentinel_count')==1
              and not result.get('missing_assertions') and not result.get('unexpected_assertions')
              and not result.get('duplicate_assertions'))
    if (not complete or base.get('return_code')!=0 or base.get('timed_out')
            or base.get('tcl_error_detected')):
        return result['status']
    text=str(base.get('stdout_tail',''))+'\n'+str(base.get('stderr_tail',''))
    errors=base.get('diagnostic_lines')
    if errors is None:
        errors=[line.strip() for line in text.splitlines()
                if re.match(r'^\s*(?:Error\b|An exception was caught\b|\*\* Exception\b)',line,re.I)]
    # A missing input can cause downstream assertions to fail. All diagnostics
    # must be attributable to this checkpoint's geometry before blaming it.
    failed = {event.get('id') for event in result.get('observed_assertion_events', []) if event['status'] == 'FAIL'}
    for line in errors:
        # The locked check caught the exception and still completed its own
        # assertions. Reject unrelated errors or an absent rejection event.
        if (line in text.splitlines() and (
                ('operation_completed' in failed and re.fullmatch(
                    r'An exception was caught 0x[0-9a-fA-F]+ : Standard_ConstructionError: GeomInt_IntSS::MakeCurve', line))
                or ('boolean_geometry' in failed and 'missing_result=1 splitter_report=' in text
                    and line == 'Error: The intersection of the arguments has failed'))):
            continue
        if not (any(p.fullmatch(line.strip()) for p in _GEOMETRY_DIAGNOSTICS)
                or any(signature and signature in line for signature in expected_failure_lines)):
            return 'runtime_error'
    if base.get('occt_error_detected') and not errors:
        return 'runtime_error'
    if errors or any(event['status']=='FAIL' for event in result.get('observed_assertion_events',[])):
        return 'geometry_fail'
    return result['status']


def apply_pending_requirements(result: dict, route: dict) -> dict:
    """An unqualified necessary check can reject, but cannot grant PASS."""
    if result.get('passed') and route.get('pending_requirements'):
        return dict(result,passed=False,status='inconclusive',pending_requirements=list(route['pending_requirements']))
    return result
