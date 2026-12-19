pload TOPTEST
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
set ::env(KERNFORGE_DRAW_OUTPUT) [pwd]
source [file join [file dirname [info script]] draw-checks.tcl]
rename kf_record kf_record_original
proc kf_record {event value} {
    if {$event eq "brep_valid" && ![string match {*This shape seems to be valid*} $value]} {error "invalid input: $value"}
    if {$event in {check_error missing_operand snapshot_error unsupported operation_error}} {error "operation or input error: $value"}
    if {$event eq "boolean_arguments" && ![string match {*seem(s) to be valid for BOP*} $value]} {error "invalid BOP arguments"}
    kf_record_original $event $value
}
rename kf_observe kf_observe_original
proc kf_observe {name object value {token {}}} {
    kf_observe_original $name $object $value $token
    if {![info exists ::expected($name)]} {return}
    lassign $::expected($name) expected tolerance kind
    if {$kind eq "bool"} {set ok [expr {$value eq $expected}]} else {
        if {![::single20::finite $value]} {error "invalid numeric observation: $name $value"}
        set ok [expr {abs(double($value)-$expected) <= $tolerance}]
    }
    ::single20::assert $name $ok "$name=$value expected=$expected tolerance=$tolerance" numeric
}
