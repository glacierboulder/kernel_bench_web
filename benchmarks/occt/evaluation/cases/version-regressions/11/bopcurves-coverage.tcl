# Both manufactured face domains intersect on x=z=0, -20 <= y <= 20.
# A DRAW support line can extend beyond the face intersection.
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
pload TOPTEST

namespace eval ::support25818 {
    variable tolerance 1.0e-7
    variable output [file join [file dirname [info script]] m25818-output]
    file mkdir $output
}

proc ::support25818::save_artifact {name filename} {
    variable output
    set path [file join $output $filename]
    uplevel #0 [list save $name $path]
    if {![file isfile $path] || [file size $path] == 0} {error "No DRAW artifact in $filename"}
    return $path
}

proc ::support25818::line_interval {path} {
    variable tolerance
    set file [open $path r]
    set words [regexp -all -inline {\S+} [read $file]]
    close $file
    if {[lindex $words 0] ne "DrawTrSurf_Curve" || [lindex $words end] ne "0"} {
        error "Unsupported DRAW curve envelope"
    }
    set type [lindex $words 1]
    if {$type eq "8" && [llength $words] == 12 && [lindex $words 4] eq "1"} {
        lassign [lrange $words 2 3] first last
        set line [lrange $words 5 10]
        if {![::single20::finite $first] || ![::single20::finite $last] || $first >= $last} {
            error "Invalid straight-curve trim"
        }
    } elseif {$type eq "1" && [llength $words] == 9} {
        set line [lrange $words 2 7]
    } else {
        error "Unsupported DRAW curve type for analytic coverage"
    }
    foreach value $line {
        if {![::single20::finite $value]} {error "Nonfinite line coefficient"}
    }
    lassign $line x y z dx dy dz
    if {abs($dy) < 1.0e-12} {return wrong_support}
    # The transverse error is the norm of an affine function of y. Its
    # maximum over the required interval is attained at an endpoint.
    foreach bound {-20.0 20.0} {
        set t [expr {($bound - $y) / $dy}]
        if {hypot($x + $t*$dx, $z + $t*$dz) > $tolerance} {
            return wrong_support
        }
    }
    if {$type eq "1"} {return {-Inf Inf}}
    set a [expr {$y + $first*$dy}]
    set b [expr {$y + $last*$dy}]
    return [list [expr {min($a,$b)}] [expr {max($a,$b)}]]
}

proc ::support25818::classify {intervals} {
    variable tolerance
    if {"wrong_support" in $intervals} {return wrong_support}
    set cursor -20.0
    foreach span [lsort -real -index 0 $intervals] {
        lassign $span low high
        if {$high < $cursor} {continue}
        if {$low > $cursor + $tolerance} {
            return [expr {$cursor == -20.0 ? "incomplete_range" : "gap"}]
        }
        set cursor $high
        if {$cursor >= 20.0 - $tolerance} {return pass}
    }
    return incomplete_range
}

proc ::support25818::control {id names expected} {
    set intervals {}
    foreach name $names {
        set path [save_artifact $name $name.draw]
        lappend intervals [line_interval $path]
    }
    set verdict [classify $intervals]
    ::single20::assert $id [expr {$verdict eq $expected}] \
        "observed=$verdict expected=$expected intervals=$intervals"
}

plane support_xy 0 0 0 0 0 1 1 0 0
plane support_yz 0 0 0 1 0 0 0 0 1
mkface face_xy support_xy -20 20 -20 20
mkface face_yz support_yz -20 20 -20 20
set areas {}
foreach face {face_xy face_yz} {
    ::support25818::save_artifact $face $face.brep
    set properties [sprops $face]
    if {![regexp {Mass\s*:\s*([-+.eE0-9]+)} $properties -> area]} {
        error "Could not measure synthetic face area ($face)"
    }
    lappend areas $area
}
lassign $areas area_a area_b
::single20::assert bounded_faces \
    [expr {abs($area_a - 1600) <= 1.0e-7 && abs($area_b - 1600) <= 1.0e-7}] \
    "areas=$areas declared_uv=-20,20,-20,20" numeric

set operation [bopcurves face_xy face_yz]
set one_curve [expr {[regexp -all -inline {\mc_[0-9]+\M} $operation] eq "c_1"}]
::single20::assert native_one_curve $one_curve "curves=[regexp -all -inline {\mc_[0-9]+\M} $operation]"
if {!$one_curve} {error "Expected one native support curve"}
::support25818::control native_coverage {c_1} pass

line forward_axis 0 0 0 0 1 0
line reversed_axis 0 5 0 0 -1 0
trim reversed_long reversed_axis -22 27
trim left_full forward_axis -20 0
trim right_full forward_axis 0 20
trim short_same_support forward_axis -12 12
trim gap_left forward_axis -20 -1
trim gap_right forward_axis 1 20
line offset_axis 0.25 0 0 0 1 0
trim offset_full offset_axis -24 24

::support25818::control reversed_coverage {reversed_long} pass
::support25818::control unbounded_coverage {forward_axis} pass
::support25818::control split_coverage {right_full left_full} pass
::support25818::control short_rejected {short_same_support} incomplete_range
::support25818::control gap_rejected {gap_left gap_right} gap
::support25818::control offset_rejected {offset_full} wrong_support
::single20::finish
