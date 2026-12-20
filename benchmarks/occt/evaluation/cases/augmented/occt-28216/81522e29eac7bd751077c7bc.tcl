set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28216 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid_shape) {true 0 bool}
set ::expected(face_count) {1 0 number}
set ::expected(edge_count) {4 0 number}
set ::expected(vertex_count) {4 0 number}
set ::expected(area) {1.9998 0.001 number}

restore $::aug_inputs/public/bug28216_initSurf.brep first
restore $::aug_inputs/public/bug28216_solid.brep second
kf_run_script result {first second} {
tscale first 0 0 0 0.25
tscale second 0 0 0 0.25
bop first second; bopcommon result
}
kf_measure valid_shape valid_shape result
kf_measure face_count count result face
kf_measure edge_count count result edge
kf_measure vertex_count count result vertex
kf_measure area area result

::single20::finish
