set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-26796 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(solid_count) {4 0 number}
set ::expected(all_valid) {true 0 bool}
set ::expected(component_volumes) {true 0 bool}
set ::expected(solid_area) {true 0 bool}
set ::expected(preserved_centroid) {true 0 bool}

pload TOPTEST
set gap 1.8e-07
set degrees 15
set rigid 0
set lower_second [expr {10.0+$gap}]
box first 10 10 10
box second $lower_second 0 0 10 10 10
explode second f
copy second_1 splitter
trotate splitter 0 5 5 0 1 0 $degrees
mksurface plane_support splitter
mkface splitter plane_support -100 100 -100 100
if {$rigid} {ttranslate first second splitter 17 -29 43}
proc kf_solid_mass {command shape} {
    if {[catch {uplevel #0 [list $command $shape -full]} text]} {return ""}
    if {![regexp {Mass\s*:\s*([-+0-9.eE]+)} $text unused value]} {return ""}
    if {![string is double -strict $value]} {return ""}
    return $value
}
kf_run_script result {first second splitter} {
    bclearobjects
    bcleartools
    baddobjects first second splitter
    bfillds
    bbuild result
}
set solids {}
catch {set solids [explode result so]}
set nsolids [llength $solids]
set theta [expr {$degrees*acos(-1)/180.0}]
set slope [expr {tan($theta)}]
set intercept [expr {($lower_second-5*sin($theta))/cos($theta)}]
set first_crossing [expr {(10-$intercept)/$slope}]
set second_crossing [expr {($lower_second-$intercept)/$slope}]
set first_wedge [expr {5.0*pow(10-$intercept,2)/$slope}]
set second_wedge [expr {5.0*pow($intercept+10*$slope-$lower_second,2)/$slope}]
set expected_volumes [lsort -real [list $first_wedge [expr {1000-$first_wedge}] $second_wedge [expr {1000-$second_wedge}]]]
set observed_volumes {}
set area 0.0
set validity_ok [expr {$nsolids == 4}]
set mass_ok 1
foreach solid $solids {
    if {[catch {checkshape $solid} validity] || [string first "This shape seems to be valid" $validity] < 0} {
        set validity_ok 0
    }
    set v [kf_solid_mass vprops $solid]
    set a [kf_solid_mass sprops $solid]
    if {$v eq "" || $a eq ""} {
        set mass_ok 0
    } else {
        lappend observed_volumes $v
        set area [expr {$area+$a}]
    }
}
set volume_ok [expr {$mass_ok && [llength $observed_volumes] == 4}]
if {$volume_ok} {
    set observed_volumes [lsort -real $observed_volumes]
    foreach actual $observed_volumes expected_volume $expected_volumes {
        if {abs($actual-$expected_volume) > 1e-4} {set volume_ok 0}
    }
}
set expected_area [expr {1200+20*($first_crossing+10-$second_crossing)/cos($theta)}]
set area_ok [expr {$mass_ok && $nsolids == 4 && abs($area-$expected_area) <= 1e-3}]
set centroid_ok 0
if {$nsolids == 4} {
    eval compound $solids solids_only
    if {![catch {vprops solids_only cx cy cz -full; set x [dval cx]; set y [dval cy]; set z [dval cz]}] && [string is double -strict $x] && [string is double -strict $y] && [string is double -strict $z]} {
        set expected_x [expr {10+$gap/2.0+($rigid ? 17 : 0)}]
        set expected_y [expr {5+($rigid ? -29 : 0)}]
        set expected_z [expr {5+($rigid ? 43 : 0)}]
        set centroid_error [expr {sqrt(pow($x-$expected_x,2)+pow($y-$expected_y,2)+pow($z-$expected_z,2))}]
        set centroid_ok [expr {$centroid_error <= 1e-6}]
    }
}
kf_observe solid_count result $nsolids
kf_observe all_valid result [expr {$validity_ok ? "true" : "false"}]
kf_observe component_volumes result [expr {$volume_ok ? "true" : "false"}]
kf_observe solid_area result [expr {$area_ok ? "true" : "false"}]
kf_observe preserved_centroid result [expr {$centroid_ok ? "true" : "false"}]

::single20::finish
