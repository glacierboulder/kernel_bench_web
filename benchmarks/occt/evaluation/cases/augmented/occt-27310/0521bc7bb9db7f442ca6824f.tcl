set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27310 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curves) {2 0 number}
set ::expected(tol) {0 0.0001 number}

restore $::aug_inputs/public/inputs/OCC496a.brep a
restore $::aug_inputs/public/inputs/OCC496b.brep b
ttranslate a 73.0 -12.0 5.0
ttranslate b 73.0 -12.0 5.0
explode a f
explode b f
set log [kf_run_script c {a b} {
  bopcurves a_8 b_2 -2d
}]
set curves {}
if {[catch {whatis c} ckind] == 0 && [string first "3d curve" $ckind] >= 0} {
  lappend curves c
} else {
  for {set i 1} {$i <= 64} {incr i} {
    if {[catch {whatis c_$i} kind] || [string first "3d curve" $kind] < 0} { break }
    lappend curves c_$i
  }
}
set tol -1.0
catch {regexp {Tolerance Reached=+([-0-9.+eE]+)} $log -> tol}
kf_observe curves c [llength $curves]
kf_observe tol c $tol

::single20::finish
