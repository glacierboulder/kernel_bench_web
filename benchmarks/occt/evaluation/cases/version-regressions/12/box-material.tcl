# Check the material of bounded orthogonal solids through their actual boundary
# plane coordinates. Membership is constant in each open Cartesian cell.
source [file join $::env(BENCH_FROZEN_CASE_ROOT) evaluation cases single20 assertions.tcl]
pload TOPTEST

namespace eval ::box33615 {
    variable tolerance 1.0e-7
}

proc ::box33615::save_artifact {shape directory name} {
    file mkdir $directory
    set path [file join $directory $name.brep]
    uplevel #0 [list save $shape $path]
    if {![file isfile $path] || [file size $path] == 0} {error "Missing BREP for $name"}
    return $path
}

proc ::box33615::cuts {path target} {
    set file [open $path r]
    set lines [split [read $file] "\n"]
    close $file
    if {"Locations 0" ni $lines} {error "BREP locations outside this Cartesian oracle"}
    lassign $target xlo ylo zlo xhi yhi zhi
    set axes [list [list $xlo $xhi] [list $ylo $yhi] [list $zlo $zhi]]
    set index [lsearch -glob $lines {Surfaces *}]
    if {$index < 0 || ![regexp {^Surfaces ([1-9][0-9]*)$} [lindex $lines $index] -> count]} {
        error "No BREP surface table"
    }
    foreach row [lrange $lines [expr {$index + 1}] [expr {$index + $count}]] {
        set fields [regexp -all -inline {\S+} $row]
        if {[llength $fields] != 13 || [lindex $fields 0] ne "1"} {
            error "Expected only planar faces"
        }
        lassign [lrange $fields 4 6] nx ny nz
        set axis -1
        foreach n [list $nx $ny $nz] i {0 1 2} {
            if {abs($n) == 1 && $axis < 0} {
                set axis $i
            } elseif {$n != 0} {
                error "Expected exactly axis-aligned face planes"
            }
        }
        if {$axis < 0} {error "Missing unit plane normal"}
        set coordinates [lindex $axes $axis]
        lappend coordinates [lindex $fields [expr {$axis + 1}]]
        lset axes $axis $coordinates
    }
    return [lmap axis $axes {lsort -real -unique $axis}]
}

proc ::box33615::segments {cut} {
    set result {}
    foreach a [lrange $cut 0 end-1] b [lrange $cut 1 end] {
        lappend result [list $a $b [expr {($a + $b) / 2.0}]]
    }
    return $result
}

proc ::box33615::inside {solid x y z} {
    uplevel #0 [list point material_probe $x $y $z]
    set state [uplevel #0 [list bclassify $solid material_probe 1.0e-7]]
    if {[string match {*point is IN *} $state]} {return 1}
    if {[string match {*point is OUT *} $state]} {return 0}
    error "Cell midpoint was not strictly interior or exterior: $state"
}

proc ::box33615::measure {path target} {
    set role [file rootname [file tail $path]]
    uplevel #0 [list restore $path measured_shape]
    if {![string match {*seems to be valid*} [uplevel #0 {checkshape measured_shape}]] ||
        ![string match {*seems to be OK*} [uplevel #0 {bopcheck measured_shape}]]} {
        error "Invalid or self-interfering solid"
    }
    set counts [uplevel #0 {nbshapes measured_shape}]
    if {![regexp {\mSOLID\s*:\s*1\M} $counts] ||
        ![regexp {\mFACE\s*:\s*([0-9]+)\M} $counts -> faces]} {
        error "Expected a single solid"
    }
    set solid measured_shape
    if {![string match {*shape SOLID *} [uplevel #0 {whatis measured_shape}]]} {
        set solids [uplevel #0 {explode measured_shape so}]
        if {[llength $solids] != 1} {error "Could not extract the unique solid"}
        set solid [lindex $solids 0]
    }
    lassign [cuts $path $target] xcuts ycuts zcuts
    lassign $target left front bottom right back top
    set cells 0
    set occupied 0
    set volume 0.0
    set missing 0.0
    set extra 0.0
    set bounds {Inf Inf Inf -Inf -Inf -Inf}
    foreach sx [segments $xcuts] {
        lassign $sx x0 x1 x
        foreach sy [segments $ycuts] {
            lassign $sy y0 y1 y
            foreach sz [segments $zcuts] {
                lassign $sz z0 z1 z
                incr cells
                set expected [expr {$left < $x && $x < $right && $front < $y && $y < $back && $bottom < $z && $z < $top}]
                set material [inside $solid $x $y $z]
                puts "CELL33615 $role point=$x,$y,$z expected=$expected actual=$material"
                set cell [expr {($x1 - $x0) * ($y1 - $y0) * ($z1 - $z0)}]
                if {$material} {
                    incr occupied
                    set volume [expr {$volume + $cell}]
                    set next {}
                    foreach a $bounds b [list $x0 $y0 $z0 $x1 $y1 $z1] i {0 1 2 3 4 5} {
                        lappend next [expr {$i < 3 ? min($a,$b) : max($a,$b)}]
                    }
                    set bounds $next
                }
                if {$expected && !$material} {set missing [expr {$missing + $cell}]}
                if {!$expected && $material} {set extra [expr {$extra + $cell}]}
            }
        }
    }
    if {!$occupied || ![regexp {Mass\s*:\s*([-+.eE0-9]+)} [uplevel #0 [list vprops $solid]] -> kernel_volume]} {
        error "No open material cells or direct volume"
    }
    variable tolerance
    if {abs($kernel_volume - $volume) > $tolerance} {error "Kernel and cell volumes disagree"}
    set conservative [uplevel #0 [list bounding $solid]]
    if {[llength $conservative] != 6} {error "No conservative solid bounds"}
    foreach a $bounds b $conservative {
        if {abs($a - $b) > 2.0e-7} {error "Conservative bounds disagree with material cells"}
    }
    set verdict pass
    if {$missing > 0 && $extra > 0} {
        set verdict misplaced
    } elseif {$missing > 0} {
        set verdict missing_material
    } elseif {$extra > 0} {
        set verdict extra_material
    }
    return [list $verdict $volume $bounds $missing $extra $faces $cells $occupied]
}

proc ::box33615::control {id shape directory target verdict volume bounds missing extra} {
    set path [save_artifact $shape $directory $id]
    lassign [measure $path $target] actual_v actual_volume actual_b actual_m actual_e faces cells occupied
    set valid [expr {$actual_v eq $verdict && $actual_volume == $volume && $actual_m == $missing && $actual_e == $extra}]
    foreach a $actual_b b $bounds {if {$a != $b} {set valid 0}}
    puts "BOX33615 $id verdict=$actual_v volume=$actual_volume bounds=[join $actual_b ,] missing=$actual_m extra=$actual_e faces=$faces cells=$cells occupied=$occupied"
    ::single20::assert $id $valid "observed=$actual_v expected=$verdict volume=$actual_volume"
    return $faces
}
