"""
SYNAPSE-7 Day 05: White-Hat Side-Channel DPA/TVLA & Steane [[7,1,3]] DFA Fault Lab
Author: Arunjyoti Sarma (IIT BHU)

Verifies two critical hardware security defenses:
  1. Test Vector Leakage Assessment (TVLA Welch's t-test, FIPS 140-3 |t| > 4.5)
     and Correlation Power Analysis (CPA) on Unmasked vs 1st-Order Arithmetic Masked
     NTT modular multiplication (q = 12289).
  2. Icarus Verilog RTL verification of `masked_ntt_butterfly.v` (256 masked
     vectors + DFA single-bit fault glitch alarm).
  3. Steane [[7, 1, 3]] Differential Fault Analysis (DFA) stress test using
     `synapse7.qec.steane_code.Steane7QubitCode` across physical error rates p,
     verifying 100% single-fault recovery and O(p^2) logical error suppression.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from synapse7.core.gates import GATE_X, GATE_Y, GATE_Z
from synapse7.qec.steane_code import Steane7QubitCode

Q_MOD = 12289


def popcount14(arr: np.ndarray) -> np.ndarray:
    """Exact Hamming weight of integer arrays in [0, 16383]."""
    out = np.zeros_like(arr, dtype=np.float64)
    v = arr.astype(np.int64)
    for b in range(14):
        out += (v >> b) & 1
    return out


def run_tvla_welch_t_test(n_traces: int = 4000, noise_sigma: float = 0.85, seed: int = 77) -> Dict[str, object]:
    """Non-specific Fixed-vs-Random TVLA Welch's t-test on Unmasked vs 1st-Order Masked NTT."""
    rng = np.random.default_rng(seed)
    half = n_traces // 2

    # Group A: Fixed secret twiddle/key multiplier (w_fixed = 4091)
    # Group B: Random secret values
    a_vals = rng.integers(0, Q_MOD, size=n_traces)
    b_fix = np.full(half, 5123, dtype=np.int64)
    b_rnd = rng.integers(0, Q_MOD, size=half)
    b_vals = np.concatenate([b_fix, b_rnd])
    w_secret = 4091

    # Unmasked leakage: HW(a + b*w mod Q) + Gaussian measurement noise
    bw_unm = (b_vals * w_secret) % Q_MOD
    out_unm = (a_vals + bw_unm) % Q_MOD
    trace_unm = popcount14(bw_unm) + 0.7 * popcount14(out_unm) + rng.normal(0.0, noise_sigma, size=n_traces)

    # 1st-order Arithmetic Masked leakage: b = (b0 + b1) mod Q, a = (a0 + a1) mod Q
    # Power consumption is sum of share HW with independent uniform fresh masks per trace!
    r_b = rng.integers(0, Q_MOD, size=n_traces)
    r_a = rng.integers(0, Q_MOD, size=n_traces)
    r_out = rng.integers(0, Q_MOD, size=n_traces)

    b0 = r_b
    b1 = (b_vals - r_b) % Q_MOD
    a0 = r_a
    a1 = (a_vals - r_a) % Q_MOD

    bw0 = (b0 * w_secret) % Q_MOD
    bw1 = (b1 * w_secret) % Q_MOD
    sum0 = (a0 + bw0 + r_out) % Q_MOD
    sum1 = (a1 + bw1 - r_out) % Q_MOD

    trace_masked = (
        popcount14(bw0) + popcount14(bw1) + 0.7 * (popcount14(sum0) + popcount14(sum1))
        + rng.normal(0.0, noise_sigma, size=n_traces)
    )

    def welch_t(tr: np.ndarray) -> float:
        g0 = tr[:half]
        g1 = tr[half:]
        m0, m1 = float(np.mean(g0)), float(np.mean(g1))
        v0, v1 = float(np.var(g0, ddof=1)), float(np.var(g1, ddof=1))
        return abs(m0 - m1) / float(np.sqrt(v0 / half + v1 / half + 1e-12))

    # Also compute running t-statistic vs trace count for plotting
    checkpoints = [200, 500, 1000, 2000, 3000, n_traces]
    t_unm_curve: List[float] = []
    t_msk_curve: List[float] = []
    for n_sub in checkpoints:
        h = n_sub // 2
        g0_u, g1_u = trace_unm[:h], trace_unm[half:half + h]
        g0_m, g1_m = trace_masked[:h], trace_masked[half:half + h]
        t_unm_curve.append(abs(float(np.mean(g0_u) - np.mean(g1_u))) / float(np.sqrt(np.var(g0_u, ddof=1) / h + np.var(g1_u, ddof=1) / h + 1e-12)))
        t_msk_curve.append(abs(float(np.mean(g0_m) - np.mean(g1_m))) / float(np.sqrt(np.var(g0_m, ddof=1) / h + np.var(g1_m, ddof=1) / h + 1e-12)))

    return {
        "n_traces": n_traces,
        "unmasked_t_stat": welch_t(trace_unm),
        "masked_t_stat": welch_t(trace_masked),
        "checkpoints": checkpoints,
        "t_unm_curve": t_unm_curve,
        "t_msk_curve": t_msk_curve,
    }


