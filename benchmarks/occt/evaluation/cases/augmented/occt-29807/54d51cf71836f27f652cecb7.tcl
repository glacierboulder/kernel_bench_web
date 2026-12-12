set ::aug_inputs [file join $::env(BENCH_FROZEN_CASE_ROOT) issues occt-29807 1]
source [file join [file dirname [info script]] runner.tcl]
set ::expected(vcount) {1 0 number}
set ::expected(ecount) {1 0 number}
set ::expected(valid) {true 0 bool}

cone con_f2 0.0 -60.91930635 0.0 0 -1 1.1102230246251565e-016 28.800000000062262 0.0
mkface f2 con_f2 0 6.2831853071795862 0 1000000
cone con_f6 0.0 -309.47272469 0.0 0 -1 1.1102230246251565e-016 43.99999999948513 0.0
mkface f6 con_f6 0 6.2831853071795862 0 1000000
kf_run_script result {f2 f6} {bsection result f2 f6}
kf_measure vcount count result vertex
kf_measure ecount count result edge
kf_measure valid valid_shape result
kf_measure length length result

::single20::finish
