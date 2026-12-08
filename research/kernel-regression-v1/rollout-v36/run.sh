#!/usr/bin/env bash
set -euo pipefail
issue=$1
case "$issue" in
  24905) source_id=occt73-24905-b-5ada54fb790c; specialist=annular-material ;;
  32701) source_id=occt77-32701-b-5614b1369a23; specialist=section-loop ;;
  *) exit 2 ;;
esac
root=$PWD
here="$root/research/kernel-regression-v1"
qualification="$root/qualification/m$issue-${2:?attempt}"
mkdir "$qualification"
export BENCH_DATA_DIR="$qualification/data" BENCH_WORK_DIR="$qualification/work"
export BENCH_CACHE_DIR="$root/cache" BENCHMARK_ROOT="$root/benchmarks/occt"
export BENCH_CONFIG="$qualification/settings.json"
export TMPDIR="$root/tmp" PYTHONDONTWRITEBYTECODE=1
export BENCH_PYTHON_PREFIX="$HOME/cad-bench-experiment/runtime/py311"
export BENCH_PYTHON="$BENCH_PYTHON_PREFIX/bin/python"
export BENCH_COMPILER_JOBS=2
printf '{"tools":{"bubblewrap":"%s"}}\n' "$here/rollout-v36/bwrap-gcc13" >"$BENCH_CONFIG"
rc=0
"$BENCH_PYTHON" -B -m backend.reevaluate --source-id "$source_id" \
    --suite-id "occt-$issue-$specialist-version-regression" --suite-version 1 \
    --patch "$here/rollout-v21/neutral.diff" >"$qualification/cli.json" 2>"$qualification/cli.stderr" || rc=$?
"$BENCH_PYTHON" -B "$here/rollout-v22/collect.py" "$qualification" "$qualification/receipts" || {
  [[ "$rc" != 0 ]] || rc=2
}
evaluation=("$qualification"/data/reevaluations/*/evaluation-workspace)
if [[ -d "${evaluation[0]}" && -d "$qualification/receipts" ]]; then
    for file in "${evaluation[0]}"/M"$issue"-*.brep "${evaluation[0]}"/locked-build-*.txt; do
        if [[ -f "$file" ]]; then cp "$file" "$qualification/receipts/"; fi
    done
    ( cd "$qualification/receipts"; sha256sum ./*.brep locked-build-*.txt ) \
        > "$qualification/receipts/run-artifact-sha256.txt" || true
fi
if [[ "$rc" == 0 ]]; then
    "$BENCH_PYTHON" -B -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["returncode"])' "$qualification/cli.json" || rc=$?
fi
printf '%s\n' "$rc" >"$qualification/exit"
exit "$rc"
