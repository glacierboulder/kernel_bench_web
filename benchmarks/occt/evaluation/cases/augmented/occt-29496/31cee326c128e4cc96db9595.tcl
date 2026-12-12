set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29496 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {3 0 number}
set ::expected(edges) {3 0 number}
set ::expected(free_ends) {0 0 number}
set ::expected(tolerance_ok) {true 0 bool}
set ::expected(max_tolerance) {2.5e-05 1e-06 number}
set ::expected(length) {620.026 0.001 number}

restore $::aug_inputs/public/bug25994_body.brep body
restore $::aug_inputs/public/bug25994_wing.brep wing
trotate body wing 0 0 0 0 0 1 19
kf_run_script sect {body wing} {bsection sect body wing}
kf_measure vertices count sect vertex
kf_measure edges count sect edge
kf_measure length length sect
set counts [nbshapes sect]
regexp {nb alone Vertices\s*:\s*([0-9]+)} [checksection sect] _ alone
kf_observe free_ends sect $alone
regexp {Tolerance MAX=([-+0-9.eE]+)} [tolerance sect] _ tol
kf_observe max_tolerance sect $tol
kf_observe tolerance_ok sect [expr {$tol < 0.00005 ? "true" : "false"}]

::single20::finish
