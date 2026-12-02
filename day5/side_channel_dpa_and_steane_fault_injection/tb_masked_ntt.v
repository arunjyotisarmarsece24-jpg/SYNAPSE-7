// ============================================================================
// SYNAPSE-7 Day 05 — Self-Checking Testbench for Masked NTT Butterfly + DFA
// ============================================================================
`timescale 1ns/1ps

module tb_masked_ntt;
    localparam [13:0] Q = 14'd12289;

    reg         clk;
    reg         rst_n;
    reg         valid_in;
    reg  [13:0] a0, a1, b0, b1, w, r_mask;
    reg         inject_fault;
    wire [13:0] sum0, sum1, dif0, dif1;
    wire        fault_alarm, valid_out;

    integer i;
    integer errors;
    reg [31:0] rng;
    reg [27:0] a_full, b_full, bw_full, exp_sum, exp_dif, got_sum, got_dif;

    masked_ntt_butterfly #(.Q(Q)) dut (
        .clk(clk), .rst_n(rst_n), .valid_in(valid_in),
        .a0(a0), .a1(a1), .b0(b0), .b1(b1), .w(w), .r_mask(r_mask),
        .inject_fault(inject_fault),
        .sum0(sum0), .sum1(sum1), .dif0(dif0), .dif1(dif1),
        .fault_alarm(fault_alarm), .valid_out(valid_out)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    function [31:0] xorshift(input [31:0] x);
        begin
            x = x ^ (x << 13);
            x = x ^ (x >> 17);
            x = x ^ (x << 5);
            xorshift = x;
        end
    endfunction

    initial begin
        $dumpfile("tb_masked_ntt.vcd");
        $dumpvars(0, tb_masked_ntt);

        errors       = 0;
        rst_n        = 1'b0;
        valid_in     = 1'b0;
        inject_fault = 1'b0;
        a0 = 0; a1 = 0; b0 = 0; b1 = 0; w = 0; r_mask = 0;
        @(posedge clk); #1;
        rst_n = 1'b1;

        rng = 32'h1357_2468;
        for (i = 0; i < 256; i = i + 1) begin
            @(negedge clk);
            rng    = xorshift(rng); a0     = rng % Q;
            rng    = xorshift(rng); a1     = rng % Q;
            rng    = xorshift(rng); b0     = rng % Q;
            rng    = xorshift(rng); b1     = rng % Q;
            rng    = xorshift(rng); w      = rng % Q;
            rng    = xorshift(rng); r_mask = rng % Q;
            valid_in     = 1'b1;
            inject_fault = 1'b0;

            @(posedge clk); #1;
            a_full  = ({14'd0, a0} + {14'd0, a1}) % Q;
            b_full  = ({14'd0, b0} + {14'd0, b1}) % Q;
            bw_full = (b_full * {14'd0, w}) % Q;
            exp_sum = (a_full + bw_full) % Q;
            exp_dif = (a_full >= bw_full) ? (a_full - bw_full) : (a_full + Q - bw_full);
            got_sum = ({14'd0, sum0} + {14'd0, sum1}) % Q;
            got_dif = ({14'd0, dif0} + {14'd0, dif1}) % Q;

            if (!valid_out || fault_alarm || got_sum !== exp_sum || got_dif !== exp_dif) begin
                $display("FAIL vector %0d: got=(%0d,%0d) exp=(%0d,%0d) fault=%b",
                         i, got_sum, got_dif, exp_sum, exp_dif, fault_alarm);
                errors = errors + 1;
            end
        end

        @(negedge clk);
        inject_fault = 1'b1;
        valid_in     = 1'b1;
        @(posedge clk); #1;
        if (!fault_alarm) begin
            $display("FAIL: DFA fault injection did not assert fault_alarm!");
            errors = errors + 1;
        end

        if (errors == 0) begin
            $display("PASS: tb_masked_ntt 256 masked vectors + DFA glitch alarm verified!");
        end else begin
            $display("FAIL: tb_masked_ntt had %0d errors", errors);
            $fatal(1);
        end
        $finish;
    end
endmodule
