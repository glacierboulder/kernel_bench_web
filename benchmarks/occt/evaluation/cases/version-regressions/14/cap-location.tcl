source [file join [file dirname [info script]] material-checks.tcl]

proc check_cap {role shape z_plane expected_witnesses} {
    set path [::material::save_shape $shape $role]
    set solids [::material::restore_solids $path 1]
    set sphere {}
    set clip {}
    foreach row [::material::surfaces $path] {
        if {[lindex $row 0] eq "4"} {
            if {[llength $sphere]} {error "Multiple spherical supports"}
            set sphere [::material::sphere_geometry $row]
        } elseif {[lindex $row 0] eq "1" && [llength $row] == 13} {
            if {[llength $clip]} {error "Multiple plane supports"}
            set clip [lrange $row 3 6]
        } else {
            error "Unsupported cap boundary"
        }
    }
    lassign $clip z nx ny nz
    set location_ok [expr {$sphere eq {0 0 0 10} && abs($z - $z_plane) <= 1.0e-7 &&
                           $nx == 0 && $ny == 0 && abs($nz) == 1}]
    set witnesses {}
    foreach point {{0 0 -7} {0 0 7} {0 0 0} {0 0 11}} {
        lappend witnesses [::material::witness $role $solids $point]
    }
    set area [::material::mass measured sprops]
    set volume [::material::mass measured vprops]
    set pi [expr {acos(-1.0)}]
    set bulk_ok [expr {[::material::near $area [expr {375*$pi}]] &&
                       [::material::near $volume [expr {1125*$pi}]]}]
    puts "CAP32470 $role area=$area volume=$volume z_plane=$z sphere=[join $sphere ,]"
    # In particular, the negative passes bulk checks but must disagree with
    # the original z=5 material direction.
    set matches_original [expr {abs($z - 5) <= 1.0e-7 && $witnesses eq {IN OUT IN OUT}}]
    ::single20::assert $role \
        [expr {$bulk_ok && $location_ok && $witnesses eq $expected_witnesses && $matches_original == ($z_plane == 5)}] \
        "bulk=$bulk_ok expected_plane=$z_plane matches_original=$matches_original"
}

psphere operand_sphere 10
box upper_cutter -20 -20 5 40 40 10
box lower_cutter -20 -20 -15 40 40 10
::material::save_shape operand_sphere operand_sphere
::material::save_shape upper_cutter upper_cutter
::material::save_shape lower_cutter lower_cutter
bcut native operand_sphere upper_cutter
bcut wrong operand_sphere lower_cutter
check_cap native_cap_location native 5 {IN OUT IN OUT}
check_cap opposite_cap_rejected wrong -5 {OUT IN IN OUT}
::single20::finish
