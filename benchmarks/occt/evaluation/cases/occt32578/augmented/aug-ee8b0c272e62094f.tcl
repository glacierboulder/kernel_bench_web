set ::augmenter_assets [file join [file dirname [info script]] .. assets]
source [file join [file dirname [info script]] runner.tcl]

restore $::augmenter_assets/bug32578_face.brep face
restore $::augmenter_assets/bug32578_edges.brep edges
trotate face 36 5.75 0 1 0 0 30
trotate edges 36 5.75 0 1 0 0 30
set tools [explode edges]
kf_run_script result {face edges} {
  bfuzzyvalue 0.01
  bclearobjects
  bcleartools
  baddobjects face
  baddtools {*}$tools
  bfillds
  catch {bsplit result} split_message
}
set exists false
if {[isdraw result]} {set exists true}
kf_observe result_exists result $exists

::single20::finish
