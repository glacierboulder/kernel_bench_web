set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28195 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] a3d7f54eb0ec9a8e6f3f1582 public]
set ::expected(valid) {true 0 bool}
set ::expected(faces) {1 0 number}
set ::expected(edges) {12 0 number}
set ::expected(area) {48426.7 10 number}

restore $::aug_public/public-original/cases/evaluation/cases/single20/occt-28195/1/bug28195_solidsKO.brep input
explode input
copy input_1 first
copy input_2 second
ttranslate first second 50 50 50
explode first f
copy first_9 fa
kf_run_script result {fa second} {bop fa second; bopcommon result}
kf_measure valid valid_shape result
kf_measure faces count result face
kf_measure edges count result edge
kf_measure area area result

::single20::finish
