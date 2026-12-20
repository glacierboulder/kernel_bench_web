set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27274 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(solids) {1 0 number}
set ::expected(faces) {4 0 number}
set ::expected(edges) {5 0 number}
set ::expected(vertices) {3 0 number}
set ::expected(area) {31996.1 0.2 number}
set ::expected(valid) {true 0 bool}
pload MODELING
pcylinder b1 50.0 145.0
tcopy b1 b2
trotate b2 0 0 0 1 0 0 45.0
kf_run bcommon result b1 b2
kf_measure solids count result solid
kf_measure faces count result face
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure area area result
kf_measure valid valid_shape result

::single20::finish
