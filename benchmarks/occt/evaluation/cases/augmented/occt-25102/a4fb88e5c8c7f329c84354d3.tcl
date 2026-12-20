set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25102 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {33 0 number}
set ::expected(vertices) {34 0 number}
set ::expected(length) {32.6778 0.001 number}
set ::expected(valid) {true 0 bool}

pload TOPTEST
restore $::aug_inputs/public/bug25102.brep input
explode input
copy input_1 first
copy input_2 second

trotate second 57.5 11 16 1 0 0 30
kf_run_script result {first second} {
    bsection result first second
}
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
