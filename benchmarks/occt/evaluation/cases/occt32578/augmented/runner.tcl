pload TOPTEST
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
set ::env(KERNFORGE_DRAW_OUTPUT) [pwd]
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases draw-checks.tcl]
rename kf_record kf_record_original
proc kf_record {event value} {
    if {$event eq "brep_valid" && ![string match {*This shape seems to be valid*} $value]} {error "invalid input: $value"}
    if {$event in {check_error missing_operand snapshot_error unsupported operation_error}} {error "operation or input error: $value"}
    kf_record_original $event $value
}
rename kf_observe kf_observe_original
proc kf_observe {name object value {token {}}} {
    kf_observe_original $name $object $value $token
    if {$name ne "result_exists" || $value ni {true false}} {error "unexpected observation"}
    ::single20::assert result_exists [expr {$value eq "true"}] "result_exists=$value" numeric
}
