pload MODELING
source [file join [file dirname [info script]] .. single20 assertions.tcl]
box a 10 10 10
box b 5 0 0 10 10 10
bcommon overlap a b
bfuse union a b
bcut remainder b a
foreach {name expected} {overlap 500 union 1500 remainder 500} {
 ::single20::assert valid_$name [string match "*This shape seems to be valid*" [checkshape $name]] "$name"
 set measurement [vprops $name]
 set value missing
 set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $measurement match value]
 ::single20::assert volume_$name [expr {$found && [::single20::finite $value] && abs($value-($expected)) <= 0.001}] "actual=$value expected=[expr {$expected}] tolerance=0.001" numeric
}
::single20::finish

