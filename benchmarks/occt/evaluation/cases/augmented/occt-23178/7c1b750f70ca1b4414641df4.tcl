set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-23178 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {6 0 number}
set ::expected(total_length) {158.856 0.002 number}
set ::expected(max_distance) {0 2e-07 number}
pload MODELING
cylinder s1 9.999999999626 2.71672286773582 0.41951781556156 -1.0 0.0 0.0 0.0 0.0 1.0 20.0
cylinder s2 19.999999999626 18.2803921136574 0.23674601166214 0.0 -0.75870713028692 0.651431877061437 0.0 -0.651431877061437 -0.75870713028692 10.0
mkface f1 s1 0 2*pi -70.0 70.0
mkface f2 s2 0 2*pi -70.0 70.0
kf_run bsection res f1 f2

set edges [llength [explode res e]]
set length -1
regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops res] _ length
set maxDist 0
foreach edge [explode res e] {
    mkcurve curve $edge
    bounds curve u1 u2
    foreach surface {s1 s2} {
        set report [xdistcs curve $surface $u1 $u2 33]
        set samples [regexp -all -inline {D=([-+0-9.eE]+)} $report]
        if {[llength $samples] < 66} {error "Incomplete surface distance samples"}
        foreach {_ dist} $samples {if {$dist > $maxDist} {set maxDist $dist}}
    }
}
kf_observe edges res $edges
kf_observe total_length res $length
kf_observe max_distance res $maxDist

::single20::finish
