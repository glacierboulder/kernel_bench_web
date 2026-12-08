set ::bench_runner_script "/out/cases/evaluation/cases/mantis-32850/1/regression.tcl"
set ::bench_runner_code [catch {source $::bench_runner_script} ::bench_runner_message ::bench_runner_options]
if {$::bench_runner_code != 0} {
  puts stderr "BENCH_TCL_ERROR: $::bench_runner_message"
  if {[dict exists $::bench_runner_options -errorinfo]} {
    puts stderr [dict get $::bench_runner_options -errorinfo]
  }
  exit 1
}
