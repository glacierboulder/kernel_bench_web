pload MODELING
restore [file join [file dirname [info script]] inputs aaed23a35740b930.brep] a
restore [file join [file dirname [info script]] inputs 62c4bb642960b8f7.brep] b
set operands {a b}
source [file join [file dirname [info script]] frozen-input-checks.tcl]
bfuse r1 a b
  bcut result r1 a
check_25242 solids 1 0
check_25242 faces 6 0
check_25242 volume 1000 0.1
check_25242 center_x 25 0.001
check_25242 center_y 25 0.001
check_25242 center_z 25 0.001
check_25242 valid 1 0
::single20::finish
