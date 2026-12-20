set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29972 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {6 0 number}
set ::expected(edge_count) {6 0 number}
set ::expected(endpoint_count) {4 0 number}
set ::expected(pair_count) {6 0 number}
set ::expected(max_pair_distance) {0 3e-06 number}
set ::expected(section_continuity) {true 0 bool}

torus s1 -78.67573243064075 2.467431672895067 164.28341641030545 -0.4155149486499241 0.4063011952712349 -0.8137976813493738 0.9076733711903687 0.24321034680169396 -0.3420201433256687 23.0 10.0
cylinder s2 -69.00946867899393 -31.117350986808766 180.67322174118274 -0.4155149486499241 0.4063011952712349 -0.8137976813493738 0.9076733711903687 0.24321034680169396 -0.3420201433256687 10.0

mkface f1 s1 0 6.283185307179586 0 6.283185307179586
mkface f2 s2 0 6.283185307179586 -100 100
kf_run_script rs {f1 f2} {
  foreach a [directory res*] {unset $a}
  intersect res s1 s2 1.0e-4
  if {[info exists res]} {renamevar res res_1}
  bclearobjects
  bcleartools
  set ic 1
  while {1} {
    if {![info exists res_$ic]} {break}
    bounds res_$ic U1 U2
    if {[dval U2-U1] < 1.0e-9} {puts "Error: Wrong curve's range!"}
    mkedge ee res_$ic
    baddobjects ee
    incr ic
  }

  set ::v_curve_count [expr {$ic - 1}]
  bfillds
  bbuild rs
  set ::v_edge_count -1
  if {[regexp {EDGE +: +([-0-9.+eE]+)} [nbshapes rs] -> v_ec]} {
    set ::v_edge_count [expr {int($v_ec)}]
  }
  set ::v_nbv -1
  set ::v_pairs 0
  set ::v_maxd 0.0
  set rep [checksection rs -r 4]
  if {[regexp {nb alone Vertices : ([-0-9.+eE]+)} $rep -> v_nb]} {
    set ::v_nbv [expr {int($v_nb)}]
  }
  if {$::v_nbv >= 2} {
    for {set i 1} {$i < $::v_nbv} {incr i} {
      for {set j [expr {$i + 1}]} {$j <= $::v_nbv} {incr j} {
        distmini dd alone_$i alone_$j
        set d [expr {double([dval dd_val])}]
        if {$d > $::v_maxd} {set ::v_maxd $d}
        incr ::v_pairs
      }
    }
  }
  set ::v_continuity false
  set expected_pairs [expr {$::v_nbv * ($::v_nbv - 1) / 2}]
  if {$::v_nbv >= 2 && $::v_pairs > 0 && $::v_pairs == $expected_pairs && $::v_maxd <= 3.0e-6} {
    set ::v_continuity true
  }
}

kf_observe curve_count rs $::v_curve_count
kf_observe edge_count rs $::v_edge_count
kf_observe endpoint_count rs $::v_nbv
kf_observe pair_count rs $::v_pairs
kf_observe max_pair_distance rs $::v_maxd
kf_observe section_continuity rs $::v_continuity

::single20::finish
