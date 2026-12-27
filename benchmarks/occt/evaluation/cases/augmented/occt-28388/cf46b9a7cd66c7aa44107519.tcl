set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-28388 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(valid_shape_0) {true 0 bool}
set ::expected(count_1) {1 0 number}
set ::expected(count_2) {4 0 number}
set ::expected(count_3) {4 0 number}
set ::expected(area_4) {1.749933777080454 0.001 number}
proc kfType {name} { return [string toupper [string range [whatis $name] [string length $name] end]] }
proc kfMark {kind index text} { puts "KF_CASE ${kind} ${index} [binary encode hex [encoding convertto utf-8 $text]]" }
proc kfDistance {name a b} { uplevel #0 [list distmini $name $a $b]; return "distance: [uplevel #0 [list dval ${name}_val]]" }
proc kfObserve {kind index command} {
  if {[catch {uplevel #0 $command} value]} { kfMark ${kind}_error $index $value } else { kfMark $kind $index $value }
}
kfMark constructing 0 {restore}
restore $::aug_inputs/public/bug28388_extKO.brep pair
kfObserve object 0 {kfType pair}
if {![regexp {\mCOMPOUND\M} [kfType pair]]} {return}
kfMark constructing 1 {compound_child}
copy pair _kf_compound_1
explode _kf_compound_1
copy _kf_compound_1_1 solid
kfObserve object 1 {kfType solid}
if {![regexp {\mSOLID\M} [kfType solid]]} {return}
kfMark constructing 2 {compound_child}
copy pair _kf_compound_2
explode _kf_compound_2
copy _kf_compound_2_2 face
kfObserve object 2 {kfType face}
if {![regexp {\mFACE\M} [kfType face]]} {return}
kfMark constructing 3 {ttranslate}
ttranslate solid 100 -50 25
kfObserve object 3 {kfType solid}
if {![regexp {\mSOLID\M} [kfType solid]]} {return}
kfMark constructing 4 {ttranslate}
ttranslate face 100 -50 25
kfObserve object 4 {kfType face}
if {![regexp {\mFACE\M} [kfType face]]} {return}

kf_run bcommon result solid face
kf_measure valid_shape_0 valid_shape result
kf_measure count_1 count result face
kf_measure count_2 count result edge
kf_measure count_3 count result vertex
kf_measure area_4 area result
::single20::finish
