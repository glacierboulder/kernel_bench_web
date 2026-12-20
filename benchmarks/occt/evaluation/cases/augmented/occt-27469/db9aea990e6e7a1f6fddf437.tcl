set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27469 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(common_edges) {0 0 number}
set ::expected(common_length) {0 1e-06 number}
pload MODELING
beziercurve c 25 0.0 0 0.0 1.0 0 0.0 2.0 0 0.0 3.0 0 0.0 4.0 0 0.0 5.0 0 0.0 6.0 0 0.0 7.0 0 0.0 8.0 0 0.0 9.0 0 0.0 10.0 0 0.0 11.0 0 0.0 12.0 0 0.0 13.0 0 0.0 14.0 0 0.0 15.0 0 0.0 16.0 0 0.0 17.0 0 0.0 18.0 0 0.0 19.0 0 0.0 20.0 0 0.0 21.0 0 0.0 22.0 0 0.0 23.0 0 0.1 24.0 0 0.0
mkedge lifted c
plane p 0 0 0 0 0 1
mkface sheet p -5 30 -5 5
trotate lifted 0 0 0 1 0 0 30
trotate sheet 0 0 0 1 0 0 30
kf_run bcommon result lifted sheet
kf_measure common_edges count result edge
kf_measure common_length length result

::single20::finish
