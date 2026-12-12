set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-33639 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid) {true 0 bool}
set ::expected(solids) {1 0 number}
set ::expected(volume) {879203614.534149 87.9203614534149 number}
set ::expected(area) {7737413.0044 0.77374130044 number}
set ::expected(kept_positive) {true 0 bool}
set ::expected(kept_negative) {true 0 bool}
set ::expected(removed_positive) {false 0 bool}
set ::expected(removed_negative) {false 0 bool}

pload TOPTEST
ptorus first 750 250 360
pcone second 200 0 2000
trotate second 0 0 0 1 0 0 90
ttranslate second 0 1000 0
trotate first second 0 0 0 1 0 0 90
ttranslate first second 17 -29 43
kf_run_script result {first second} {
    bcut result first second
}
set vt [vprops result 1e-10 -full]
if {![regexp {Mass\s*:\s*([-+0-9.eE]+)} $vt -> vol]} {error "no volume"}
kf_observe volume result $vol
set at [sprops result 1e-10 -full]
if {![regexp {Mass\s*:\s*([-+0-9.eE]+)} $at -> ar]} {error "no area"}
kf_observe area result $ar
kf_measure valid valid_shape result
kf_measure solids count result solid
set solids2 [explode result so]
point w_kept_positive 767.0 -29.0 43.0
set st [bclassify [lindex $solids2 0] w_kept_positive 1e-7]
kf_observe kept_positive result [expr {[string match *IN* $st] ? "true" : "false"}]
point w_kept_negative -733.0 -29.0 43.0
set st [bclassify [lindex $solids2 0] w_kept_negative 1e-7]
kf_observe kept_negative result [expr {[string match *IN* $st] ? "true" : "false"}]
point w_removed_positive 17.0 -29.0 793.0
set st [bclassify [lindex $solids2 0] w_removed_positive 1e-7]
kf_observe removed_positive result [expr {[string match *IN* $st] ? "true" : "false"}]
point w_removed_negative 17.0 -29.0 -707.0
set st [bclassify [lindex $solids2 0] w_removed_negative 1e-7]
kf_observe removed_negative result [expr {[string match *IN* $st] ? "true" : "false"}]


::single20::finish
