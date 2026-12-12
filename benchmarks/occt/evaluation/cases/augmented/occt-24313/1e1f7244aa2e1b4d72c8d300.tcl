set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24313 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(operation_completed) {true 0 bool}
set ::expected(branch_count) {true 0 bool}
set ::expected(support_residual) {true 0 bool}
set ::expected(domain_coverage) {true 0 bool}
plane psup 17.0 -29.0 43.0 [expr {cos(0.5235987755982988)}] [expr {sin(0.5235987755982988)}] 0 0 0 1
mkface f2 psup
kf_run_script r {f2} {
set ox 17.0
set oy -29.0
set oz 43.0
set radius 100.0
set angle 0.5235987755982988
set nx [expr {cos($angle)}]
set ny [expr {sin($angle)}]
circle basis 17.0 -29.0 43.0 0 0 1 1 0 0 100.0
extsurf support basis 0 0 1
mkface f1 support
set operation_error [catch {bopcurves f1 f2} operation_log]
set curves {}
if {!$operation_error} {
    for {set i 1} {$i <= 8} {incr i} {
        if {[catch {whatis c_$i} description] || [string first "3d curve" $description] < 0} {break}
        lappend curves c_$i
    }
}
set branch_ok [expr {!$operation_error && [llength $curves] == 2}]
set residual_ok $branch_ok
set span_ok $branch_ok
set positive 0
set negative 0
if {$branch_ok} {
    foreach curve $curves {
        if {[catch {bounds $curve lower_bound upper_bound; set lower [dval lower_bound]; set upper [dval upper_bound]}]} {
            set span_ok 0
        } elseif {$lower > -1e10 || $upper < 1e10} {
            set span_ok 0
        }
        foreach parameter {-11.0 0.0 11.0} {
            if {[catch {cvalue $curve $parameter px py pz; set x [dval px]; set y [dval py]; set z [dval pz]}]} {
                set residual_ok 0
                continue
            }
            set dx [expr {$x-$ox}]
            set dy [expr {$y-$oy}]
            set d1 [expr {abs(sqrt($dx*$dx+$dy*$dy)-$radius)}]
            set d2 [expr {abs($dx*$nx+$dy*$ny)}]
            set distance [expr {$d1 > $d2 ? $d1 : $d2}]
            if {$distance > 1e-7} {set residual_ok 0}
            set side [expr {-$dx*$ny+$dy*$nx}]
            if {abs($side-$radius) <= 1e-7} {set positive 1}
            if {abs($side+$radius) <= 1e-7} {set negative 1}
        }
    }
}
set domain_ok [expr {$span_ok && $positive && $negative}]
}
kf_observe operation_completed r [expr {$operation_error ? "false" : "true"}]
kf_observe branch_count r [expr {$branch_ok ? "true" : "false"}]
kf_observe support_residual r [expr {$residual_ok ? "true" : "false"}]
kf_observe domain_coverage r [expr {$domain_ok ? "true" : "false"}]
::single20::finish
