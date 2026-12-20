set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28491 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] 35d1ee645d68bcc932333533 public]
set ::expected(std_vertices) {2 0 number}
set ::expected(std_edges) {1 0 number}
set ::expected(std_length) {0.000533341 1e-07 number}
set ::expected(d2_vertices) {2 0 number}
set ::expected(d2_edges) {1 0 number}
set ::expected(d2_length) {0.000533341 1e-07 number}

pload MODELING
restore $::aug_public/public-original/cases/evaluation/cases/occt28491/bug24094_face.brep faceA_std
plane surfB_std 183.605 0.0 0.0 1.0 0.0 0.0 0.0 1.0 0.0
mkface faceB_std surfB_std
kf_run_script res_std {faceB_std faceA_std} {bsection res_std faceB_std faceA_std}
kf_measure std_vertices count res_std vertex
kf_measure std_edges count res_std edge
kf_measure std_length length res_std
restore $::aug_public/public-original/cases/evaluation/cases/occt28491/bug24094_face.brep faceA_2d
plane surfB_2d 183.605 0.0 0.0 1.0 0.0 0.0 0.0 1.0 0.0
mkface faceB_2d surfB_2d
kf_run_script res_2d {faceB_2d faceA_2d} {bsection res_2d faceB_2d faceA_2d -n2d1}
kf_measure d2_vertices count res_2d vertex
kf_measure d2_edges count res_2d edge
kf_measure d2_length length res_2d

::single20::finish
