# The ordinary regression operands taken from regression_overlap_boxes_payload.tcl.
source [file join [file dirname [info script]] box-material.tcl]
set target {5 5 5 10 10 10}
set directory [file join [file dirname [info script]] registered-output]
box operand_a 0 0 0 10 10 10
box operand_b 5 5 5 15 15 15
::box33615::save_artifact operand_a $directory operand_a
::box33615::save_artifact operand_b $directory operand_b
bcommon native_result operand_a operand_b
box shifted 4 5 5 5 5 5
::box33615::control registered_native native_result $directory $target pass 125 $target 0 0
::box33615::control registered_equal_volume_translation shifted $directory $target misplaced 125 {4 5 5 9 10 10} 25 25
::single20::finish
