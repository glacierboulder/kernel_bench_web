pload MODELING
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
pcylinder Cylinder 5 50 360
ptorus Torus 20 5 -180 180 360
trotate Torus 0 0 0 1 0 0 90
ttranslate Torus 20 0 0
trotate Cylinder 0 0 0 0 0 1 17
trotate Torus 0 0 0 0 0 1 17
puts OPERATION_STARTED
puts [bfuse Fusion Cylinder Torus]
puts [checkshape Fusion]
puts [nbshapes Fusion]
puts [vprops Fusion]
::single20::assert fusion_valid [string match "*This shape seems to be valid*" [checkshape Fusion]] "fusion"
::single20::assert solid_count [regexp -line {^\s*SOLID\s*:\s*2\s*$} [nbshapes Fusion]] "expected=2" numeric
set value missing
set found [regexp {Mass\s*:\s*([-+0-9.eE]+)} [vprops Fusion] match value]
::single20::assert fusion_volume [expr {$found && [::single20::finite $value] && abs($value-(1000*acos(-1)*acos(-1)+1250*acos(-1))) <= 0.2}] "actual=$value expected=[expr {1000*acos(-1)*acos(-1)+1250*acos(-1)}] tolerance=0.2" numeric
::single20::finish
