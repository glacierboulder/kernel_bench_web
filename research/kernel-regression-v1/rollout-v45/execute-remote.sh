#!/bin/bash
set -euo pipefail
scratch=$1
repo=$2
image=$3
id=occt71-28492-b-176a7959209e
commit=176a7959209e938a9b57a6eb900f4a5488829e43
tree=32df374b44fcc8ac207c773605812369623c3228bee4b422d5843bbbec4dc89c
source="$scratch/cache/sources/$id/source"
core="$repo/research/kernel-regression-v1"
entry="$scratch/entry-check"
out="$entry/workspace/output"
test "$(cat "$scratch/output/build.exit")" = 0
test ! -e "$out"
test ! -e "$scratch/output/common-six.json"
sandbox=(env -i PATH=/usr/bin:/bin bwrap --unshare-all --die-with-parent
 --ro-bind "$image/usr" /usr --ro-bind "$image/bin" /bin --ro-bind "$image/lib" /lib
 --ro-bind "$image/lib64" /lib64 --ro-bind "$image/etc" /etc --proc /proc --dev /dev --tmpfs /tmp
 --ro-bind "$source" /source
 --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv TMPDIR /tmp --setenv LC_ALL C
 --setenv BENCH_CXX /usr/bin/g++ --setenv BENCH_TOOLCHAIN_NAME gcc
 --setenv LD_LIBRARY_PATH /workspace/build/lin64/gcc/lib)
"${sandbox[@]}" --ro-bind "$scratch/build" /workspace/build --bind "$scratch/output" /workspace/output --ro-bind "$core/replay.py" /core/replay.py \
 --ro-bind "$core/probe.cxx" /core/probe.cxx --chdir /workspace/output \
 /usr/bin/python3 -B /core/replay.py --include /workspace/build/include/opencascade \
 --lib /workspace/build/lin64/gcc/lib --out /workspace/output/common-six.json --cxx /usr/bin/g++ \
 --std c++17 --source-id "$id" --commit "$commit" --tree "$tree" --toolchain occt71-28492-gcc13-o0-tcl86 \
 --role clean-exact-build &
core_pid=$!
"${sandbox[@]}" --bind "$entry/workspace" /workspace --ro-bind "$scratch/build" /workspace/build \
 --ro-bind "$scratch/output" /build-proof --ro-bind "$scratch/output/source.json" /identity.json \
 --ro-bind "$entry/case-input" /case-input --ro-bind "$repo/backend/suite_driver.py" /suite_driver.py \
 --chdir /workspace /usr/bin/python3 -B /case-input/run-checkpoints.py &
specialist_pid=$!
core_exit=0
specialist_exit=0
wait "$core_pid" || core_exit=$?
wait "$specialist_pid" || specialist_exit=$?
printf 'common=%s\nspecialist=%s\n' "$core_exit" "$specialist_exit" >"$scratch/output/replay.exit"
[[ "$core_exit" == 0 && "$specialist_exit" == 0 ]]
printf 'output_directory_before_probe=absent\noutput_directory_after_probe=present\n' >"$out/entry-layout.txt"
python3 -B - "$scratch" <<'PY'
from pathlib import Path
import hashlib
import json
import sys
root=Path(sys.argv[1])
out=root/"output"
entry=root/"entry-check"
art=entry/"workspace/output"
read=lambda p: json.loads(p.read_text())
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sp=read(art/"specialist.json")
core=read(out/"common-six.json")
source=read(out/"source.json")
libs={Path(name).name: fingerprint for fingerprint,name in
      (line.split(maxsplit=1) for line in (out/"build-files.sha256").read_text().splitlines())}
assert source == sp["source"] and source["source_id"] == core["source_id"]
assert source["commit"] == core["baseline_commit"] and source["tree_sha256"] == core["baseline_tree_sha256"]
assert sp["checkpoint"]["status"] == "passed" and sp["build_files_sha256"] == sha(out/"build-files.sha256")
assert sp["build_receipt_sha256"] == sha(out/"build-receipt.json")
assert sp["suite_sha256"] == sha(entry/"case-input/suite.json")
assert sp["case_sha256"] == sha(entry/"case-input"/sp["checkpoint"]["case"])
assert core["status"] == "PASS" and len(core["cases"]) == 6
names=sp["artifacts_sha256"]
assert len(names)==6 and all(sha(art/name)==digest for name,digest in names.items())
assert all(c["geometry"]["status"]=="PASS" and c["expected_fault_rejected"] for c in core["cases"].values())
linked=sp["linked_libraries_sha256"]
assert linked and all(core["kernel_libraries_sha256"].get(k)==v for k,v in linked.items())
assert all(libs[name.split(".so")[0]+".so"]==digest
           for name,digest in core["kernel_libraries_sha256"].items())
evidence = ["output/"+n for n in ("source.json","git-tree.txt","toolchain.json","build-receipt.json",
                                  "build-files.sha256","build.exit","replay.exit","common-six.json")]
evidence += ["entry-check/workspace/output/"+n for n in ("entry-layout.txt","specialist.json",*sorted(names))]
verification={"scope":"regular bounded planar Section only","source_id":source["source_id"],
              "build_fingerprints_verified":len(core["kernel_libraries_sha256"]),
              "specialist_fingerprints_verified":len(linked),"brep_hashes_verified":len(names),
              "files_sha256":{name:sha(root/name) for name in evidence}}
(out/"evidence-index.json").write_text(json.dumps(verification,indent=2)+"\n")
print("Archive retained on server. BREP hashes matched:",len(names))
print("Same-build library fingerprints matched:",len(linked),"specialist;",len(core["kernel_libraries_sha256"]),"common")
PY
