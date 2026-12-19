set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-30760 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(count_0) {1 0 number}
set ::expected(count_1) {14 0 number}
set ::expected(volume_2) {0.000106046 1e-08 number}
set ::expected(valid_shape_3) {true 0 bool}
proc kfType {name} { return [string toupper [string range [whatis $name] [string length $name] end]] }
proc kfMark {kind index text} { puts "KF_CASE ${kind} ${index} [binary encode hex [encoding convertto utf-8 $text]]" }
proc kfDistance {name a b} { uplevel #0 [list distmini $name $a $b]; return "distance: [uplevel #0 [list dval ${name}_val]]" }
proc kfObserve {kind index command} {
  if {[catch {uplevel #0 $command} value]} { kfMark ${kind}_error $index $value } else { kfMark $kind $index $value }
}
kfMark constructing 0 {restore}
restore $::aug_inputs/public/bug30760_shapes.brep modelA
kfObserve object 0 {kfType modelA}
if {![regexp {\mCOMPOUND\M} [kfType modelA]]} {return}
kfMark constructing 1 {restore}
restore $::aug_inputs/public/bug30760_shapes.brep modelB
kfObserve object 1 {kfType modelB}
if {![regexp {\mCOMPOUND\M} [kfType modelB]]} {return}
kfMark constructing 2 {compound_child}
copy modelA _kf_compound_2
explode _kf_compound_2
copy _kf_compound_2_1 pairA
kfObserve object 2 {kfType pairA}
if {![regexp {\mCOMPOUND\M} [kfType pairA]]} {return}
kfMark constructing 3 {compound_child}
copy pairA _kf_compound_3
explode _kf_compound_3
copy _kf_compound_3_1 first
kfObserve object 3 {kfType first}
if {![regexp {\mSOLID\M} [kfType first]]} {return}
kfMark constructing 4 {compound_child}
copy modelB _kf_compound_4
explode _kf_compound_4
copy _kf_compound_4_2 pairB
kfObserve object 4 {kfType pairB}
if {![regexp {\mCOMPOUND\M} [kfType pairB]]} {return}
kfMark constructing 5 {compound_child}
copy pairB _kf_compound_5
explode _kf_compound_5
copy _kf_compound_5_1 second
kfObserve object 5 {kfType second}
if {![regexp {\mSOLID\M} [kfType second]]} {return}
kfMark constructing 6 {ttranslate}
ttranslate first 0.1 0.03 -0.02
kfObserve object 6 {kfType first}
if {![regexp {\mSOLID\M} [kfType first]]} {return}
kfMark constructing 7 {ttranslate}
ttranslate second 0.1 0.03 -0.02
kfObserve object 7 {kfType second}
if {![regexp {\mSOLID\M} [kfType second]]} {return}

kf_run bcommon common first second
kf_measure count_0 count common solid
kf_measure count_1 count common face
set props [vprops common 0.0000001 c]
if {![regexp -nocase {Mass\s*:\s*([-+0-9.eE]+)} $props match mass]} {error "volume missing"}
kf_observe volume_2 common $mass $mass
kf_measure valid_shape_3 valid_shape common
::single20::finish
