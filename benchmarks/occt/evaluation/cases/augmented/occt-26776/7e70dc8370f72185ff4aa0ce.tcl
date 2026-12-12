set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26776 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(length) {54.6878 0.0055 number}
set ::expected(vertex_count) {2 0 number}
set ::expected(edge_count) {1 0 number}
set ::expected(valid) {true 0 bool}

restore $::aug_inputs/public/bug26580-plate-2.brep first
restore $::aug_inputs/public/bug26776_b2.brep second
kf_run_script result {first second} {
  tscale first 3093.5 3030 3390 2.0
tscale second 3093.5 3030 3390 2.0
  bsection result first second
}
kf_measure edge_count count result edge
kf_measure vertex_count count result vertex
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
