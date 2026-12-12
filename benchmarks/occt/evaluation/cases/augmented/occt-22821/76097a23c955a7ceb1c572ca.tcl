set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-22821 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(fillet_exists) {true 0 bool}
set ::expected(fillet_valid) {true 0 bool}
set ::expected(fillet_area_ok) {true 0 bool}
restore $::aug_inputs/public/corner.brep a
ttranslate a 0.002 -0.003 0.004
trotate a 0 0 0 0 0 1 15
kf_run_script dummy {a} {
  explode a E
  set ::kf_exists false
  set ::kf_valid false
  set ::kf_area_ok false
  if {![catch {fillet r a 0.01 a_1} why] && [isdraw r]} {
    set ::kf_exists true
    if {[string match {*This shape seems to be valid*} [checkshape r]]} { set ::kf_valid true }
    if {[regexp {Mass[ \t]*:[ \t]*([-+0-9.eE]+)} [sprops r] -> ar]} {
      if {abs($ar - 0.220328) <= 1.0e-5} { set ::kf_area_ok true }
    }
  }
  box dummy 1 1 1
}
kf_observe fillet_exists dummy $::kf_exists
kf_observe fillet_valid dummy $::kf_valid
kf_observe fillet_area_ok dummy $::kf_area_ok

::single20::finish
