# Execute a prepared multi-step DRAW operation after checking and recording its operands.
proc kf_run_script {result operands script} {
    unset -nocomplain ::kf_checked_result
    foreach operand $operands {
        if {![uplevel #0 [list isdraw $operand]]} {
            kf_record missing_operand $operand
            continue
        }
        set filename "operand-[incr ::kf_operand_number].draw"
        set target [file join $::env(KERNFORGE_DRAW_OUTPUT) $filename]
        if {[catch {uplevel #0 [list bsave $operand $target]} message] || ![file isfile $target]} {
            kf_record snapshot_error "$operand\n$message"
        } else {
            kf_record operand "$operand\n$filename"
        }
        set failed [catch {uplevel #0 [list checkshape $operand]} value]
        kf_record [expr {$failed ? "check_error" : "brep_valid"}] "checkshape $operand\n$value"
    }
    kf_record operation $script
    kf_record started script
    if {[catch {uplevel #0 $script} value options]} {
        kf_record operation_error $value
        return -options $options $value
    }
    set ::kf_checked_result $result
    kf_record completed script
    return $value
}
