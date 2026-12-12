set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues mantis-32942 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(result_exists) {true 0 bool}
restore $::aug_inputs/bug32942.brep a
kf_run_script result {a} {explode a
trotate a_1 0 0 0 0 0 1 90
trotate a_2 0 0 0 0 0 1 90
ttranslate a_1 13 -7 5
ttranslate a_2 13 -7 5
bcommon result a_1 a_2
}
set _kf_faces [explode result F]
if {[llength $_kf_faces] > 0} {set _kf_exists true} else {set _kf_exists false}
kf_observe result_exists result $_kf_exists

::single20::finish
