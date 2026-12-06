set ::augmenter_assets [file join [file dirname [info script]] .. assets]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(exists) {true 0 bool}
set ::expected(edges) {1 0 number}
set ::expected(vertices) {2 0 number}
set ::expected(length) {0.00670288413697581 1e-07 number}
set ::expected(valid) {true 0 bool}

restore $::augmenter_assets/bug30354_Face_14.brep f
restore $::augmenter_assets/bug30354_vol_neg.brep g
ttranslate f 0.001 0.001 0
ttranslate g 0.001 0.001 0
kf_run_script result {f g} {
    bclearobjects
    bcleartools
    baddobjects f
    baddtools g
    bfillds
    bbop result 4
}
kf_observe exists result [expr {[isdraw result] ? "true" : "false"}]
if {[isdraw result]} {
kf_measure edges count result edge
kf_measure vertices count result vertex
kf_measure length length result
kf_measure valid valid_shape result
}

::single20::finish
