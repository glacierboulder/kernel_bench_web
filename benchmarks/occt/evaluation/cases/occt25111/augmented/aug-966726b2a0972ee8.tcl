set ::augmenter_assets [file join [file dirname [info script]] .. .. single20 occt-25111 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edge_count) {2 0 number}
set ::expected(length_norm) {53.1714 0.0053 number}
set ::expected(valid) {true 0 bool}

restore $::augmenter_assets/bug25111_s1.draw s1
restore $::augmenter_assets/bug25111_s2.draw s2
mkface first s1 -4.13891143580258e-013 6.28318530717959 -11.180339887499 0
mkface second s2 0 6.28318530717959 0 6.28318530717959
tscale first second 0 0 0 1.0
ttranslate first second -100.0 50.0 -20.0
kf_run_script result {first second} {
  bsection result first second
}
kf_measure edge_count count result edge
set length [kf_read_measure length result ""]
kf_observe length result $length
kf_observe length_norm result [expr {$length / 1.0}]
kf_measure valid valid_shape result

::single20::finish
