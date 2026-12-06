source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {2 0}
set ::expected(interference_points) {2 0}
set ::expected(x_min) {-2.7071067811865475 1e-09}
set ::expected(x_max) {-1.2928932188134525 1e-09}
set ::expected(y_min) {1.5 1e-09}
set ::expected(y_max) {1.5 1e-09}
set ::expected(z_min) {-0.75 1e-09}
set ::expected(z_max) {-0.75 1e-09}

beziercurve parab 3 -10.0 0 0.995 0 0 -1.005 10.0 0 0.995
mkedge e parab
settolerance e 0.01
plane p 0 0 0 0 0 1
mkface f p -20.0 20.0 -20.0 20.0
if {-2.0 != 0 || 1.5 != 0 || -0.75 != 0} {
  ttranslate e -2.0 1.5 -0.75
  ttranslate f -2.0 1.5 -0.75
}
kf_run_script result {e f} {
  bclearobjects
  bcleartools
  baddobjects e
  baddtools f
  bfillds
  set interferences [bopinterf e f]
  set nv [bopnews v]
  set ::interference_points [regexp -all {\([0-9]+, [0-9]+, [0-9]+\)} $interferences]
  if {[llength $nv] == 0} {
    compound result
  } else {
    eval compound $nv result
  }
  set ::xs {}
  set ::ys {}
  set ::zs {}
  foreach v $nv {
    mkpoint pos $v
    coord pos px py pz
    lappend ::xs [dval px]
    lappend ::ys [dval py]
    lappend ::zs [dval pz]
  }
  set ::xs [lsort -real $::xs]
  set ::ys [lsort -real $::ys]
  set ::zs [lsort -real $::zs]
  set ::xmin [lindex $::xs 0]
  set ::xmax [lindex $::xs end]
  set ::ymin [lindex $::ys 0]
  set ::ymax [lindex $::ys end]
  set ::zmin [lindex $::zs 0]
  set ::zmax [lindex $::zs end]
}
kf_measure vertices count result vertex
kf_observe interference_points result $::interference_points
kf_observe x_min result $::xmin
kf_observe x_max result $::xmax
kf_observe y_min result $::ymin
kf_observe y_max result $::ymax
kf_observe z_min result $::zmin
kf_observe z_max result $::zmax

::single20::finish
