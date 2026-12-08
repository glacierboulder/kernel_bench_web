pload MODELING
set base $::env(BENCH_COMPARE_ASSETS)
restore [file join $base bug25111_s1.draw] s1
restore [file join $base bug25111_s2.draw] s2
mkface d1 s1
mkface d2 s2
mkface e1 s1 -4.13891143580258e-013 6.28318530717959 -11.180339887499 0
mkface e2 s2 0 6.28318530717959 0 6.28318530717959
bsave d1 default1.brep
bsave d2 default2.brep
bsave e1 explicit1.brep
bsave e2 explicit2.brep
puts "DEFAULT1 [sprops d1]"
puts "EXPLICIT1 [sprops e1]"
puts "DEFAULT2 [sprops d2]"
puts "EXPLICIT2 [sprops e2]"
