# Inspect the result of the one regular geometry call without replacing it.
proc m32850_observe {command code result operation} {
    if {$command ne "bopcurves f2 f1"} { return }
    trace remove execution source leavestep m32850_observe
    if {[catch {
        if {$code != 0 ||
            ![regexp {Tolerance Reached=+([-0-9.+eE]+)\n+([-0-9.+eE]+)} $result all tol count] ||
            $count < 1 || $count > 8} { error "unusable regular intersection output" }
        uplevel #0 [list save f1 /out/f1.brep]
        uplevel #0 [list save f2 /out/f2.brep]
        for {set i 1} {$i <= $count} {incr i} {
            uplevel #0 [list save c_$i /out/c_$i.draw]
        }
        set note [open /out/observation.txt {WRONLY CREAT EXCL}]
        puts $note "bopcurves f2 f1\n$count\n$tol"
        close $note
    } message]} {
        set note [open /out/observation-error.txt w]
        puts $note $message
        close $note
    }
}
trace add execution source leavestep m32850_observe
