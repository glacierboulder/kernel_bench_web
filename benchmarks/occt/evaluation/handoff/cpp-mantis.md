# Mantis C++ geometry handoff

Select the linked suite version from the catalog. Each row has one original, two neighborhoods and one regression (60 required checkpoints in total). The JSON identifies the exact entry point, visibility, ordered libraries, argv inputs, output markers and timeout for **each** check. The checks compare geometry, not just process completion.

For M25237 and M28366, request **v3 for four checks** (v1 geometry) or **v4 for six checks** (all v2 geometry). The group defaults remain v1. Both handoff versions compile `.cxx` translation units; stage the suite's `support_files` too, including the sealed `.cpp` files those units include. Do not compile them a second time. BREP fixtures, v4 headers and reference data are resolved relative to the case directory, not passed as argv. The public Tcl/STEP materials are not the scored C++ entry points. M23612 and M33570 also retain their public and scored `.cpp` files alongside their `.cxx` entries.

| Mantis / suite | Original geometry | Neighborhoods | Healthy regression |
| --- | --- | --- | --- |
| [23214](../suites/occt-23214-suite/1.json) | Face/shell section: topology, validity and total edge length | Swap operands; translate together | Bounded planes: one edge of length 3 |
| [23612](../suites/occt-23612-suite/1.json) | Partial torus: validity, one toroidal face and its angular ranges | Larger radii; wider sweep | Trim with increasing endpoint heights |
| [23738](../suites/occt-23738-suite/1.json) | Fuse near-axial quadrics: topology, area and validity | Swap; translate | Intersecting cylinders: fused solid volume |
| [24060](../suites/occt-24060-suite/1.json) | General Fuse: unique corner vertex on a square face | Swap; translate | Vertex away from the face |
| [24286](../suites/occt-24286-suite/1.json) | Trimmed-face section: number of edges and vertices, length and validity | Swap; translate | Intersecting planar patches |
| [25163](../suites/occt-25163-suite/1.json) | Cylindrical patches: nonempty common face and expected area | Swap; translate | Overlapping planar rectangles |
| [25199](../suites/occt-25199-suite/1.json) | Fillet: edge tolerance, total area, face count and validity | Rotate; translate | Fillet on a box |
| [25237 v3](../suites/occt-25237-suite/3.json) | Common of curved edges: edge count and expected length in **both** orders | Translate; rotate | Separate edges: empty common |
| [25450](../suites/occt-25450-suite/1.json) | Difference of BREP shapes: retained boundary area | Box added to tool; box added to object | Box difference with area 400 |
| [25715](../suites/occt-25715-suite/1.json) | Oblique cylinder cut: topology counts, validity and volume | Rotate; translate | Separated cutter |
| [25820](../suites/occt-25820-suite/1.json) | Plane/revolved surface section: one short edge with two vertices | Two alternate plane cases | Two planar faces |
| [25828](../suites/occt-25828-suite/1.json) | Section of complex shapes: total length and validity | Rotate; translate | Two planar intersections of total length 20 |
| [25982](../suites/occt-25982-suite/1.json) | General Fuse: mirrored surface pieces, topology and area | Swap; translate | Disjoint mirrored rectangles |
| [28366 v3](../suites/occt-28366-suite/3.json) | Plane/fuselage common: valid single face, positive finite adaptive area, no warnings | Plane directions at 37 and 90 degrees | Box sections |
| [33570](../suites/occt-33570-suite/1.json) | Overlapping sphere difference: analytic volume, validity and topology | Translate; scale by two | Disjoint spheres |

## Optional checks

Each six-check suite below **replaces**, rather than supplements, the four-check selection for its issue. The version-regression suites each add one independent check. Selecting both extensions and both regressions gives 66 distinct checks across the 15 issues.

