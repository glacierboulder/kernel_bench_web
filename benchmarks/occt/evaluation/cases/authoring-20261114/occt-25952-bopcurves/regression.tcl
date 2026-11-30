pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
box a 10 10 10
box b 5 2 3 10 10 10
explode a f
explode b f
foreach {face1 face2 expected} {a_2 b_3 7 a_2 b_5 8 a_4 b_1 7 a_4 b_5 5 a_6 b_1 8 a_6 b_3 5} {
 set log [bopcurves $face1 $face2 -2d]
 set curves [lsort -unique [regexp -all -inline {\mc_[0-9]+\M} $log]]
 set count [llength $curves]
 ::single20::assert count_${face1}_$face2 [expr {$count == 1}] "actual=$count expected=1" numeric
 set measure {}
 if {$count == 1} {set measure [length [lindex $curves 0]]}
 set value missing
 set found [regexp {is\s+([-+0-9.eE]+)} $measure match value]
 ::single20::assert length_${face1}_$face2 [expr {$found && [::single20::finite $value] && abs($value-($expected)) <= 1e-7}] "actual=$value expected=[expr {$expected}] tolerance=1e-7" numeric
}
::single20::finish
