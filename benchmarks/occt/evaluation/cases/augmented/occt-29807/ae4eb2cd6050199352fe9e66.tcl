set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29807 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {3 0 number}

cone s1 11.4307383137554 3.49999999999979 -89.7537975119388 0.05 -0.1 1 1 0 0 80.00072567014229 9.45659107381736
cone s2 -3.6479413426839 -11.578679656441 -89.9782110643133 -0.15 0.05 1 0 1 0 5.0 0.250951325477062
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
