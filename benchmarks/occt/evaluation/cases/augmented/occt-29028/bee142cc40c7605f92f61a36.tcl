set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29028 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] bee142cc40c7605f92f61a36 tests]
set ::expected(nbedges) {2 0 number}
set ::expected(nvertices) {2 0 number}
set ::expected(length) {8.5688 0.001 number}
set ::expected(valid) {true 0 bool}
set ::expected(support_f1) {true 0 bool}
set ::expected(support_f2) {true 0 bool}
pload MODELING
restore $::aug_tests/shared-1.draw f1
restore $::aug_tests/shared-2.draw f2
kf_run_script result {f1 f2} {
bop f1 f2
bopsection result
}

kf_measure nbedges count result edge
kf_measure nvertices count result vertex
kf_measure length length result
kf_measure valid valid_shape result


set edges [explode result e]
set ok_f1 1
set ok_f2 1
set worst_f1 -1.0
set worst_f2 -1.0
foreach edge $edges {
  mkcurve measured $edge
  bounds measured lo hi
  for {set j 0} {$j <= 20} {incr j} {
    set t [expr {[dval lo]+([dval hi]-[dval lo])*$j/20.0}]
    cvalue measured $t px py pz
    vertex probe [dval px] [dval py] [dval pz]
    foreach face {f1 f2} {
      dset delta_val -1
      distmini delta probe $face
      set val [dval delta_val]
      if {![string is double -strict $val] || $val < 0} {
        set ok_$face 0
      } elseif {$val > [set worst_$face]} {
        set worst_$face $val
      }
    }
  }
}
foreach face {f1 f2} {
  if {[set ok_$face] && [set worst_$face] >= 0 && [set worst_$face] <= 1e-5} {
    kf_observe support_$face result true
  } else {
    kf_observe support_$face result false
  }
}


::single20::finish
