# Use the geometry kernel's V1 writer where available, including across B/F versions.
proc kf_save_operand {operand target} {
    if {[llength [info commands writebrep]]} {
        uplevel #0 [list writebrep $operand $target -version 1]
    } else {
        uplevel #0 [list bsave $operand $target]
    }
}

proc kf_record {event value} {
    puts "KF_CHECK $event [binary encode hex [encoding convertto utf-8 $value]]"
    flush stdout
}

# These DRAW commands take a result name followed by two operands.
proc kf_run {command result left right args} {
    unset -nocomplain ::kf_checked_result
    set invocation [list $command $result $left $right {*}$args]
    if {$command eq "2dintersect"} {
        set invocation [list $command $left $right {*}$args]
    }
    set boolean [dict create bsection -S bcut -C bcommon -O bfuse -F]
    set checks {}
    if {[dict exists $boolean $command]} {
        foreach operand [list $left $right] {
            lappend checks [list brep_valid checkshape $operand]
        }
        lappend checks [list boolean_arguments bopargcheck $left $right [dict get $boolean $command] #F]
    } elseif {$command in {intersect 2dintersect}} {
        if {$command eq "intersect"} {
            lappend checks [list curve_or_surface whatis $left] [list surface whatis $right]
        } else {
            foreach operand [list $left $right] {
                lappend checks [list curve2d whatis $operand]
            }
        }
    } else {
        kf_record unsupported $command
    }
    kf_record operation $invocation
    foreach operand [list $left $right] {
        if {![uplevel #0 [list isdraw $operand]]} {
            kf_record missing_operand $operand
            continue
        }
        set filename "operand-[incr ::kf_operand_number].draw"
        set target [file join $::env(KERNFORGE_DRAW_OUTPUT) $filename]
        if {[catch {kf_save_operand $operand $target} message] || ![file isfile $target]} {
            kf_record snapshot_error "$operand\n$message"
        } else {
            kf_record operand "$operand\n$filename"
        }
    }
    foreach check $checks {
        lassign $check kind tool
        set failed [catch {uplevel #0 [lrange $check 1 end]} value]
        kf_record [expr {$failed ? "check_error" : $kind}] "[lrange $check 1 end]\n$value"
    }
    kf_record started $command
    if {[catch {uplevel #0 $invocation} value options]} {
        kf_record operation_error $value
        return -options $options $value
    }
    set ::kf_checked_result $result
    kf_record completed $command
    return $value
}

proc kf_observe {name result value {mass_token {}}} {
    if {![regexp {^[A-Za-z][A-Za-z0-9_]{0,63}$} $name]} {error "invalid observation name"}
    if {![info exists ::kf_checked_result] || $result ne $::kf_checked_result} {
        error "observation must name the result of the latest kf_run"
    }
    if {$value ni {true false} && ![string is double -strict $value]} {error "invalid observation value"}
    kf_record bound_observation "$name $mass_token"
    puts "KERNFORGE_OBSERVATION {\"$name\":$value}"
}

proc kf_measure {name kind object {entity {}}} {
    set value [kf_read_measure $kind $object $entity]
    set token {}
    if {$kind in {length area volume}} {set token $value}
    kf_observe $name $object $value $token
}

proc kf_read_measure {kind object entity} {
    switch -- $kind {
        count {
            if {$entity ni {shape solid face edge wire shell compound compsolid vertex}} {error "invalid shape type"}
            set text [uplevel #0 [list nbshapes $object]]
            set pattern [format {(?in)^\s*%s\s*:\s*([0-9]+)} $entity]
        }
        length - area - volume {
            set command [dict get {length lprops area sprops volume vprops} $kind]
            set text [uplevel #0 [list $command $object]]
            set pattern {(?i)Mass\s*:\s*([-+0-9.eE]+)}
        }
        valid_shape {
            set text [uplevel #0 [list checkshape $object]]
            if {[string match {*This shape seems to be valid*} $text]} {return true}
            if {[regexp -nocase {faulty|invalid|defect|not valid} $text]} {return false}
            error "shape validity unavailable: $text"
        }
        default {error "unsupported measurement $kind"}
    }
    if {![regexp $pattern $text match value] || ![string is double -strict $value]} {
        error "measurement unavailable ($kind on $object): $text"
    }
    return $value
}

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
        if {[catch {kf_save_operand $operand $target} message] || ![file isfile $target]} {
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
