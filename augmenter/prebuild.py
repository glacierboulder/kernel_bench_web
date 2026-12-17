"""Build the requested cohort and revalidate every member before generation."""
import asyncio

from . import batch
from .freeze_implementation import check_snapshot
from .progress import read, write


def pool_for(root):
    plan = read(root / 'preflight.json')
    pool = plan['selected'] + plan.get('reserves', [])
    if not plan.get('include_registered'):
        registered = read(batch.ROOT / 'benchmarks/occt/evaluation/augmentations.json')
        exclude = {row['issue_id'] for row in registered['issues']}
        pool = [row for row in pool if row['issue'] not in exclude]
    if len({row['issue'] for row in pool}) != len(pool):
        raise ValueError('duplicate issue in preflight')
    if not 0 < plan['target'] <= len(pool):
        raise ValueError(f"only {len(pool)}/{plan['target']} eligible, see preflight.json")
    return plan['target'], pool


async def check_wave(root, rows, jobs, build):
    workers = asyncio.Semaphore(jobs)

    async def check(row):
        async with workers:
            stages = ['ready']
            if build:
                stages = ['build'] + (['qualify'] if row.get('qualification_required') else []) + stages
            for stage in stages:
                batch.check_space(root)
                check_snapshot(root)
                if await batch.run_case(root, row['issue'], stage):
                    # Global drift must abort the queue, never consume a reserve.
                    check_snapshot(root)
                    return False
            return True

    return await asyncio.gather(*(check(row) for row in rows))


async def validate(root, rows, jobs):
    passed = await check_wave(root, rows, jobs, build=False)
    failures = [row['issue'] for row, ok in zip(rows, passed) if not ok]
    if failures:
        raise RuntimeError('final build verification failed: ' + ', '.join(failures))
    return check_snapshot(root)


async def build(root, jobs):
    check_snapshot(root)
    target, pool = pool_for(root)
    if (root / 'effective-selection.json').exists():
        raise ValueError('generation already started, use generate to resume the same cohort')
    write(root / 'ready.json', {'issues': []})
    passed = []
    while pool and len(passed) < target:
        n = target - len(passed)
        wave, pool = pool[:n], pool[n:]
        results = await check_wave(root, wave, jobs, build=True)
        passed.extend(row for row, ok in zip(wave, results) if ok)
    if len(passed) != target:
        raise RuntimeError(f'only {len(passed)}/{target} ready, see progress.jsonl')
    identity = await validate(root, passed, jobs)
    issues = [row['issue'] for row in passed]
    (root / 'sample.txt').write_text(''.join(issue + '\n' for issue in issues))
    write(root / 'ready.json', {'identity': identity, 'issues': issues})
    return passed


async def resume(root, jobs):
    identity = check_snapshot(root)
    target, pool = pool_for(root)
    cohort = read(root / 'ready.json', {})
    issues = cohort.get('issues', [])
    by_id = {row['issue']: row for row in pool}
    if (cohort.get('identity') != identity or len(issues) != target or len(set(issues)) != target
            or not set(issues) <= by_id.keys()):
        raise ValueError('no complete verified cohort, run build first')
    rows = [by_id[issue] for issue in issues]
    await validate(root, rows, jobs)
    return rows
