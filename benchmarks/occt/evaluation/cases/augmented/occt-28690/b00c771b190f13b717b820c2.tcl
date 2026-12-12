set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28690 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {3 0 number}
set ::expected(vertices) {4 0 number}
set ::expected(bad_range_edges) {0 0 number}
set ::expected(total_length) {594.045 0.01 number}
set ::expected(valid_result) {true 0 bool}

restore $::aug_inputs/public/bug28690_m8_faces.brep a
ttranslate a -20000.0 -584.4122542556237 0.0
plane f 0 0 0 1 0.001 0
mkface f f

kf_run_script r {a f} {
restore $::aug_inputs/public/bug28690_m8_faces.brep a
ttranslate a -20000.0 -584.4122542556237 0.0
plane f 0 0 0 1 0.001 0
mkface f f

bsection r a f
}
kf_measure edges count r edge
kf_measure vertices count r vertex
kf_measure total_length length r
set kf_bad 0
foreach e [explode r e] {
  if {[string match {*no valid range*} [validrange $e]]} {incr kf_bad}
}
kf_observe bad_range_edges r $kf_bad
kf_measure valid_result valid_shape r

::single20::finish
