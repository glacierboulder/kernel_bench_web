set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-31850-default 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vol) {34951.1 2 number}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/inputs/bug31850.brep s
explode s
trotate s_1 0 0 0 1 0 0 10
trotate s_2 0 0 0 1 0 0 10
kf_run_script r {s_1 s_2} {bcut r s_2 s_1}
kf_measure vol volume r
kf_measure valid valid_shape r

::single20::finish
