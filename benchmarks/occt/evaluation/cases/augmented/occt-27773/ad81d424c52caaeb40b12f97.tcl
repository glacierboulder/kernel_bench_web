set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27773 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vertices) {2 0 number}
set ::expected(matches_analytic) {true 0 bool}
set cx 0.0
set cy 0.0
set r 20.0
set off 10.0
set nx -0.9998476951563913
set ny -0.017452406437283477
set lx 0.0
set ly 0.0
circle c $cx $cy 0 $r
offset c1 c $off 0 0 1
mkedge e1 c1
vertex v1 0.6108342253049217 -34.99466933047369 0
vertex v2 -0.6108342253049217 34.99466933047369 0
edge e2 v1 v2
kf_run_script result {e1 e2} {
bsection result e1 e2
}
kf_measure vertices count result vertex
set nverts [kf_read_measure count result vertex]
set ok false
if {$nverts == 2} {
  explode result v
  set good 1
  foreach p {result_1 result_2} {
    if {[catch {getcoords $p} coords]} {set good 0; continue}
    if {![regexp {:\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)} $coords -> px py pz]} {set good 0; continue}
    set px [expr {double($px)}]
    set py [expr {double($py)}]
    set pz [expr {double($pz)}]
    set rho [expr {sqrt(($px-$cx)**2+($py-$cy)**2)}]
    set ldist [expr {abs(($px-$lx)*$nx+($py-$ly)*$ny)}]
    if {abs($rho-$r-$off) > 1e-5 || $ldist > 1e-5 || abs($pz) > 1e-7} {set good 0}
  }
  if {$good} {set ok true}
}
kf_observe matches_analytic result $ok

::single20::finish
