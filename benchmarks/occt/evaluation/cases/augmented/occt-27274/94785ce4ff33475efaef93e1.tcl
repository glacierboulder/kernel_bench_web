set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27274 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(solids) {3 0 number}
set ::expected(faces) {10 0 number}
set ::expected(edges) {11 0 number}
set ::expected(vertices) {5 0 number}
set ::expected(area) {618073 3 number}
set ::expected(valid) {true 0 bool}
pload MODELING
pcylinder b1 100.0 290.0
tcopy b1 b2
trotate b2 0 0 0 1 0 0 45.0
kf_run_script result {b1 b2} {
    bclearobjects
    bcleartools
    baddobjects b1
    baddtools b2
    bfillds
    bbuild result
}
kf_measure solids count result solid
kf_measure faces count result face
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure area area result
kf_measure valid valid_shape result

::single20::finish
