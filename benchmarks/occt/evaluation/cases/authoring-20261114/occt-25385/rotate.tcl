pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
puts "============"
puts "OCC25385"
puts "============"
puts ""
#######################################################################
# steep increase in tolerance by intersection
#######################################################################

restore [file join [file dirname [info script]] bug25385_shell2.brep] s


plane p 28.5 0 0 1 0 0 0 1 0
mkface f p
trotate s 0 0 0 0 0 1 17
trotate f 0 0 0 0 0 1 17
set preTolerance [dump s]
bop s f
set postTolerance [dump s]
bopsection r
copy r result
puts [nbshapes result]
puts [checkshape result]
puts [vprops result]
puts [lprops result]


set top [nbshapes result]
set lengthLog [lprops result]
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*14\s*$} $top] "expected=14" numeric
::single20::assert result_valid [string match "*This shape seems to be valid*" [checkshape result]] "result"
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $lengthLog match value]
::single20::assert section_length [expr {$found && [::single20::finite $value] && abs($value-(36.2401)) <= 0.001}] "actual=$value expected=[expr {36.2401}] tolerance=0.001" numeric
foreach face {s f} {set worst($face) -1; set measuredOK($face) 1}
set edges [explode result e]

foreach edge $edges {
mkcurve measured $edge
bounds measured lo hi
for {set j 0} {$j <= 20} {incr j} {
 set t [expr {[dval lo]+([dval hi]-[dval lo])*$j/20.0}]
 cvalue measured $t px py pz
 vertex probe [dval px] [dval py] [dval pz]
 foreach face {s f} {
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
foreach face {s f} {
 ::single20::assert support_$face [expr {$measuredOK($face) && $worst($face) >= 0 && $worst($face) <= 0.000504}] "max=$worst($face) tolerance=0.000504" numeric
}


proc maxShapeTolerance {dumpText} {
  set maximum -1
  foreach {match value} [regexp -all -inline -line {Tolerance[ \t]*:[ \t]*(.*)$} $dumpText] {
    set value [string trim $value]
    if {![::single20::finite $value]} {return -1}
    set maximum [expr {max($maximum,$value)}]
  }
  return $maximum
}
set before [maxShapeTolerance $preTolerance]
set after [maxShapeTolerance $postTolerance]
::single20::assert tolerance_inflation [expr {$before > 0 && $after > 0 && $after - $before <= 0.0001 + 0.0001 * $before}] "before=$before after=$after" numeric
::single20::finish
