set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29323 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {2 0 number}
set ::expected(edges) {1 0 number}
set ::expected(length) {1.93162 2e-05 number}
set ::expected(tolerance_ok) {true 0 bool}
set ::expected(valid) {true 0 bool}
restore $::aug_inputs/public/bug27615.brep body
kf_run_script sec {body} {
  explode body f
  copy body_1 f1
  copy body_19 f2
  ttranslate f1 f2 6 -4 3
  trotate f1 f2 0 0 0 0 0 1 37
  bsection sec f1 f2
}
kf_measure vertices count sec vertex
kf_measure edges count sec edge
kf_measure length length sec
regexp {Tolerance MAX=([-+0-9.eE]+)} [tolerance sec] _ maxTolerance
if {$maxTolerance < 6.0e-6} {
  kf_observe tolerance_ok sec true
} else {
  kf_observe tolerance_ok sec false
}
kf_measure valid valid_shape sec
::single20::finish
