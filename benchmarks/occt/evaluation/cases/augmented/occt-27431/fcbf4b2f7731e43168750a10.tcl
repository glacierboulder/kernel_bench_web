set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27431 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {2 0 number}
set ::expected(vertices) {2 0 number}
set ::expected(length) {125.8173 0.02 number}
set ::expected(valid) {true 0 bool}
set ::expected(tol_ok) {true 0 bool}
set ::expected(gap_ok) {true 0 bool}
pload MODELING

proc kf_support_gap {shape faces} {
    global $shape {*}$faces
    global kf_support kf_curve3d kf_uvcurve kf_lo kf_hi kf_u kf_v kf_xs kf_ys kf_zs kf_xc kf_yc kf_zc
    set worst 0.0
    foreach face $faces {
        mksurface kf_support $face
        foreach edge [explode $shape e] {
            mkcurve kf_curve3d $edge
            mk2dcurve kf_uvcurve $edge $face
            bounds kf_curve3d kf_lo kf_hi
            for {set i 0} {$i <= 24} {incr i} {
                set t [expr {[dval kf_lo]+([dval kf_hi]-[dval kf_lo])*$i/24.0}]
                2dcvalue kf_uvcurve $t kf_u kf_v
                svalue kf_support $kf_u $kf_v kf_xs kf_ys kf_zs
                cvalue kf_curve3d $t kf_xc kf_yc kf_zc
                set dx [expr {[dval kf_xs]-[dval kf_xc]}]
                set dy [expr {[dval kf_ys]-[dval kf_yc]}]
                set dz [expr {[dval kf_zs]-[dval kf_zc]}]
                set distance [expr {sqrt($dx*$dx+$dy*$dy+$dz*$dz)}]
                if {$distance > $worst} {set worst $distance}
            }
        }
    }
    return $worst
}

restore $::aug_inputs/public/OCC13116_sh1.brep b1
restore $::aug_inputs/public/OCC13116_sh2.brep b2
kf_run_script sec {b1 b2} {
    explode b1 f
    explode b2 f
    mksurface s1 b1_3
    mksurface s2 b2_1
    mkface f1 s1 0 6.283185307179586 -10 10
    mkface f2 s2
    ttranslate f2 0 0 0.02
trotate f1 f2 2536.817 -462.5 0 0 0 1 37

    bsection sec f1 f2
}

kf_measure edges count sec edge
kf_measure vertices count sec vertex
kf_measure length length sec
kf_measure valid valid_shape sec
set kf_max_tol -1
set kf_tol_ok false
if {![catch {regexp {Tolerance MAX=([-+0-9.eE]+)} [tolerance sec] _ kf_max_tol}] && $kf_max_tol ne ""} {
    if {$kf_max_tol < 0.005} {set kf_tol_ok true}
}
kf_observe max_tol sec $kf_max_tol
kf_observe tol_ok sec $kf_tol_ok


set kf_gap -1
set kf_gap_ok false
if {![catch {set kf_gap [kf_support_gap sec {f1 f2}]}]} {
    if {$kf_gap <= 1e-5} {set kf_gap_ok true}
}
kf_observe gap sec $kf_gap
kf_observe gap_ok sec $kf_gap_ok


::single20::finish
