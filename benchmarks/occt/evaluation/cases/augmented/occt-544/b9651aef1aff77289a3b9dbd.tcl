set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-544 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(result_exists) {true 0 bool}
set ::expected(result_valid) {true 0 bool}
restore $::aug_inputs/public/solid.brep body
explode body W
mkplane f body_18
prism p f 0 0 12
set dir [expr {[info exists ::env(KERNFORGE_DRAW_OUTPUT)] ? $::env(KERNFORGE_DRAW_OUTPUT) : "/tmp"}]
set child [file join $dir child_unify_h12_wbody_18_.tcl]
set out [file join $dir child_unify_h12_wbody_18_.brep]
set valid [file join $dir child_unify_h12_wbody_18_.valid]
set log [file join $dir child_unify_h12_wbody_18_.stdout]
set err [file join $dir child_unify_h12_wbody_18_.stderr]
file delete -force $out $valid $log $err $child
set fh [open $child w]
puts $fh {pload TOPTEST}
puts $fh {restore $::aug_inputs/public/solid.brep body}
puts $fh {explode body W}
puts $fh {mkplane f body_18}
puts $fh {prism p f 0 0 12}
puts $fh {bfuse r p body}
puts $fh {unifysamedom u r }
puts $fh {set out [file join $::env(KERNFORGE_DRAW_OUTPUT) child_unify_h12_wbody_18_.brep]}
puts $fh {set valid [file join $::env(KERNFORGE_DRAW_OUTPUT) child_unify_h12_wbody_18_.valid]}
puts $fh {bsave u $out}
puts $fh {if {[string match {*This shape seems to be valid*} [checkshape u]]} {set vf [open $valid w]; puts $vf 1; close $vf}}
puts $fh {puts CHILD_DONE}
close $fh
kf_run_script u {p body} {
  set rc [catch {exec timeout 4 [info nameofexecutable] -b -f $child > $log 2> $err} msg]
  if {[file isfile $out] && [file size $out] > 0} {set exists true} else {set exists false}
  if {[file isfile $valid] && [file size $valid] > 0} {set good true} else {set good false}
}
kf_observe result_exists u $exists
kf_observe result_valid u $good

::single20::finish
