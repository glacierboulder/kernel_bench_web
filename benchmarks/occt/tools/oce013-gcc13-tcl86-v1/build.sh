#!/usr/bin/env bash
set -euo pipefail
source_dir=$(realpath "$1")
build_dir=$(realpath -m "$2")
work="$build_dir/oce-compat"
mkdir -p "$work/source" "$work/include"
cp -a "$source_dir/." "$work/source/"
chmod -R u+w "$work/source"
printf '#include <locale.h>\n' > "$work/include/xlocale.h"
sed -i 's/\<fsqrt\>/oce_local_fsqrt/g' "$work/source/src/BOPTools/BOPTools_AlgoTools.cxx"
cmake -S "$work/source" -B "$work/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
 -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ -DOCE_DRAW=ON \
 -DOCE_WITH_FREEIMAGE=OFF -DOCE_WITH_GL2PS=OFF \
 "-DCMAKE_CXX_FLAGS=-I$work/include -Wno-narrowing -fno-delete-null-pointer-checks"
for attempt in 1 2 3 4 5; do
 if cmake --build "$work/build" --target DRAWEXE TKTopTest --parallel "${BENCH_COMPILER_JOBS:-2}" 2>&1 | tee "$work/build.log"; then
  break
 fi
 if [[ "$attempt" == 5 ]] || ! grep -q 'internal compiler error:' "$work/build.log"; then
  exit 1
 fi
done
mkdir -p "$build_dir/lin64/gcc/bin" "$build_dir/lin64/gcc/lib"
draw="$work/build/adm/cmake/DRAWEXE/DRAWEXE"
if [[ -x "$work/build/lin64/gcc/bin/DRAWEXE" ]]; then
 draw="$work/build/lin64/gcc/bin/DRAWEXE"
fi
test -x "$draw"
ln -srfn "$draw" "$build_dir/lin64/gcc/bin/DRAWEXE"
while IFS= read -r -d '' lib; do
 ln -srfn "$lib" "$build_dir/lin64/gcc/lib/$(basename "$lib")"
done < <(find "$work/build" -name '*.so*' -print0)
