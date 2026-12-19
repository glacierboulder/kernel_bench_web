set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24161 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid) {true 0 bool}
set ::expected(solids) {1 0 number}
set ::expected(volume) {2339180 20 number}
restore $::aug_inputs/public/inputs/bug24161_MirrorSolids.brep m
ttranslate m 0.001 0.002 0.003
explode m
kf_run_script result {m_1 m_2} {
  bop m_1 m_2
  bopfuse result
}
kf_measure valid valid_shape result
kf_measure solids count result solid
kf_measure volume volume result

::single20::finish
