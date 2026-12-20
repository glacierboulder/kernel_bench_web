set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29711 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] b4a16a5c2d31606a1a1ea711 public]
set ::expected(solids) {1 0 number}
set ::expected(faces) {9 0 number}
set ::expected(shells) {1 0 number}
set ::expected(wires) {9 0 number}
set ::expected(area) {2057.76 0.03 number}
set ::expected(volume) {3809.06 0.05 number}
set ::expected(valid) {true 0 bool}

pload MODELING
restore $::aug_public/public-original/cases/evaluation/cases/occt29711/assets/CTO900_pro10658a.rle a
restore $::aug_public/public-original/cases/evaluation/cases/occt29711/assets/pro10658b.rle b
tscale a b 0 0 0 0.5
kf_run_script r {a b} {
  bfuse r a b
}
kf_measure solids count r solid
kf_measure faces count r face
kf_measure shells count r shell
kf_measure wires count r wire
kf_measure area area r
kf_measure volume volume r
kf_measure valid valid_shape r

::single20::finish
