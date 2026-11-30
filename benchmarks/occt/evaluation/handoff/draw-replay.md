# DRAW checkpoint format parity

Native Linux DRAW replay, 2026-11-30. Each of 28 checkpoints ran four times:
the pre-handoff case from `6a4145a106f8a7eae31722cd6cfaa5656ae36e1b` and
the named-assertion case, each on the historical baseline (B) and the later
authoring reference (F). The geometry inputs within each pair were identical.
All **56/56 paired verdicts agreed** across 112 native invocations.

| Issue | B: checks rejected by both formats | B: checks accepted by both | F accepted by both | Failing B assertion IDs |
| --- | --- | --- | --- | --- |
| 29028 | original, rotate, shift | regression | 4/4 | edge_count |
| 24811 | original, rotate, shift | regression | 4/4 | edge_count, part_count |
| 25242 | original, mirror, shift | overlap | 4/4 | solid_count, result_volume, center_x |
| 25385 | original, rotate, shift | regression | 4/4 | edge_count, section_length, tolerance_inflation |
| 25781 | original, rotate, shift | regression | 4/4 | fusion_valid, solid_count, fusion_volume |
| 25952-bopcurves | original, rotate, shift | regression | 4/4 | curve_count, curve_length, support_b1, support_b2 |
| 31850-default | default-options, rotate | shift, regression | 4/4 | measure_r1, measure_r3, measure_rgf |

The new protocol emitted all 314 expected assertion events (157 per runtime).
Each of the 56 named executions produced one completion sentinel and a
consistent summary, without missing, duplicate or unexpected IDs. B yielded
20 geometry failures and eight geometry passes; F yielded 28 geometry passes.
No execution timed out. In particular the translated 31850 case still passes
on B; only its original and rotated placements separate B from F.

## Runner and verdicts

Both formats ran through `backend/runtime/public_draw.py` with the corresponding
suite's `case_timeout_seconds` as the wall and CPU limit, the build's own DRAW
plugins and resources, and the real Tcl 8.6 initialization script.
The old cases do not implement the named protocol: their pass requires one
standalone `TEST_DONE` and no Tcl/OCCT error, timeout or nonzero process exit.
The baseline rejects printed a caught Tcl error before the completion marker;
all process return codes, including these rejects, were zero. For new cases,
`backend/runtime/assertion_oracle.py` validated the runner JSON with the
checkpoint's registered IDs and classified completed failures. No heuristic
translates a bare old-format marker into a new-format pass.

To repeat an individual observation on Linux, set `BUILD`, `DRAW_RESOURCES`,
`CASE_DIR`, `SCRIPT` and `SECONDS_LIMIT` for the chosen build and checkpoint;
use the same build and inputs for both case versions:

```sh
python3 backend/runtime/public_draw.py --build-dir "$BUILD" --resource-dir "$DRAW_RESOURCES" \
  --case-dir "$CASE_DIR" --script "$SCRIPT" --timeout-seconds "$SECONDS_LIMIT" \
  --cpu-limit-seconds "$SECONDS_LIMIT"
```

## Runtime identity

B used the retained GCC build of the cached OCE 0.13 authoring baseline, not
the separate development build used to experiment on issue 24161. The cache
receipt identifies commit `5434272be3eecaf06f0921f8fa4f1a6df7672033`
and source-tree SHA-256 `f87a2533d98b8816ac2820b9ba0e4a2eb791c1467ef422c41348c1fe3d2ad6ec`.
F used the retained Linux authoring reference, documented in the 20261114
issue packages as the later derived commit `9dd2d67c21767c7198a7e0b474f6c464fcd39b15`.
The configure and build log SHA-256 values match the archived
`mantis-25242/evidence/linux` records. This identifies the retained build by
provenance; this replay did not rebuild either runtime from source, certify a
bit-for-bit toolchain match, identify the first upstream fix, or exercise the
full worker queue. No distribution OCCT build was substituted.

## Frozen builder check

Named DRAW checks previously selected the generic OCCT builder automatically.
On the verified OCE source its version check rejected OCCT 6.6 before CMake.
The OCE profile now opts to keep its locked solver-side `build.sh` and
supervisor-side `run_eval.py`; the common named DRAW oracle is still installed.
A fresh M29028 snapshot was verified against the cached source, including
byte-for-byte checks of both builders in frozen and direct evaluator setup.
Two further native runs of the original checkpoint through the frozen
supervisor returned `geometry_fail` (B, only `edge_count`) and `geometry_pass`
(F), with `oracle_ran=true` for both. These checks used the retained binaries;
they were separate from the 112-run matrix and did not perform a cold build.

| Executed artifact (SHA-256) | B | F |
| --- | --- | --- |
| DRAWEXE | `7f88c0880935bf11a9376d693af1a29ff4f3b50b5a1a902b4b8e8d5692e72aff` | `31ef8e07758007b4e169fa9be81f534f05b451c43e0256bed6fa06f79acb64c8` |
| libTKBO | `2b110a3b5645840b0cc125d2d30db75023427a16c562b3db155b021693643850` | `1d7f0fd0da2e5bc0035ae11981ae342144df363f8f7a6e263e605ab4ba9cf347` |
| libTKGeomAlgo | `6f10fa308158d1461815b45f69589ef3ed9ef7bd2b910ffe466a36eefc2415c1` | `e1538550dea32c8e25dc3c3bdb6d25af12cf550199554e6182d36a0d0ca73e83` |
