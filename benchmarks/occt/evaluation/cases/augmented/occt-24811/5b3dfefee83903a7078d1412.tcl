set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24811 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {4 0 number}
set ::expected(vertices) {5 0 number}
set ::expected(parts) {4 0 number}
set ::expected(length) {3.28963 0.001 number}
set ::expected(valid) {true 0 bool}
set ::expected(support) {true 0 bool}

restore $::aug_inputs/public/bug24811_e1.brep a
restore $::aug_inputs/public/bug24811_e2.brep b
kf_run_script result {a b} {
trotate a 0 0 0 0 0 1 180
trotate b 0 0 0 0 0 1 180
ttranslate a 3 4 5
ttranslate b 3 4 5
  bop a b
  bopcut result
}
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure length length result
kf_measure valid valid_shape result
set parts [explode result]
kf_observe parts result [llength $parts]
set support 1
foreach edge [explode result e] {
 mkcurve measured $edge
 bounds measured lo hi
 for {set k 0} {$k<=10} {incr k} {
  cvalue measured [expr {[dval lo]+([dval hi]-[dval lo])*$k/10.0}] px py pz
  vertex probe [dval px] [dval py] [dval pz]
  dset delta_val -1
  distmini delta probe a
  set val [dval delta_val]
  if {![string is double -strict $val] || $val < 0 || $val > 1e-6} { set support 0 }
 }
}
kf_observe support result [expr {$support ? "true" : "false"}]

::single20::finish
