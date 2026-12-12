set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26310 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(num_curves) {4 0 number}
set ::expected(section_edges) {6 0 number}
set ::expected(section_alone) {0 0 number}
set ::expected(section_vertices) {6 0 number}
set ::expected(section_valid) {true 0 bool}
set ::expected(support_max) {0 1e-06 number}

pload TOPTEST
restore $::aug_inputs/public/OCC26310-b1.brep first
restore $::aug_inputs/public/OCC26310-b2.brep second
trotate first -30480 52730.4 37000 1 2 3 47
trotate second -30480 52730.4 37000 1 2 3 47
explode first f
explode second f
kf_run_script curves {first second} {
  catch {bopcurves first_1 second_1 -2d} log
  set curves {}
  for {set i 1} {$i<32} {incr i} {
    if {[string first "3d curve" [whatis c_$i]]<0} {break}
    lappend curves c_$i
  }
  set ::nf_curves [llength $curves]
  set ::nf_support 0.0
  if {[llength $curves] > 0} {
    array set cyl {}
    foreach face {first_1 second_1} {
      mksurface sf_$face $face
      set info [dump sf_$face]
      regexp {Origin\s*:\s*([-+0-9.eE]+),\s*([-+0-9.eE]+),\s*([-+0-9.eE]+)} $info unused ox oy oz
      regexp {Axis\s*:\s*([-+0-9.eE]+),\s*([-+0-9.eE]+),\s*([-+0-9.eE]+)} $info unused dx dy dz
      regexp {Radius\s*:\s*([-+0-9.eE]+)} $info unused radius
      set nn [expr {sqrt($dx*$dx+$dy*$dy+$dz*$dz)}]
      set cyl($face) [list $ox $oy $oz [expr {$dx/$nn}] [expr {$dy/$nn}] [expr {$dz/$nn}] $radius]
    }
    foreach curve $curves {
      bounds $curve low high
      set a [dval low]
      set b [dval high]
      for {set i 0} {$i<=32} {incr i} {
        cvalue $curve [expr {$a+($b-$a)*$i/32.0}] px py pz
        foreach face {first_1 second_1} {
          lassign $cyl($face) ox oy oz dx dy dz radius
          set x [expr {[dval px]-$ox}]
          set y [expr {[dval py]-$oy}]
          set z [expr {[dval pz]-$oz}]
          set along [expr {$x*$dx+$y*$dy+$z*$dz}]
          set value [expr {abs(sqrt(pow($x-$along*$dx,2)+pow($y-$along*$dy,2)+pow($z-$along*$dz,2))-$radius)}]
          if {$value>$::nf_support} {set ::nf_support $value}
        }
      }
    }
  }
}
kf_observe num_curves curves $::nf_curves
kf_observe support_max curves $::nf_support
kf_run_script section {first second} {
  bsection section first second
  set ::nf_alone -1
  catch {regexp {nb alone Vertices : ([-0-9.+eE]+)} [checksection section] unused ::nf_alone}
}
kf_measure section_edges count section edge
kf_measure section_vertices count section vertex
kf_observe section_alone section $::nf_alone
kf_measure section_valid valid_shape section

::single20::finish
