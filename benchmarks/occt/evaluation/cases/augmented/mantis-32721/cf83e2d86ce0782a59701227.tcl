set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-32721 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] cf83e2d86ce0782a59701227 tests]
set ::expected(faces) {8 0 number}
set ::expected(volume) {406.357 0.001 number}
set ::expected(valid) {true 0 bool}
restore $::aug_tests/bug32721.brep prism
pcone cone 6 0 10
trotate cone 0 0 0 0 0 1 90
trotate prism 0 0 0 0 0 1 90
ttranslate cone 13 -7 5
ttranslate prism 13 -7 5
kf_run bfuse r cone prism
kf_measure faces count r face
kf_measure volume volume r
kf_measure valid valid_shape r

::single20::finish
