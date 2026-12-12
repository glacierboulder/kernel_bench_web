set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-24905 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(section_edges) {8 0 number}
set ::expected(section_vertices) {8 0 number}
set ::expected(section_length) {3965.07 0.1 number}
set ::expected(section_closed) {true 0 bool}
set ::expected(cut_faces) {7 0 number}
set ::expected(cut_volume) {3472420 100 number}

circle c1 0 0 0 0 -1 0 75
circle c2 0 0 0 0 -1 0 65
mkedge c1 c1
mkedge c2 c2
wire c1 c1
wire c2 c2
orientation c2 R
mkplane f1 c1 1
add c2 f1
prism p1 f1 0 1000 0
trotate p1 0 0 0 0 0 1 180
circle c3 50 500 -2000 0 0 1 50
mkedge c3 c3
wire c3 c3
mkplane f2 c3 1
prism p2 f2 0 0 4000
trotate p2 0 500 0 1 0 0 -77
trotate p2 0 0 0 0 0 1 180
ttranslate p1 0 0 32
ttranslate p2 0 0 32
ttranslate p2 0 0 0
kf_run_script cutResult {p1 p2} {
    bclearobjects
    bcleartools
    baddobjects p1
    baddtools p2
    bfillds
    bbop cutResult 2
}
kf_measure cut_faces count cutResult face
kf_measure cut_solids count cutResult solid
kf_measure cut_volume volume cutResult
kf_measure cut_valid valid_shape cutResult
kf_run_script sectionResult {p1 p2} {
    bclearobjects
    bcleartools
    baddobjects p1
    baddtools p2
    bfillds
    bbop sectionResult 4
}
kf_measure section_edges count sectionResult edge
kf_measure section_vertices count sectionResult vertex
kf_measure section_length length sectionResult
if {[string match {*Section is OK*} [checksection sectionResult -r 0]]} {set closed true} else {set closed false}
kf_observe section_closed sectionResult $closed

::single20::finish
