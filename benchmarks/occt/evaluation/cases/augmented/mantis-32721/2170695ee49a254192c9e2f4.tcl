set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-32721 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] 2170695ee49a254192c9e2f4 tests]
set ::expected(result_exists) {true 0 bool}
restore $::aug_tests/bug32721.brep prism
pcone cone 6 0 10
kf_run bcommon r cone prism
set exists false
if {![catch {set parts [explode r f]}] && [llength $parts] > 0} {set exists true}
kf_observe result_exists r $exists

::single20::finish
