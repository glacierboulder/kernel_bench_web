set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-32721 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] 85468f871d8f53af60b029d3 tests]
set ::expected(faces) {8 0 number}
set ::expected(volume) {50.7945 0.01 number}
set ::expected(valid) {true 0 bool}
restore $::aug_tests/bug32721.brep prism
pcone cone 3 0 5
tscale prism 0 0 0 0.5
kf_run bfuse r cone prism
kf_measure faces count r face
kf_measure volume volume r
kf_measure valid valid_shape r

::single20::finish
