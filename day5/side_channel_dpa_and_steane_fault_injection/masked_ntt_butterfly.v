// ============================================================================
// SYNAPSE-7 Day 05 — 1st-Order Arithmetic Masked NTT Butterfly (q = 12289)
// + Dual-Rail Glitch/Fault Alarm
// ============================================================================
`timescale 1ns/1ps

module masked_ntt_butterfly #(
    parameter [13:0] Q = 14'd12289
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        valid_in,
    input  wire [13:0] a0,
    input  wire [13:0] a1,
    input  wire [13:0] b0,
    input  wire [13:0] b1,
    input  wire [13:0] w,
    input  wire [13:0] r_mask,
    input  wire        inject_fault,
    output reg  [13:0] sum0,
    output reg  [13:0] sum1,
    output reg  [13:0] dif0,
    output reg  [13:0] dif1,
    output reg         fault_alarm,
    output reg         valid_out
);

    function automatic [13:0] mod_add(input [13:0] x, input [13:0] y);
        reg [14:0] s;
        begin
            s = {1'b0, x} + {1'b0, y};
            mod_add = (s >= {1'b0, Q}) ? (s - {1'b0, Q}) : s[13:0];
        end
    endfunction

    function automatic [13:0] mod_sub(input [13:0] x, input [13:0] y);
        begin
            mod_sub = (x >= y) ? (x - y) : (x + Q - y);
        end
    endfunction

    function automatic [13:0] mod_mul(input [13:0] x, input [13:0] y);
        reg [27:0] p;
        begin
            p = {14'd0, x} * {14'd0, y};
            mod_mul = p % Q;
        end
    endfunction

    wire [13:0] bw0 = mod_mul(b0, w);
    wire [13:0] bw1 = mod_mul(b1, w);

    wire [13:0] raw_sum0 = mod_add(a0, bw0);
    wire [13:0] raw_sum1 = mod_add(a1, bw1);
    wire [13:0] raw_dif0 = mod_sub(a0, bw0);
    wire [13:0] raw_dif1 = mod_sub(a1, bw1);

    wire [13:0] nxt_sum0 = mod_add(raw_sum0, r_mask);
    wire [13:0] nxt_sum1 = mod_sub(raw_sum1, r_mask);
    wire [13:0] nxt_dif0 = mod_add(raw_dif0, r_mask);
    wire [13:0] nxt_dif1 = mod_sub(raw_dif1, r_mask);

    wire [13:0] cor_sum0 = inject_fault ? (nxt_sum0 ^ 14'h0001) : nxt_sum0;
    wire        parity_err = (^cor_sum0) ^ (^nxt_sum0);

    always @(posedge clk) begin
        if (!rst_n) begin
            sum0        <= 14'd0;
            sum1        <= 14'd0;
            dif0        <= 14'd0;
            dif1        <= 14'd0;
            fault_alarm <= 1'b0;
            valid_out   <= 1'b0;
        end else begin
            valid_out <= valid_in;
            if (valid_in) begin
                sum0        <= cor_sum0;
                sum1        <= nxt_sum1;
                dif0        <= nxt_dif0;
                dif1        <= nxt_dif1;
                fault_alarm <= parity_err;
            end
        end
    end

endmodule
