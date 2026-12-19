set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28195 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] 6eb894184ee7e19c3d70afdf public]
set ::expected(valid) {true 0 bool}
set ::expected(faces) {1 0 number}

restore $::aug_public/public-original/cases/evaluation/cases/single20/occt-28195/1/bug28195_solidsKO.brep input
explode input
copy input_1 first
copy input_2 second
trotate first second 0 0 0 0 0 1 45
ttranslate first second 0 0 0
explode first f
copy first_9 fa
kf_run_script result {fa second} {bop fa second; bopcommon result}
kf_measure valid valid_shape result
kf_measure faces count result face
kf_measure edges count result edge
kf_measure area area result

::single20::finish
