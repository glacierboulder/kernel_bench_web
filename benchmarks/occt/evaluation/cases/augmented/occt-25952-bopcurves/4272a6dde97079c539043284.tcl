set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25952-bopcurves 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {1 0 number}
set ::expected(total_length) {0.000686635914 1e-07 number}
set ::expected(support_b1) {0 1e-06 number}
set ::expected(support_b2) {0 1e-06 number}

restore $::aug_inputs/public/bug25952_shape.brep q
trotate q 0 0 0 1 1 1 73
ttranslate q -3 2 0.5
explode q
copy q_1 b1
copy q_2 b2
kf_run_script curves {b1 b2} {
  set info [bopcurves b1 b2 -2d]
  puts "INFO $info"
  set curves [lsort -unique [regexp -all -inline {\mc_[0-9]+\M} $info]]
  set total 0.0
  foreach c $curves {
    set text [length $c]
    regexp {is\s+([-+0-9.eE]+)} $text match value
    set total [expr {$total + $value}]
  }
  foreach face {b1 b2} {set worst($face) -1}
  foreach c $curves {
    bounds $c lo hi
    for {set k 0} {$k <= 20} {incr k} {
      set t [expr {[dval lo]+([dval hi]-[dval lo])*$k/20.0}]
      cvalue $c $t px py pz
      vertex probe [dval px] [dval py] [dval pz]
      foreach face {b1 b2} {
        dset dprobe_val -1
        distmini dprobe probe $face
        set distance [dval dprobe_val]
        if {$distance > $worst($face)} {set worst($face) $distance}
      }
    }
  }
}
kf_observe curve_count curves [llength $curves]
kf_observe total_length curves $total
kf_observe support_b1 curves $worst(b1)
kf_observe support_b2 curves $worst(b2)

::single20::finish
