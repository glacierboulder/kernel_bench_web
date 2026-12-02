source [file join [file dirname [info script]] material-checks.tcl]

proc check_fuse {role shape left expected_witnesses} {
    set path [::material::save_shape $shape $role]
    set solids [::material::restore_solids $path 2]
    set sphere_part {}
    set box_part {}
    foreach solid $solids {
        set part [::material::save_shape $solid "$role-$solid"]
        set rows [::material::surfaces $part]
        if {[llength $rows] == 1 && [lindex $rows 0 0] eq "4"} {
            if {[llength $sphere_part] || [::material::sphere_geometry [lindex $rows 0]] ne {0 0 0 2}} {
                error "Wrong spherical component"
            }
            set sphere_part $solid
        } else {
            if {[llength $box_part] || [llength $rows] != 6} {error "Wrong box component"}
            set box_part $solid
            set coordinates {{} {} {}}
            foreach row $rows {
                if {[llength $row] != 13 || [lindex $row 0] ne "1"} {error "Expected planar box faces"}
                set axis -1
                foreach n [lrange $row 4 6] i {0 1 2} {
                    if {abs($n) == 1 && $axis < 0} {
                        set axis $i
                    } elseif {$n != 0} {
                        error "Expected an axis-aligned box"
                    }
                }
                if {$axis < 0} {error "Missing box face normal"}
                set positions [lindex $coordinates $axis]
                lappend positions [lindex $row [expr {$axis + 1}]]
                lset coordinates $axis $positions
            }
            set box_limits [lmap axis $coordinates {lsort -real $axis}]
        }
    }
    if {![llength $sphere_part] || ![llength $box_part]} {error "Expected one sphere and one box"}
    set sphere_volume [::material::mass $sphere_part vprops]
    set box_volume [::material::mass $box_part vprops]
    set area [::material::mass measured sprops]
    set volume [::material::mass measured vprops]
    set pi [expr {acos(-1.0)}]
    set bulk_ok [expr {[::material::near $sphere_volume [expr {32*$pi/3}]] && [::material::near $box_volume 8] &&
                       [::material::near $area [expr {16*$pi + 24}]] && [::material::near $volume [expr {32*$pi/3 + 8}]]}]
    set witnesses {}
    foreach point {{0 0 0} {11 11 11} {14 11 11} {3 0 0}} {
        lappend witnesses [::material::witness $role $solids $point]
    }
    set right [expr {$left + 2}]
    set box_ok [expr {$box_limits eq [list [list $left $right] {10 12} {10 12}]}]
    set matches_original [expr {$box_limits eq {{10 12} {10 12} {10 12}} && $witnesses eq {IN IN OUT OUT}}]
    puts "UNION32502 $role area=$area volume=$volume sphere_volume=$sphere_volume box_volume=$box_volume box_limits=$box_limits"
    ::single20::assert $role \
        [expr {$bulk_ok && $box_ok && $witnesses eq $expected_witnesses && $matches_original == ($left == 10)}] \
        "bulk=$bulk_ok expected_box_x=$left matches_original=$matches_original"
}

psphere operand_sphere 2
box operand_box 10 10 10 2 2 2
box shifted_box 13 10 10 2 2 2
::material::save_shape operand_sphere operand_sphere
::material::save_shape operand_box operand_box
::material::save_shape shifted_box shifted_box
bfuse native operand_sphere operand_box
bfuse wrong operand_sphere shifted_box
check_fuse native_piece_locations native 10 {IN IN OUT OUT}
check_fuse shifted_box_rejected wrong 13 {IN OUT IN OUT}
::single20::finish
