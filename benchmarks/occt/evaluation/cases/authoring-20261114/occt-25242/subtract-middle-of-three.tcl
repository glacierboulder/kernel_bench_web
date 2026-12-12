pload MODELING
restore [file join [file dirname [info script]] inputs aaed23a35740b930.brep] a
restore [file join [file dirname [info script]] inputs e15348dd843ff3e1.brep] b
restore [file join [file dirname [info script]] inputs 300a31c1f17f763a.brep] c
set operands {a b c}
source [file join [file dirname [info script]] frozen-input-checks.tcl]
bfuse r1 a b
  bfuse r2 r1 c
  bcut result r2 b
check_25242 solids 2 0
check_25242 faces 12 0
check_25242 volume 2000 0.1
check_25242 center_x 25 0.001
check_25242 center_y 5 0.001
check_25242 center_z 5 0.001
check_25242 valid 1 0
::single20::finish
