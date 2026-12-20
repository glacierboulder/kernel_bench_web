set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26775 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces) {1 0 number}
set ::expected(edges) {6 0 number}
set ::expected(vertices) {6 0 number}
set ::expected(area) {2.96956 0.01 number}
set ::expected(valid) {true 0 bool}

pload MODELING
restore $::aug_inputs/public/buc60532a.brep p
restore $::aug_inputs/public/buc60532b.brep t1
restore $::aug_inputs/public/buc60532c.brep t2
kf_run_script result {p t1 t2} {
  halfspace h1 t1 10 10 0
  halfspace h2 t2 10 10 0

  bcut first p h1
  bcut result first h2
}
kf_measure faces count result face
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure area area result
kf_measure valid valid_shape result

::single20::finish
