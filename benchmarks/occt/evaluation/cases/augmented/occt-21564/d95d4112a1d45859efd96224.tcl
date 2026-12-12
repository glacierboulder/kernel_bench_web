set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-21564 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(poles) {2 0 number}
set ::expected(edges) {1 0 number}
set ::expected(length) {22.360679775 0.001 number}
set ::expected(valid) {true 0 bool}
plane pa 0 0 0 0 0 1
trim ta pa -10 10 -10 10
convert sa ta
mkface fa sa
plane pb 0 0 0 1 2 0
mkface fb pb -15 15 -15 15
trotate fa 2 -1 3 1 2 3 57
trotate fb 2 -1 3 1 2 3 57
set pair {fa fb}
set args {}
kf_run bsection result {*}$pair {*}$args
set poles -1
regexp {([0-9]+) Poles} [dump result] _ poles
kf_observe poles result $poles
kf_measure edges count result edge
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
