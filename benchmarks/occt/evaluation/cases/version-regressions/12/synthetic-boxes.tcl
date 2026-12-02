source [file join [file dirname [info script]] box-material.tcl]
set target {2 1 0 4 3 1}
set directory [file join [file dirname [info script]] synthetic-output]

box operand_a 0 0 0 4 3 2
box operand_b 2 1 -1 4 3 2
::box33615::save_artifact operand_a $directory operand_a
::box33615::save_artifact operand_b $directory operand_b
bcommon native_result operand_a operand_b
box healthy 2 1 0 2 2 1
box half_left 2 1 0 1 2 1
box half_right 3 1 0 1 2 1
bfuse partitioned half_left half_right
box shifted 1 1 0 2 2 1
box cavity 2.5 1.5 0.25 1 1 0.5
bcut hollow healthy cavity

::box33615::control native native_result $directory $target pass 4 $target 0 0
set single_faces [::box33615::control single_box healthy $directory $target pass 4 $target 0 0]
set split_faces [::box33615::control equivalent_partition partitioned $directory $target pass 4 $target 0 0]
::single20::assert different_topology [expr {$split_faces > $single_faces}] "split_faces=$split_faces single_faces=$single_faces"
::box33615::control equal_volume_translation shifted $directory $target misplaced 4 {1 1 0 3 3 1} 2 2
::box33615::control internal_cavity hollow $directory $target missing_material 3.5 $target 0.5 0
::single20::finish
