pload MODELING
set here [file dirname [info script]]
restore [file join $here solid.brep] body
explode body W
mkplane f body_18
prism p f 0 0 12
bclearobjects
bcleartools
baddobjects p
baddtools body
foreach operand {p body} {
    if {![isdraw $operand] || ![string match {*This shape seems to be valid*} [checkshape $operand]]} {
        error "invalid performance input"
    }
}
puts BENCH_VALIDATED_INPUTS_START_OPERATION
flush stdout
bfillds
bsimplify -f 1
bapibop res_simple 1
puts BENCH_OPERATION_DONE
flush stdout
puts "TEST_DONE issue=544"
