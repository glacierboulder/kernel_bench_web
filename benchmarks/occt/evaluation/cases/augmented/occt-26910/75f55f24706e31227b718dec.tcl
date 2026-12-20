set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26910 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {5 0 number}
set ::expected(edges) {4 0 number}
set ::expected(length) {597.8506378332205 0.02 number}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug26910.brep input
explode input
copy input_1 first
copy input_2 second
ttranslate second -0.992512276881296 -79.99384300919792 6.03936712e-06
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
