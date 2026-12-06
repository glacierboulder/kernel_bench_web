set ::augmenter_assets [file join [file dirname [info script]] .. assets]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {2 0 number}
set ::expected(vertices) {3 0 number}
set ::expected(length) {22.2575 0.001 number}
set ::expected(valid) {true 0 bool}

pload MODELING
restore $::augmenter_assets/GEN758_nofog.rle a
explode a f
copy a_1 left
copy a_2 right
trotate left right 0 0 0 1 0 0 -30
kf_run_script result {left right} {
  bsection result left right
}
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
