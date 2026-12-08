#!/usr/bin/env bash
# Capture read-only artifacts of our own active evaluator build before its temporary tree is cleaned.
set -euo pipefail
issue=$1
cmake_pid=$2
attempt=$3
root=$PWD
case "$issue" in 23178|27032) ;; *) exit 2 ;; esac
receipt="$root/qualification/m$issue-$attempt"
out="$receipt/core-output-complete"
mkdir "$out"
mapfile -d '' -t invocation <"/proc/$cmake_pid/cmdline"
if [[ "${invocation[0]}" == /mnt/lima-rosetta/rosetta ]]; then invocation=("${invocation[@]:1}"); fi
[[ "${invocation[0]}" == /usr/bin/cmake && "${invocation[1]}" == --build ]]
build_path="${invocation[2]}"
[[ "$build_path" == /tmp/manifest-suite-*/build ]]
namespace_build="/proc/$cmake_pid/root$build_path"
printf '%s\n' "$build_path" > "$out/build-path.txt"
modules=(TKernel TKMath TKG2d TKG3d TKGeomBase TKBRep TKGeomAlgo TKTopAlgo TKPrim TKShHealing TKBO)
until
    complete=yes
    for module in "${modules[@]}"; do
        if [[ ! -s "$namespace_build/lin64/gcc/lib/lib$module.so" ]]; then complete=no; break; fi
    done
    [[ "$complete" == yes ]]
do
    [[ -d "$namespace_build" ]] || exit 3
    sleep 2
done
cached="$receipt/core-build-complete"
mkdir -p "$cached/lib"
for module in "${modules[@]}"; do
    cp -L "$namespace_build/lin64/gcc/lib/lib$module.so" "$cached/lib/lib$module.so"
    # The ELF SONAME may include a major-version suffix.
    for alias in "$namespace_build/lin64/gcc/lib/lib$module.so."*; do
        if [[ -L "$alias" ]]; then
            ln -sfn "lib$module.so" "$cached/lib/${alias##*/}"
        fi
    done
done
headers="$namespace_build/include/opencascade"
if [[ ! -d "$headers" ]]; then headers="$namespace_build/inc"; fi
cp -LR "$headers" "$cached/include"
cp "$namespace_build/CMakeCache.txt" "$cached/CMakeCache.txt"
(cd "$cached"; sha256sum CMakeCache.txt lib/*.so) > "$out/copied-build-sha256.txt"
