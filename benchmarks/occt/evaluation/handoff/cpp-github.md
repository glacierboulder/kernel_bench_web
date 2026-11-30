# GitHub C++ geometry checks

Evaluator-side index. The first link in each row is the group-pinned suite at version 1.
An **extra** link is a separately registered version-regression suite, not another checkpoint in the default run.
The 14 primary suites contain 56 checkpoints; the seven extras each contain one. GH-1163 is reporting-only below.

## How to read a checkpoint

The linked manifests give the exact `case` (.cxx translation unit), ordered `runner_options.libraries`, ordered
`runner_options.inputs` and required `runner_options.stdout_contains` for **each** checkpoint.
`[]` means the geometry is built in the program, without positional file arguments. Small primary entry points
include the original accepted .cpp programs, listed in `support_files` so they are also present in a frozen
export. Compile the entry only; do not separately link the included implementation. Extra suites keep their
existing .cxx sources and geometry controls.

The [runner](../../../../backend/suite_driver.py) compiles C++17 against the selected OCCT build, passes the
resolved input paths as separate arguments in manifest order, then checks the captured output tail. Passing
requires **exit 0, no timeout, and every declared marker**. A negative control can pass by correctly rejecting
a deliberately wrong shape. For GH-1371, GH-1701 and GH-1702 an explicit refusal to return defective geometry
is acceptable for the original case; it does not establish that a good fillet was constructed.

## Evidence by issue

Except where noted, failures are fresh, completed original checks with exit 1 on the cached GCC baseline
(OCCT `b8f597c677811d1f9f4d8a97f5ae2825c0353a42`). Native rows used the frozen .cxx entries and declared
arguments, not the public reproduction programs. Output is excerpted; successful controls are named expressly.
Archived passing examples quote the original checkpoint's local `evaluation.raw.json` stdout (exit 0); the
short run identifiers distinguish them from this handoff's fresh replays. The linked public reference records
give whole-suite totals rather than raw stdout. No archived result is presented as a fresh run.

| Issue / suite | Geometry and primary input | Passing example | Failing example |
| --- | --- | --- | --- |
| [1177](../suites/single/occt-github-1177/1.json) / [extra](../suites/regression/occt-github-1177-version-regression/1.json) | Opposed fillets meet; profile parameters | original: `cylinders=2 remaining=0`, `pass=1` + `TEST_DONE` on cached GH-1177 build | Illustrative only: `5,5 done=0`, exit 1, no `TEST_DONE` |
| [1371](../suites/single/occt-github-1371/1.json) / [extra](../suites/regression/occt-github-1371-version-regression/1.json) | Closed spline rim; radius file | patched library: `closed B-spline rim: Build not done` + `TEST_DONE` (healthy controls valid) | `BRepCheck=INVALID selfInterference=FAULTY`, `selfIntersect=3 tooSmallEdge=8 other=1` |
| [1501](../suites/occt-github-1501-suite/1.json) / [extra](../suites/regression/occt-github-1501-version-regression/1.json) | Periodic spine fillet continuity; no arguments | `verdict=pass`; run `f2a469fbbaecc362`, [reference, 6/6](../provenance/geometry-1501/offline-reference.json) | `(countC0BSplineFaces(aResult))==(0)` failed; `verdict=fail` |
| [1550](../suites/occt-github-1550-suite/1.json) / [extra](../suites/regression/occt-github-1550-tangents-version-regression/1.json) | Coons boundary interpolation; no arguments | `verdict=pass`; run `73bf09f30566ce4e`, [reference, 4/4](../provenance/geometry-1550/offline-reference.json) | boundary sample `(3., 7.)` did not match the expected point; `verdict=fail` |
| [1587](../suites/occt-github-1587-suite/1.json) | Centroidal inertia; no arguments | `I11: actual=40 expected=40`, `verdict=pass`; run `3e6786f8ce62c1d5`, [reference, 4/4](../provenance/geometry-1587/offline-reference.json) | `I11: actual=160 expected=40`; `verdict=fail` |
| [1601](../suites/occt-github-1601-suite/1.json) | Properties about an offset plane; no arguments | `GK mass: actual=11.999999999999996 expected=12`, `verdict=pass`; run `6902468f8566a5af`, [reference, 4/4](../provenance/geometry-1601/offline-reference.json) | `GK mass: actual=36 expected=12`; `verdict=fail` |
| [1610](../suites/occt-github-1610-suite/1.json) | Fuse helical tubes; no arguments | patched: `solids=1 overlapRemoved=14.398312`, `verdict=pass` | `solids=2 overlapRemoved=0.000105`, `verdict=geometry_fail` |
| [1634-singularity](../suites/occt-github-1634-singularity-suite/1.json) | Collapsed surface boundary; no arguments | `UV=(0.375,0) expected=(0.375,0) residual=0`, `verdict=pass`; run `912ed21a7d7306b9`, [reference, 4/4](../provenance/geometry-1634-singularity/offline-reference.json) | U returned 0.27325832227192431 instead of 0.375 despite zero residual; `verdict=fail` |
| [1644-offset-plane](../suites/occt-github-1644-offset-plane-suite/1.json) | Directed UV normal; no arguments | `native error=3.1401849173675503e-16 equivalent error=3.1401849173675503e-16`, `verdict=pass`; run `9fe76e35713dddd5`, [reference, 4/4](../provenance/geometry-1644-offset-plane/offline-reference.json) | `native error=0.50000000000000022 equivalent error=0.50000000000000022`; `verdict=fail` |
| [1644-offset2d](../suites/occt-github-1644-offset2d-suite/1.json) | Periodic 2D trim; no arguments | `domain=[8.25,9.75] expected=[8.25,9.75]`, `verdict=pass`; run `a1b95e42cb6d2701`, [reference, 4/4](../provenance/geometry-1644-offset2d/offline-reference.json) | `domain=[1.9668146928204138,3.4668146928204138] expected=[8.25,9.75]`; `verdict=fail` |
| [1644-offset3d](../suites/occt-github-1644-offset3d-suite/1.json) | 3D offset derivatives; no arguments | `EvalD3 D2.X=-3 EvalD2 D2.X=-3 expected=-3`, `verdict=pass`; run `2945045af5406486`, [reference, 4/4](../provenance/geometry-1644-offset3d/offline-reference.json) | `EvalD3 D2.X=-1.5 EvalD2 D2.X=-3 expected=-3`; `verdict=fail` |
| [1701](../suites/single/occt-github-1701/1.json) / [extra](../suites/regression/occt-github-1701-version-regression/1.json) | Vertex tolerance and downstream cut; BREP then parameters | smaller-radius control: `cut_valid=1 removed=99.999999973` + `TEST_DONE` | original: `tol=4.82660878515`, `cut_valid=0 removed=197.958737892` |
| [1702](../suites/single/occt-github-1702/1.json) / [extra](../suites/regression/occt-github-1702-version-regression/1.json) | Fillet wire validity; BREP then parameters | line-only control: `valid=1`, `faults=0` + `TEST_DONE` | original: `valid=0`, `faults=5` |
| [1738](../suites/single/occt-github-1738/1.json) / [extra](../suites/regression/occt-github-1738-edge8-version-regression/1.json) | Fillet end intersections; BREP then parameters | patched library: `tol=1e-06`, `faults=0` + `TEST_DONE` | `tol=93.1450481867`, `faults=63` |

