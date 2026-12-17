"""Offline-first interface for OCCT sample augmentation."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from . import backlog, batch, prebuild, prepare
from .doctor import doctor, dsh_problem
from .freeze_implementation import check_snapshot
from .progress import brief, controller, read, status


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError('must be positive')
    return n


def parser():
    cli = argparse.ArgumentParser(prog='python -m augmenter', description=__doc__)
    sub = cli.add_subparsers(required=True, dest='command')
    backlog.arguments(sub.add_parser('backlog', help='list unaugmented issues, pending reviews and discrepancies'))
    env = sub.add_parser('doctor', help='check tools, environment, sandbox and Git repositories without model calls')
    env.add_argument('--repository', action='append', type=Path)
    env.add_argument('--issue', action='append', help='limit compiler probes to these issues')
    env.add_argument('--for-generation', action='store_true', help='also require a configured key')
    prepare.arguments(sub.add_parser('prepare', help='select issues, stage assets and record identities'))
    for name, title in [
        ('build', 'build and verify a complete cohort offline'),
        ('generate', 'recheck cohort and invoke DeepSeek (paid)'),
        ('status', 'show progress and failures without changing the run'),
        ('verify', 'replay generated candidates and screen duplicates'),
        ('replay', 'replay an indexed archive on fresh B/F builds'),
        ('check-suite', 'replay specified registered checkpoints and regression controls'),
        ('package', 'export verified candidates for review without changing the catalog'),
    ]:
        p = sub.add_parser(name, help=title)
        p.add_argument('root', type=Path, help='directory created by prepare')
        if name in ('build', 'generate'):
            p.add_argument('--jobs', type=positive, default=1, help='concurrent issues, default 1')
        elif name == 'status':
            p.add_argument('--brief', action='store_true', help='show one line per issue instead of JSON')
        else:
            p.add_argument('issue')
        if name == 'check-suite':
            p.add_argument('checkpoints', nargs='+')
        if name == 'build':
            p.add_argument('--generate', action='store_true', help='invoke DeepSeek once the entire cohort passes (paid)')
    return cli


async def execute(args, root):
    paid = args.command == 'generate' or getattr(args, 'generate', False)
    if paid:
        if not os.environ.get('DEEPSEEK_API_KEY', '').strip():
            raise ValueError('DEEPSEEK_API_KEY required for generation')
        if problem := dsh_problem():
            raise ValueError(problem)
    if args.command in ('generate', 'build'):
        action = prebuild.build if args.command == 'build' else prebuild.resume
        rows = await action(root, args.jobs)
        if paid:
            await batch.generate(root, rows, min(args.jobs, 4))
        return
    check_snapshot(root)
    plan = read(root / 'preflight.json')
    if args.issue not in {r['issue'] for r in plan['selected'] + plan['reserves']}:
        raise ValueError('issue not in preflight')
    if await batch.run_case(root, args.issue, 'ready'):
        raise RuntimeError('B/F check failed, see ready.log')
    if args.command == 'verify':
        if not batch.verify_case(root, args.issue):
            raise RuntimeError('standard replay failed')
    elif args.command == 'check-suite':
        from .verify_integrated import verify
        verify(root, args.issue, args.checkpoints)
    else:
        from . import archives
        if args.command == 'replay':
            archives.replay(root, args.issue)
        else:
            archives.package(root, args.issue)


async def run_controller(args, root):
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    signals = (signal.SIGTERM, signal.SIGHUP)
    for sig in signals:
        loop.add_signal_handler(sig, task.cancel)
    try:
        await execute(args, root)
    except asyncio.CancelledError as exc:
        raise RuntimeError('controller terminated, inspect status before resuming') from exc
    finally:
        for sig in signals:
            loop.remove_signal_handler(sig)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'backlog':
            return backlog.show(args)
        if args.command == 'doctor':
            return doctor(args)
        if args.command == 'prepare':
            return prepare.prepare(args)
        root = args.root.resolve()
        if args.command == 'status':
            info = status(root)
            print(brief(info) if args.brief else json.dumps(info, ensure_ascii=False, indent=2))
            return
        if not os.environ.get('CONDA_PREFIX') or Path(os.environ['CONDA_PREFIX']).resolve() != Path(sys.prefix).resolve():
            raise ValueError('activate the build environment and use its python (CONDA_PREFIX)')
        with controller(root, args.command):
            asyncio.run(run_controller(args, root))
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f'augmenter: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
