pload MODELING
source [file join [file dirname [info script]] .. single20 assertions.tcl]
restore [file join [file dirname [info script]] inputs bug31850.brep] s
explode s
trotate s_1 0 0 0 0 0 1 30
trotate s_2 0 0 0 0 0 1 30
bclearobjects
bcleartools
baddobjects s_1
baddtools s_2
bfillds
bbop r0 0
bbop r1 1
bbop r2 2
bbop r3 3
bbop r4 4
bbuild rgf

foreach {name expected} {r0 472.152 r1 37939.8 r2 2516.56 r3 34951.1 r4 203.491 rgf 37939.8} {
 ::single20::assert valid_$name [string match "*This shape seems to be valid*" [checkshape $name]] "$name"
 set measurement [expr {$name eq "r4" ? [lprops $name] : [vprops $name]}]
 set value missing
 set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} $measurement match value]
 ::single20::assert measure_$name [expr {$found && [::single20::finite $value] && abs($value-($expected)) <= 0.2}] "actual=$value expected=[expr {$expected}] tolerance=0.2" numeric
}
::single20::assert solid_count [regexp -line {^\s*SOLID\s*:\s*3\s*$} [nbshapes rgf]] "expected=3" numeric
::single20::finish