GH-1610 also has an [archived baseline/patched pair](../provenance/geometry-1610/catalog-replay.json) for the
same geometry. The fresh GH-1610 pair used its cached unmodified and patched builds; GH-1371 and GH-1738
used the same base with their respective cached patched TKFillet library. These were cached-library checks,
not clean kernel rebuilds. GH-1177 used a different cached build: its original and gap control passed, but the
binary's B/F identity was not established. The GH-1177 failure text above shows the source's rejection format,
not a claimed observed baseline failure.

## Optional regression evidence

Each receipt below records a passing checkpoint (exit 0, `TEST_DONE`). The two columns quote stdout
substrings from that same execution. A correctly rejected negative control is part of a pass, not a failed
checkpoint. The linked suite manifests above contain the rest of the required markers.

| Issue / archived receipt | Healthy shape | Deliberately wrong shape |
| --- | --- | --- |
| [1177](../../../../research/kernel-regression-v1/rollout-v26/receipts/formal/driver.json) | `CONTROL native exists=1 width_ok=1 center_ok=1 endpoints_ok=1` | `CONTROL shifted exists=1 width_ok=1 center_ok=0 endpoints_ok=0` |
| [1371](../../../../research/kernel-regression-v1/rollout-v20/receipts/special-rim/final/checkpoint-1.json) | `native pass` | `wrong-rim wrong_rim` |
| [1501](../../../../research/kernel-regression-v1/rollout-v27/receipts/formal-specialist/driver.json) | `CONTROL cylinder-top native healthy=1 material=96` | `CONTROL cylinder-top opposite rejected=1` |
| [1550](../../../../research/kernel-regression-v1/rollout-v33/receipts/formal/driver.json) | `CONTROL rectangle native good_u=25 good_v=25` | `CONTROL rectangle swap good_u=0 good_v=0` |
| [1701](../../../../research/kernel-regression-v1/rollout-v24/receipts/formal/driver.json) | `CONTROL native fillet_errors=0 target_faces=1 alternate_faces=0` | `CONTROL wrong-cut fillet_errors=0 target_faces=1 alternate_faces=0 cut_errors=37` |
| [1702](../../../../research/kernel-regression-v1/rollout-v23/receipts/formal/driver.json) | `CONTROL native changed_side=-1 wrong_target=0 fixed=8` | `CONTROL wrong-edge changed_side=1 wrong_target=10 fixed=8` |
| [1738](../../../../research/kernel-regression-v1/rollout-v32/receipts/formal/driver.json) | `VERDICT live PASS` | `VERDICT wrong-edge FAIL` |

## When failure is not geometry

- `phase=compile`: inspect compiler/linker output. No geometric predicate ran.
- A missing declared input fails path resolution before the executable is invoked; an unreadable or malformed
  input can instead give a program-specific nonzero exit. Neither is evidence against the geometry.
- A timeout, signal or loader error is an execution failure. Exit 0 with a missing marker is an oracle-contract
  failure. The legacy C++ supervisor can report several of these as `failed`; inspect phase, return code,
  timeout flag and diagnostics before attributing a geometric regression.
- A completed measurement inconsistent with the expected value, such as GH-1610's two solids instead of one,
  establishes a geometric failure. `passed=false` by itself does not.

**GH-1163 (reporting only).** The archived verification report records a process crash on the defective
baseline and passing reference checkpoints. Sanitized reporting examples (not verbatim logs):
`PASS: exit 0; stdout: TEST_DONE` versus `RUNTIME FAILURE: abnormal process exit; no completed TEST_DONE marker`.
The latter is not a completed geometric verdict. The original source is unmodified. No trigger or runnable
handoff artifact is provided here, and this issue was not executed.
