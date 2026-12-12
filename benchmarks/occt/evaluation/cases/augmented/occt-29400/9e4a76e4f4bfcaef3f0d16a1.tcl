set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29400 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {3 0 number}
set ::expected(edges) {2 0 number}
set ::expected(length) {1.78839 3e-05 number}
set ::expected(clean) {true 0 bool}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug29400_edges.brep input

trotate input 0 0 0 1 2 3 37
ttranslate input -3 4 5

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
