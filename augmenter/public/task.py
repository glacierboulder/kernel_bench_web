"""Export the benchmark's allowlisted task, original checks and public builder."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil

from backend import occt_runtime
from .public_original import export_public_original


LEGACY = '''    try:
        jobs = min(2, max(1, int(os.environ.get("BENCH_COMPILER_JOBS", "2"))))
    except ValueError as exc:
        raise ValueError("BENCH_COMPILER_JOBS must be 1 or 2") from exc
    if str(jobs) != os.environ.get("BENCH_COMPILER_JOBS", str(jobs)):
        # Reject values such as 0, 3, or malformed strings after the clamp.
        raise ValueError("BENCH_COMPILER_JOBS must be 1 or 2")'''


CURRENT = '''    jobs = int(os.environ.get("KERNFORGE_COMPILER_JOBS", os.environ.get("BENCH_COMPILER_JOBS", "8")))
    if not 1 <= jobs <= 256:
        raise ValueError("compiler jobs must be between 1 and 256")'''


def upgrade_builder(source):
    if source.count(LEGACY) == 1:
        source = source.replace(LEGACY, CURRENT)
    elif source.count(CURRENT) != 1 or LEGACY in source:
        raise ValueError('unknown builder resource implementation; cannot migrate automatically')
    # Keep an unchanged compatibility header older than its dependent objects.
    old = r'(shim / "xlocale.h").write_text("#pragma once\n#include <locale.h>\n")'
    new = ('header = shim / "xlocale.h"\n'
           r'            contents = "#pragma once\n#include <locale.h>\n"' '\n'
           '            if not header.exists() or header.read_text() != contents:\n'
           '                header.write_text(contents)')
    return source.replace(old, new)


def _member_ids(group: dict) -> list[str]:
    members = group.get('members')
    if not isinstance(members, list) or not members:
        raise ValueError(f"group {group.get('id', '<unknown>')} has no members")
    values = [member if isinstance(member, str) else member.get('issue_id') for member in members]
    if any(not isinstance(value, str) or not value for value in values):
        raise ValueError(f"group {group.get('id', '<unknown>')} has malformed members")
    return values


def _write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_file(source: Path, destination: Path):
    if source.is_symlink() or not source.is_file():
        raise ValueError(f'not an ordinary trusted file: {source}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.is_symlink() or _sha256(source) != _sha256(destination):
            raise ValueError(f'conflicting frozen asset: {destination}')
        return
    shutil.copy2(source, destination)


def _profile(config: dict, toolchain: dict) -> dict:
    value = config.get('public_build_profile') or {
        'compiler_output_directory': toolchain['compiler_output_directory'],
        'optimization_flags': toolchain.get('optimization_flags',
            '-O3 -DNDEBUG' if toolchain['compiler_output_directory'] == 'clang-o3' else '-O0 -DNDEBUG'),
    }
    if value.get('compiler_output_directory') != toolchain.get('compiler_output_directory'):
        raise ValueError('public build profile/compiler output directory mismatch')
    if value.get('optimization_flags') not in {'-O0 -DNDEBUG', '-O1 -DNDEBUG', '-O2 -DNDEBUG', '-O3 -DNDEBUG'}:
        raise ValueError('unsupported locked optimization profile')
    return {'compiler_output_directory': value['compiler_output_directory'],
            'optimization_flags': value['optimization_flags']}


def _public_task_profile(bundle_root: Path, group: dict, toolchain: dict) -> dict:
    registry_path = bundle_root / 'evaluation/runtime.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8')) if registry_path.is_file() else {}
    suite_ref = group['evaluation_suite']
    registered = registry.get('suites', {}).get(f"{suite_ref['id']}@{suite_ref['version']}", {})
    if registered.get('public_build_profile'):
        return _profile(registered, toolchain)
    fallback = {'public_build_profile': {
        'compiler_output_directory': toolchain['compiler_output_directory'],
        'optimization_flags': toolchain.get('optimization_flags',
            '-O3 -DNDEBUG' if toolchain['compiler_output_directory'] == 'clang-o3' else '-O0 -DNDEBUG')}}
    return _profile(fallback, toolchain)


def _public_statement(group: dict, cards: list[dict], asset_destinations: dict[str, list[str]]) -> str:
    card_by_id = {card['id']: card for card in cards}
    sections = [f"# {group['title']}\n"]
    for member in group['members']:
        issue_id = member['issue_id']
        card = card_by_id[issue_id]
        sections.append(f"## Member: {issue_id} (version {member['issue_version']})\n")
        sections.append(f"Title: {card['title']}\n\n{card['body'].strip()}\n")
        files = asset_destinations.get(issue_id, [])
        if files:
            sections.append('Public files for this member are under `/workspace/input/assets/members/' + issue_id + '/`:\n'
                            + '\n'.join(f'- `{name}`' for name in files) + '\n')
    sections.append('Public assets are under `/workspace/input/assets`. The build helper uses the locked source toolchain and Tcl environment. Build completion is not a geometry oracle.\n')
    return '\n'.join(sections)


def _build_command(toolchain: dict, conda_prefix: Path, compiler_jobs=8) -> dict:
    env = ['env', 'BENCH_TOOLCHAIN_NAME=' + toolchain['compiler_output_directory'], 'BENCH_COMPILER_JOBS=' + str(compiler_jobs),
           'BENCH_CC=' + toolchain['executables']['c_compiler'], 'BENCH_CXX=' + toolchain['executables']['cxx_compiler'],
           'BENCH_CMAKE=' + toolchain['executables']['cmake'], 'BENCH_TCL_DIR=' + str(conda_prefix),
           'BENCH_TCL_INCLUDE_DIR=' + str(conda_prefix / 'include'),
           'BENCH_TCL_LIBRARY=' + str(conda_prefix / 'lib' / f"libtcl{toolchain['tcl_version']}.so"),
           'BENCH_TCL_LIBRARY_DIR=' + str(conda_prefix / 'lib')]
    return {'id': 'build', 'argv': env + ['bash', '/workspace/input/assets/build.sh', '/workspace/source', '/workspace/build'],
            'cwd': 'build', 'timeout_ms': 3_600_000}


def export_public_task(group: dict, bundle: dict, catalog: dict, issue_refs: dict,
                        repository: Path, conda_prefix: Path, output: Path, framework: Path, compiler_jobs=8,
                        public_scope=None):
    group_id = group['id']
    members = _member_ids(group)
    task_id = members[0] if group['kind'] == 'single' else group_id
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', task_id):
        raise ValueError(f'unsafe task id: {task_id}')
    source = bundle['sources'][group['source_id']]
    toolchain = json.loads(catalog.resolve_relative(bundle['root'], f"toolchains/{source['toolchain']}.json").read_text(encoding='utf-8'))
    public_card = catalog.public_task(bundle, group)
    card_by_id = {card['id']: card for card in public_card['issues']}
    public_root = output / 'public' / task_id
    public_root.mkdir(parents=True, exist_ok=False)
    public_assets = []
    member_assets: dict[str, list[str]] = {}
    for member in group['members']:
        issue_id = member['issue_id']
        issue_ref = issue_refs[(issue_id, member['issue_version'])]
        issue = bundle['issues'][(issue_id, member['issue_version'])]
        issue_root = catalog.resolve_relative(bundle['root'], issue_ref['path']).parent
        member_assets[issue_id] = []
        materials = issue['public_materials']
        if public_scope is not None:
            materials = public_scope['materials']
            if not set(materials) <= set(issue['public_materials']):
                raise ValueError('public scope references undeclared materials: ' + issue_id)
        for material in materials:
            material_path = PurePosixPath(material)
            if (material_path.is_absolute() or '\\' in material or
                    any(part in {'', '.', '..'} for part in material_path.parts)):
                raise ValueError(f'unsafe public material path for {issue_id}: {material}')
            source_file = catalog.resolve_relative(issue_root, material)
            destination = PurePosixPath('members', issue_id, *material_path.parts)
            target = public_root.joinpath(*destination.parts)
            _copy_file(source_file, target)
            public_assets.append({'source': str(target), 'destination': destination.as_posix()})
            member_assets[issue_id].append(PurePosixPath(*PurePosixPath(material).parts).as_posix())

    profile = _public_task_profile(bundle['root'], group, toolchain)
    helper_source = framework / 'backend/runtime/public_build.py'
    _copy_file(helper_source, public_root / 'public_build.py')
    (public_root / 'public_build.py').write_text(upgrade_builder((public_root / 'public_build.py').read_text()))
    _write_json(public_root / 'build-profile.json', profile)
    wrapper = public_root / 'build.sh'
    wrapper.write_text('#!/bin/sh\nset -eu\nexec python3 /workspace/input/assets/public_build.py "$@"\n', encoding='utf-8')
    _copy_file(Path(__file__).resolve().parent / 'draw-public.py', public_root / 'draw-public.py')
    public_assets.extend({'source': str(public_root / name), 'destination': name}
                         for name in ('build.sh', 'public_build.py', 'build-profile.json', 'draw-public.py'))

    if len(group['members']) != 1:
        raise ValueError('public original export currently requires single-issue tasks; use import-single-issues.py for the current pool')
    member = group['members'][0]
    suite_ref = group['evaluation_suite']
    suite = bundle['suites'][(suite_ref['id'], suite_ref['version'])]
    runtime_config = occt_runtime.configuration(bundle['root'], suite)
    issue = bundle['issues'][(member['issue_id'], member['issue_version'])]
    if public_scope is not None:
        primary = public_scope['checkpoint']
        if not any(cp['id'] == primary and cp['category'] == 'original' for cp in suite['checkpoints']):
            raise ValueError('public scope must select an original checkpoint: ' + primary)
        suite = {**suite, 'checkpoints': [
            {**cp, 'category': 'neighborhood'} if cp['category'] == 'original' and cp['id'] != primary else cp
            for cp in suite['checkpoints']
        ]}
        issue = {**issue, 'public_materials': public_scope['materials']}
    public_checks = export_public_original(bundle_root=bundle['root'], framework_root=framework,
        issue=issue,
        issue_ref=issue_refs[(member['issue_id'], member['issue_version'])], suite=suite,
        runtime_config=runtime_config, public_root=public_root)
    public_assets.extend(public_checks['assets'])

    cards = [card_by_id[member['issue_id']] for member in group['members']]
    issue_id = group_id if group['kind'] == 'group' else members[0]
    task = {'schema_version': 'kernforge.task.v1', 'issue_id': issue_id, 'group_id': group_id,
            'related_issue_ids': members,
            'description': _public_statement(group, cards, member_assets) + '\n' + public_checks['description'],
            'source': {'repository': str(repository), 'commit': source['commit'], 'source_id': group['source_id']},
            'public_assets': public_assets,
            'commands': {'build': [_build_command(toolchain, conda_prefix, compiler_jobs)], 'regression': public_checks['regression']}}
    if 'wok' in source['toolchain']:
        builder = 'members/' + issue_id + '/public/public-build.sh'
        if not any(asset['destination'] == builder for asset in public_assets):
            raise ValueError('locked WOK public builder is missing')
        task['commands']['build'][0]['argv'] = [
            'env', 'BENCH_COMPILER_JOBS=' + str(compiler_jobs), 'BENCH_CXX=g++',
            'CPLUS_INCLUDE_PATH=' + str(conda_prefix / 'include'), 'bash',
            '/workspace/input/assets/' + builder, '/workspace/source', '/workspace/build']
    elif toolchain.get('preserve_toolchain_build'):
        builder = bundle['root'] / 'tools' / toolchain['tools_directory'] / 'build.sh'
        destination = public_root / 'toolchain-build.sh'
        _copy_file(builder, destination)
        public_assets.append({'source': str(destination), 'destination': 'toolchain-build.sh'})
        task['commands']['build'][0]['argv'] = [
            'env', 'BENCH_COMPILER_JOBS=' + str(compiler_jobs), 'bash',
            '/workspace/input/assets/toolchain-build.sh', '/workspace/source', '/workspace/build']
    task_path = output / 'tasks' / f'{task_id}.json'
    _write_json(task_path, task)
    return task_id, task_path, task, toolchain
