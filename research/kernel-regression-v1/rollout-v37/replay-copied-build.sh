#!/usr/bin/env bash
# Replay the common probes on captured libraries with generated header paths preserved.
set -euo pipefail
issue=$1
attempt=$2
root=$PWD
case "$issue" in
    27274) source_id=occt70-27274-b-66d914e8ea22; toolchain=occt70-27274-gcc13-o0-tcl86 ;;
    30760) source_id=occt73-30760-b-9324aa2d0db7; toolchain=occt73-30760-gcc13-o0-tcl86 ;;
    *) exit 2 ;;
esac
receipt="$root/qualification/m$issue-$attempt"
capture="$receipt/core-output-complete"
cached="$receipt/core-build-complete"
source="$root/cache/sources/$source_id"
out="$receipt/core-replay"
build_path=$(cat "$capture/build-path.txt")
[[ "$build_path" == /tmp/manifest-suite-*/build ]]
test -s "$capture/copied-build-sha256.txt"
mkdir "$out"
image=/var/tmp/cad-boolean-screen30-20261118/image
read -r commit tree < <(python3 -c 'import json,sys; x=json.load(open(sys.argv[1])); print(x["commit"],x["tree_sha256"])' "$source/source.json")
env -i PATH=/usr/bin:/bin bwrap --unshare-all --die-with-parent \
    --ro-bind "$image/usr" /usr --ro-bind "$image/bin" /bin \
    --ro-bind "$image/lib" /lib --ro-bind "$image/lib64" /lib64 --ro-bind "$image/etc" /etc \
    --proc /proc --dev /dev --tmpfs /tmp --ro-bind "$cached" /build \
    --ro-bind "$source/source" "${build_path%/build}/source" \
    --ro-bind "$root/research/kernel-regression-v1" /inputs --bind "$out" /out \
    --chdir /out --setenv HOME /tmp --setenv LC_ALL C \
    python3 -B /inputs/replay.py --include /build/include --lib /build/lib --out /out/common-six.json \
    --cxx /usr/bin/g++ --std c++17 --source-id "$source_id" --commit "$commit" --tree "$tree" \
    --toolchain "$toolchain" --role neutral-formal-build
