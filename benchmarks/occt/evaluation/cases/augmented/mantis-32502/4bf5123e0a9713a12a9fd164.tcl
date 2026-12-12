set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-32502 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces) {5 0 number}
set ::expected(edges) {11 0 number}
set ::expected(wires) {5 0 number}
set ::expected(area) {7000.39 2 number}
set ::expected(volume) {39577.6 5 number}
set ::expected(valid) {true 0 bool}
psphere sph 20.0
plane pln 0 0 14.0 0 1 0 0 0 1
pcylinder cyl pln 6.0 80.0
ttranslate cyl 0 -40.0 0
kf_run bfuse result sph cyl
kf_measure faces count result face
kf_measure edges count result edge
kf_measure wires count result wire
kf_measure area area result
kf_measure volume volume result
kf_measure valid valid_shape result
::single20::finish
