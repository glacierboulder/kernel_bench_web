pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
restore [file join [file dirname [info script]] bug24811_e1.brep] a
restore [file join [file dirname [info script]] bug24811_e2.brep] b
trotate a 0 0 0 0 0 1 17
trotate b 0 0 0 0 0 1 17
bop a b
bopcut result
puts "PARTS [llength [explode result]]"
puts [nbshapes result]
puts [checkshape result]
puts [vprops result]
puts [lprops result]


set top [nbshapes result]
set lengthLog [lprops result]
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*4\s*$} $top] "expected=4" numeric
::single20::assert result_valid [string match "*This shape seems to be valid*" [checkshape result]] "result"
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $lengthLog match value]
::single20::assert section_length [expr {$found && [::single20::finite $value] && abs($value-(3.28963)) <= 0.001}] "actual=$value expected=[expr {3.28963}] tolerance=0.001" numeric
set partCount [llength [explode result]]
::single20::assert part_count [expr {$partCount == 4}] "actual=$partCount expected=4" numeric
set parts [explode result e]
set worst -1
set measuredOK 1
foreach edge $parts {
 mkcurve measured $edge
 bounds measured lo hi
 for {set k 0} {$k<=10} {incr k} {
  cvalue measured [expr {[dval lo]+([dval hi]-[dval lo])*$k/10.0}] px py pz
  vertex probe [dval px] [dval py] [dval pz]
  dset delta_val -1
  distmini delta probe a
  set val [dval delta_val]
  if {![::single20::finite $val] || $val < 0} {
   set measuredOK 0
  } elseif {$val > $worst} {
   set worst $val
  }
 }
}
::single20::assert curve_support [expr {$measuredOK && $worst >= 0 && $worst <= 1e-6}] "max=$worst tolerance=1e-6" numeric
foreach {id x y} {point_1 0 1 point_2 0.0202691578002498 0.999794559518151} {
 vertex expected_point $x $y 0
 trotate expected_point 0 0 0 0 0 1 17
 dset point_distance_val -1
 distmini point_distance expected_point result
 set gap [dval point_distance_val]
 ::single20::assert $id [expr {[::single20::finite $gap] && $gap >= 0 && $gap <= 1e-6}] "gap=$gap tolerance=1e-6" numeric
}
::single20::finish
