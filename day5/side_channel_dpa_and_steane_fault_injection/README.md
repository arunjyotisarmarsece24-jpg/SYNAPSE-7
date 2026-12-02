# SYNAPSE-7 — Day 05: Side-Channel DPA/TVLA & Steane [[7,1,3]] Fault Injection

- **Date:** 2026-12-02
- **Directory:** `day5/side_channel_dpa_and_steane_fault_injection`

## Engineering Milestones

1. **1st-Order Arithmetic Masked NTT Butterfly (`masked_ntt_butterfly.v`):**
   - Splits operands modulo $q=12289$ into two random shares ($a = a_0 + a_1 \bmod q$) and remasks outputs with fresh entropy `r_mask` while checking dual-rail parity for single-event fault glitches.
   - Self-checking Verilog testbench (`tb_masked_ntt.v`) verifies 256 randomized masked butterflies + DFA glitch alarm via Icarus Verilog.
2. **TVLA Welch's t-Test & CPA Key Recovery (`dpa_tvla_and_dfa_lab.py`):**
   - Demonstrates FIPS 140-3 TVLA failure ($|t| \gg 4.5$) and CPA key extraction on unmasked NTT arithmetic vs clean TVLA pass ($|t| < 4.5$) with 1st-order arithmetic masking.
3. **Steane [[7,1,3]] DFA Fault-Suppression Audit:**
   - Exhaustively tests all 21 single-qubit Pauli faults $\{X, Y, Z\} \times 7$ qubits ($100.0\%$ fidelity recovery) and benchmarks quadratic $O(p^2)$ logical fault suppression across physical glitch probabilities $p$.

## Run & Verify

```powershell
python day5/side_channel_dpa_and_steane_fault_injection/dpa_tvla_and_dfa_lab.py
python -m pytest -v tests/test_day05_sidechannel_dpa.py
```
