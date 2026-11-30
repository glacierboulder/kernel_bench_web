pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
set here [file dirname [info script]]
restore [file join [file dirname [info script]] bug25952_shape.brep] q

ttranslate q 0.001 0.002 0.003
explode q
copy q_1 b1
copy q_2 b2
set info [bopcurves b1 b2 -2d]
puts $info
set curves [lsort -unique [regexp -all -inline {\mc_[0-9]+\M} $info]]
puts "CURVES [llength $curves]"
::single20::assert curve_count [expr {[llength $curves] == 1}] "actual=[llength $curves] expected=1" numeric
set measurement {}
foreach face {b1 b2} {set worst($face) -1; set measuredOK($face) 1}
foreach c $curves {
 set measurement [length $c]
 puts $measurement
 bounds $c lo hi
 for {set k 0} {$k <= 20} {incr k} {
  set t [expr {[dval lo]+([dval hi]-[dval lo])*$k/20.0}]
  cvalue $c $t px py pz
  vertex probe [dval px] [dval py] [dval pz]
  foreach face {b1 b2} {
   dset dprobe_val -1
   distmini dprobe probe $face
   set distance [dval dprobe_val]
   if {![::single20::finite $distance] || $distance < 0} {
    set measuredOK($face) 0
   } elseif {$distance > $worst($face)} {
    set worst($face) $distance
   }
  }
 }
}
set value missing
set found [regexp {is\s+([-+0-9.eE]+)} $measurement match value]
::single20::assert curve_length [expr {$found && [::single20::finite $value] && abs($value-(0.000686635914)) <= 1e-7}] "actual=$value expected=[expr {0.000686635914}] tolerance=1e-7" numeric
foreach face {b1 b2} {
 ::single20::assert support_$face [expr {$measuredOK($face) && $worst($face) >= 0 && $worst($face) <= 1e-6}] "max=$worst($face) tolerance=1e-6" numeric
}
::single20::finish
