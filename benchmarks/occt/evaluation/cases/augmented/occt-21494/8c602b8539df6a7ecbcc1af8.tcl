set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-21494 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {2 0 number}
set ::expected(point_count) {0 0 number}
set ::expected(other_count) {0 0 number}
set ::expected(has_curve) {true 0 bool}
set ::expected(has_point) {false 0 bool}
set ::expected(output_count) {2 0 number}

pcone c 15.0 0 10.0
psphere s 9.9999999
ttranslate c 0.0 0.0 0.0
ttranslate s 0.0 0.0 0.0
explode c f
explode s f
mksurface sc c_1
mksurface ss s_1
set objects [kf_run intersect r sc ss]
set curve_count 0
set point_count 0
set other_count 0
foreach o $objects {
  set w [whatis $o]
  if {[string first "3d curve" $w] >= 0} {
    incr curve_count
  } elseif {[string first "point" $w] >= 0} {
    incr point_count
  } else {
    incr other_count
  }
}
kf_observe output_count r [llength $objects]
kf_observe curve_count r $curve_count
kf_observe point_count r $point_count
kf_observe other_count r $other_count
kf_observe has_curve r [expr {$curve_count > 0 ? "true" : "false"}]
kf_observe has_point r [expr {$point_count > 0 ? "true" : "false"}]

::single20::finish
