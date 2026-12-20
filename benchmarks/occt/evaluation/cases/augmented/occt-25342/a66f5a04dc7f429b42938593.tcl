set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25342 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(exists) {true 0 bool}
set ::expected(edges) {4 0 number}
set ::expected(length) {401.118 0.01 number}

restore $::aug_inputs/public/bug25342_pump2.brep input
explode input
copy input_1 first
copy input_2 second
trotate first second 0 0 0 0 1 0 60
ttranslate first second 105 -52 27
kf_run_script result {first second} {
  bop first second
  bopsection result
}
kf_observe exists result [expr {[isdraw result] ? "true" : "false"}]
kf_measure edges count result edge
kf_measure length length result

::single20::finish
