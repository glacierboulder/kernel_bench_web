pload MODELING
box f1 10 10 10
plane p 0 0 5 0 0 1
mkface f2 p
bsection e f1 f2
puts [nbshapes e]
puts [checkshape e]
puts [lprops e]

source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
set topology [nbshapes e]
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*4\s*$} $topology] $topology numeric
set validity [checkshape e]
::single20::assert result_valid [string match "*This shape seems to be valid*" $validity] $validity
set len unavailable
set length_ok [expr {[regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops e] match len]
                     && [string is double -strict $len] && abs($len-40) <= 0.001}]
::single20::assert section_length $length_ok "length=$len expected=40 tolerance=0.001" numeric
::single20::finish


