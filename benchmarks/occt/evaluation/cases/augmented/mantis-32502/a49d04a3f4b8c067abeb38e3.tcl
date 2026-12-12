set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-32502 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces) {5 0 number}
set ::expected(edges) {11 0 number}
set ::expected(wires) {5 0 number}
set ::expected(area) {1750.1 0.5 number}
set ::expected(volume) {4947.2 0.5 number}
set ::expected(valid) {true 0 bool}
psphere sph 10.0
plane pln 0.0 0 7.0 0 1 0 0 0 1
pcylinder cyl pln 3.0 40.0
ttranslate cyl 0 -20.0 0
trotate sph 0 0 0 1 0 0 90.0
trotate cyl 0 0 0 1 0 0 90.0
kf_run bfuse result sph cyl
kf_measure faces count result face
kf_measure edges count result edge
kf_measure wires count result wire
kf_measure area area result
kf_measure volume volume result
kf_measure valid valid_shape result
::single20::finish
