pload MODELING
cylinder s1 25.8071575178163 0 -373.974517822281 0 1 0 -1.73024882663956e-06 0 0.999999999998503 408.974517822893
trim s1 s1 0 0.0225015452057227 -146.010003766057 2146.01000376606
cylinder s2 0 1974.19284248218 -373.974517822281 1 0 0 0 1.73024882663956e-06 0.999999999998503 408.974517822893
trim s2 s2 0 0.0225015452057227 -146.010003766057 946.010003766057
mkface f1 s1; mkface f2 s2
proc m32850_binary_bytes {path} {
    set channel [open $path rb]
    set data [read $channel]
    close $channel
    return $data
}
foreach face {f1 f2} {
    set filename /out/generated-$face.brep
    save $face $filename
    if {[m32850_binary_bytes $filename] ne [m32850_binary_bytes /inputs/expected/$face.brep]} {
        error "generated face differs from its qualified frozen bytes: $face"
    }
}
set marker [open /out/input-qualified.txt {WRONLY CREAT EXCL}]
puts $marker "f1 and f2 match qualified BREP bytes before intersection"
close $marker
