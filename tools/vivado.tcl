# Non-project implementation in a fresh working directory. No hardware commands.
set here [file dirname [file normalize [info script]]]
if {$argc!=2} {error "Supply generated FIR source and matching sample width"}
lassign $argv rtl sample
if {![string is integer -strict $sample] || $sample<8 || $sample>24} {error "Sample width must be 8..24"}
if {[file exists timing.rpt]} {error "Use a fresh directory"}
set_param general.maxThreads 4
read_verilog $rtl
read_verilog [file join $here harness.v]
read_xdc [file join $here harness.xdc]
synth_design -top fir_harness -part xc7a75tfgg484-2 -generic S=$sample
if {[llength [get_clocks -quiet clk]]!=1} {error "Missing clock"}
set actual [llength [get_pins -quiet {filter/in_data[*]}]]
if {$actual!=$sample} {error "Different sample widths in FIR and fixture: $actual, $sample"}
opt_design
place_design
route_design
report_utilization -file usage.rpt
report_utilization -hierarchical -file tree.rpt
report_route_status -file route.rpt
report_timing_summary -file timing.rpt
report_drc -file drc.rpt
puts "FIR_DSP [llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
puts "FIR_BRAM [llength [get_cells -hier -filter {REF_NAME =~ RAMB*}]]"
foreach type {max min} {
    set slack [get_property SLACK [get_timing_paths -delay_type $type -max_paths 1]]
    puts "FIR_SLACK $type $slack"
    if {$slack eq "" || $slack < 0} {error "Timing failed"}
}
write_verilog -mode funcsim -force mapped.v
puts FIR_ROUTE_OK
exit
