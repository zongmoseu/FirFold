// SPDX-License-Identifier: MIT
// A timing fixture, not an audio board design.
// Register-to-register traffic exercises all FIR data bits, including backpressure.
`timescale 1ns/1ps
module fir_harness #(parameter integer S=16) (
    input wire clk, output wire [3:0] led
);
    reg [2:0] init=0;
    always @(posedge clk) init <= {init[1:0],1'b1};
    wire rst=~init[2];
    reg [31:0] feedback=32'h6751e9b3;
    reg signed [S-1:0] sample=0;
    reg pending=0, sink=0;
    wire ready, valid, clip;
    wire signed [S-1:0] result;
    reg [15:0] signature=0;
    always @(posedge clk) begin
        feedback <= {feedback[30:0],feedback[31]^feedback[21]^feedback[1]^feedback[0]};
        sink <= feedback[0] | feedback[7];
        if(!pending || ready) begin
            sample <= feedback[S-1:0];
            pending <= feedback[27];
        end
        if(rst) begin
            signature <= 0;
            pending <= 0;
        end else if(valid && sink) begin
            signature <= {signature[14:0],signature[15]^clip^(^result)};
        end
    end
    assign led=signature[15:12];
    (* KEEP_HIERARCHY = "yes" *) firfold filter (
        .clk(clk),.rst(rst),.in_data(sample),.in_valid(pending),.in_ready(ready),
        .out_data(result),.out_valid(valid),.out_ready(sink),.clipped(clip)
    );
endmodule