| Selection | What is added | Observed geometry signatures |
| --- | --- | --- |
| [M25237 v4](../suites/occt-25237-suite/4.json) | Tilted edges (neighborhood), overlapping subarcs (regression) | B: reverse tilted length `0.1048216976426592` instead of `0.1000017070944093`; overlapping half-length `0.05000085354720905` in both orders and `TEST_DONE`. B 2/6 fresh; F 6/6 in the [sealed v2 record](../provenance/common-25237-28366-v2/qualification.json). |
| [M28366 v4](../suites/occt-28366-suite/4.json) | Placed section (neighborhood), offset section (regression) | B: placed section `witnesses=642 wrong=382` and `warnings=1`; offset `wrong=0`, `warnings=0`, `TEST_DONE`. B 2/6 fresh; F 6/6 in the same sealed record. |
| [M23612 torus-trim v1](../suites/regression/occt-23612-version-regression/1.json) | Periodic parameter equivalence and trimmed torus bounds | Pass: `period pass`, `u-shift displaced`, `v-shift displaced`, `truncated truncated`, `TEST_DONE`. Deliberately swapping healthy and U-shift fixtures produced `healthy displaced`, `u-shift pass`, exit 1. |
| [M33570 disjoint-cut v1](../suites/regression/occt-33570-version-regression/1.json) | Disjoint sphere cut: mass, surface support and material location | Pass: `native pass`, `healthy pass`, `negative wrong_location`, `TEST_DONE`. Swapping healthy and negative fixtures produced `healthy wrong_location`, `negative pass`, exit 1. |

The two fixture-swap examples are fresh deliberate tests of the oracle, not evidence of an upstream defect. Both ran on `b8f597c6`; for M23612 this demonstrates packaging only.

## Reading a result

The registered runner compiles the single case with C++17 and the declared libraries from the issue's OCCT build. It runs the executable **in the case directory** with resolved inputs as separate, ordered argv entries. Preserve the layout of sibling support files, including fixture names. A pass requires exit 0, no timeout and every case-sensitive stdout_contains marker in the captured output. M25237 checks both orders: one pass=1 does not override a failing exit code.

Use the compile result, execution result and measured geometry together. A compile/link error, missing fixture, loader error, signal, timeout, or missing marker without a measured discrepancy is not a geometric rejection. A legacy checkpoint status of failed by itself does not distinguish these outcomes. Baseline failure below means a completed measurement outside the case's criteria; the control may pass on the same baseline.

## Original-check output examples

The table quotes selected fields, not complete stdout. B = defective baseline; F = positive reference. Where marked illustrative, a verdict string is taken from the executable, not an archived measurement. For M25237/M28366, the [raw evidence archive](../provenance/common-25237-28366-v2/raw-evidence.tar.gz) contains the original C++ check's output in `evidence/<number>/{B,F}/native.json`, key `original.result.output_tail`; v3 includes those same sealed sources.

