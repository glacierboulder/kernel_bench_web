set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29711 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] a0bdac307cddc92cfbad7baa public]
set ::expected(solids) {1 0 number}
set ::expected(faces) {9 0 number}
set ::expected(shells) {1 0 number}
set ::expected(wires) {9 0 number}
set ::expected(area) {12861 0.5 number}
set ::expected(volume) {59516.5 2 number}
set ::expected(valid) {true 0 bool}

pload MODELING
restore $::aug_public/public-original/cases/evaluation/cases/occt29711/assets/CTO900_pro10658a.rle a
restore $::aug_public/public-original/cases/evaluation/cases/occt29711/assets/pro10658b.rle b
tscale a b -70 -10 40 1.25
ttranslate a b 6 -4 3
trotate a b 0 0 0 0 0 1 19
kf_run_script r {a b} {
  bfuse r b a
}
kf_measure solids count r solid
kf_measure faces count r face
kf_measure shells count r shell
kf_measure wires count r wire
kf_measure area area r
kf_measure volume volume r
kf_measure valid valid_shape r

::single20::finish
