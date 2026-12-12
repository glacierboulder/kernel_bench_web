set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-32701 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(defect_free) {true 0 bool}
set ::expected(valid) {true 0 bool}
set ::expected(nedges) {1 0 number}
set ::expected(nverts) {2 0 number}
set ::expected(length) {56.5773 0.001 number}
set ::expected(gap) {0 1e-06 number}
set ::expected(maxtol) {0 3e-05 number}

pload MODELING
set assets $::aug_inputs/public
restore [file join $assets bug32701s.brep] f1
restore [file join $assets bug32701t.brep] t
explode t f
copy t_3 f2
tscale f1 0 0 0 0.5
tscale f2 0 0 0 0.5
kf_run bsection sec f1 f2
kf_measure nedges count sec edge
kf_measure nverts count sec vertex
kf_measure length length sec
kf_measure valid valid_shape sec
set toltext [tolerance sec]
if {![regexp {Tolerance MAX=([-+0-9.eE]+)} $toltext _ maxtol]} {error "tolerance missing"}
kf_observe maxtol sec $maxtol
proc support_gap {shape faces} {
    global $shape {*}$faces
    global support curve3d uvcurve lo hi u v xs ys zs xc yc zc
    set worst 0.0
    foreach face $faces {
        mksurface support $face
        foreach edge [explode $shape e] {
            mkcurve curve3d $edge
            mk2dcurve uvcurve $edge $face
            bounds curve3d lo hi
            for {set i 0} {$i <= 24} {incr i} {
                set t [expr {[dval lo]+([dval hi]-[dval lo])*$i/24.0}]
                2dcvalue uvcurve $t u v
                svalue support u v xs ys zs
                cvalue curve3d $t xc yc zc
                set dx [expr {[dval xs]-[dval xc]}]
                set dy [expr {[dval ys]-[dval yc]}]
                set dz [expr {[dval zs]-[dval zc]}]
                set distance [expr {sqrt($dx*$dx+$dy*$dy+$dz*$dz)}]
                if {$distance > $worst} {set worst $distance}
            }
        }
    }
    return $worst
}
set g [support_gap sec {f1 f2}]
kf_observe gap sec $g
if {$g <= 1.0e-6 && $maxtol < 3.0e-5} {
    kf_observe defect_free sec true
} else {
    kf_observe defect_free sec false
}

::single20::finish
