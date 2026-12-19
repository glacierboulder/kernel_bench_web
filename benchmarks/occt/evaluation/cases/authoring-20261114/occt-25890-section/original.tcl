pload MODELING
set here [file dirname [info script]]
restore [file join $here bug25890_f1.brep] f1
restore [file join $here bug25890_f2.brep] f2

foreach operand {f1 f2} {
    if {![isdraw $operand] || ![string match {*This shape seems to be valid*} [checkshape $operand]]} {
        error "invalid performance input"
    }
}
puts BENCH_VALIDATED_INPUTS_START_OPERATION
flush stdout
bsection e f1 f2
puts BENCH_OPERATION_DONE
flush stdout
puts [nbshapes e]
puts [checkshape e]
puts [lprops e]
source [file join $here section_assertions.tcl]
