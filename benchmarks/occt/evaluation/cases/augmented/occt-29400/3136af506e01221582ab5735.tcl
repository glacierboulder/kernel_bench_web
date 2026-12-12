set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29400 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {10 0 number}
set ::expected(edges) {10 0 number}
set ::expected(length) {1.90839 3e-05 number}
set ::expected(clean) {true 0 bool}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug29400_edges.brep input

explode input E
vertex a1 172.5 16.10 1.78
vertex b1 172.5 16.16 1.78
edge c1 a1 b1
vertex a2 171.89 16.10 1.78
vertex b2 171.89 16.16 1.78
edge c2 a2 b2
compound input_1 input_2 c1 c2 input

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
