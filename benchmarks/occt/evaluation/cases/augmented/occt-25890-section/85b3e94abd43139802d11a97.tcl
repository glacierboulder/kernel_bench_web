set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25890-section 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(exists) {true 0 bool}
set ::expected(edges) {1 0 number}
set ::expected(length) {5.03636 0.0001 number}
set ::expected(valid) {true 0 bool}

pload MODELING
restore [file join $::aug_inputs public/bug25890_f1.brep] f1
restore [file join $::aug_inputs public/bug25890_f2.brep] f2
kf_run_script e {f1 f2} {
  trotate f1 0 0 0 1 0 0 45
trotate f2 0 0 0 1 0 0 45
bsection e f1 f2
}
kf_observe exists e [expr {[isdraw e] ? "true" : "false"}]
kf_measure edges count e edge
kf_measure length length e
kf_measure valid valid_shape e

::single20::finish
