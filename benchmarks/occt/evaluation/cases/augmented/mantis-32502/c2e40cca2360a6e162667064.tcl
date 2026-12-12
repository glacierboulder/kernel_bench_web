set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-32502 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces) {3 0 number}
set ::expected(edges) {4 0 number}
set ::expected(wires) {3 0 number}
set ::expected(area) {178.918 0.5 number}
set ::expected(volume) {141.283 0.5 number}
set ::expected(valid) {true 0 bool}
set ::expected(nonempty) {true 0 bool}
psphere sph 10.0
plane pln 0.0 0 8.0 0 1 0 0 0 1
pcylinder cyl pln 2.0 40.0
ttranslate cyl 0 -20.0 0
kf_run bcommon result sph cyl
kf_measure faces count result face
kf_measure edges count result edge
kf_measure wires count result wire
kf_measure area area result
kf_measure volume volume result
kf_measure valid valid_shape result
if {[kf_read_measure count result face] > 0} {
    kf_observe nonempty result true
} else {
    kf_observe nonempty result false
}
::single20::finish
