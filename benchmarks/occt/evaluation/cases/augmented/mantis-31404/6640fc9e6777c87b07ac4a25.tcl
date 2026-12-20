set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-31404 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(faces_ab) {2 0 number}
set ::expected(faces_ba) {2 0 number}
set ::expected(valid_ab) {true 0 bool}
set ::expected(valid_ba) {true 0 bool}
set ::expected(bop_ab) {true 0 bool}
set ::expected(bop_ba) {true 0 bool}
set ::expected(tolok_ab) {true 0 bool}
set ::expected(tolok_ba) {true 0 bool}
set ::expected(area_match) {true 0 bool}
set ::expected(volume_match) {true 0 bool}
psphere sph1 25
plane p2 32 68 -27
psphere sph2 p2 75
compound sph1 sph2 pair
trotate pair 0 0 0 0 0 1 90
ttranslate pair 13 -7 5
explode pair so
kf_run_script fuse_ab {pair_1 pair_2} {
copy pair_1 a_ab
copy pair_2 b_ab
bfuse fuse_ab a_ab b_ab
}
kf_measure faces_ab count fuse_ab face
kf_measure valid_ab valid_shape fuse_ab
set bc_ab [bopcheck fuse_ab]
kf_observe bop_ab fuse_ab [expr {[regexp {OK} $bc_ab] ? "true" : "false"}]
set tol_ab [checkmaxtol fuse_ab]
kf_observe tolok_ab fuse_ab [expr {$tol_ab <= 2.e-7 ? "true" : "false"}]
set area_ab [kf_read_measure area fuse_ab {}]
set vol_ab [kf_read_measure volume fuse_ab {}]

kf_run_script fuse_ba {pair_1 pair_2} {
copy pair_1 a_ba
copy pair_2 b_ba
bfuse fuse_ba b_ba a_ba
}
kf_measure faces_ba count fuse_ba face
kf_measure valid_ba valid_shape fuse_ba
set bc_ba [bopcheck fuse_ba]
kf_observe bop_ba fuse_ba [expr {[regexp {OK} $bc_ba] ? "true" : "false"}]
set tol_ba [checkmaxtol fuse_ba]
kf_observe tolok_ba fuse_ba [expr {$tol_ba <= 2.e-7 ? "true" : "false"}]
set area_ba [kf_read_measure area fuse_ba {}]
set vol_ba [kf_read_measure volume fuse_ba {}]

set area_match [expr {abs($area_ab - $area_ba) <= 1.e-6 * max(1.0, abs($area_ab)) ? "true" : "false"}]
set volume_match [expr {abs($vol_ab - $vol_ba) <= 1.e-6 * max(1.0, abs($vol_ab)) ? "true" : "false"}]
kf_observe area_match fuse_ba $area_match
kf_observe volume_match fuse_ba $volume_match

::single20::finish
