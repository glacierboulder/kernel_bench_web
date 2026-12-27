set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27227 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {8 0 number}
set ::expected(operation_completed) {true 0 bool}
set ::expected(support_ok) {true 0 bool}
set ::expected(support_max) {0 1e-05 number}
set ::expected(coverage_max) {0 1e-05 number}
set ::expected(coverage_ok) {true 0 bool}

proc kf_finite {value} {
  return [expr {[string is double -strict $value] && ![catch {expr {abs(double($value)) <= 1.7976931348623157e308}} result] && $result}]
}
ptorus first 100.0 20.0
tcopy first second
set ox 0.0
set oy 0.0
set oz 0.0
set cphi 0.29237170472273677
set sphi 0.9563047559630354
kf_run_script result {first second} {
  if {41.0 != 0} { trotate second 0 0 0 0 0 1 41.0 }
  trotate second 0 0 0 1 0 0 90
  if {73.0 != 0} { trotate second 0 0 0 0 0 1 73.0 }
  if {$ox != 0 || $oy != 0 || $oz != 0} { ttranslate first second $ox $oy $oz }
  explode first f
  explode second f
  set first_name first_1
  set second_name second_1
  if {0} { set saved_name $first_name; set first_name $second_name; set second_name $saved_name }
  set error_code [catch {bopcurves $first_name $second_name -2d} operation_log]
  set prefix c
  set curves {}
  if {[string first "3d curve" [whatis $prefix]]>=0} {lappend curves $prefix}
  for {set index 1} {$index<100} {incr index} {
    set name ${prefix}_$index
    if {[string first "3d curve" [whatis $name]]<0} {break}
    lappend curves $name
  }
  set limit 1e-5
  set support_ok [expr {[llength $curves]>0}]
  set maximum 0.0
  set edges {}
  set index 0
  foreach curve $curves {
    bounds $curve low high
    set a [dval low]
    set b [dval high]
    if {![kf_finite $a] || ![kf_finite $b] || $b<=$a} {set support_ok 0; continue}
    incr index
    mkedge edge_$index $curve $a $b
    lappend edges edge_$index
    for {set i 0} {$i<=64} {incr i} {
      set t [expr {$a+($b-$a)*$i/64.0}]
      cvalue $curve $t px py pz
      set x [expr {[dval px]-$ox}]
      set y [expr {[dval py]-$oy}]
      set z [expr {[dval pz]-$oz}]
      set first_error [expr {abs(sqrt(pow(sqrt($x*$x+$y*$y)-100.0,2)+$z*$z)-20.0)}]
      set x0 [expr {$x*$cphi+$y*$sphi}]
      set y0 [expr {-$x*$sphi+$y*$cphi}]
      set second_error [expr {abs(sqrt(pow(sqrt($x0*$x0+$z*$z)-100.0,2)+$y0*$y0)-20.0)}]
      if {![kf_finite $first_error] || ![kf_finite $second_error]} {set support_ok 0; continue}
      set maximum [expr {max($maximum,$first_error,$second_error)}]
      if {$first_error>$limit || $second_error>$limit} {set support_ok 0}
    }
  }
  set witnesses {}
  foreach frac {-1.0 -0.995 -0.5 0.0 0.5 0.995 1.0} {
    set t [expr {20.0*$frac}]
    set q [expr {20.0*20.0-$t*$t}]
    set radical [expr {sqrt(max(0,$q))}]
    foreach radial {-1 1} {
      set rho [expr {100.0+$radial*$radical}]
      set xsq [expr {$rho*$rho-$t*$t}]
      if {$xsq < 0} {continue}
      foreach sign {-1 1} {
        set bx [expr {$sign*sqrt($xsq)}]
        set by $t
        foreach plane {-1 1} {
          set bz [expr {$plane*$t}]
          set wx [expr {$bx*$cphi-$by*$sphi}]
          set wy [expr {$bx*$sphi+$by*$cphi}]
          lappend witnesses [list $wx $wy $bz]
        }
      }
    }
  }
  set coverage_ok [expr {[llength $edges]>0}]
  set worst 0.0
  if {[llength $edges]>0} {
    eval compound $edges result
    foreach witness $witnesses {
      lassign $witness x y z
      vertex point_witness [expr {$x+$ox}] [expr {$y+$oy}] [expr {$z+$oz}]
      # Reset every time to reject absent or stale results, even after a successful previous witness.
      dset distance_val -1
      set draw_status [catch {distmini distance point_witness result} draw_details]
      set value [dval distance_val]
      if {$draw_status && ![string match "*StdFail_NotDone: BRep_API: command not done*" $draw_details]} {error $draw_details}
      if {!($value >= 0 && $value <= 1.7976931348623157e308)} {error "No valid scalar returned by distmini"}
      puts "DISTANCE_READOUT $draw_status $value"
      if {![kf_finite $value] || $value>$limit} {set coverage_ok 0}
      set worst [expr {max($worst,$value)}]
    }
  }
  set ::measured $curves
}
kf_observe curve_count result [llength $measured]
kf_observe operation_completed result [expr {$error_code==0 ? "true" : "false"}]
kf_observe support_max result $maximum
kf_observe support_ok result [expr {$support_ok ? "true" : "false"}]
kf_observe coverage_max result $worst
kf_observe coverage_ok result [expr {$coverage_ok ? "true" : "false"}]

::single20::finish
