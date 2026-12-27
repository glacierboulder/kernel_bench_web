set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-27032 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid_shape_0) {true 0 bool}
set ::expected(area_1) {1809490 20 number}
proc kfType {name} { return [string toupper [string range [whatis $name] [string length $name] end]] }
proc kfMark {kind index text} { puts "KF_CASE ${kind} ${index} [binary encode hex [encoding convertto utf-8 $text]]" }
proc kfDistance {name a b} { uplevel #0 [list distmini $name $a $b]; return "distance: [uplevel #0 [list dval ${name}_val]]" }
proc kfObserve {kind index command} {
  if {[catch {uplevel #0 $command} value]} { kfMark ${kind}_error $index $value } else { kfMark $kind $index $value }
}
kfMark constructing 0 {restore}
restore $::aug_inputs/public/OCC27032_sh.brep pair
kfObserve object 0 {kfType pair}
if {![regexp {\mCOMPOUND\M} [kfType pair]]} {return}
kfMark constructing 1 {translate}
translate pair -50 50 50
kfObserve object 1 {kfType pair}
if {![regexp {\mCOMPOUND\M} [kfType pair]]} {return}
kfMark constructing 2 {compound_child}
copy pair _kf_compound_2
explode _kf_compound_2
copy _kf_compound_2_1 first
kfObserve object 2 {kfType first}
if {![regexp {\mCOMPOUND\M} [kfType first]]} {return}
kfMark constructing 3 {compound_child}
copy pair _kf_compound_3
explode _kf_compound_3
copy _kf_compound_3_2 second
kfObserve object 3 {kfType second}
if {![regexp {\mSOLID\M} [kfType second]]} {return}

kf_run bcut result first second
kf_measure valid_shape_0 valid_shape result
kf_measure area_1 area result
::single20::finish
