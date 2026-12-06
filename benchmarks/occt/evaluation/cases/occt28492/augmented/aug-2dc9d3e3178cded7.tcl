set ::augmenter_assets [file join [file dirname [info script]] .. assets]
source [file join [file dirname [info script]] runner.tcl]

restore $::augmenter_assets/a350.brep a
restore $::augmenter_assets/b350.brep b
kf_run_script sec {a b} {
  tscale a 0 0 0 0.5
tscale b 0 0 0 0.5
  bsection sec a b
}
kf_measure edges count sec edge
kf_measure vertices count sec vertex
kf_measure valid valid_shape sec
set reference {0.63425 0.63425 0.65 0.65 0.66655 0.66655 0.67596 0.67596 1.23207 1.23207 1.23997 1.23997 1.3 1.33289 1.33289 2.04206 5.73109 5.73109}
set scale 0.5
set lengths {}
foreach e [explode sec e] {
  if {![regexp {Mass\s*:\s*([-+0-9.eE]+)} [lprops $e] _ length]} {
    error "section edge length unavailable"
  }
  lappend lengths $length
}
set lengths [lsort -real $lengths]
set lengths_ok [expr {[llength $lengths] == [llength $reference]}]
if {$lengths_ok} {
  foreach actual $lengths expected $reference {
    if {abs($actual - $expected * $scale) > 0.001 * $scale} {
      set lengths_ok 0
      break
    }
  }
}
if {$lengths_ok} {
  kf_observe lengths_ok sec true
} else {
  kf_observe lengths_ok sec false
}

::single20::finish
