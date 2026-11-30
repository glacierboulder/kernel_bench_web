pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
puts "============"
puts "OCC27079"
puts "============"
puts ""
##################################################################
# Bad approximation of intersection curves with variable curvature
##################################################################

restore [file join [file dirname [info script]] bug27079_s3.draw] s3
restore [file join [file dirname [info script]] bug27079_s4.draw] s4
trim  ts3 s3 pi-pi/30 pi -5 -2
mkface f1 ts3
mkface f2 s4

trotate f1 0 0 0 0 0 1 17
trotate f2 0 0 0 0 0 1 17
bop f1 f2
bopsection result
puts [nbshapes result]
puts [checkshape result]
puts [vprops result]
puts [lprops result]


set top [nbshapes result]
set lengthLog [lprops result]
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*2\s*$} $top] "expected=2" numeric
::single20::assert result_valid [string match "*This shape seems to be valid*" [checkshape result]] "result"
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $lengthLog match value]
::single20::assert section_length [expr {$found && [::single20::finite $value] && abs($value-(8.5688)) <= 0.001}] "actual=$value expected=[expr {8.5688}] tolerance=0.001" numeric
foreach face {f1 f2} {set worst($face) -1; set measuredOK($face) 1}
set edges [explode result e]

foreach edge $edges {
mkcurve measured $edge
bounds measured lo hi
for {set j 0} {$j <= 20} {incr j} {
 set t [expr {[dval lo]+([dval hi]-[dval lo])*$j/20.0}]
 cvalue measured $t px py pz
 vertex probe [dval px] [dval py] [dval pz]
 foreach face {f1 f2} {
  dset delta_val -1
  distmini delta probe $face
  set val [dval delta_val]
  if {![::single20::finite $val] || $val < 0} {
   set measuredOK($face) 0
  } elseif {$val > $worst($face)} {
   set worst($face) $val
  }
 }
}
}
foreach face {f1 f2} {
 ::single20::assert support_$face [expr {$measuredOK($face) && $worst($face) >= 0 && $worst($face) <= 1e-5}] "max=$worst($face) tolerance=1e-5" numeric
}

::single20::finish
