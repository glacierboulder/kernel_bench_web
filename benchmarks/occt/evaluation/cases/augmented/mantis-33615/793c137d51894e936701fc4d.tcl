set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-33615 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertex_count) {5 0 number}
set ::expected(edge_count) {8 0 number}
set ::expected(wire_count) {5 0 number}
set ::expected(face_count) {4 0 number}

plane plane -5 0 4 -1 0 0
pcone cone plane 3 1 10
pcylinder cylinder 10 20
trotate cone -5 0 4 0 1 0 5
explode cylinder f
explode cone f
kf_run_script result {cone_1 cylinder_1} {
  bclearobjects
  bcleartools
  baddobjects cone_1
  baddtools cylinder_1
  bfillds
  bbuild result
}
kf_measure vertex_count count result vertex
kf_measure edge_count count result edge
kf_measure wire_count count result wire
kf_measure face_count count result face

::single20::finish
