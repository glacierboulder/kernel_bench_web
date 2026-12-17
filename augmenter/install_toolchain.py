"""Install the compiler launchers into a fresh environment made from our lock."""
from pathlib import Path
import sys
import tempfile

# Resolve the prefix at run time. This works both in bwrap and on the host.
HEADER = '''#!/bin/sh
set -eu
prefix=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
'''
LAUNCHERS = {
    'gcc': '''exec "$prefix/bin/x86_64-conda-linux-gnu-gcc" -idirafter "$prefix/include" "$@"
''',
    'g++': '''# The WOK extractor is loaded by host Tcl and needs the host C++ ABI.
for arg do
  case "$arg" in
    */wok_extract.cxx) exec /usr/bin/g++ "$@" ;;
    -lfontconfig) set -- "-L$prefix/lib" -L/usr/lib/x86_64-linux-gnu "$@" ;;
  esac
done
exec "$prefix/bin/x86_64-conda-linux-gnu-g++" -idirafter "$prefix/include" -idirafter /usr/include "$@"
''',
    'clang++-10': '''link=yes
for arg do
  case "$arg" in -c|-E|-S|-M|-MM|-fsyntax-only) link=no ;; esac
done
if [ "$link" = yes ]; then
  set -- "-Wl,--sysroot=$prefix/x86_64-conda-linux-gnu/sysroot" -Wl,-rpath-link,/usr/lib/x86_64-linux-gnu "$@"
fi
exec "$prefix/bin/clang++" --gcc-toolchain=/usr -B/usr/bin/ "$@"
''',
}


def install(prefix):
    folder = prefix / 'bin'
    if not (prefix / 'conda-meta').is_dir() or not (prefix / 'x86_64-conda-linux-gnu/sysroot').is_dir():
        raise ValueError('use the environment created from augmenter/environment-linux-64.lock')
    pending = {}
    for tool, launcher in LAUNCHERS.items():
        binary = folder / ('clang++' if tool == 'clang++-10' else 'x86_64-conda-linux-gnu-' + tool)
        if not binary.is_file():
            raise ValueError(f'missing {binary}')
        target = folder / tool
        if target.is_symlink():
            if target.resolve() != binary.resolve():
                raise ValueError(f'unexpected compiler link: {target}')
        elif target.exists():
            if target.read_bytes() == (HEADER + launcher).encode():
                continue
            raise ValueError(f'preserving custom compiler: {target}. Use a fresh environment.')
        pending[target] = HEADER + launcher
    for target, content in pending.items():
        with tempfile.NamedTemporaryFile('w', dir=folder, delete=False) as f:
            f.write(content)
        temp = Path(f.name)
        temp.chmod(0o755)
        temp.replace(target)
        print('installed', target)


if __name__ == '__main__':
    install(Path(sys.prefix).resolve())
