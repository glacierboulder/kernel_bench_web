pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
vertex v1 -2 0 0
vertex v2 2 0 0
vertex v3 0 -2 0
vertex v4 0 2 0
edge a v1 v2
edge b v3 v4
bop a b
bopcut result
::single20::assert edge_count [regexp -line {^\s*EDGE\s*:\s*2\s*$} [nbshapes result]] "expected=2" numeric
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops result] match value]
::single20::assert section_length [expr {$found && [::single20::finite $value] && abs($value-(4)) <= 1e-6}] "actual=$value expected=[expr {4}] tolerance=1e-6" numeric
::single20::finish
