set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-31850-default 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vol) {37939.8 2 number}
set ::expected(valid) {true 0 bool}
set ::expected(solids) {3 0 number}

restore $::aug_inputs/public/inputs/bug31850.brep s
explode s
trotate s_1 0 0 0 0 1 0 45
trotate s_2 0 0 0 0 1 0 45
kf_run_script r {s_1 s_2} {bclearobjects; bcleartools; baddobjects s_1; baddtools s_2; bfillds; bbuild r}
kf_measure vol volume r
kf_measure valid valid_shape r
kf_measure solids count r solid

::single20::finish
