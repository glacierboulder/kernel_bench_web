"""Run the verified cohort, sharing no model credentials with offline steps."""
import asyncio
import os
from pathlib import Path
import shutil
import time

from .duplicate_check import analyze
from .export_standard import export
from .freeze_implementation import check_snapshot
from .progress import controller_fd, event, read, write
from .summarize import summarize
from .verify_standard import verify

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / 'augmenter/runtime/run_case.mjs'


async def run_case(root, issue, mode):
    logs = root / 'cases' / issue
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / (mode + '.log')
    env = os.environ.copy()
    if mode != 'run':
        env.pop('DEEPSEEK_API_KEY', None)
    lock = controller_fd.get()
    event(root, issue=issue, stage=mode, status='running', log=str(path))
    with path.open('ab', buffering=0) as output:
        child = await asyncio.create_subprocess_exec(
            shutil.which('node') or 'node', str(RUNNER), str(root), issue, mode,
            cwd=ROOT, stdout=output, stderr=output, env=env, pass_fds=() if lock is None else (lock,))
        try:
            code = await child.wait()
        except asyncio.CancelledError:
            if child.returncode is None:
                child.terminate()
                await child.wait()
            raise
    event(root, issue=issue, stage=mode, status='failed' if code else 'finished',
          exit_code=code, log=str(path))
    return code


def check_space(root):
    if shutil.disk_usage(root).free < 30 * 1024**3:
        raise RuntimeError('free disk below 30 GiB')


def verify_case(root, issue):
    case = root / 'cases' / issue
    if not (case / 'standard-suite/suite.json').is_file():
        export(root, issue)
    result = verify(root, issue)
    analyze(root, issue)
    return result['all_match']


async def generate(root, rows, jobs):
    if not os.environ.get('DEEPSEEK_API_KEY', '').strip():
        raise RuntimeError('missing DEEPSEEK_API_KEY')
    started = time.monotonic()
    results = []
    running = set()
    peak_agents = 0
    sem = asyncio.Semaphore(jobs)
    started_issues = read(root / 'effective-selection.json', {}).get('started', [])

    async def agent(issue):
        nonlocal peak_agents
        case = root / 'cases' / issue
        async with sem:
            check_snapshot(root)
            check_space(root)
            if issue not in started_issues:
                started_issues.append(issue)
            write(root / 'effective-selection.json', {'started': started_issues})
            running.add(issue)
            peak_agents = max(peak_agents, len(running))
            record = {'issue': issue, 'stage': 'run'}
            try:
                # On resume a completed model session is never re-issued.
                code = 0 if (case / 'summary.json').is_file() else await run_case(root, issue, 'run')
                if code == 0:
                    case_summary = read(case / 'summary.json')
                    if not case_summary:
                        raise ValueError('model session produced no summary')
                    record['candidate_count'] = case_summary['candidate_count']
                    record['agent_status'] = case_summary.get('status')
                    if not record['candidate_count']:
                        record['outcome'] = 'no_candidates'
                        if record['agent_status'] in ('invalid_output', 'execution_exception'):
                            code = 1
                    else:
                        record['stage'] = 'verify'
                        event(root, **record, status='running')
                        code = 0 if await asyncio.to_thread(verify_case, root, issue) else 1
                record['exit_code'] = code
            except Exception as exc:
                record.update(exit_code=1, error=str(exc))
            finally:
                running.remove(issue)
            results.append(record)
            event(root, **record, status='failed' if record['exit_code'] else 'finished')

    await asyncio.gather(*(agent(row['issue']) for row in rows))
    write(root / 'batch-summary.json', {'elapsed_seconds': time.monotonic()-started,
                                        'peak_agent_processes': peak_agents, 'results': results})
    write(root / 'experiment-summary.json', summarize(root))
    empty = [r['issue'] for r in results if r.get('outcome') == 'no_candidates']
    if empty:
        print('No qualifying candidates: ' + ', '.join(empty), flush=True)
    failed = [row['issue'] for row in results if row['exit_code']]
    if failed:
        raise RuntimeError('generation or verification failed: ' + ', '.join(failed))
