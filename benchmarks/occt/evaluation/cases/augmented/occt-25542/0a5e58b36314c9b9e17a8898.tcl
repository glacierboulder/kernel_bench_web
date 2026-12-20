set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25542 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid_shape) {true 0 bool}
set ::expected(solids) {1 0 number}
set ::expected(faces) {3 0 number}
set ::expected(area) {27805.6 0.5 number}
set ::expected(volume) {203254 5 number}
restore $::aug_inputs/public/bug25542_cylinder.brep first
restore $::aug_inputs/public/bug25542_cone.brep second
tscale first 0 0 0 2
tscale second 0 0 0 2
kf_run_script result {first second} {bop first second; bopcommon result}
kf_measure valid_shape valid_shape result
kf_measure solids count result solid
kf_measure faces count result face
kf_measure area area result
kf_measure volume volume result

::single20::finish
