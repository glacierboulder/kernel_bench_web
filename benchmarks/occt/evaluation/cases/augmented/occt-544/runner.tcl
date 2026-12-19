pload TOPTEST
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
set ::env(KERNFORGE_DRAW_OUTPUT) [pwd]
source [file join [file dirname [info script]] draw-checks.tcl]
rename kf_record kf_record_original
proc kf_record {event value} {
    if {$event eq "brep_valid" && ![string match {*This shape seems to be valid*} $value]} {error "invalid input: $value"}
    if {$event in {check_error missing_operand snapshot_error unsupported operation_error}} {error "operation or input error: $value"}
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

# Separate DRAW processes do not inherit Tcl globals. Quote the path as data.
proc aug_child_start {fh} {
    puts $fh [list set ::aug_inputs $::aug_inputs]
}
proc aug_child_finish {fh result} {
    puts $fh [list set result $result]
    puts $fh {
        puts CHILD_SOLVED
        if {![isdraw $result]} {error CHILD_NO_RESULT}
        bsave $result $out
        if {![file isfile $out] || [file size $out] == 0} {error CHILD_SAVE_FAILED}
        set report [checkshape $result -short]
        if {[string match {*This shape seems to be valid*} $report]} {
            set vf [open $valid w]
            puts $vf 1
            close $vf
        } elseif {![string match {*This shape has faulty shapes*} $report]} {
            error "CHILD_CHECK_FAILED $report"
        }
        puts CHILD_DONE
    }
}
proc aug_run_child {child log err} {
    set start [clock milliseconds]
    set rc [catch {exec timeout 7 prlimit --cpu=4:5 -- [info nameofexecutable] -b -f $child > $log 2> $err} msg opts]
    set code [expr {$rc ? [dict get $opts -errorcode] : "OK"}]
    puts "AUG_CHILD exit=$code elapsed_ms=[expr {[clock milliseconds] - $start}]"
    foreach stream {stdout stderr} path [list $log $err] {
        set data {}
        if {[file isfile $path]} {
            set f [open $path r]
            if {[file size $path] > 4096} {seek $f -4096 end}
            set data [read $f]
            close $f
        }
        # Do not inject child output into the parent's line-based oracle.
        puts "AUG_CHILD $stream=[string map [list \n {\n} \r {\r}] $data]"
        if {$stream eq "stdout"} {set lines [split $data \n]}
    }
    if {$rc} {
        if {[lindex $code 0] eq "CHILDKILLED" && [lindex $code 2] eq "SIGXCPU"
                && [lsearch -exact $lines CHILD_INPUT_READY] >= 0
                && [lsearch -exact $lines CHILD_SOLVED] < 0} {
            puts AUG_CHILD_CPU_LIMIT
            flush stdout
            exit 0
        }
        if {[lindex $code 0] eq "CHILDSTATUS" && [lindex $code 2] == 124} {
            puts AUG_CHILD_TIMEOUT
        }
        error "child execution failed: $code $msg"
    }
    set stages {}
    foreach line $lines {
        if {$line in {CHILD_INPUT_READY CHILD_SOLVED CHILD_DONE}} {lappend stages $line}
    }
    if {$stages ne {CHILD_INPUT_READY CHILD_SOLVED CHILD_DONE}} {
        error "child incomplete: $stages"
    }
}
