set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27252 1]
source [file join [file dirname [info script]] runner.tcl]
set ::aug_tests [file join [file dirname [info script]] ca962a76f15f7fc230313e42 tests]
set ::expected(curves) {1 0 number}

restore $::aug_tests/bug27221.brep a
explode a
mkplane f a_2
prism p f -25 0 0
explode a_1 f
explode p f
ttranslate a_1_7 1000 -500 100
ttranslate p_3 1000 -500 100
set bopscript {
  foreach v [info globals c_*] { unset -nocomplain $v }
  set log [bopcurves a_1_7 p_3 -2d]
  set n 0
  foreach v [info globals c_*] {
    if {[info exists $v] && [string match "c_*" $v] && [string first "3d curve" [whatis $v]] >= 0} { incr n }
  }
  set result $n
}
set n [kf_run_script result {a_1_7 p_3} $bopscript]
kf_observe curves result $n

::single20::finish