| Mantis | Geometric failure (B) | Pass (F) | Evidence |
| --- | --- | --- | --- |
| 23214 | `length=3.5833936893959 valid=1 verdict=FAIL` | `length=2.9408571879641 valid=1 verdict=PASS` | [B](../provenance/occt23214/frozen-public-B.txt) / [F](../provenance/occt23214/frozen-public-F.txt) |
| 23612 | `verdict=fail` | `verdict=pass` | Illustrative stdout; [F summary](../provenance/geometry-928/offline-reference.json) |
| 23738 | `faces=2 shells=2` | `faces=6 shells=1` | [B](../provenance/occt23738/frozen-public-B.txt) / [F](../provenance/occt23738/frozen-public-F.txt) |
| 24060 | `vertices=5 coincident=2` | `vertices=4 coincident=1` | [B](../provenance/occt24060/cold-public-B.txt) / [F](../provenance/occt24060/cold-public-F.txt) |
| 24286 | `edges=3 vertices=4 length_mm=79.885527802753` | `edges=2 vertices=3 length_mm=72.422217828633` | [B](../provenance/occt24286/public-cold-B.txt) / [F](../provenance/occt24286/public-cold-F.txt) |
| 25163 | `vertices=0 edges=0 faces=0 shells=0 area=0` | `vertices=4 edges=4 faces=1 shells=1 area=3417.7118648226` | [B](../provenance/occt25163/cold-public-B.txt) / [F](../provenance/occt25163/cold-public-F.txt) |
| 25199 | `edge21_mm=310.821196000985` | `edge21_mm=1e-07` | [B](../provenance/occt25199/public-cold-B.txt) / [F](../provenance/occt25199/public-cold-F.txt) |
| 25237 | `swap=1 edges=1 length=0.104822 pass=0` | `swap=1 edges=1 length=0.100002 pass=1` | [B/F matrix](../provenance/common-25237-28366-v2/qualification.json); raw output above |
| 25450 | `area=1773.59641848921 expected=2471.48` | `area=2471.48255519881 expected=2471.48` | [B/F checkpoint record](../provenance/occt25450/frozen-all-checkpoints.json) |
| 25715 | `counts=6,8,6,4,1,1,0,1,27` | `counts=4,6,6,4,1,1,0,1,23` | [B/F checkpoint record](../provenance/occt25715/frozen-all-checkpoints.json) |
| 25820 | `edges=0 vertices=2 length=0` | `edges=1 vertices=2 length=2.4999999941836e-05` | [B](../provenance/occt25820/cold-public-B.txt) / [F](../provenance/occt25820/cold-public-F.txt) |
| 25828 | `length=261.261890488497 expected=264.314` | `length=264.046080105004 expected=264.314` | [B/F checkpoint record](../provenance/occt25828/frozen-all-checkpoints.json) |
| 25982 | `faces=1 shells=0 solids=0 area=152.61359154988` | `faces=2 shells=0 solids=0 area=306.2853422396` | [B](../provenance/occt25982/frozen-public-B.txt) / [F](../provenance/occt25982/frozen-public-F.txt) |
| 28366 | `ADAPTIVE_AREA 70354916.150485 WARN 1 VALID 1` | `ADAPTIVE_AREA 332402335.24762 WARN 0 VALID 1` | [B/F matrix](../provenance/common-25237-28366-v2/qualification.json); raw output above |
| 33570 | `verdict=fail` (illustrative) | `volume actual=266.557729127896 expected=266.557729137243`, `verdict=pass` | Fresh positive replay below; [archived F summary](../provenance/geometry-33570/offline-reference.json) |

## Native spot checks

On 2026-11-30 the registered C++ runner compiled and ran the M23214 suite against the cached issue-specific GCC builds: B (`a2d5ab2e`) passed the control alone, F (`989341c5`) passed all four. The original lengths agreed with the linked logs.

The frozen M25237 and M28366 v3 suites each passed their sole control on a clean build of their registered baseline (`b8f597c6`); v4 passed both regressions on the same build. Each original measurement agreed with the archived B example. On that build M33570 passed all four primary checks: its [locked baseline](../provenance/geometry-33570/recreate-locked-baseline.sh) is this revision with the one-line reference change reversed. M23612 also compiled and passed all four there, but its [accepted reference](../provenance/geometry-928/source.json) uses different blobs: this was a packaging smoke test only, not a new B/F qualification.

M23738, M24286, M25199, M25715 and M25982 were also freshly compiled and run from frozen case directories against the cached issue-specific B and F builds: 40 executions, with each B passing only its regression and each F passing all four. The original and transformed defects failed by measured predicates (exit 1), not build errors or timeouts. Unlisted primary suites rely on the linked historical records for their complete four-check matrices.

For M24060, M25163 and M25820 the cached standalone probes and controls still ran, although their original cold-build libraries were unavailable for a new compile. All 24 B/F measurements for the four geometric situations per issue agreed with the archived outcomes. M25820's diagnostic probe exits 0 even on B: the zero-edge, zero-length measurement, not its exit code, identifies the discrepancy. These probes are not a fresh frozen-suite run. M25450 and M25828 use archived evidence only.
