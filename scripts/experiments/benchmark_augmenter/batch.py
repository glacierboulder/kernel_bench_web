#!/usr/bin/env python3
"""Prepare one B/F pair at a time while ready DSH sessions run concurrently."""
import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path
from summarize import summarize
from export_standard import export
from verify_standard import verify
from duplicate_check import analyze

ROOT = Path(__file__).resolve().parents[3]
RUNNER = ROOT / 'scripts/experiments/benchmark_augmenter/run_case.mjs'


def disk_bytes(root):
    total = 0
    for folder, _, files in os.walk(root):
        for name in files:
            try:
                total += (Path(folder) / name).lstat().st_blocks * 512
            except FileNotFoundError:
                pass
    return total


async def run_case(root, issue, mode):
    logs = root / 'cases' / issue
    logs.mkdir(parents=True, exist_ok=True)
    with (logs / (mode + '.log')).open('ab', buffering=0) as output:
        child = await asyncio.create_subprocess_exec(
            shutil.which('node'), str(RUNNER), str(root), issue, mode,
            cwd=ROOT, stdout=output, stderr=output, env=os.environ.copy())
        return await child.wait()


async def main(root, *, require_pilot=True):
    preflight = json.loads((root / 'preflight.json').read_text())
    selection = preflight['selected']
    reserves = iter(preflight.get('reserves', []))
    pilot = selection[0]['issue'] if require_pilot else None
    if require_pilot:
        pilot_summary = json.loads((root / 'cases' / pilot / 'summary.json').read_text())
        if not pilot_summary.get('paired_replay_count'):
            raise RuntimeError('pilot did not complete a paired independent replay')
        if not pilot_summary.get('candidate_count'):
            raise RuntimeError('pilot produced no independently replayed candidate')
        if not json.loads(
                (root / 'cases' / pilot / 'standard-validation.json').read_text())['all_match']:
            raise RuntimeError('pilot candidates did not pass the standard suite entry')
    started = time.monotonic()
    active = []
    results = [{'issue': pilot, 'status': 'pilot_complete'}] if pilot else []
    sem = asyncio.Semaphore(4)
    running = set()
    peak_agents = 0
    peak_bytes = 0
    stop_sampling = asyncio.Event()

    async def sample_disk():
        nonlocal peak_bytes
        while not stop_sampling.is_set():
            peak_bytes = max(peak_bytes, await asyncio.to_thread(disk_bytes, root))
            try:
                await asyncio.wait_for(stop_sampling.wait(), timeout=300)
            except asyncio.TimeoutError:
                pass

    sampler = asyncio.create_task(sample_disk())

    async def agent(issue):
        nonlocal peak_agents
        error = None
        async with sem:
            running.add(issue)
            peak_agents = max(peak_agents, len(running))
            try:
                code = await run_case(root, issue, 'run')
                case_summary = root / 'cases' / issue / 'summary.json'
                if code == 0 and case_summary.exists() and json.loads(case_summary.read_text())['candidate_count']:
                    await asyncio.to_thread(export, root, issue)
                    if not (await asyncio.to_thread(verify, root, issue))['all_match']:
                        code = 1
                    await asyncio.to_thread(analyze, root, issue)
            except Exception as exc:
                code, error = 1, str(exc)
            finally:
                running.remove(issue)
        results.append({'issue': issue, 'stage': 'agent', 'exit_code': code})
        if error:
            results[-1]['error'] = error
        print(json.dumps(results[-1]), flush=True)

    pending = list(selection[1:] if pilot else selection)
    started_issues = [pilot] if pilot else []
    while pending:
        row = pending.pop(0)
        issue = row['issue']
        if os.statvfs(root).f_bavail * os.statvfs(root).f_frsize < 30 * 1024**3:
            results.append({'issue': issue, 'stage': 'build', 'error': 'free disk below 30 GiB'})
            continue
        stage = 'build'
        code = await run_case(root, issue, stage)
        if not code and row.get('qualification_required'):
            stage = 'qualify'
            code = await run_case(root, issue, stage)
        if code:
            results.append({'issue': issue, 'stage': stage, 'exit_code': code})
            print(json.dumps(results[-1]), flush=True)
            replacement = next(reserves, None)
            if replacement:
                pending.append(replacement)
            continue
        started_issues.append(issue)
        (root / 'effective-selection.json').write_text(json.dumps({'started': started_issues}, indent=2) + '\n')
        task = asyncio.create_task(agent(issue))
        active.append(task)
    if active:
        await asyncio.gather(*active)
    stop_sampling.set()
    await sampler
    peak_bytes = max(peak_bytes, await asyncio.to_thread(disk_bytes, root))
    summary = {'elapsed_seconds': time.monotonic()-started, 'peak_agent_processes': peak_agents,
               'peak_run_bytes_sampled': peak_bytes, 'disk_sample_interval_seconds': 300, 'results': results}
    (root / 'batch-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    (root / 'experiment-summary.json').write_text(json.dumps(summarize(root), indent=2, ensure_ascii=False) + '\n')
    print('BENCHMARK_AUGMENTER_BATCH_FINISHED', flush=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--no-pilot', action='store_true', help='run all selected issues without a pilot gate')
    args = parser.parse_args()
    asyncio.run(main(args.root.resolve(), require_pilot=not args.no_pilot))
