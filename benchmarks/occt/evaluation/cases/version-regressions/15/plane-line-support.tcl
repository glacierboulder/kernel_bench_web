source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
pload TOPTEST
set output [file join [file dirname [info script]] output]
file mkdir $output

proc inspect_line {role curve expected_y} {
    global output
    set artifact [file join $output $role.draw]
    uplevel #0 [list save $curve $artifact]
    set handle [open $artifact r]
    set words [regexp -all -inline {\S+} [read $handle]]
    close $handle
    lassign $words header kind x y z dx dy dz marked
    if {[llength $words] != 9 || $header ne "DrawTrSurf_Curve" || $kind ne "1" || $marked ne "0"} {
        error "Expected an unbounded DRAW line"
    }
    foreach value [lrange $words 2 7] {
        if {![::single20::finite $value]} {error "Expected finite line coefficients"}
    }
    # Any nonzero Y/Z slope leaves the planes over the unbounded domain.
    # The parameter origin can move along X and either orientation is valid.
    set parallel [expr {abs($dx) == 1 && $dy == 0 && $dz == 0}]
    set matches_planes [expr {$parallel && abs($y) <= 1.0e-7 && abs($z) <= 1.0e-7}]
    puts "LINE33244 $role origin=$x,$y,$z direction=$dx,$dy,$dz matches_planes=$matches_planes"
    ::single20::assert $role \
        [expr {$parallel && abs($y - $expected_y) <= 1.0e-7 && abs($z) <= 1.0e-7 &&
               $matches_planes == ($expected_y == 0)}] \
        "origin=$x,$y,$z direction=$dx,$dy,$dz matches_planes=$matches_planes"
}

plane first_plane 0 0 0 0 0 1
plane second_plane 0 0 0 0 1 0
set curves [intersect common_line first_plane second_plane]
if {[llength $curves] != 1} {error "Expected exactly one plane-plane intersection"}
line reversed_equivalent 7 0 0 -1 0 0
line wrong_line 0 0.25 0 1 0 0
inspect_line native_plane_support [lindex $curves 0] 0
inspect_line reversed_line_accepted reversed_equivalent 0
inspect_line off_plane_line_rejected wrong_line 0.25
::single20::finish
