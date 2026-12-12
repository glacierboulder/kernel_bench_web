set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29400 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {13 0 number}
set ::expected(edges) {16 0 number}
set ::expected(clean) {true 0 bool}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug29400_edges.brep input

box bx 0.2 0.2 0.2
ttranslate bx 172.5 16.02 1.68
explode input E
compound input_1 input_2 bx input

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
