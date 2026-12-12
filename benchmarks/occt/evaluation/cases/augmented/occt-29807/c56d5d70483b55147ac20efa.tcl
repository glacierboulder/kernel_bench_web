set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29807 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {3 0 number}

cone s1 5.7153691568777 1.749999999999895 -44.8768987559694 0 0 1 1 0 0 80.00072567014229 4.72829553690868
cone s2 -1.82397067134195 -5.7893398282205 -44.98910553215665 0 0 1 0 1 0 5.0 0.125475662738531
kf_run intersect res s1 s2 1.0e-4
if {[string first "3d curve" [whatis res]] >= 0} {
  renamevar res res_1
}
set ic 1
while {1} {
  set che [whatis res_$ic]
  if {[string first "3d curve" $che] < 0} { break }
  incr ic
}
kf_observe curve_count res [expr {$ic-1}]

::single20::finish
