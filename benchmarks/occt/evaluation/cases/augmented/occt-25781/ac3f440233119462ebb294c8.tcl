set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25781 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] ac3f440233119462ebb294c8 tests]
set ::expected(fusion_valid) {true 0 bool}
set ::expected(solid_count) {2 0 number}
set ::expected(volume) {9848.753457640856 0.2 number}
pload MODELING
restore $::aug_tests/shared-1.draw Cylinder
restore $::aug_tests/shared-2.draw Torus
kf_run bfuse Fusion Cylinder Torus
kf_measure fusion_valid valid_shape Fusion
kf_measure solid_count count Fusion solid
kf_measure volume volume Fusion

::single20::finish
