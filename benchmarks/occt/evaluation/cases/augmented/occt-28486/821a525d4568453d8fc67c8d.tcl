set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28486 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid) {true 0 bool}
set ::expected(face_count) {4 0 number}
set ::expected(area_ok_count) {4 0 number}
set ::expected(two_wire_count) {4 0 number}
set ::expected(total_wires) {8 0 number}
set ::expected(boundary_count) {4 0 number}
set ::expected(internal_count) {4 0 number}
set ::expected(other_wire_count) {0 0 number}

plane planeA 0 0 0 0 0 1
mkface faceA planeA -10 10 -10 10
copy faceA faceB
trotate faceB 0 0 0 1 0 0 20
line lineTool 0 0 0 0 1 0
mkedge edgeTool lineTool -8.0 8.0
trotate edgeTool 0 0 0 1 0 0 10.0
settolerance edgeTool 1.5
trotate faceA faceB edgeTool 0 0 0 1 1 1 37
kf_run_script result {faceA faceB edgeTool} {
bclearobjects
bcleartools
baddobjects faceA faceB
baddtools edgeTool
bfillds
bbuild result
set kf_valid [expr {[string match {*seems to be valid*} [checkshape result]] ? {true} : {false}}]
set kf_faces [explode result f]
set kf_face_count [llength $kf_faces]
set kf_area_ok 0
set kf_two_wire 0
set kf_total_wires 0
set kf_boundary 0
set kf_internal 0
set kf_other 0
foreach f $kf_faces {
  regexp {Mass\s*:\s*([-+0-9.eE]+)} [sprops $f] _ area
  if {abs($area - 200.0) < 0.01} {incr kf_area_ok}
  set ws [explode $f w]
  incr kf_total_wires [llength $ws]
  if {[llength $ws] == 2} {incr kf_two_wire}
  foreach w $ws {
    regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops $w] _ len
    set ne [llength [explode $w e]]
    if {abs($len - 60.0) < 0.01} {
      incr kf_boundary
    } elseif {$ne == 1 && abs($len - 8.0) < 0.01} {
      incr kf_internal
    } else {
      incr kf_other
    }
  }
}
}
kf_observe valid result $kf_valid
kf_observe face_count result $kf_face_count
kf_observe area_ok_count result $kf_area_ok
kf_observe two_wire_count result $kf_two_wire
kf_observe total_wires result $kf_total_wires
kf_observe boundary_count result $kf_boundary
kf_observe internal_count result $kf_internal
kf_observe other_wire_count result $kf_other

::single20::finish
