set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29400 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {6 0 number}
set ::expected(edges) {5 0 number}
set ::expected(length) {1.84839 3e-05 number}
set ::expected(clean) {true 0 bool}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug29400_edges.brep input

ttranslate input 1 2 -4
explode input E
vertex ca 173.5 18.10 -2.22
vertex cb 173.5 18.16 -2.22
edge cross ca cb
compound input_1 input_2 cross input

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
