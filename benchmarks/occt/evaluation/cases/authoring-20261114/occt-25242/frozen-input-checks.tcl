source [file join [file dirname [info script]] .. .. single20 assertions.tcl]

set valid 1
foreach operand $operands {
    if {![string match "*This shape seems to be valid*" [checkshape $operand]]} {
        set valid 0
    }
}
::single20::assert inputs_valid $valid "operands=$operands"

proc check_25242 {name expected tolerance} {
    switch -- $name {
        solids - faces {
            set label [dict get {solids SOLID faces FACE} $name]
            set value missing
            regexp -line "^\\s*$label\\s*:\\s*(\\d+)\\s*\$" [uplevel #0 {nbshapes result}] match value
        }
        volume {
            set value missing
            regexp {Mass\s*:\s*([-+0-9.eE]+)} [uplevel #0 {vprops result}] match value
        }
        center_x - center_y - center_z {
            set axis [string toupper [string index $name end]]
            set pattern [format {^\s*%s\s*=\s*([-+0-9.eE]+)} $axis]
            set value missing
            regexp -line $pattern [uplevel #0 {vprops result}] match value
        }
        valid {
            set value [string match "*This shape seems to be valid*" [uplevel #0 {checkshape result}]]
        }
    }
    ::single20::assert $name [expr {[::single20::finite $value] && abs($value-$expected) <= $tolerance}] "actual=$value expected=$expected tolerance=$tolerance" numeric
}
