set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-31835 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(r_maxtol) {1.002e-07 1e-06 number}
plane p1 -200 0 12.693529428901501 1 -9.9999999999999998e-13 0
pcylinder c1 p1 100 400
plane p2 0 0 -187.30647057109849 0 0 1
pcylinder c2 p2 100 400
set target [kf_run bcommon r c1 c2]
kf_measure r_volume volume r
regexp {Tolerance MAX=([-0-9.+eE]+)} [tolerance r] -> t_r
kf_observe r_maxtol r $t_r

::single20::finish
