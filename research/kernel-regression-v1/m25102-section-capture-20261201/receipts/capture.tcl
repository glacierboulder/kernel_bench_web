pload TOPTEST
plane first_support 0 0 0 0 0 1
plane second_support 0 0 0 0 1 0
mkface first first_support -5 5 -5 5
mkface second second_support -5 5 -5 5
bsection result first second
save result /workspace/result.brep
puts "CAPTURED_SECTION"
