set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-25385 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(edges) {14 0 number}
set ::expected(length) {36.2401 0.001 number}
set ::expected(section_valid) {true 0 bool}
set ::expected(tolerance_before) {0.0005038649 1e-07 number}
set ::expected(tolerance_after) {0.0005038649 1e-07 number}
set ::expected(tolerance_inflation) {true 0 bool}

proc kfMaxShapeTolerance {dumpText} {
  set maximum -1
  foreach {match value} [regexp -all -inline -line {Tolerance[ \t]*:[ \t]*(.*)$} $dumpText] {
    set value [string trim $value]
    if {![string is double -strict $value]} {return -1}
    if {$value > $maximum} {set maximum $value}
  }
  return $maximum
}
restore $::aug_inputs/public/bug25385_shell2.brep s
plane p 28.5 0 0 1 0 0 0 1 0
mkface f p
ttranslate s 10 -20 5
ttranslate f 10 -20 5
trotate s 0 0 0 1 1 1 23
trotate f 0 0 0 1 1 1 23
set preDump [dump s]
kf_run_script r {s f} {
  bop s f
  set ::kf_tol_after [kfMaxShapeTolerance [dump s]]
  bopsection r
}
set before [kfMaxShapeTolerance $preDump]
set after $::kf_tol_after
set inflation [expr {$before > 0 && $after > 0 && $after - $before <= 0.0001 + 0.0001 * $before}]
kf_measure edges count r edge
kf_measure length length r
kf_measure section_valid valid_shape r
kf_observe tolerance_before r $before
kf_observe tolerance_after r $after
kf_observe tolerance_inflation r [expr {$inflation ? "true" : "false"}]

::single20::finish
