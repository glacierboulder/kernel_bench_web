set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27948 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid) {true 0 bool}
set ::expected(vertices) {20 0 number}
set ::expected(edges) {37 0 number}
set ::expected(wires) {19 0 number}
set ::expected(faces) {17 0 number}
set ::expected(shells) {1 0 number}
set ::expected(solids) {1 0 number}
set ::expected(area) {135.137 0.015 number}
set ::expected(volume) {40.573 0.015 number}

pload MODELING
restore $::aug_inputs/public/bug27948_a.brep a
restore $::aug_inputs/public/bug27948_b.brep b
kf_run_script result {a b} {trotate a b 0 0 0 0 0 1 90
bcut result a b}
kf_measure valid valid_shape result
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure wires count result wire
kf_measure faces count result face
kf_measure shells count result shell
kf_measure solids count result solid
kf_measure area area result
kf_measure volume volume result

::single20::finish
