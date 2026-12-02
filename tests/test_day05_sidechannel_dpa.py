"""Tests for SYNAPSE-7 Day 05: Side-Channel TVLA/CPA & Steane [[7,1,3]] DFA."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DAY5_DIR = REPO_ROOT / "day5" / "side_channel_dpa_and_steane_fault_injection"


def _load_day5():
    spec = importlib.util.spec_from_file_location(
        "dpa_tvla_and_dfa_lab", DAY5_DIR / "dpa_tvla_and_dfa_lab.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_masked_ntt_butterfly_rtl(tmp_path: Path) -> None:
    if shutil.which("iverilog") is None or shutil.which("vvp") is None:
        pytest.skip("iverilog / vvp not installed")
    vvp = tmp_path / "sim_masked_ntt.vvp"
    comp = subprocess.run(
        [
            "iverilog",
            "-Wall",
            "-o",
            str(vvp),
            str(DAY5_DIR / "masked_ntt_butterfly.v"),
            str(DAY5_DIR / "tb_masked_ntt.v"),
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )
    assert comp.returncode == 0, comp.stderr
    sim = subprocess.run(["vvp", str(vvp)], cwd=str(tmp_path), capture_output=True, text=True, check=False)
    assert sim.returncode == 0
    assert "PASS: tb_masked_ntt" in sim.stdout


def test_tvla_cpa_and_steane_dfa() -> None:
    mod = _load_day5()
    tvla = mod.run_tvla_welch_t_test(n_traces=3000)
    assert tvla["unmasked_t_stat"] > 10.0
    assert tvla["masked_t_stat"] < 4.5

    cpa = mod.run_cpa_key_recovery(n_traces=400)
    assert cpa["unmasked_guess"] == cpa["true_w"]
    assert cpa["unmasked_corr"] > 0.35
    assert cpa["masked_corr"] < 0.20

    dfa = mod.run_steane_dfa_sweep(shots_per_p=250)
    assert dfa["min_single_fault_fidelity"] > 0.999999
    assert dfa["logical_err_rates"][0] < dfa["p_list"][0]
