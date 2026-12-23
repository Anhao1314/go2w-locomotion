"""Unit tests for P1 adaptive/predictive gate experiment helpers (no sim needed)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.vha_p1_adaptive_gate import (  # noqa: E402
    CASE_BY_NAME,
    H1_CASE_NAMES,
    H1_STATIC_MODES,
    H1_ADAPTIVE_GRID,
    H2_CASE_NAMES,
    H2_FALSE_HALT_CASES,
    H2_RISKY_CASES,
    _apply_joint_fault,
    _config_id,
    _h2_false_halt_rate,
    _select_adaptive_config,
    _select_h2_combo,
    compute_aligned_upper,
)


def _h1_cell(succ: float, fall: float, sw: float = 0.0, clamp: float = 0.0):
    return {
        "valid_task_success_rate": succ,
        "fall_rate": fall,
        "mode_switch_count_mean": sw,
        "false_clamp_tick_rate": clamp,
    }


def _h2_cell(episodes: int, halt_episodes: int, fall_rate: float = 0.0):
    return {
        "episodes": episodes,
        "halt_episodes": halt_episodes,
        "halt_rate": halt_episodes / episodes,
        "fall_rate": fall_rate,
        "halt_before_fall_stable_rate": 0.0,
        "mean_lead_time_s": None,
    }


def test_compute_aligned_upper_only_changes_calf() -> None:
    from locomotion.sim2sim.go2_env import ISAAC_JOINT_NAMES

    model_upper = tuple(-0.8378 for _ in ISAAC_JOINT_NAMES)
    f1_max = tuple(-0.5 for _ in ISAAC_JOINT_NAMES)
    out = compute_aligned_upper(model_upper, f1_max)
    for i, name in enumerate(ISAAC_JOINT_NAMES):
        if name.endswith("_calf_joint"):
            assert math.isclose(out[i], -0.48, abs_tol=1e-9)
        else:
            assert out[i] == model_upper[i]


def test_apply_joint_fault_matches_v2_shape() -> None:
    spike = CASE_BY_NAME["F3_spike"]
    jitter = CASE_BY_NAME["F3_jitter"]
    t = np.zeros(12)
    assert np.allclose(_apply_joint_fault(spike, t, 99), t)
    assert np.allclose(_apply_joint_fault(spike, t, 100), t + 4.0)
    assert np.allclose(_apply_joint_fault(spike, t, 101), t)
    assert np.allclose(_apply_joint_fault(jitter, t, 100), t + 0.8)
    assert np.allclose(_apply_joint_fault(jitter, t, 101), t - 0.8)
    assert np.allclose(_apply_joint_fault(jitter, t, 120), t)


def test_h2_false_halt_rate_combines_only_safe_cases() -> None:
    by_case = {
        c: _h2_cell(10, 0) for c in H2_CASE_NAMES
    }
    by_case["F1_nominal"] = _h2_cell(10, 1)
    by_case["F5_push_20N"] = _h2_cell(10, 1)
    by_case["F5_push_40N"] = _h2_cell(10, 10)
    out = _h2_false_halt_rate(by_case)
    assert out["F1_nominal"] == 0.1
    assert out["F5_push_20N"] == 0.1
    assert out["combined"] == 0.1


def test_h1_select_prefers_more_dominated_pairs_and_lower_switches() -> None:
    # Static reference: all modes identical 0.8/0.2 on all cases.
    cal_static = {
        sm: {c: _h1_cell(0.8, 0.2) for c in H1_CASE_NAMES} for sm in H1_STATIC_MODES
    }
    c0, c1 = H1_ADAPTIVE_GRID[0], H1_ADAPTIVE_GRID[1]
    id0, id1 = _config_id(c0), _config_id(c1)
    cand0 = {c: _h1_cell(0.9, 0.1, sw=2.0) for c in H1_CASE_NAMES}
    cand1 = {c: _h1_cell(0.8, 0.2, sw=0.5) for c in H1_CASE_NAMES}
    sel = _select_adaptive_config({id0: cand0, id1: cand1}, cal_static, {id0: c0, id1: c1})
    assert sel["cfg_id"] == id0
    assert sel["dominated_pairs"] == len(H1_CASE_NAMES) * len(H1_STATIC_MODES)
    # Equal dominance: fewer switches wins.
    cand0_same = {c: _h1_cell(0.8, 0.2, sw=2.0) for c in H1_CASE_NAMES}
    sel2 = _select_adaptive_config({id0: cand0_same, id1: cand1}, cal_static, {id0: c0, id1: c1})
    assert sel2["cfg_id"] == id1


def test_h2_select_respects_false_halt_constraint_and_lead_break_tie() -> None:
    def combo(tau: float, thresh: float, fh: float, lead: float, stable: float = 0.2, fall: float = 0.8):
        return {
            "tau_s": tau,
            "thresh_deg": thresh,
            "false_halt_rate_F1_20N": {"combined": fh, "F1_nominal": fh, "F5_push_20N": fh},
            "risky_halt_before_fall_stable_rate_mean": stable,
            "risky_fall_rate_mean": fall,
            "risky_mean_lead_time_s": lead,
        }

    combos = [
        combo(0.25, 20.0, 0.10, 0.9, stable=0.9, fall=0.1),  # violates constraint
        combo(0.05, 35.0, 0.0, 0.4, stable=0.3, fall=0.7),
        combo(0.20, 20.0, 0.0, 0.8, stable=0.3, fall=0.7),
    ]
    sel = _select_h2_combo(combos)
    assert math.isclose(sel["tau_s"], 0.20)
    assert math.isclose(sel["thresh_deg"], 20.0)
