set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25818 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(operation_completed) {true 0 bool}
set ::expected(branch_count) {1 0 number}
set ::expected(support_residual) {true 0 bool}
set ::expected(domain_coverage) {true 0 bool}

plane p1 100.0 -250.0 37.0 -0.4364357804719848 0.2182178902359924 0.8728715609439696 -0.8771974451117901 -0.31898088913156 -0.35885350027300505
plane p2 100.0 -250.0 37.0 0.13736056394868904 0.5494422557947561 -0.8241633836921342 -0.8771974451117901 -0.31898088913156 -0.358853500273005
mkface f1 p1
mkface f2 p2
kf_run_script r {f1 f2} {
  set op_error [catch {bopcurves f1 f2} op_log]
  set curves {}
  for {set i 1} {$i <= 8} {incr i} {
    if {[catch {whatis c_$i} desc] || [string first "3d curve" $desc] < 0} {break}
    lappend curves c_$i
  }
  set residual_ok [expr {[llength $curves] == 1}]
  set span_ok [expr {[llength $curves] == 1}]
  set worst 0.0
  set lower 0.0
  set upper 0.0
  foreach curve $curves {
    if {[catch {bounds $curve lower_bound upper_bound; set lower [dval lower_bound]; set upper [dval upper_bound]}]} {
      set span_ok 0
    } elseif {![string is double -strict $lower] || ![string is double -strict $upper] || abs($lower) > 1e300 || abs($upper) > 1e300} {
      set span_ok 0
    } else {
      if {$lower > -1e10 || $upper < 1e10} {set span_ok 0}
    }
    foreach parameter {-1.0 0.0 1.0} {
      if {[catch {cvalue $curve $parameter x y z; set cx [dval x]; set cy [dval y]; set cz [dval z]}]} {
        set residual_ok 0
        continue
      }
      set dx [expr {$cx - (100.0)}]
      set dy [expr {$cy - (-250.0)}]
      set dz [expr {$cz - (37.0)}]
      set e1 [expr {abs($dx*(-0.4364357804719848) + $dy*(0.2182178902359924) + $dz*(0.8728715609439696))}]
      set e2 [expr {abs($dx*(0.13736056394868904) + $dy*(0.5494422557947561) + $dz*(-0.8241633836921342))}]
      set plane_error [expr {$e1 > $e2 ? $e1 : $e2}]
      if {$plane_error > $worst} {set worst $plane_error}
      if {$plane_error > 1e-7} {set residual_ok 0}
    }
  }
  set ::op_ok [expr {$op_error == 0 ? "true" : "false"}]
  set ::ncurves [llength $curves]
  set ::res_ok [expr {$residual_ok ? "true" : "false"}]
  set ::span_ok [expr {$span_ok ? "true" : "false"}]
  set ::worst $worst
  set ::lower $lower
  set ::upper $upper
}
kf_observe operation_completed r $::op_ok
kf_observe branch_count r $::ncurves
kf_observe support_residual r $::res_ok
kf_observe domain_coverage r $::span_ok

::single20::finish
