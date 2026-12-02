# Ordinary full-sphere Fuse, with the same operands as the registered regression.
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
pload TOPTEST

namespace eval ::sphere31404 {
    variable output [file join [file dirname [info script]] sphere-output]
    file mkdir $output
}

proc ::sphere31404::save_shape {name} {
    variable output
    set path [file join $output $name.brep]
    uplevel #0 [list save $name $path]
    return $path
}

proc ::sphere31404::surface {path} {
    set file [open $path r]
    set lines [split [read $file] "\n"]
    close $file
    set index [lsearch -exact $lines {Surfaces 1}]
    if {$index < 0 || "Locations 0" ni $lines} {error "Expected one unlocated sphere surface"}
    set fields [regexp -all -inline {\S+} [lindex $lines [expr {$index + 1}]]]
    if {[llength $fields] != 14 || [lindex $fields 0] ne "4"} {error "Expected spherical BREP support"}
    set sphere [concat [lrange $fields 1 3] [lindex $fields end]]
    foreach value $sphere {
        if {![::single20::finite $value]} {error "Nonfinite sphere geometry"}
    }
    return $sphere
}

proc ::sphere31404::check {role name expect_location expected_witnesses} {
    set path [save_shape $name]
    lassign [surface $path] x y z radius
    uplevel #0 [list restore $path checked_sphere]
    set topology [uplevel #0 {nbshapes checked_sphere}]
    set regular [expr {
        [regexp {\mFACE\s*:\s*1\M} $topology] && [regexp {\mSHELL\s*:\s*1\M} $topology] &&
        [regexp {\mSOLID\s*:\s*1\M} $topology] &&
        [string match {*seems to be valid*} [uplevel #0 {checkshape checked_sphere}]] &&
        [string match {*seems to be OK*} [uplevel #0 {bopcheck checked_sphere}]]
    }]
    if {!$regular} {error "Expected a valid single full sphere solid"}
    set solid checked_sphere
    if {![string match {*shape SOLID *} [uplevel #0 {whatis checked_sphere}]]} {
        set parts [uplevel #0 {explode checked_sphere so}]
        if {[llength $parts] != 1} {error "Expected one solid in the result"}
        set solid [lindex $parts 0]
    }

    set observed {}
    # Each point is at least 2.5 units away from the analytic boundary in the
    # comparisons that distinguish the correct and translated sphere.
    foreach point {{-62.5 0 0} {87.5 0 0} {10 0 0} {10 72.5 0} {10 77.5 0}} {
        uplevel #0 [list point sphere_witness {*}$point]
        set state [uplevel #0 [list bclassify $solid sphere_witness 1.0e-7]]
        if {[string match {*point is IN *} $state]} {
            lappend observed IN
        } elseif {[string match {*point is OUT *} $state]} {
            lappend observed OUT
        } else {
            error "Sphere witness has no definite membership"
        }
        puts "WITNESS31404 $role point=[join $point ,] state=[lindex $observed end]"
    }
    set center_error [expr {sqrt(($x-10)*($x-10)+$y*$y+$z*$z)}]
    set radius_ok [expr {abs($radius - 75) <= 1.0e-7}]
    set location_ok [expr {$center_error <= 1.0e-7 && $observed eq {IN OUT IN IN OUT}}]
    # Verify that the negative control has the specified five-unit translation.
    set injected [expr {$expect_location || (abs($x-15) <= 1.0e-7 && abs($y) <= 1.0e-7 && abs($z) <= 1.0e-7)}]
    ::single20::assert $role \
        [expr {$radius_ok && $observed eq $expected_witnesses && $location_ok == $expect_location && $injected}] \
        "center=$x,$y,$z radius=$radius center_error=$center_error location_ok=$location_ok"
}

psphere small 25
plane outer_axis 10 0 0
psphere outer outer_axis 75
set small_geometry [::sphere31404::surface [::sphere31404::save_shape small]]
set outer_geometry [::sphere31404::surface [::sphere31404::save_shape outer]]
::single20::assert contained_operands \
    [expr {$small_geometry eq {0 0 0 25} && $outer_geometry eq {10 0 0 75}}] \
    "small=$small_geometry outer=$outer_geometry margin=40"

bfuse forward small outer
bfuse reversed outer small
plane shifted_axis 15 0 0
psphere shifted shifted_axis 75
::sphere31404::check inner_outer forward 1 {IN OUT IN IN OUT}
::sphere31404::check outer_inner reversed 1 {IN OUT IN IN OUT}
::sphere31404::check same_radius_shift_rejected shifted 0 {OUT IN IN IN OUT}
::single20::finish
