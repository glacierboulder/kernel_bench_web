set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29843 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(count_0) {5 0 number}
set ::expected(count_1) {1 0 number}
set ::expected(volume_2) {1176100 11.761 number}
set ::expected(valid_shape_3) {true 0 bool}
proc kfType {name} { return [string toupper [string range [whatis $name] [string length $name] end]] }
proc kfMark {kind index text} { puts "KF_CASE ${kind} ${index} [binary encode hex [encoding convertto utf-8 $text]]" }
proc kfDistance {name a b} { uplevel #0 [list distmini $name $a $b]; return "distance: [uplevel #0 [list dval ${name}_val]]" }
proc kfObserve {kind index command} {
  if {[catch {uplevel #0 $command} value]} { kfMark ${kind}_error $index $value } else { kfMark $kind $index $value }
}
kfMark constructing 0 {restore}
restore $::aug_inputs/public/bug29843_loc.brep pair
kfObserve object 0 {kfType pair}
if {![regexp {\mCOMPOUND\M} [kfType pair]]} {return}
kfMark constructing 1 {ttranslate}
ttranslate pair -10000000000 5000000000 -2000000000
kfObserve object 1 {kfType pair}
if {![regexp {\mCOMPOUND\M} [kfType pair]]} {return}
kfMark constructing 2 {compound_child}
copy pair _kf_compound_2
explode _kf_compound_2
copy _kf_compound_2_1 s1
kfObserve object 2 {kfType s1}
if {![regexp {\m(?:SOLID|FACE|EDGE|WIRE|SHELL|COMPOUND|COMPSOLID|VERTEX)\M} [kfType s1]]} {return}
kfMark constructing 3 {compound_child}
copy pair _kf_compound_3
explode _kf_compound_3
copy _kf_compound_3_2 s2
kfObserve object 3 {kfType s2}
if {![regexp {\m(?:SOLID|FACE|EDGE|WIRE|SHELL|COMPOUND|COMPSOLID|VERTEX)\M} [kfType s2]]} {return}

kf_run bcommon result s2 s1
kf_measure count_0 count result face
kf_measure count_1 count result solid
set props [vprops result 0.0000001 c]
if {![regexp -nocase {Mass\s*:\s*([-+0-9.eE]+)} $props match mass]} {error "volume missing"}
kf_observe volume_2 result $mass $mass
kf_measure valid_shape_3 valid_shape result
::single20::finish
