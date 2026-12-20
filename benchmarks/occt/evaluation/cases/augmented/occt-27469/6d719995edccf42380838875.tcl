set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27469 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(common_edges) {0 0 number}
set ::expected(common_length) {0 1e-06 number}
pload MODELING
beziercurve c 25 0.0 0 0.0 0.5 0 0.0 1.0 0 0.0 1.5 0 0.0 2.0 0 0.0 2.5 0 0.0 3.0 0 0.0 3.5 0 0.0 4.0 0 0.0 4.5 0 0.0 5.0 0 0.0 5.5 0 0.0 6.0 0 0.0 6.5 0 0.0 7.0 0 0.0 7.5 0 0.0 8.0 0 0.0 8.5 0 0.0 9.0 0 0.0 9.5 0 0.0 10.0 0 0.0 10.5 0 0.0 11.0 0 0.0 11.5 0 0.1 12.0 0 0.0
mkedge lifted c
plane p 0 0 0 0 0 1
mkface sheet p -5 30 -5 5
kf_run bcommon result lifted sheet
kf_measure common_edges count result edge
kf_measure common_length length result

::single20::finish
