set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24097 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(length) {0.125056 1e-06 number}
set ::expected(vertices) {2 0 number}
set ::expected(edges) {1 0 number}
set ::expected(valid) {true 0 bool}
restore $::aug_inputs/public/bug24097_face1.brep first
restore $::aug_inputs/public/bug24097_face2.brep second
kf_run_script result {first second} {
tmirror first 0 0 0 1 0 0
tmirror second 0 0 0 1 0 0
bsection result first second
}
kf_measure length length result
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure valid valid_shape result

::single20::finish
