// SPDX-License-Identifier: MIT
// Connect the unmodified SynthLab synth_engine (ready pulses per sample) to
// the released 16-bit / 48 kHz FirFold. The output sink is always ready.
`timescale 1ns/1ps
module chain;
    reg clk=0, reset=1;
    reg [63:0] keys=0;
    reg [11:0] divider=0;
    wire tick=divider>=3122;
    always #10 clk=~clk;
    always @(posedge clk) begin
        if(reset)divider<=0;
        else divider<=tick ? divider-3122 : divider+3;
    end
    wire signed [15:0] source,result;
    wire [7:0] voices;
    wire valid,can_take,new_sample,clip;
    synth_engine synth(
        .clk(clk), .enable(!reset), .tick(tick), .keys(keys),
        .shape(8'd210), .spread(8'd19), .tone(8'd253),
        .attack(8'd3), .decay(8'd38), .sustain(8'd198), .tail(8'd9),
        .sample(source), .ready(valid), .voices(voices)
    );
    firfold filter(
        .clk(clk), .rst(reset), .in_valid(valid), .in_ready(can_take), .in_data(source),
        .out_valid(new_sample), .out_ready(1'b1), .out_data(result), .clipped(clip)
    );
    integer fd, accepted=0, emitted=0, elapsed=0;
    reg signed [15:0] held;
    initial begin
        fd=$fopen("stream.txt","w");
        if(!fd)$fatal(1,"Cannot open stream.txt");
        repeat(10)@(negedge clk);
        reset=0;
        keys=64'h000000000048403c;
    end
    always @(posedge clk) if(!reset)begin
        elapsed=elapsed+1;
        if(elapsed>27000000)$fatal(1,"Integration timeout");
        if(valid)begin
            if(can_take!==1 || accepted!=emitted)$fatal(1,"Dropped synth sample");
            if(^source===1'bx)$fatal(1,"Unknown synth sample");
            held=source;
            accepted=accepted+1;
        end
        if(new_sample)begin
            if(accepted!=emitted+1 || ^result===1'bx || ^clip===1'bx)$fatal(1,"Invalid FIR response");
            $fdisplay(fd,"%0d %0d %0d",held,result,clip);
            emitted=emitted+1;
            case(emitted)
                6000: keys=64'h00000000004c4340;
                12000: keys=64'h0000000000534843;
                18000: keys=64'h0000000000584f48;
                22200: keys=0;
                24000:begin
                    $fclose(fd);
                    $display("SYNTHLAB_CHAIN_PASS accepted=%0d emitted=%0d clocks=%0d",accepted,emitted,elapsed);
                    $finish;
                end
            endcase
        end
    end
endmodule
