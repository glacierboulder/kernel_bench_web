set case_dir [file dirname [info script]]
source [file join $case_dir .. 14 material-checks.tcl]
set ::material::output [file join $case_dir output]
file mkdir $::material::output

namespace eval ::cone_clip {}

proc ::cone_clip::surfaces {path} {
    set stream [open $path r]
    set lines [split [read $stream] "\n"]
    close $stream
    set index [lsearch -exact $lines {Surfaces 3}]
    if {$index < 0 || "Locations 0" ni $lines} {error "Unexpected frustum BREP layout"}
    incr index
    set surfaces {}
    for {set face 0} {$face < 3} {incr face} {
        set row [regexp -all -inline {\S+} [lindex $lines $index]]
        incr index
        if {[lindex $row 0] eq "3"} {
            # This locked ASCII format writes the cone semi-angle separately.
            lappend row [string trim [lindex $lines $index]]
            incr index
        }
        lappend surfaces $row
    }
    if {![string match {Triangulations *} [lindex $lines $index]]} {
        error "Unexpected data after frustum supports"
    }
    return $surfaces
}

proc ::cone_clip::inspect {id shape shift expected_states} {
    set path [::material::save_shape $shape $id]
    set solids [::material::restore_solids $path 1]
    set caps {}
    set cone {}
    foreach row [::cone_clip::surfaces $path] {
        lassign $row type x y z nx ny nz
        if {$nx != 0 || $ny != 0 || abs($nz) != 1} {error "Unexpected frustum axis"}
        if {$type eq "1" && [llength $row] == 13} {
            lappend caps $z
        } elseif {$type eq "3" && [llength $row] == 15 && $x == 0 && $y == 0} {
            lappend cone [list $z [lindex $row 13] [lindex $row 14]]
        } else {
            error "Unexpected frustum support"
        }
    }
    if {[llength $cone] != 1 || [llength $caps] != 2} {error "Expected one cone and two planar caps"}
    lassign [lindex $cone 0] axis_origin base_radius semi_angle
    if {abs($base_radius - 10) > 1.0e-7 || abs($axis_origin - $shift) > 1.0e-7 ||
        abs(tan($semi_angle) + 0.5) > 1.0e-7} {
        error "Unexpected frustum radius or slope"
    }
    lassign [lsort -real $caps] low high
    set tolerance 1.0e-7
    set expected_location [expr {abs($low - (5 + $shift)) <= $tolerance &&
                                 abs($high - (15 + $shift)) <= $tolerance}]
    set matches_original [expr {abs($low - 5) <= $tolerance && abs($high - 15) <= $tolerance}]
    set states [lmap p {{0 0 5.5} {0 0 15.5} {4 0 10} {6 0 10} {0 0 0}} {
        ::material::witness $id $solids $p
    }]
    set volume [::material::mass measured vprops]
    set volume_ok [::material::near $volume [expr {1625 * acos(-1.0) / 6}]]
    puts "CONE32721 $id low=$low high=$high volume=$volume matches_original=$matches_original"
    ::single20::assert $id [expr {$expected_location && $matches_original == ($shift == 0) &&
                                  $volume_ok && $states eq $expected_states}] \
        "caps=$low,$high volume=$volume witnesses=[join $states ,] matches_original=$matches_original"
}

pcone original_cone 10 0 20
box original_clip -20 -20 5 40 40 10
plane shifted_axis 0 0 1
pcone shifted_cone shifted_axis 10 0 20
box shifted_clip -20 -20 6 40 40 10
foreach shape {original_cone original_clip shifted_cone shifted_clip} {
    ::material::save_shape $shape $shape
}
bcommon native original_cone original_clip
bcommon wrong shifted_cone shifted_clip
::cone_clip::inspect native_clip_location native 0 {IN OUT IN OUT OUT}
::cone_clip::inspect translated_cut_rejected wrong 1 {OUT IN IN OUT OUT}
::single20::finish
