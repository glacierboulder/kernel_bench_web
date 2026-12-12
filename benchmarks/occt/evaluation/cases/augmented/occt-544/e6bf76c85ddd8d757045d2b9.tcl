set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-544 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(result_exists) {true 0 bool}
set ::expected(result_valid) {true 0 bool}
restore $::aug_inputs/public/solid.brep body
ttranslate body 10 20 30
explode body W
mkplane f body_18
prism p f 0 0 12
set dir [expr {[info exists ::env(KERNFORGE_DRAW_OUTPUT)] ? $::env(KERNFORGE_DRAW_OUTPUT) : "/tmp"}]
set child [file join $dir child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.tcl]
set out [file join $dir child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.brep]
set valid [file join $dir child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.valid]
set log [file join $dir child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.stdout]
set err [file join $dir child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.stderr]
file delete -force $out $valid $log $err $child
set fh [open $child w]
puts $fh {pload TOPTEST}
puts $fh {restore $::aug_inputs/public/solid.brep body}
puts $fh {ttranslate body 10 20 30}
puts $fh {explode body W}
puts $fh {mkplane f body_18}
puts $fh {prism p f 0 0 12}
puts $fh {bclearobjects}
puts $fh {bcleartools}
puts $fh {baddobjects p}
puts $fh {baddtools body}
puts $fh {bfillds}
puts $fh {bsimplify -f 1}
puts $fh {bapibop res 1}
puts $fh {set out [file join $::env(KERNFORGE_DRAW_OUTPUT) child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.brep]}
puts $fh {set valid [file join $::env(KERNFORGE_DRAW_OUTPUT) child_h12_wbody_18_dz12_p(0,_0,_0)_bt(10,_20,_30)_brNone_sw0.valid]}
puts $fh {bsave res $out}
puts $fh {if {[string match {*This shape seems to be valid*} [checkshape res]]} {set vf [open $valid w]; puts $vf 1; close $vf}}
puts $fh {puts CHILD_DONE}
close $fh
kf_run_script res {p body} {
  set rc [catch {exec timeout 4 [info nameofexecutable] -b -f $child > $log 2> $err} msg]
  if {[file isfile $out] && [file size $out] > 0} {set exists true} else {set exists false}
  if {[file isfile $valid] && [file size $valid] > 0} {set good true} else {set good false}
}
kf_observe result_exists res $exists
kf_observe result_valid res $good

::single20::finish
