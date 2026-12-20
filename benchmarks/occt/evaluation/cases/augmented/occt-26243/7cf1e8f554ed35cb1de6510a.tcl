set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26243 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(solids) {1 0 number}
set ::expected(valid) {true 0 bool}
set ::expected(area) {272911 2 number}
set ::expected(volume) {4182350 20 number}
restore $::aug_inputs/public/bug26243_anc101.brep first
tcopy first second
trotate second 155.0 100.75 0.0 0.0 0.0 1.0 90.0
ttranslate first 17.0 -29.0 43.0
ttranslate second 17.0 -29.0 43.0
trotate first 0.0 0.0 0.0 0.0 0.0 1.0 30.0
trotate second 0.0 0.0 0.0 0.0 0.0 1.0 30.0
kf_run_script result {first second} {
  bcommon result first second
}
kf_measure solids count result solid
kf_measure valid valid_shape result
kf_measure area area result
kf_measure volume volume result

::single20::finish
