pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
box a 10 10 10
plane plane1 0 0 5 0 0 1
mkface b plane1
bsection result a b
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*4\s*$} [nbshapes result]] "expected=4" numeric
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops result] match value]
::single20::assert section_length [expr {$found && [::single20::finite $value] && abs($value-(40)) <= 1e-6}] "actual=$value expected=[expr {40}] tolerance=1e-6" numeric
::single20::finish
