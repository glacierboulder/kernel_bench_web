set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-33244 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(count) {2 0 number}
set ::expected(has_3) {false 0 bool}
set PI180 0.017453292519943295
cone s1 -5.4465225850686885 2.1820506008826679 14.299737408141279 -1.05794851588922e-07 -1.3927833779457299e-08 0.999999999999994 [expr {0.78539816336096702 / $PI180}] 0.22400000002445963
cone s2 -5.0000000834591489 1.6850700979627082 14.29973744844 -1.0579485006224201e-07 -1.3927835075682501e-08 0.999999999999994 [expr {0.78539816339624802 / $PI180}] 0.31415926535849925
set curves [kf_run intersect ii s1 s2]
kf_observe count ii [llength $curves]
kf_observe has_3 ii [expr {[isdraw ii_3] ? {true} : {false}}]
::single20::finish
