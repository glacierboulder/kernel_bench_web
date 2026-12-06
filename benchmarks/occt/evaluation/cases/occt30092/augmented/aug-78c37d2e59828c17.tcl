set ::augmenter_assets [file join [file dirname [info script]] .. assets]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {5 0 number}
set ::expected(edges) {4 0 number}
set ::expected(length) {1250.23 0.02 number}
set ::expected(valid) {true 0 bool}

restore $::augmenter_assets/bug26795_c.brep c
explode c f
line l 20004.79838769 2164.224708162 210.8580203953 -0.716336050762455 0.65536108806844 0.239508886314894
mkedge e l -0.15 0.15
settolerance e 0.04
kf_run_script result {c_1 c_2 e} {

  bclearobjects
  bcleartools
  baddobjects c_2
  baddtools e
  bfillds
  bsplit c_2
  bclearobjects
  bcleartools
  baddobjects e c_1
  baddtools c_2
  bfillds
  bbop result 4
}
kf_measure vertices count result vertex
kf_measure edges count result edge
kf_measure length length result
kf_measure valid valid_shape result

::single20::finish
