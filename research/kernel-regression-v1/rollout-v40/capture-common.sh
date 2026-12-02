#!/usr/bin/env bash
# Track the build descended from the corresponding local formal runner.
set -euo pipefail
issue=$1
attempt=$2
parent=$3
root=$PWD
qual="$root/qualification/m$issue-$attempt"
here="$root/research/kernel-regression-v1/rollout-v40"

find_cmake() {
    local parent=$1 child
    local -a invocation
    for child in $(cat "/proc/$parent/task/$parent/children" 2>/dev/null); do
        mapfile -d '' -t invocation < "/proc/$child/cmdline" 2>/dev/null || continue
        if [[ "${invocation[0]:-}" == /mnt/lima-rosetta/rosetta ]]; then invocation=("${invocation[@]:1}"); fi
        if [[ "${invocation[0]:-}" == /usr/bin/cmake && "${invocation[1]:-}" == --build ]]; then
            printf '%s\n' "$child"
            return 0
        fi
        find_cmake "$child" && return 0
    done
    return 1
}

while kill -0 "$parent" 2>/dev/null; do
    if pid=$(find_cmake "$parent"); then
        bash "$here/reuse-build.sh" "$issue" "$pid" "$attempt"
        exec bash "$here/replay-copied-build.sh" "$issue" "$attempt"
    fi
    [[ ! -f "$qual/exit" ]] || break
    sleep 2
done
exit 3
