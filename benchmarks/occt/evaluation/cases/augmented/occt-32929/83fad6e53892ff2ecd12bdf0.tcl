set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-32929 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(exists) {true 0 bool}
set ::expected(blend_ok) {true 0 bool}

pload MODELING
restore $::aug_inputs/public/inputs/bug32929.brep b
tscale b 0 0 0 0.5
ttranslate b 31 -17 9
explode b E
set ::blend_ok true
set ::blend_msg {}
kf_run_script result {b} {
  if {[catch {blend result b 0.5 b_8} msg]} {
    set ::blend_ok false
    set ::blend_msg $msg
  }
}
set ::exists false
if {[info exists result] && [isdraw result]} {set ::exists true}
puts "CASE=scale_0.5_translate_r0.5 BLEND_OK=$::blend_ok EXISTS=$::exists MSG=$::blend_msg"
kf_observe exists result $::exists
kf_observe blend_ok result $::blend_ok
if {$::exists} {
  kf_measure valid valid_shape result
  kf_measure faces count result face
  kf_measure solids count result solid
  kf_measure area area result
  kf_measure volume volume result
}

::single20::finish
