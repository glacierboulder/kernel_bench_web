#!/bin/bash
set -euo pipefail
scratch="$(cd "$(dirname "$0")" && pwd)"
image=/var/tmp/cad-boolean-screen30-20261118/image
helper="$HOME/cad-bench-experiment/rollout38.lb0mgUeB/benchmarks/occt/evaluation/cases/occt-single-v4-runtime-o0/run_eval.py"
source="$scratch/cache/sources/occt70-27431-b-416022a12ff2/source"
if env -i PATH=/usr/bin:/bin bwrap --unshare-all --die-with-parent \
 --ro-bind "$image/usr" /usr --ro-bind "$image/bin" /bin --ro-bind "$image/lib" /lib \
 --ro-bind "$image/lib64" /lib64 --ro-bind "$image/etc" /etc --proc /proc --dev /dev --tmpfs /tmp \
 --ro-bind "$helper" /run_eval.py --ro-bind "$source" /source --bind "$scratch" /workspace \
 --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv TMPDIR /tmp --setenv LC_ALL C \
 --setenv BENCH_CC gcc --setenv BENCH_CXX g++ --setenv BENCH_CMAKE cmake \
 --setenv BENCH_TOOLCHAIN_NAME gcc --setenv BENCH_COMPILER_JOBS 2 --chdir /workspace \
 python3 -B -c '
import hashlib, json, runpy, sys
from pathlib import Path
root = Path("/workspace")
result = runpy.run_path("/run_eval.py")["configure_and_build"](Path("/source"), root / "build")
(root / "output/build-receipt.json").write_text(json.dumps(result, indent=2)+"\n")
if (result.get("build") or {}).get("return_code") != 0:
    sys.exit(1)
libraries = root / "build/lin64/gcc/lib"
paths = [root / "build/CMakeCache.txt", *sorted(libraries.glob("libTK*.so"))]
with (root / "output/build-files.sha256").open("w") as stream:
    for path in paths:
        with path.open("rb") as source:
            stream.write(hashlib.file_digest(source,"sha256").hexdigest()+"  "+str(path.relative_to(root))+"\n")
'; then
  printf '0\n' >"$scratch/output/build.exit"
else
  status=$?
  printf '%s\n' "$status" >"$scratch/output/build.exit"
  exit "$status"
fi
