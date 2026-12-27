# Reset every time to reject absent or stale results, even after a successful previous witness.
dset distance_val -1
set draw_status [catch {distmini distance point_witness result} draw_details]
set value [dval distance_val]
if {$draw_status && ![string match "*StdFail_NotDone: BRep_API: command not done*" $draw_details]} {error $draw_details}
if {!($value >= 0 && $value <= 1.7976931348623157e308)} {error "No valid scalar returned by distmini"}
puts "DISTANCE_READOUT $draw_status $value"
