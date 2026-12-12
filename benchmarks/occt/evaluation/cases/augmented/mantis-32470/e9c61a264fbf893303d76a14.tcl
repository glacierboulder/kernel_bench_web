set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-32470 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces) {2 0 number}
set ::expected(edges) {5 0 number}
set ::expected(vertices) {3 0 number}
set ::expected(area) {1229.686457213285 0.02 number}
set ::expected(volume) {3945.5963266258477 0.2 number}
set ::expected(valid) {true 0 bool}

psphere sph 10.0
box b 20.0 100.0 100.0
ttranslate b 0 -50.0 -50.0
ttranslate sph 20.0 -20.0 5.0
ttranslate b 20.0 -20.0 5.0
kf_run_script result {sph b} {
  trotate b 20.0 -20.0 15.0 0 -1 0 45.0
  bcut result sph b
}
kf_measure faces count result face
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure area area result
kf_measure volume volume result
kf_measure valid valid_shape result

::single20::finish
