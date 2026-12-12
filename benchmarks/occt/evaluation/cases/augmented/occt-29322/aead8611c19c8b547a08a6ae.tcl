set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29322 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {2 0 number}
set ::expected(edges) {1 0 number}
set ::expected(length) {10 0.001 number}
set ::expected(valid) {true 0 bool}

line line1 0.0 0.0 0.0 0 0 1
mkedge e1 line1 0 10.0
line line2 0.0 0.49 0.0 0 0 1
mkedge e2 line2 0 10.0
vertex v1 0.0 0.245 0.0
settolerance v1 0.25
vertex v2 0.0 0.245 10.0
settolerance v2 0.25
kf_run_script result {e1 e2 v1 v2} {
bclearobjects
bcleartools
baddobjects e1 e2 v1 v2
bfillds
bbuild result
}
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
