set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-31470 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(tol_ok) {true 0 bool}
set ::expected(valid) {true 0 bool}
set ::expected(faces) {3 0 number}

plane pln 51.899912462 99.996691888 62.33204004
psphere outer pln 20
psphere inner pln 10
bcut shell outer inner
box bx 100 100 100
kf_run bcommon result bx shell
set tol [checkmaxtol result]
kf_observe maxtol result $tol
kf_observe tol_ok result [expr {$tol <= 2.e-7 ? "true" : "false"}]
kf_measure faces count result face
kf_measure valid valid_shape result
kf_measure volume volume result

::single20::finish
