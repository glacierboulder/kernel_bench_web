set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-33244 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(count) {2 0 number}
set ::expected(has_3) {false 0 bool}
set PI180 0.017453292519943295
cone s1 122.33969353732829 -793.55687349779328 358.92734352035319 -1.05794851588922e-07 -1.3927833779457299e-08 0.999999999999994 [expr {0.78539816336096702 / $PI180}] 0.56000000006114903
cone s2 123.45599979135213 -794.79932475509315 358.92734362110002 -1.0579485006224201e-07 -1.3927835075682501e-08 0.999999999999994 [expr {0.78539816339624802 / $PI180}] 0.78539816339624802
set curves [kf_run intersect ii s2 s1]
kf_observe count ii [llength $curves]
kf_observe has_3 ii [expr {[isdraw ii_3] ? {true} : {false}}]
::single20::finish
