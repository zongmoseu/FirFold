// SPDX-License-Identifier: MIT
// Check all handshakes, accepted inputs, valid outputs and the top LED.
// The names below are the named signals of tools/harness.v. If a newer
// implementation renames them, elaboration fails rather than losing coverage.
// The 200 ns start delay allows the unisim global reset to settle.
`timescale 1ns/1ps
module tb_signature;
    reg clk=0;
    wire [3:0] led;
    reg [59:0] expected[0:99999];
    reg [59:0] refbus;
    wire [23:0] sample = $unsigned(dut.sample);
    wire [23:0] result = $unsigned(dut.result);
    wire [3:0] controls = {dut.pending,dut.ready,dut.valid,dut.sink};
    integer i;
    fir_harness dut(.clk(clk),.led(led));
    initial begin
        $readmemh("bus.hex",expected);
        #200;
        for(i=0;i<100000;i=i+1)begin
            #9;
            refbus=expected[i];
            if(^refbus===1'bx ||
               (i>=3 && controls!==refbus[59:56]) ||
               (refbus[59] && sample!==refbus[55:32]) ||
               (refbus[57] && {dut.clip,result}!==refbus[28:4])) begin
                $display("SIGNATURE_MISMATCH cycle=%d controls=%h in=%h clip=%b out=%h expected=%h",i,controls,sample,dut.clip,result,refbus);
                $finish;
            end
            #1 clk=1;
            #5;
            if(led!==refbus[3:0]) begin
                $display("SIGNATURE_MISMATCH cycle=%d observed=%h expected=%h",i,led,refbus[3:0]);
                // Some simulator versions continue after $fatal alone.
                $finish;
            end
            #5 clk=0;
        end
        $display("SIGNATURE_PASS cycles=100000");
        $finish;
    end
endmodule
