pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
box a 100 0 0 10 10 10
box b 120 0 0 10 10 10
bfuse r0 a b
bcut result r0 a
set topology [nbshapes result]
set properties [vprops result]
set validity [checkshape result]
puts $topology
puts $properties
puts $validity
::single20::assert solid_count [regexp -line {^\s*SOLID\s*:\s*1\s*$} $topology] "expected=1" numeric
::single20::assert result_valid [string match "*This shape seems to be valid*" $validity] "result"
set volume missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $properties match volume]
::single20::assert result_volume [expr {$found && [::single20::finite $volume] && abs($volume-(1000)) <= 0.001}] "actual=$volume expected=[expr {1000}] tolerance=0.001" numeric
set cx missing
set found [regexp -line {^\s*X\s*=\s*([-+0-9.eE]+)} $properties match cx]
::single20::assert center_x [expr {$found && [::single20::finite $cx] && abs($cx-(125)) <= 0.001}] "actual=$cx expected=[expr {125}] tolerance=0.001" numeric
::single20::finish
