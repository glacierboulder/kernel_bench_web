set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26910 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {5 0 number}
set ::expected(edges) {4 0 number}
set ::expected(length) {1195.701275666441 0.04 number}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug26910.brep input
explode input
copy input_1 first
copy input_2 second
tscale first second 0 0 0 2
ttranslate first second 17 -29 43
kf_run_script result {first second} {
bclearobjects
bcleartools
baddobjects first
baddtools second
bfillds
bbuild result
}
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
