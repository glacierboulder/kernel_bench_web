pload MODELING
box a 10 10 10
box b 5 0 0 10 10 10
bop a b
bopfuse result

set validity [checkshape result]
set topology [nbshapes result]
set properties [vprops result]
puts $validity
puts $topology
puts $properties
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
::single20::assert result_valid [string match "*This shape seems to be valid*" $validity] $validity
::single20::assert solid_count [regexp -line {^\s*SOLID\s*:\s*1\s*$} $topology] $topology numeric
set volume unavailable
set volume_ok [expr {[regexp {Mass\s*:\s*([-+0-9.eE]+)} $properties match volume]
                     && [string is double -strict $volume] && abs($volume - 1500) <= 0.001}]
::single20::assert result_volume $volume_ok "volume=$volume expected=1500 tolerance=0.001" numeric
::single20::finish
