source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
pload TOPTEST

namespace eval ::material {
    variable output [file join [file dirname [info script]] output]
    file mkdir $output
}

proc ::material::save_shape {shape name} {
    variable output
    set path [file join $output $name.brep]
    uplevel #0 [list save $shape $path]
    if {![file isfile $path] || [file size $path] == 0} {error "Missing BREP for $name"}
    return $path
}

proc ::material::surfaces {path} {
    set file [open $path r]
    set lines [split [read $file] "\n"]
    close $file
    set index [lsearch -glob $lines {Surfaces *}]
    if {$index < 0 || "Locations 0" ni $lines ||
        ![regexp {^Surfaces ([1-9][0-9]*)$} [lindex $lines $index] -> count]} {
        error "Unexpected BREP surface layout"
    }
    return [lmap line [lrange $lines [expr {$index + 1}] [expr {$index + $count}]] {
        regexp -all -inline {\S+} $line
    }]
}

proc ::material::sphere_geometry {row} {
    if {[llength $row] != 14 || [lindex $row 0] ne "4"} {error "Expected spherical support"}
    return [concat [lrange $row 1 3] [lindex $row end]]
}

proc ::material::restore_solids {path count} {
    uplevel #0 [list restore $path measured]
    if {![string match {*seems to be valid*} [uplevel #0 {checkshape measured}]] ||
        ![string match {*seems to be OK*} [uplevel #0 {bopcheck measured}]]} {
        error "Expected valid solid material"
    }
    set inventory [uplevel #0 {nbshapes measured}]
    if {![regexp {\mSOLID\s*:\s*([0-9]+)\M} $inventory -> actual] || $actual != $count} {
        error "Unexpected number of solids"
    }
    if {[string match {*shape SOLID *} [uplevel #0 {whatis measured}]]} {return {measured}}
    set solids [uplevel #0 {explode measured so}]
    if {[llength $solids] != $count} {error "Unexpected solid enumeration"}
    return $solids
}

proc ::material::mass {shape command_name} {
    set properties [uplevel #0 [list $command_name $shape]]
    if {![regexp {Mass\s*:\s*([-+.eE0-9]+)} $properties -> result] || ![::single20::finite $result]} {
        error "Missing finite mass property"
    }
    return $result
}

proc ::material::near {a b} {
    # DRAW prints rounded mass properties. Position comes from the BREP and
    # the strict interior/exterior witnesses, with their own tolerances.
    expr {abs($a - $b) <= 1.0e-5 * $b}
}

proc ::material::witness {role solids point} {
    uplevel #0 [list point material_probe {*}$point]
    set inside 0
    foreach solid $solids {
        set result [uplevel #0 [list bclassify $solid material_probe 1.0e-7]]
        if {[string match {*point is IN *} $result]} {
            set inside 1
        } elseif {![string match {*point is OUT *} $result]} {
            error "Uncertain material witness"
        }
    }
    set state [expr {$inside ? "IN" : "OUT"}]
    puts "MATERIAL_WITNESS $role point=[join $point ,] state=$state"
    return $state
}
