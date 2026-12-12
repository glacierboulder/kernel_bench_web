set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29400 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {6 0 number}
set ::expected(edges) {4 0 number}
set ::expected(length) {3.57678 3e-05 number}
set ::expected(clean) {true 0 bool}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug29400_edges.brep input

restore $::aug_inputs/public/bug29400_edges.brep pair2
trotate pair2 0 0 0 0 0 1 180
ttranslate pair2 345 0 0
explode input E
explode pair2 E
compound input_1 input_2 pair2_1 pair2_2 input

set rc [kf_run_script result input {
  bclearobjects
  bcleartools
  baddcompound input
  bfillds
  bbuild result
}]
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure length length result
set bop [bopcheck result]
kf_observe clean result [expr {[string equal [string trim $bop] {This shape seems to be OK.}] ? true : false}]
kf_measure valid valid_shape result
puts "BOP=$bop"

::single20::finish
