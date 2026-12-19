pload MODELING
restore [file join [file dirname [info script]] bug24161_MirrorSolids.brep] m
trotate m 0 0 0 0 0 1 19
explode m
foreach operand {m_1 m_2} {
    if {![isdraw $operand] || ![string match {*This shape seems to be valid*} [checkshape $operand]]} {
        error "invalid performance input"
    }
}
puts BENCH_VALIDATED_INPUTS_START_OPERATION
flush stdout
bop m_1 m_2
bopfuse result
puts BENCH_OPERATION_DONE
flush stdout

set validity [checkshape result]
set topology [nbshapes result]
set properties [vprops result]
puts $validity
puts $topology
puts $properties
source [file join [file dirname [info script]] .. .. single20 assertions.tcl]
::single20::assert result_valid [string match "*This shape seems to be valid*" $validity] $validity
::single20::assert solid_count [regexp -line {^\s*SOLID\s*:\s*1\s*$} $topology] $topology numeric
set volume unavailable
set volume_ok [expr {[regexp {Mass\s*:\s*([-+0-9.eE]+)} $properties match volume]
                     && [string is double -strict $volume] && abs($volume - 2339180) <= 20}]
::single20::assert result_volume $volume_ok "volume=$volume expected=2339180 tolerance=20" numeric
::single20::finish