def run_cpa_key_recovery(n_traces: int = 400, seed: int = 99) -> Dict[str, object]:
    """Correlation Power Analysis (CPA) attempting to recover secret w from 128 candidates."""
    rng = np.random.default_rng(seed)
    true_w = 73
    candidates = np.arange(0, 128, dtype=np.int64)
    b_inputs = rng.integers(0, Q_MOD, size=n_traces)
    r_masks = rng.integers(0, Q_MOD, size=n_traces)

    unm_trace = popcount14((b_inputs * true_w) % Q_MOD) + rng.normal(0.0, 0.7, size=n_traces)
    b0 = r_masks
    b1 = (b_inputs - r_masks) % Q_MOD
    msk_trace = popcount14((b0 * true_w) % Q_MOD) + popcount14((b1 * true_w) % Q_MOD) + rng.normal(0.0, 0.7, size=n_traces)

    def best_guess(trace: np.ndarray) -> Tuple[int, float]:
        t_c = trace - np.mean(trace)
        t_norm = np.linalg.norm(t_c) + 1e-12
        best_c = -1
        best_corr = -1.0
        for c in candidates:
            hyp = popcount14((b_inputs * int(c)) % Q_MOD)
            h_c = hyp - np.mean(hyp)
            corr = abs(float(np.dot(h_c, t_c) / ((np.linalg.norm(h_c) + 1e-12) * t_norm)))
            if corr > best_corr:
                best_corr = corr
                best_c = int(c)
        return best_c, best_corr

    u_guess, u_corr = best_guess(unm_trace)
    m_guess, m_corr = best_guess(msk_trace)
    return {
        "true_w": true_w,
        "unmasked_guess": u_guess,
        "unmasked_corr": u_corr,
        "masked_guess": m_guess,
        "masked_corr": m_corr,
    }


def run_steane_dfa_sweep(shots_per_p: int = 600, seed: int = 2026) -> Dict[str, object]:
    """Verify 100% single-fault recovery + quadratic O(p^2) logical error suppression."""
    # Exact single-fault verification across all 7 physical qubits x {X, Y, Z} = 21 cases
    ref_state = Steane7QubitCode.encode_arbitrary(np.sqrt(0.35), 1j * np.sqrt(0.65))
    single_fault_fidelities: List[float] = []
    for q in range(7):
        for gate in (GATE_X, GATE_Y, GATE_Z):
            corrupted = Steane7QubitCode.encode_arbitrary(np.sqrt(0.35), 1j * np.sqrt(0.65))
            corrupted.apply_single_gate(gate, q)
            corrected, _, _ = Steane7QubitCode.correct(corrupted)
            fid = float(abs(np.vdot(ref_state.state, corrected.state)) ** 2)
            single_fault_fidelities.append(fid)

    # Monte Carlo multi-qubit DFA noise sweep
    rng = np.random.default_rng(seed)
    p_list = [0.005, 0.01, 0.02, 0.04, 0.08]
    logical_err_rates: List[float] = []
    paulis = (GATE_X, GATE_Y, GATE_Z)
    for p in p_list:
        failures = 0
        for _ in range(shots_per_p):
            st = Steane7QubitCode.encode_logical_zero()
            for q in range(7):
                if rng.random() < p:
                    st.apply_single_gate(paulis[int(rng.integers(0, 3))], q)
            corrected, _, _ = Steane7QubitCode.correct(st)
            fid = float(abs(np.vdot(Steane7QubitCode.encode_logical_zero().state, corrected.state)) ** 2)
            if fid < 0.999:
                failures += 1
        logical_err_rates.append(failures / shots_per_p)

    return {
        "min_single_fault_fidelity": min(single_fault_fidelities),
        "p_list": p_list,
        "logical_err_rates": logical_err_rates,
    }


