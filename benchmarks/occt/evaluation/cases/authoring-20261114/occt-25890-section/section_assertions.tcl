source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
set edges [explode e e]
set one_edge [expr {[llength $edges] == 1}]
::single20::assert edge_count $one_edge "edges=[llength $edges] expected=1" numeric

# A missing edge or distance cannot establish support on the two faces.
set have_distances $one_edge
set worst 0
if {$one_edge} {
    mkcurve measured [lindex $edges 0]
    bounds measured lo hi
    for {set j 0} {$j <= 20} {incr j} {
        set t [expr {[dval lo]+([dval hi]-[dval lo])*$j/20.0}]
        cvalue measured $t px py pz
        vertex probe [dval px] [dval py] [dval pz]
        foreach face {f1 f2} {
            dset delta_val -1
            distmini delta probe $face
            set val [dval delta_val]
            if {![::single20::finite $val] || $val < 0} {
                set have_distances 0
            } elseif {$val > $worst} {
                set worst $val
            }
        }
    }
}
puts "SUPPORT_MAX $worst"
::single20::assert support_distance [expr {$have_distances && $worst <= 1e-5}] \
    "all_distances=$have_distances max=$worst tolerance=1e-5" numeric
set length unavailable
set length_ok [expr {[regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops e] match length]
                     && [string is double -strict $length] && abs($length-5.03636) <= 0.0001}]
::single20::assert section_length $length_ok "length=$length expected=5.03636 tolerance=0.0001" numeric
set validity [checkshape e]
::single20::assert result_valid [string match "*This shape seems to be valid*" $validity] $validity
::single20::finish
