set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-github-1543 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid) {true 0 bool}
set ::expected(solids) {1 0 number}
set ::expected(volume) {5828.75 0.1 number}

pcylinder cylinder 8.0 30.0
restore $::aug_inputs/public/tool-original.brep tool
ttranslate tool 0 0 -1.0
kf_run_script result {cylinder tool} {bcut result cylinder tool}
kf_measure valid valid_shape result
kf_measure solids count result solid
kf_measure volume volume result

::single20::finish