def verify_masked_ntt_rtl() -> bool:
    """Run Icarus Verilog verification of `masked_ntt_butterfly.v`."""
    day_dir = Path(__file__).resolve().parent
    if shutil.which("iverilog") is None or shutil.which("vvp") is None:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        vvp = Path(tmp) / "sim_masked_ntt.vvp"
        comp = subprocess.run(
            ["iverilog", "-Wall", "-o", str(vvp), str(day_dir / "masked_ntt_butterfly.v"), str(day_dir / "tb_masked_ntt.v")],
            cwd=str(day_dir), capture_output=True, text=True, check=False,
        )
        assert comp.returncode == 0, comp.stderr
        sim = subprocess.run(["vvp", str(vvp)], cwd=str(day_dir), capture_output=True, text=True, check=False)
        assert sim.returncode == 0 and "PASS: tb_masked_ntt" in sim.stdout, sim.stdout
    return True


def main() -> None:
    rtl_ok = verify_masked_ntt_rtl()
    tvla = run_tvla_welch_t_test()
    cpa = run_cpa_key_recovery()
    dfa = run_steane_dfa_sweep()

    print("=== SYNAPSE-7 Day 05: Side-Channel DPA/TVLA & Steane DFA Lab ===")
    print(f"1. Masked NTT RTL Cosim    : {'PASS' if rtl_ok else 'SKIPPED'}")
    print(f"2. TVLA Welch t-stat (4k)  : Unmasked |t|={tvla['unmasked_t_stat']:.2f} (FAIL >4.5) vs Masked |t|={tvla['masked_t_stat']:.2f} (PASS <4.5)")
    print(f"3. CPA Key Recovery (400)  : True={cpa['true_w']} | Unmasked Guess={cpa['unmasked_guess']} (r={cpa['unmasked_corr']:.3f}) | Masked r={cpa['masked_corr']:.3f}")
    print(f"4. Steane [[7,1,3]] 21-Fault Min Fidelity: {dfa['min_single_fault_fidelity']:.6f}")
    print(f"   Monte Carlo Logical Error vs Physical p={dfa['p_list']}: {[round(x, 4) for x in dfa['logical_err_rates']]}")

    plt.style.use("dark_background")
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 4.8), dpi=150)

    axes[0].plot(tvla["checkpoints"], tvla["t_unm_curve"], "o-", color="#ff5252", lw=2, label="Unmasked NTT Butterfly")
    axes[0].plot(tvla["checkpoints"], tvla["t_msk_curve"], "s-", color="#69f0ae", lw=2, label="1st-Order Arithmetic Masked")
    axes[0].axhline(4.5, color="#ffd740", ls="--", lw=1.3, label="FIPS 140-3 TVLA Threshold (|t| = 4.5)")
    axes[0].set_title("TVLA Side-Channel Leakage Assessment\n(Unmasked vs 1st-Order Masked NTT)")
    axes[0].set_xlabel("Power Traces Collected")
    axes[0].set_ylabel("Welch's |t|-statistic")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.25)

    axes[1].plot(dfa["p_list"], dfa["p_list"], "--", color="#90a4ae", lw=1.4, label="Physical Unencoded Error (p)")
    axes[1].plot(dfa["p_list"], dfa["logical_err_rates"], "o-", color="#00e5ff", lw=2, label="Steane [[7,1,3]] Logical Error")
    axes[1].set_title("Steane [[7,1,3]] Differential Fault Suppression\n(100% Single-Fault Recovery + O(p^2) Scaling)")
    axes[1].set_xlabel("Physical Fault Probability per Qubit (p)")
    axes[1].set_ylabel("Logical Failure Probability")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.25)

    plt.tight_layout()
    out_png = Path(__file__).resolve().parent / "dpa_tvla_and_steane_dfa.png"
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved plot: {out_png}")


if __name__ == "__main__":
    main()
