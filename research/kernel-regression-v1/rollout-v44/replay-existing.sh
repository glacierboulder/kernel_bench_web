#!/bin/bash
# Requires the verified, read-only source and the one completed clean build.
set -euo pipefail
scratch=$1
repo=$2
image=$3
id=occt70-27431-b-416022a12ff2
source="$scratch/cache/sources/$id/source"
expected_commit=416022a12ff2315850442a0244f59d61888e17e0
expected_tree=d118091059dce09a56ee781c2fc7d3941b9439312e6444218c1ff93eda19a7bc
test "$(cat "$scratch/output/build.exit")" = 0
test ! -e "$scratch/output/replay.exit"
test ! -e "$scratch/output/common-six.json"
test ! -e "$scratch/output/specialist.json"
core="$repo/research/kernel-regression-v1"
isolated=(env -i PATH=/usr/bin:/bin bwrap --unshare-all --die-with-parent
 --ro-bind "$image/usr" /usr --ro-bind "$image/bin" /bin --ro-bind "$image/lib" /lib
 --ro-bind "$image/lib64" /lib64 --ro-bind "$image/etc" /etc --proc /proc --dev /dev --tmpfs /tmp
 --ro-bind "$scratch/build" /workspace/build --bind "$scratch/output" /workspace/output
 --ro-bind "$scratch/output" /build-proof
 --ro-bind "$source" /source --ro-bind "$scratch/output/source.json" /identity.json
 --ro-bind "$repo/backend/suite_driver.py" /suite_driver.py
 --ro-bind "$core/replay.py" /core/replay.py --ro-bind "$core/probe.cxx" /core/probe.cxx
 --ro-bind "$scratch/case-input" /case-input
 --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv TMPDIR /tmp --setenv LC_ALL C
 --setenv BENCH_CXX /usr/bin/g++ --setenv BENCH_TOOLCHAIN_NAME gcc
 --setenv LD_LIBRARY_PATH /workspace/build/lin64/gcc/lib --chdir /workspace/output)
"${isolated[@]}" /usr/bin/python3 -B /core/replay.py --include /workspace/build/include/opencascade \
 --lib /workspace/build/lin64/gcc/lib --out /workspace/output/common-six.json \
 --cxx /usr/bin/g++ --std c++17 --source-id "$id" --commit "$expected_commit" --tree "$expected_tree" \
 --toolchain occt70-27431-gcc13-o0-tcl86 --role clean-exact-build &
core_pid=$!
"${isolated[@]}" /usr/bin/python3 -B /case-input/run-checkpoints.py &
specialist_pid=$!
core_exit=0
specialist_exit=0
wait "$core_pid" || core_exit=$?
wait "$specialist_pid" || specialist_exit=$?
printf 'common=%s\nspecialist=%s\n' "$core_exit" "$specialist_exit" >"$scratch/output/replay.exit"
[[ "$core_exit" == 0 && "$specialist_exit" == 0 ]]
