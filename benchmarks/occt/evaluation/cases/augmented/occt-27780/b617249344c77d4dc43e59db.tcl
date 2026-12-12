set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27780 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(curve_count) {1 0 number}
set ::expected(curve_exists) {true 0 bool}
set ::expected(pcurves_exist) {true 0 bool}
set ::expected(direction_p) {true 0 bool}
set ::expected(direction_t) {true 0 bool}

restore $::aug_inputs/public/inputs/buc60532a.brep p
restore $::aug_inputs/public/inputs/buc60532b.brep t1
tscale p 0 0 0 0.75
tscale t1 0 0 0 0.75
explode t1 f
set out [kf_run_script c {p t1_2} {
  set curves [bopcurves p t1_2 -2d -p 6.240662176421555 0.239999994635582 0.0003444488759544846 -5.001965745862519]
  set ::kf_n 0
  catch {regexp {([0-9]+) curve\(s\) found} $curves -> ::kf_n}
  if {[info exists c_1]} { set ::kf_ce true } else { set ::kf_ce false }
  if {[info exists c2d1_1] && [info exists c2d2_1]} { set ::kf_pe true } else { set ::kf_pe false }
  pcurve p
  trim c c2d1_1 0 1
  2dcvalue c 0 ua0 va0
  2dcvalue c 1 ua1 va1 dua dva
  dset ua01 ua1-ua0
  dset va01 va1-va0
  dset dot1 ua01*dua+va01*dva
  trim c2 c2d2_1 0 1
  2dcvalue c2 0 ub0 vb0
  2dcvalue c2 1 ub1 vb1 dub dvb
  dset ub01 ub1-ub0
  dset vb01 vb1-vb0
  dset dot2 ub01*dub+vb01*dvb
  set ::kf_dot1 [dval dot1]
  set ::kf_dot2 [dval dot2]
  if {$::kf_dot1 > 0} { set ::kf_ok1 true } else { set ::kf_ok1 false }
  if {$::kf_dot2 > 0} { set ::kf_ok2 true } else { set ::kf_ok2 false }
}]
kf_observe curve_count c $::kf_n
kf_observe curve_exists c $::kf_ce
kf_observe pcurves_exist c $::kf_pe
kf_observe dot_on_p c [expr {$::kf_dot1}]
kf_observe dot_on_t c [expr {$::kf_dot2}]
kf_observe direction_p c $::kf_ok1
kf_observe direction_t c $::kf_ok2

::single20::finish
