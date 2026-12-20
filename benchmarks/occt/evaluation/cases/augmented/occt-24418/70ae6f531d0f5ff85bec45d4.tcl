set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24418 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(operation_completed) {true 0 bool}
set ::expected(curve_count) {2 0 number}
set ::expected(support_residual) {0 2e-07 number}
set ::expected(residual_ok) {true 0 bool}
set ::expected(branch_closed) {true 0 bool}

pload TOPTEST
catch {rename writebrep {}}
ptorus torus_shape 25.0 24.0 90.0
plane cone_axis 20.0 20.0 10.0 0 0 1
pcone cone_shape cone_axis 10.0 8.0 40.0
trotate torus_shape 0 0 0 0 0 1 -70
trotate cone_shape 0 0 0 0 0 1 -70
ttranslate torus_shape -25 61 17
ttranslate cone_shape -25 61 17
explode torus_shape f
explode cone_shape f
mksurface torus_support torus_shape_1
mksurface cone_support cone_shape_1
trimu torus_domain torus_support 0.0 1.5707963267948966
trimv cone_domain cone_support 0.0 40.049968789001575
set first torus_domain
set second cone_domain
if {0} {set first cone_domain; set second torus_domain}
set op_error [catch {set made [kf_run intersect section $first $second]} op_log]
set curves {}
if {$op_error == 0} {
    if {[info exists made] && [llength $made] > 0} {
        foreach candidate $made {
            if {![catch {whatis $candidate} desc] && [string first "3d curve" $desc] >= 0} {lappend curves $candidate}
        }
    }
    if {[llength $curves] == 0} {
        for {set i 1} {$i <= 24} {incr i} {
            if {[catch {whatis section_$i} desc] || [string first "3d curve" $desc] < 0} {break}
            lappend curves section_$i
        }
    }
}
kf_observe operation_completed section [expr {$op_error == 0 ? "true" : "false"}]
kf_observe curve_count section [llength $curves]
set worst 0.0
set residual_ok 1
set closure_ok 1
set endpoints {}
set endpoint_nodes {}
array set degree {}
array set neighbors {}
foreach curve $curves {
    if {[catch {bounds $curve low high}]} {set residual_ok 0; set closure_ok 0; continue}
    set lower [dval low]
    set upper [dval high]
    if {![string is double -strict $lower] || ![string is double -strict $upper] || $upper <= $lower} {
        set residual_ok 0; set closure_ok 0; continue
    }
    set ep {}
    for {set i 0} {$i <= 64} {incr i} {
        set t [expr {$lower+($upper-$lower)*$i/64.0}]
        if {[catch {cvalue $curve $t px py pz}]} {set residual_ok 0; continue}
        set x [dval px]; set y [dval py]; set z [dval pz]
        if {$i == 0 || $i == 64} {lappend ep [list $x $y $z]}
        set dx [expr {$x--25}]
        set dy [expr {$y-61}]
        set lz [expr {$z-17}]
        set lx [expr {0.34202014332566882*$dx + -0.93969262078590832*$dy}]
        set ly [expr {--0.93969262078590832*$dx + 0.34202014332566882*$dy}]
        set torus_err [expr {abs(sqrt(pow(sqrt($lx*$lx+$ly*$ly)-25.0,2)+$lz*$lz)-24.0)}]
        set cone_radius [expr {10.0-0.05*($lz-10.0)}]
        set cone_err [expr {abs(sqrt(pow($lx-20.0,2)+pow($ly-20.0,2))-$cone_radius)/sqrt(1.0025)}]
        if {$torus_err > $worst} {set worst $torus_err}
        if {$cone_err > $worst} {set worst $cone_err}
        if {$torus_err > 2e-7 || $cone_err > 2e-7} {set residual_ok 0}
    }
    if {[llength $ep] != 2} {
        set closure_ok 0
    } else {
        set pair {}
        foreach point $ep {
            lassign $point x y z
            set matching -1
            for {set node 0} {$node < [llength $endpoint_nodes]} {incr node} {
                lassign [lindex $endpoint_nodes $node] nx ny nz
                set gap [expr {sqrt(pow($x-$nx,2)+pow($y-$ny,2)+pow($z-$nz,2))}]
                if {$gap <= 2e-7} {set matching $node; break}
            }
            if {$matching < 0} {
                set matching [llength $endpoint_nodes]
                lappend endpoint_nodes $point
                set degree($matching) 0
                set neighbors($matching) {}
            }
            incr degree($matching)
            lappend pair $matching
        }
        lassign $pair n1 n2
        lappend neighbors($n1) $n2
        lappend neighbors($n2) $n1
    }
}
set visited {}
if {[llength $endpoint_nodes]} {
    set pending {0}
    while {[llength $pending]} {
        set node [lindex $pending end]
        set pending [lrange $pending 0 end-1]
        if {[lsearch -exact $visited $node] >= 0} {continue}
        lappend visited $node
        if {$degree($node) != 2} {set closure_ok 0}
        foreach next $neighbors($node) {lappend pending $next}
    }
    if {[llength $visited] != [llength $endpoint_nodes]} {set closure_ok 0}
} else {
    set closure_ok 0
}
kf_observe support_residual section $worst
kf_observe residual_ok section [expr {$residual_ok ? "true" : "false"}]
kf_observe branch_closed section [expr {$closure_ok ? "true" : "false"}]

::single20::finish
