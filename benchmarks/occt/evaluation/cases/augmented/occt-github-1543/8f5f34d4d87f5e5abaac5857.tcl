set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-github-1543 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_public [file join [file dirname [info script]] 8f5f34d4d87f5e5abaac5857 public]
set ::expected(valid) {true 0 bool}
set ::expected(solids) {1 0 number}
set ::expected(volume) {5847.38 0.1 number}

pcylinder cylinder 8.0 30.0
restore $::aug_public/existing-neighborhood/evaluation/cases/single20/occt-github-1543/1/inputs/tool-offset.brep tool
ttranslate tool 0 0 0.0
kf_run_script result {cylinder tool} {bcut result cylinder tool}
kf_measure valid valid_shape result
kf_measure solids count result solid
kf_measure volume volume result

::single20::finish
