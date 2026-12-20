set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-30703 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(solution_count) {1 0 number}
set ::expected(total_curve_length) {18.23312557497128 0.001 number}
set ::expected(named_result_curve) {true 0 bool}
set ::expected(result_exists) {true 0 bool}

proc kf_total_length {curves} {
  set total 0.0
  foreach c $curves {
    set report [uplevel #0 [list length $c 1.0e-4]]
    if {![regexp {is ([-+0-9.eE]+)} $report -> value]} {
      error "cannot parse curve length report: $report"
    }
    set total [expr {$total + $value}]
  }
  return $total
}
proc kf_named_curve {name} {
  if {[catch {set text [uplevel #0 [list whatis $name]]}]} { return false }
  if {[regexp -nocase {is a[ \t]+[^\n]*curve} $text]} { return true }
  return false
}

restore $::aug_inputs/bug30703s1 f1s
restore $::aug_inputs/bug30703s2 f2s
mkface f1 f1s
mkface f2 f2s
kf_run_script res {f1 f2} {
  restore $::aug_inputs/bug30703s1 s1
  restore $::aug_inputs/bug30703s2 s2
  
  set kf_curves [intersect res s1 s2 -1000 1000 -1000 1000 0 1 0.01 0.03]
  set kf_count [llength $kf_curves]
  set kf_total [kf_total_length $kf_curves]
  set kf_named [kf_named_curve res]
  set kf_exists [expr {$kf_count > 0 ? "true" : "false"}]
}
kf_observe solution_count res $kf_count
kf_observe total_curve_length res $kf_total
kf_observe named_result_curve res $kf_named
kf_observe result_exists res $kf_exists

::single20::finish
