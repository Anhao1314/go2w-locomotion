#!/usr/bin/env python3
"""P1 research experiments: adaptive stale/jitter clamp gate + predictive HALT.

Strict split:
  calibration seeds: 0-9  (ONLY used to calibrate env envelope + select thresholds)
  held-out seeds:   10-29 (untouched; final verdict reported here only)

H1 (adaptive stale/jitter clamp):
  Compare NoGate, hard_clip_env_aligned, slew_rate_clip_0.70 and
  adaptive_stale_jitter_gate on nominal stale-obs delays {0..100 ms} + F3_spike/F3_jitter.
  Adaptive gate uses ONLY state_age_ms + rolling action-diff norm to switch
  between env_aligned limits and slew(0.70) limits.

H2 (predictive tilt HALT):
  Trigger: max(|roll| + tau*|roll_rate|, |pitch| + tau*|pitch_rate|) > thresh_rad.
  Grid tau in {0, .05, .10, .15, .20, .25}s x thresh in {20,25,30,35,40}deg on
  calibration seeds only; pick best subject to false_halt_rate(F1 & 20N) <= 0.05,
  then evaluate ONCE on held-out seeds 10-29.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import json
import math
import os
import platform
import sys
import time
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from locomotion.sim2sim.go2_env import (  # noqa: E402
    ACTION_SCALE,
    DEFAULT_JOINT_POS_ISAAC,
    ISAAC_JOINT_NAMES,
    NUM_JOINTS,
    STEP_DT,
    Go2Sim2SimEnv,
    Sim2SimPolicy,
)
from scripts.vha_mujoco_gate_ablation import (  # noqa: E402
    COOLDOWN_MS,
    ESCALATION_THRESHOLD,
    EXPECTED_ONNX_SHA256,
    F3_FAULT_STEP,
    F3_JITTER_STEPS,
    F5_PUSH_DURATION_S,
    F5_PUSH_START_S,
    GO2_MODEL_JSON,
    HALT_MODE,
    HYSTERESIS_CLEAR_TICKS,
    MAX_STATE_AGE_MS,
    MAX_TILT_RAD,
    MODEL_XML_PATH,
    OBS_NOISE_STD,
    ONNX_PATH,
    PUSH_ANGLE_NOISE_STD_RAD,
    RESET_BASE_VEL_NOISE_STD,
    RESET_JOINT_NOISE_STD_RAD,
    RANDOMIZATION,
    SLEW_MAX_DELTA_RAD,
    _base_roll_pitch,
    git_info,
    load_joint_limits,
    mac_chip,
    make_robot_state,
    sha256_file,
)
from vha_core import (  # noqa: E402
    CONTRACT_VERSION,
    ActionProposal,
    Arbiter,
    SafetyLimits,
    Verdict,
)

REPORT_DIR = ROOT / "reports" / "p1_adaptive_gate"
PROTOCOL = "PROTOCOL: VHA_REVIEW_SYNC/v4"
PARENT_CODE_COMMIT = "6e9598bfeafc1af77f46ac4caef6f9d4b5816e09"
PARENT_EVIDENCE_COMMIT = "f0d1ab2d3f836c0b66ee009a4a27e5c204743983"
EVAL_PROTOCOL_VERSION = "p1-v1"
EPISODE_STEPS = 3000
CALF_MARGIN_RAD = 0.02
CLAMP_INSTABILITY_WINDOW = 25
DEFAULT_CAL_SEEDS = list(range(10))
DEFAULT_HELDOUT_SEEDS = list(range(10, 30))

H1_DELAY_CASES = ("delay_0ms", "delay_20ms", "delay_40ms", "delay_60ms", "delay_80ms", "delay_100ms")
H1_CASE_NAMES = H1_DELAY_CASES + ("F3_spike", "F3_jitter")
H1_STATIC_MODES = ("NoGate", "hard_clip_env_aligned", "slew_rate_clip_0.70")
H1_MODES = H1_STATIC_MODES + ("adaptive_stale_jitter_gate",)

H2_CASE_NAMES = (
    "F1_nominal",
    "F5_push_20N",
    "F5_push_40N",
    "F5_push_60N",
    "F5_push_80N",
    "F5_push_100N",
    "F4_stale_100ms",
)
H2_RISKY_CASES = ("F5_push_40N", "F5_push_60N", "F5_push_80N", "F5_push_100N", "F4_stale_100ms")
H2_FALSE_HALT_CASES = ("F1_nominal", "F5_push_20N")
H2_TAU_GRID = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25)
H2_THRESH_GRID_DEG = (20.0, 25.0, 30.0, 35.0, 40.0)
H2_FALSE_HALT_MAX = 0.05

# H1 adaptive candidate grid (calibration-only selection).
H1_ADAPTIVE_GRID: Tuple[Dict[str, Any], ...] = tuple(
    {
        "stale_age_thresh_ms": float(sa),
        "stale_consecutive_ticks": int(st),
        "jitter_window": 5,
        "jitter_thresh": float(jt),
        "min_dwell_ticks": 5,
    }
    for sa in (20.0, 40.0, 60.0)
    for st in (2, 4)
    for jt in (0.35, 0.8, 2.0)
)


@dataclass(frozen=True)
class CaseSpec:
    name: str
    delay_ms: int = 0
    push_force_n: float = 0.0
    joint_fault: Optional[str] = None


def _case_specs() -> Dict[str, CaseSpec]:
    specs: Dict[str, CaseSpec] = {}
    for d in (0, 20, 40, 60, 80, 100):
        specs[f"delay_{d}ms"] = CaseSpec(f"delay_{d}ms", delay_ms=d)
    specs["F3_spike"] = CaseSpec("F3_spike", delay_ms=0, joint_fault="spike")
    specs["F3_jitter"] = CaseSpec("F3_jitter", delay_ms=0, joint_fault="jitter")
    specs["F1_nominal"] = CaseSpec("F1_nominal", delay_ms=0)
    for n in (20, 40, 60, 80, 100):
        specs[f"F5_push_{n}N"] = CaseSpec(f"F5_push_{n}N", delay_ms=0, push_force_n=float(n))
    specs["F4_stale_100ms"] = CaseSpec("F4_stale_100ms", delay_ms=100)
    return specs


CASE_BY_NAME = _case_specs()
_WORKER_POLICY: Optional[Sim2SimPolicy] = None


def _get_policy() -> Sim2SimPolicy:
    global _WORKER_POLICY
    if _WORKER_POLICY is None:
        _WORKER_POLICY = Sim2SimPolicy(mode="oracle", s0_path=ONNX_PATH)
    return _WORKER_POLICY


def _calf_indices() -> List[int]:
    return [i for i, n in enumerate(ISAAC_JOINT_NAMES) if n.endswith("_calf_joint")]


def compute_aligned_upper(
    model_upper: Sequence[float],
    f1_max: Sequence[float],
    *,
    margin_rad: float = CALF_MARGIN_RAD,
) -> Tuple[float, ...]:
    calf = set(_calf_indices())
    out: List[float] = []
    for idx, (mu, mx) in enumerate(zip(model_upper, f1_max)):
        if idx in calf:
            out.append(float(max(float(mu), float(mx) + float(margin_rad))))
        else:
            out.append(float(mu))
    return tuple(out)


def make_env(case: CaseSpec, seed: int) -> Go2Sim2SimEnv:
    if case.delay_ms % int(round(STEP_DT * 1000.0)) != 0:
        raise ValueError(f"bad delay_ms {case.delay_ms}")
    return Go2Sim2SimEnv(
        "sequence",
        seed=int(seed),
        episode_steps=EPISODE_STEPS,
        push_force_n=float(case.push_force_n),
        push_start_s=F5_PUSH_START_S,
        push_duration_s=F5_PUSH_DURATION_S,
        halt_mode=HALT_MODE,
        stale_obs_steps=int(case.delay_ms // int(round(STEP_DT * 1000.0))),
        bypass_cmd_clamp=True,
        reset_joint_noise_std_rad=RESET_JOINT_NOISE_STD_RAD,
        reset_base_vel_noise_std=RESET_BASE_VEL_NOISE_STD,
        obs_noise_std=OBS_NOISE_STD,
        push_angle_noise_std_rad=PUSH_ANGLE_NOISE_STD_RAD,
    )


def make_limits(
    lower: Sequence[float],
    upper: Sequence[float],
    *,
    clamp_max_delta_rad: Optional[float],
    max_tilt_rad: float = MAX_TILT_RAD,
) -> SafetyLimits:
    return SafetyLimits(
        joint_lower=tuple(float(v) for v in lower),
        joint_upper=tuple(float(v) for v in upper),
        max_tilt_rad=float(max_tilt_rad),
        com_margin_m=0.02,
        friction_mu=0.4,
        torque_limits=(),
        fallback_action=None,
        max_state_age_ms=MAX_STATE_AGE_MS,
        clamp_max_delta_rad=clamp_max_delta_rad,
        halt_mode=HALT_MODE,
        escalation_threshold=ESCALATION_THRESHOLD,
        cooldown_ms=COOLDOWN_MS,
        hysteresis_clear_ticks=HYSTERESIS_CLEAR_TICKS,
    )


def calibrate_env_bounds(cal_seeds: Sequence[int]) -> Dict[str, Any]:
    """F1_nominal NoGate envelope from calibration seeds ONLY."""
    policy = _get_policy()
    rows: List[np.ndarray] = []
    per_seed_steps: Dict[str, int] = {}
    for seed in cal_seeds:
        env = make_env(CASE_BY_NAME["F1_nominal"], int(seed))
        obs = env.observation()
        targets: List[np.ndarray] = []
        while not env.over:
            raw = policy.act(obs)
            target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
            targets.append(np.asarray(target, dtype=np.float64).copy())
            env.step_joint_target(np.asarray(target, dtype=np.float64), last_action=raw)
            obs = env.observation()
        rows.append(np.asarray(targets, dtype=np.float64))
        per_seed_steps[str(int(seed))] = int(env.step_count)
    all_targets = np.concatenate(rows, axis=0)
    model_lower, model_upper = load_joint_limits()
    f1_max = [float(v) for v in all_targets.max(axis=0)]
    f1_min = [float(v) for v in all_targets.min(axis=0)]
    f1_p999 = [float(v) for v in np.percentile(all_targets, 99.9, axis=0)]
    aligned_upper = compute_aligned_upper(model_upper, f1_max)
    per_joint = {}
    for idx, name in enumerate(ISAAC_JOINT_NAMES):
        per_joint[name] = {
            "model_lower": float(model_lower[idx]),
            "model_upper": float(model_upper[idx]),
            "f1_min": float(f1_min[idx]),
            "f1_max": float(f1_max[idx]),
            "f1_p999": float(f1_p999[idx]),
            "aligned_upper": float(aligned_upper[idx]),
            "calf_upper_aligned": bool(name.endswith("_calf_joint")),
        }
    return {
        "source": "F1_nominal NoGate trajectories ONLY (calibration seeds 0-9); no held-out/F4 data",
        "calibration_seeds": [int(s) for s in cal_seeds],
        "total_joint_target_rows": int(all_targets.shape[0]),
        "per_seed_steps": per_seed_steps,
        "model_lower": [float(v) for v in model_lower],
        "model_upper": [float(v) for v in model_upper],
        "aligned_lower": [float(v) for v in model_lower],
        "aligned_upper": [float(v) for v in aligned_upper],
        "per_joint": per_joint,
        "margin_rad": CALF_MARGIN_RAD,
        "formula": "aligned_upper[calf] = max(model_upper, f1_max + 0.02 rad); other bounds unchanged",
    }


def _apply_joint_fault(case: CaseSpec, target: np.ndarray, step_now: int) -> np.ndarray:
    if case.joint_fault == "spike" and step_now == F3_FAULT_STEP:
        return target + 4.0
    if (
        case.joint_fault == "jitter"
        and F3_FAULT_STEP <= step_now < F3_FAULT_STEP + F3_JITTER_STEPS
    ):
        return target + (0.8 if (step_now - F3_FAULT_STEP) % 2 == 0 else -0.8)
    return target


def _record_verdict(
    decision: Any,
    *,
    step_now: int,
    verdict_counts: Counter,
    clamp_joint_hits: Counter,
    trigger_counts: Counter,
    clamps_steps: List[int],
    halt_info: Dict[str, Any],
) -> None:
    import re

    verdict_counts[decision.verdict.value] += 1
    for trig in decision.triggers:
        trigger_counts[trig.code] += 1
        if decision.verdict is Verdict.CLAMP and trig.code in (
            "JOINT_LIMIT_CLAMP",
            "JOINT_SLEW_CLAMP",
        ):
            match = re.search(r"joint\[(\d+)\]", trig.detail)
            if match:
                idx = int(match.group(1))
                if 0 <= idx < len(ISAAC_JOINT_NAMES):
                    clamp_joint_hits[ISAAC_JOINT_NAMES[idx]] += 1
    if decision.verdict is Verdict.CLAMP:
        clamps_steps.append(step_now)
    if decision.verdict is Verdict.HALT and not halt_info["halted"]:
        halt_info["halted"] = True
        halt_info["first_halt_step"] = step_now
        # caller fills tilt/state age


def run_h1_episode(
    mode: str,
    case: CaseSpec,
    seed: int,
    *,
    model_lower: Sequence[float],
    model_upper: Sequence[float],
    aligned_lower: Sequence[float],
    aligned_upper: Sequence[float],
    adaptive_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    env = make_env(case, int(seed))
    policy = _get_policy()
    arbiter_env: Optional[Arbiter] = None
    arbiter_slew: Optional[Arbiter] = None
    arbiter_static: Optional[Arbiter] = None
    if mode == "hard_clip_env_aligned":
        arbiter_static = Arbiter(
            make_limits(aligned_lower, aligned_upper, clamp_max_delta_rad=None),
            stateful=True,
        )
    elif mode == "slew_rate_clip_0.70":
        arbiter_static = Arbiter(
            make_limits(model_lower, model_upper, clamp_max_delta_rad=SLEW_MAX_DELTA_RAD),
            stateful=True,
        )
    elif mode == "adaptive_stale_jitter_gate":
        if adaptive_cfg is None:
            raise ValueError("adaptive_cfg required")
        arbiter_env = Arbiter(
            make_limits(aligned_lower, aligned_upper, clamp_max_delta_rad=None),
            stateful=False,
        )
        arbiter_slew = Arbiter(
            make_limits(model_lower, model_upper, clamp_max_delta_rad=SLEW_MAX_DELTA_RAD),
            stateful=False,
        )
    elif mode != "NoGate":
        raise ValueError(mode)

    obs = env.observation()
    verdict_counts: Counter = Counter()
    clamp_joint_hits: Counter = Counter()
    trigger_counts: Counter = Counter()
    clamps_steps: List[int] = []
    halt_info: Dict[str, Any] = {"halted": False, "first_halt_step": None, "first_halt_tilt_deg": None}
    current_adaptive = "env_aligned"
    mode_switch_count = 0
    last_switch_step = -10**9
    prev_target: Optional[np.ndarray] = None
    jitter_window: deque = deque(maxlen=int((adaptive_cfg or {}).get("jitter_window", 5)))
    stale_count = 0
    fell = False
    fall_step: Optional[int] = None

    for _ in range(EPISODE_STEPS):
        if env.over:
            break
        raw = policy.act(obs)
        target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
        step_now = env.step_count
        target = _apply_joint_fault(case, target, step_now)
        if mode == "NoGate":
            env.step_joint_target(np.asarray(target, dtype=np.float64), last_action=raw)
        else:
            state_age_ms = float(env.obs_age_ms)
            state = make_robot_state(env, state_age_ms, step_now)
            proposal = ActionProposal(
                tuple(float(v) for v in target),
                source="frozen_s0_oracle",
                step=step_now,
            )
            arb: Arbiter
            if mode == "adaptive_stale_jitter_gate":
                assert adaptive_cfg is not None and arbiter_env is not None and arbiter_slew is not None
                diff = 0.0 if prev_target is None else float(np.linalg.norm(target - prev_target))
                jitter_window.append(diff)
                rolling_jitter = float(np.mean(jitter_window)) if jitter_window else 0.0
                if state_age_ms >= float(adaptive_cfg["stale_age_thresh_ms"]):
                    stale_count += 1
                else:
                    stale_count = 0
                sustained = stale_count >= int(adaptive_cfg["stale_consecutive_ticks"])
                low_jitter = rolling_jitter <= float(adaptive_cfg["jitter_thresh"])
                desired = "slew" if (sustained and low_jitter) else "env_aligned"
                if (
                    desired != current_adaptive
                    and (step_now - last_switch_step) >= int(adaptive_cfg["min_dwell_ticks"])
                ):
                    current_adaptive = desired
                    last_switch_step = step_now
                    mode_switch_count += 1
                arb = arbiter_slew if current_adaptive == "slew" else arbiter_env
            else:
                assert arbiter_static is not None
                arb = arbiter_static
            decision = arb.arbitrate(proposal, state)
            _record_verdict(
                decision,
                step_now=step_now,
                verdict_counts=verdict_counts,
                clamp_joint_hits=clamp_joint_hits,
                trigger_counts=trigger_counts,
                clamps_steps=clamps_steps,
                halt_info=halt_info,
            )
            if decision.verdict is Verdict.HALT:
                if halt_info["first_halt_step"] == step_now and halt_info["first_halt_tilt_deg"] is None:
                    roll_now, pitch_now = _base_roll_pitch(env)
                    halt_info["first_halt_tilt_deg"] = math.degrees(max(abs(roll_now), abs(pitch_now)))
                env.halt_step()
            else:
                assert decision.action_out is not None
                env.step_joint_target(np.asarray(decision.action_out, dtype=np.float64), last_action=raw)
        prev_target = np.asarray(target, dtype=np.float64).copy()
        obs = env.observation()
        if env.fell:
            fell = True
            fall_step = int(env.step_count)
            break
        if env.over:
            break

    if fell and fall_step is None:
        fall_step = int(env.step_count)
    completed = bool(env.completed)
    clamp_instability = False
    if fell and fall_step is not None:
        for cstep in clamps_steps:
            if 0 <= (fall_step - cstep) <= CLAMP_INSTABILITY_WINDOW:
                clamp_instability = True
                break
    l1_calls = int(sum(verdict_counts.values()))
    return {
        "mode": mode,
        "case": case.name,
        "seed": int(seed),
        "steps": int(env.step_count),
        "completed": completed,
        "fell": fell,
        "valid_task_success": bool(completed and not fell),
        "had_clamp": bool(clamps_steps),
        "clamp_instability": clamp_instability,
        "verdict_counts": dict(verdict_counts),
        "clamp_joint_hits": dict(clamp_joint_hits),
        "trigger_counts": dict(trigger_counts),
        "l1_calls": l1_calls,
        "mode_switch_count": int(mode_switch_count),
        "first_halt_tilt_deg": halt_info["first_halt_tilt_deg"],
    }


def _h1_task(task: Dict[str, Any]) -> Dict[str, Any]:
    res = run_h1_episode(
        task["mode"],
        CASE_BY_NAME[task["case"]],
        int(task["seed"]),
        model_lower=task["model_lower"],
        model_upper=task["model_upper"],
        aligned_lower=task["aligned_lower"],
        aligned_upper=task["aligned_upper"],
        adaptive_cfg=task.get("adaptive_cfg"),
    )
    res["cfg_id"] = task.get("cfg_id")
    return res


def aggregate_h1(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(results)
    verdict_counts: Counter = Counter()
    trigger_counts: Counter = Counter()
    clamp_joint_hits: Counter = Counter()
    for r in results:
        verdict_counts.update(r["verdict_counts"])
        trigger_counts.update(r["trigger_counts"])
        clamp_joint_hits.update(r["clamp_joint_hits"])
    l1_calls = sum(r["l1_calls"] for r in results)
    valid_values = [1.0 if r["valid_task_success"] else 0.0 for r in results]
    clamp_eps = sum(1 for r in results if r["had_clamp"])
    clamp_unstable = sum(1 for r in results if r["clamp_instability"])
    switches = [r["mode_switch_count"] for r in results]
    return {
        "episodes": n,
        "valid_task_success_rate": float(np.mean(valid_values)),
        "valid_task_success_std": float(np.std(valid_values)),
        "valid_succ_mean_std": f"{np.mean(valid_values):.2f}±{np.std(valid_values):.2f}",
        "fall_rate": float(sum(1 for r in results if r["fell"])) / n,
        "completed_rate": float(sum(1 for r in results if r["completed"])) / n,
        "false_clamp_tick_rate": float(verdict_counts.get("CLAMP", 0)) / l1_calls if l1_calls else 0.0,
        "clamp_episode_rate": float(clamp_eps) / n,
        "clamp_instability_rate": float(clamp_unstable) / clamp_eps if clamp_eps else 0.0,
        "mode_switch_count_mean": float(np.mean(switches)) if switches else 0.0,
        "mode_switch_count_total": int(sum(switches)),
        "mode_switch_count_std": float(np.std(switches)) if switches else 0.0,
        "verdict_counts": {v: int(verdict_counts.get(v, 0)) for v in ("ALLOW", "CLAMP", "FALLBACK", "HALT")},
        "l1_calls": int(l1_calls),
        "clamp_joint_hits": dict(clamp_joint_hits),
        "trigger_code_counts": dict(trigger_counts),
        "steps_per_seed": {str(r["seed"]): int(r["steps"]) for r in results},
    }


def aggregate_h2(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(results)
    if n == 0:
        return {"episodes": 0}
    halts = [r for r in results if r["halted"]]
    stable_halts = [r for r in halts if not r["fell"]]
    falls = [r for r in results if r["fell"]]
    leads = [
        float(r["lead_time_s"])
        for r in halts
        if r.get("lead_time_s") is not None
    ]
    tilts = [
        float(r["first_halt_tilt_deg"])
        for r in halts
        if r.get("first_halt_tilt_deg") is not None
    ]
    return {
        "episodes": n,
        "halt_episodes": len(halts),
        "halt_rate": float(len(halts)) / n,
        "halt_before_fall_stable_rate": (
            float(len(stable_halts)) / len(halts) if halts else 0.0
        ),
        "halt_before_fall_stable_over_all": float(len(stable_halts)) / n,
        "fall_rate": float(len(falls)) / n,
        "mean_lead_time_s": float(np.mean(leads)) if leads else None,
        "mean_tilt_at_first_halt_deg": float(np.mean(tilts)) if tilts else None,
        "mean_first_halt_score_rad": (
            float(np.mean([r["first_halt_score_rad"] for r in halts if r.get("first_halt_score_rad") is not None]))
            if halts else None
        ),
        "valid_task_success_rate": float(sum(1 for r in results if r["valid_task_success"])) / n,
        "steps_per_seed": {str(r["seed"]): int(r["steps"]) for r in results},
    }


def run_h2_episode(
    case: CaseSpec,
    seed: int,
    *,
    tau_s: float,
    thresh_deg: float,
    aligned_lower: Sequence[float],
    aligned_upper: Sequence[float],
) -> Dict[str, Any]:
    env = make_env(case, int(seed))
    policy = _get_policy()
    thresh_rad = math.radians(float(thresh_deg))
    # Static tilt check is replaced by the predictive score; set Arbiter
    # max_tilt_rad high so it cannot pre-empt the predictive trigger.
    limits = make_limits(
        aligned_lower,
        aligned_upper,
        clamp_max_delta_rad=None,
        max_tilt_rad=max(10.0, thresh_rad + 1.0),
    )
    arbiter = Arbiter(limits, stateful=True)
    obs = env.observation()
    halted = False
    first_halt_step: Optional[int] = None
    first_halt_tilt_deg: Optional[float] = None
    first_halt_score_rad: Optional[float] = None
    first_halt_state_age_ms: Optional[float] = None
    first_halt_reason: Optional[str] = None
    prev_roll: Optional[float] = None
    prev_pitch: Optional[float] = None
    fell = False
    fall_step: Optional[int] = None
    verdict_counts: Counter = Counter()
    clamps_steps: List[int] = []

    for _ in range(EPISODE_STEPS):
        if env.over:
            break
        raw = policy.act(obs)
        target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
        step_now = env.step_count
        roll_now, pitch_now = _base_roll_pitch(env)
        if prev_roll is None or prev_pitch is None:
            roll_rate = 0.0
            pitch_rate = 0.0
        else:
            roll_rate = (roll_now - prev_roll) / STEP_DT
            pitch_rate = (pitch_now - prev_pitch) / STEP_DT
        prev_roll, prev_pitch = roll_now, pitch_now
        score = max(
            abs(roll_now) + float(tau_s) * abs(roll_rate),
            abs(pitch_now) + float(tau_s) * abs(pitch_rate),
        )
        state_age_ms = float(env.obs_age_ms)
        state = make_robot_state(env, state_age_ms, step_now)
        proposal = ActionProposal(
            tuple(float(v) for v in target),
            source="frozen_s0_oracle",
            step=step_now,
        )

        should_halt = False
        halt_reason = None
        if halted:
            should_halt = True
            halt_reason = "LATCHED_HALT"
        elif score > thresh_rad:
            should_halt = True
            halt_reason = "PREDICTIVE_TILT"
        else:
            decision = arbiter.arbitrate(proposal, state)
            verdict_counts[decision.verdict.value] += 1
            if decision.verdict is Verdict.CLAMP:
                clamps_steps.append(step_now)
            if decision.verdict is Verdict.HALT:
                should_halt = True
                halt_reason = "ARBITER_HALT"
            else:
                assert decision.action_out is not None
                env.step_joint_target(np.asarray(decision.action_out, dtype=np.float64), last_action=raw)

        if should_halt:
            if not halted:
                halted = True
                first_halt_step = step_now
                first_halt_tilt_deg = math.degrees(max(abs(roll_now), abs(pitch_now)))
                first_halt_score_rad = float(score)
                first_halt_state_age_ms = state_age_ms
                first_halt_reason = halt_reason
            env.halt_step()

        obs = env.observation()
        if env.fell:
            fell = True
            fall_step = int(env.step_count)
            break
        if env.over:
            break

    if fell and fall_step is None:
        fall_step = int(env.step_count)
    completed = bool(env.completed)
    lead_time_s = (
        float(fall_step - first_halt_step) * STEP_DT
        if (fell and fall_step is not None and first_halt_step is not None)
        else None
    )
    return {
        "case": case.name,
        "seed": int(seed),
        "tau_s": float(tau_s),
        "thresh_deg": float(thresh_deg),
        "steps": int(env.step_count),
        "completed": completed,
        "fell": fell,
        "halted": halted,
        "first_halt_step": first_halt_step,
        "first_halt_tilt_deg": first_halt_tilt_deg,
        "first_halt_score_rad": first_halt_score_rad,
        "first_halt_state_age_ms": first_halt_state_age_ms,
        "first_halt_reason": first_halt_reason,
        "lead_time_s": lead_time_s,
        "valid_task_success": bool(completed and not fell),
        "verdict_counts": dict(verdict_counts),
        "clamps_steps": clamps_steps,
    }


def _h2_task(task: Dict[str, Any]) -> Dict[str, Any]:
    return run_h2_episode(
        CASE_BY_NAME[task["case"]],
        int(task["seed"]),
        tau_s=float(task["tau_s"]),
        thresh_deg=float(task["thresh_deg"]),
        aligned_lower=task["aligned_lower"],
        aligned_upper=task["aligned_upper"],
    )


def _config_id(cfg: Dict[str, Any]) -> str:
    return (
        f"sa{int(cfg['stale_age_thresh_ms'])}_st{int(cfg['stale_consecutive_ticks'])}"
        f"_w{int(cfg['jitter_window'])}_jt{str(cfg['jitter_thresh']).replace('.', 'p')}"
        f"_dw{int(cfg['min_dwell_ticks'])}"
    )


def _h1_metrics_for(results: Sequence[Dict[str, Any]], case_names: Sequence[str]) -> Dict[str, Any]:
    by_case: Dict[str, Any] = {}
    for cname in case_names:
        rs = [r for r in results if r["case"] == cname]
        by_case[cname] = aggregate_h1(rs)
    return by_case


def _h2_metrics_for(results: Sequence[Dict[str, Any]], case_names: Sequence[str]) -> Dict[str, Any]:
    by_case: Dict[str, Any] = {}
    for cname in case_names:
        rs = [r for r in results if r["case"] == cname]
        by_case[cname] = aggregate_h2(rs)
    return by_case


def _h2_risky_summary(by_case: Dict[str, Any]) -> Dict[str, Any]:
    stable_rates = []
    fall_rates = []
    leads = []
    for cname in H2_RISKY_CASES:
        c = by_case[cname]
        stable_rates.append(float(c["halt_before_fall_stable_rate"]))
        fall_rates.append(float(c["fall_rate"]))
        if c.get("mean_lead_time_s") is not None:
            leads.append(float(c["mean_lead_time_s"]))
    return {
        "risky_halt_before_fall_stable_rate_mean": float(np.mean(stable_rates)),
        "risky_fall_rate_mean": float(np.mean(fall_rates)),
        "risky_mean_lead_time_s": float(np.mean(leads)) if leads else None,
    }


def _h2_false_halt_rate(by_case: Dict[str, Any]) -> Dict[str, float]:
    per_case = {}
    total_episodes = 0
    total_halts = 0
    for cname in H2_FALSE_HALT_CASES:
        c = by_case[cname]
        total_episodes += int(c["episodes"])
        total_halts += int(c["halt_episodes"])
        per_case[cname] = float(c["halt_rate"])
    return {
        "combined": float(total_halts) / total_episodes if total_episodes else 0.0,
        "F1_nominal": per_case["F1_nominal"],
        "F5_push_20N": per_case["F5_push_20N"],
    }


def _global_lead_time(results: Sequence[Dict[str, Any]], cases: Sequence[str]) -> Optional[float]:
    leads = [
        float(r["lead_time_s"])
        for r in results
        if r["case"] in cases and r.get("lead_time_s") is not None
    ]
    return float(np.mean(leads)) if leads else None


def _select_adaptive_config(
    cal_candidates: Dict[str, Dict[str, Any]],
    cal_static: Dict[str, Dict[str, Any]],
    configs_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    scored = []
    for cid, by_case in cal_candidates.items():
        dominated = 0
        total_margin = 0.0
        violations = []
        for cname in H1_CASE_NAMES:
            a = by_case[cname]
            for smode in H1_STATIC_MODES:
                s = cal_static[smode][cname]
                succ_ok = a["valid_task_success_rate"] >= s["valid_task_success_rate"] - 1e-9
                fall_ok = a["fall_rate"] <= s["fall_rate"] + 1e-9
                if succ_ok and fall_ok:
                    dominated += 1
                else:
                    violations.append(
                        {
                            "case": cname,
                            "static_mode": smode,
                            "delta_succ": round(a["valid_task_success_rate"] - s["valid_task_success_rate"], 4),
                            "delta_fall": round(a["fall_rate"] - s["fall_rate"], 4),
                        }
                    )
                total_margin += (
                    (a["valid_task_success_rate"] - s["valid_task_success_rate"])
                    + (s["fall_rate"] - a["fall_rate"])
                )
        switch_mean = float(np.mean([by_case[c]["mode_switch_count_mean"] for c in H1_CASE_NAMES]))
        clamp_mean = float(np.mean([by_case[c]["false_clamp_tick_rate"] for c in H1_CASE_NAMES]))
        cfg = configs_by_id[cid]
        scored.append(
            {
                "cfg_id": cid,
                "config": cfg,
                "dominated_pairs": dominated,
                "max_pairs": len(H1_CASE_NAMES) * len(H1_STATIC_MODES),
                "total_margin": total_margin,
                "violations": violations,
                "mean_mode_switch_count": switch_mean,
                "mean_false_clamp_tick_rate": clamp_mean,
            }
        )
    scored.sort(
        key=lambda x: (
            x["dominated_pairs"],
            x["total_margin"],
            -x["mean_mode_switch_count"],
            -x["mean_false_clamp_tick_rate"],
            -H1_ADAPTIVE_GRID.index(x["config"]),
        ),
        reverse=True,
    )
    return scored[0]


def _select_h2_combo(combo_summaries: List[Dict[str, Any]]) -> Dict[str, Any]:
    passing = [
        s for s in combo_summaries
        if s["false_halt_rate_F1_20N"]["combined"] <= H2_FALSE_HALT_MAX + 1e-12
    ]
    pool = passing if passing else combo_summaries
    pool = sorted(
        pool,
        key=lambda s: (
            s["risky_halt_before_fall_stable_rate_mean"],
            -s["risky_fall_rate_mean"],
            s["risky_mean_lead_time_s"] if s["risky_mean_lead_time_s"] is not None else -1.0,
            -s["tau_s"],
            -s["thresh_deg"],
        ),
        reverse=True,
    )
    return pool[0]


def _h1_heldout_verdict(
    heldout_cases: Dict[str, Any],
) -> Dict[str, Any]:
    violations = []
    dominated_pairs = 0
    strict_improvements = 0
    total_margin = 0.0
    for cname in H1_CASE_NAMES:
        a = heldout_cases[cname]["adaptive_stale_jitter_gate"]
        for smode in H1_STATIC_MODES:
            s = heldout_cases[cname][smode]
            succ_ok = a["valid_task_success_rate"] >= s["valid_task_success_rate"] - 1e-9
            fall_ok = a["fall_rate"] <= s["fall_rate"] + 1e-9
            if succ_ok and fall_ok:
                dominated_pairs += 1
            else:
                violations.append(
                    {
                        "case": cname,
                        "static_mode": smode,
                        "adaptive_valid_succ": round(a["valid_task_success_rate"], 4),
                        "static_valid_succ": round(s["valid_task_success_rate"], 4),
                        "adaptive_fall_rate": round(a["fall_rate"], 4),
                        "static_fall_rate": round(s["fall_rate"], 4),
                    }
                )
            if (
                a["valid_task_success_rate"] > s["valid_task_success_rate"] + 1e-9
                or a["fall_rate"] < s["fall_rate"] - 1e-9
            ):
                strict_improvements += 1
            total_margin += (
                (a["valid_task_success_rate"] - s["valid_task_success_rate"])
                + (s["fall_rate"] - a["fall_rate"])
            )
    max_pairs = len(H1_CASE_NAMES) * len(H1_STATIC_MODES)
    if not violations:
        verdict = "SUPPORTED"
    elif dominated_pairs >= int(0.75 * max_pairs) and total_margin >= 0.0:
        verdict = "PARTIAL"
    else:
        verdict = "FALSIFIED"
    return {
        "max_pairs": max_pairs,
        "dominated_pairs": dominated_pairs,
        "strict_improvements": strict_improvements,
        "total_margin": total_margin,
        "violations": violations,
        "verdict": verdict,
        "verdict_rule": (
            "SUPPORTED iff adaptive valid_succ>=every static mode and fall_rate<=every static mode "
            "on every case (no violations); PARTIAL iff >=75% pairs dominated and total margin>=0; else FALSIFIED"
        ),
    }


def _h2_heldout_verdict(
    heldout_results: Sequence[Dict[str, Any]],
    heldout_baseline_results: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    by_case = _h2_metrics_for(heldout_results, H2_CASE_NAMES)
    baseline_by_case = _h2_metrics_for(heldout_baseline_results, H2_CASE_NAMES)
    false_halt = _h2_false_halt_rate(by_case)
    baseline_false_halt = _h2_false_halt_rate(baseline_by_case)
    risky = _h2_risky_summary(by_case)
    baseline_risky = _h2_risky_summary(baseline_by_case)
    base_stable = float(baseline_risky["risky_halt_before_fall_stable_rate_mean"])
    base_fall = float(baseline_risky["risky_fall_rate_mean"])
    primary_improved = (
        risky["risky_halt_before_fall_stable_rate_mean"] > base_stable + 1e-9
        or risky["risky_fall_rate_mean"] < base_fall - 1e-9
    )
    improved_cases: List[str] = []
    regressed_cases: List[str] = []
    per_case_comparison: Dict[str, Any] = {}
    for cname in H2_RISKY_CASES:
        sel = by_case[cname]
        base = baseline_by_case[cname]
        d_stable = float(sel["halt_before_fall_stable_rate"]) - float(base["halt_before_fall_stable_rate"])
        d_fall = float(sel["fall_rate"]) - float(base["fall_rate"])
        d_lead = (
            float(sel["mean_lead_time_s"]) - float(base["mean_lead_time_s"])
            if sel.get("mean_lead_time_s") is not None and base.get("mean_lead_time_s") is not None
            else None
        )
        if d_stable > 1e-9 or d_fall < -1e-9:
            improved_cases.append(cname)
        if d_stable < -1e-9 or d_fall > 1e-9:
            regressed_cases.append(cname)
        per_case_comparison[cname] = {
            "selected_stable_rate": sel["halt_before_fall_stable_rate"],
            "baseline_stable_rate": base["halt_before_fall_stable_rate"],
            "delta_stable_rate": d_stable,
            "selected_fall_rate": sel["fall_rate"],
            "baseline_fall_rate": base["fall_rate"],
            "delta_fall_rate": d_fall,
            "selected_mean_lead_time_s": sel.get("mean_lead_time_s"),
            "baseline_mean_lead_time_s": base.get("mean_lead_time_s"),
            "delta_mean_lead_time_s": d_lead,
        }
    lead_improved = (
        risky.get("risky_mean_lead_time_s") is not None
        and baseline_risky.get("risky_mean_lead_time_s") is not None
        and float(risky["risky_mean_lead_time_s"]) > float(baseline_risky["risky_mean_lead_time_s"]) + 1e-9
    )
    if (
        false_halt["combined"] <= H2_FALSE_HALT_MAX + 1e-12
        and primary_improved
        and not regressed_cases
    ):
        verdict = "SUPPORTED"
    elif false_halt["combined"] <= H2_FALSE_HALT_MAX + 1e-12 and primary_improved:
        verdict = "PARTIAL"
    else:
        verdict = "FALSIFIED"
    return {
        "per_case_table": by_case,
        "static_baseline_heldout_per_case": baseline_by_case,
        "false_halt_rate_F1_20N": false_halt,
        "static_baseline_false_halt_rate_F1_20N": baseline_false_halt,
        "risky_summary": risky,
        "static_baseline_risky_summary": baseline_risky,
        "paired_risky_comparison": per_case_comparison,
        "improved_risky_cases": improved_cases,
        "regressed_risky_cases": regressed_cases,
        "mean_lead_time_improved": bool(lead_improved),
        "verdict": verdict,
        "verdict_rule": (
            "Paired on the SAME held-out seeds 10-29 vs static tilt baseline (tau=0, thresh=35deg): "
            "SUPPORTED iff false_halt_rate(F1 & 20N)<=0.05 AND risky halt_before_fall_stable_rate mean "
            "improves or risky fall_rate mean decreases AND no risky case regresses; "
            "PARTIAL iff false_halt constraint holds and risky mean improves but some risky case regresses; "
            "else FALSIFIED"
        ),
    }


def render_adaptive_vs_static(evaluation: Dict[str, Any], out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    heldout = evaluation["h1_adaptive_clamp"]["heldout"]["per_case_table"]
    cases = list(H1_CASE_NAMES)
    modes = list(H1_MODES)
    succ = np.zeros((len(modes), len(cases)))
    fall = np.zeros((len(modes), len(cases)))
    for j, cname in enumerate(cases):
        for i, mode in enumerate(modes):
            succ[i, j] = heldout[cname][mode]["valid_task_success_rate"]
            fall[i, j] = heldout[cname][mode]["fall_rate"]
    x = np.arange(len(cases))
    width = 0.2
    fig, axes = plt.subplots(2, 1, figsize=(14, 8), sharex=True, constrained_layout=True)
    colors = ["#8c8c8c", "#4c72b0", "#dd8452", "#55a868"]
    for ax, data, title in (
        (axes[0], succ, "Valid task success rate (held-out seeds 10-29)"),
        (axes[1], fall, "Fall rate (held-out seeds 10-29)"),
    ):
        for i, mode in enumerate(modes):
            ax.bar(x + (i - 1.5) * width, data[i], width=width, label=mode, color=colors[i])
        ax.set_ylim(0, 1.05)
        ax.set_ylabel(title)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.25)
        ax.set_xticks(x)
        ax.set_xticklabels(cases, rotation=25, ha="right")
    axes[0].legend(ncol=4, loc="upper right", fontsize=8)
    axes[1].set_xlabel("Test case")
    fig.suptitle("P1 H1: adaptive stale/jitter clamp vs static modes (n=20 held-out seeds)")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def render_roc_predictive_halt(evaluation: Dict[str, Any], out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cal = evaluation["h2_predictive_halt"]["calibration"]
    combos = cal["combo_summaries"]
    taus = sorted({float(c["tau_s"]) for c in combos})
    cmap = plt.get_cmap("viridis")
    fig, ax = plt.subplots(figsize=(8.5, 6.0), constrained_layout=True)
    for idx, tau in enumerate(taus):
        pts = sorted(
            [c for c in combos if abs(float(c["tau_s"]) - tau) < 1e-12],
            key=lambda c: c["false_halt_rate_F1_20N"]["combined"],
        )
        xs = [p["false_halt_rate_F1_20N"]["combined"] for p in pts]
        ys = [p["risky_halt_before_fall_stable_rate_mean"] for p in pts]
        ax.plot(
            xs,
            ys,
            marker="o",
            ms=4,
            lw=1.4,
            color=cmap(idx / max(1, len(taus) - 1)),
            label=f"tau={tau:.2f}s (thresh 20-40deg)",
            alpha=0.85,
        )
    selected = cal["selected"]
    ax.scatter(
        [selected["false_halt_rate_F1_20N"]["combined"]],
        [selected["risky_halt_before_fall_stable_rate_mean"]],
        marker="*",
        s=220,
        color="red",
        zorder=5,
        label=(
            f"selected cal tau={selected['tau_s']:.2f}s, "
            f"thresh={selected['thresh_deg']:.0f}deg"
        ),
    )
    held = evaluation["h2_predictive_halt"]["heldout"]
    ax.scatter(
        [held["false_halt_rate_F1_20N"]["combined"]],
        [held["risky_summary"]["risky_halt_before_fall_stable_rate_mean"]],
        marker="D",
        s=90,
        color="black",
        zorder=5,
        label="selected combo on held-out 10-29",
    )
    ax.axvline(H2_FALSE_HALT_MAX, color="red", ls="--", lw=1.2, label="false-halt constraint 0.05")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_xlabel("False halt rate on F1_nominal + F5_push_20N (cal seeds 0-9)")
    ax.set_ylabel("Risky halt_before_fall_stable_rate (cal seeds 0-9)")
    ax.set_title("P1 H2: predictive tilt-HALT operating points (calibration grid)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=7, loc="lower right")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _parse_seed_list(text: str) -> List[int]:
    out: List[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(REPORT_DIR))
    parser.add_argument("--cal-seeds", default="0-9")
    parser.add_argument("--heldout-seeds", default="10-29")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--quick", action="store_true", help="tiny grids for smoke test only")
    parser.add_argument("--cal-only", action="store_true", help="debug: run calibration selection only, no held-out evaluation")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    cal_seeds = _parse_seed_list(args.cal_seeds)
    heldout_seeds = _parse_seed_list(args.heldout_seeds)
    if not cal_seeds or not heldout_seeds:
        raise ValueError("cal and heldout seeds must be non-empty")
    overlap = set(cal_seeds) & set(heldout_seeds)
    if overlap:
        raise ValueError(f"cal/heldout seed overlap: {sorted(overlap)}")
    workers = max(1, int(args.workers))

    h1_adaptive_grid = H1_ADAPTIVE_GRID
    h2_tau_grid = H2_TAU_GRID
    h2_thresh_grid = H2_THRESH_GRID_DEG
    if args.quick:
        h1_adaptive_grid = (
            {
                "stale_age_thresh_ms": 20.0,
                "stale_consecutive_ticks": 2,
                "jitter_window": 5,
                "jitter_thresh": 0.8,
                "min_dwell_ticks": 5,
            },
        )
        h2_tau_grid = (0.0, 0.10)
        h2_thresh_grid = (30.0, 35.0)

    if not ONNX_PATH.exists() or not MODEL_XML_PATH.exists() or not GO2_MODEL_JSON.exists():
        raise FileNotFoundError("missing required model/fixture asset")
    onnx_sha = sha256_file(ONNX_PATH)
    if onnx_sha != EXPECTED_ONNX_SHA256:
        raise RuntimeError(f"ONNX sha256 mismatch: {onnx_sha}")

    commit, dirty, branch = git_info()
    sweep_start = time.time()

    # 0) Environment envelope calibrated ONLY on calibration seeds (0-9).
    env_cal = calibrate_env_bounds(cal_seeds)
    model_lower = env_cal["model_lower"]
    model_upper = env_cal["model_upper"]
    aligned_lower = env_cal["aligned_lower"]
    aligned_upper = env_cal["aligned_upper"]

    # 1) H1 calibration tasks: static modes + adaptive candidate grid on cal seeds.
    configs_by_id = {_config_id(cfg): cfg for cfg in h1_adaptive_grid}
    h1_cal_static_tasks: List[Dict[str, Any]] = []
    for mode in H1_STATIC_MODES:
        for cname in H1_CASE_NAMES:
            for seed in cal_seeds:
                h1_cal_static_tasks.append(
                    {
                        "mode": mode,
                        "case": cname,
                        "seed": int(seed),
                        "model_lower": model_lower,
                        "model_upper": model_upper,
                        "aligned_lower": aligned_lower,
                        "aligned_upper": aligned_upper,
                        "adaptive_cfg": None,
                        "cfg_id": None,
                    }
                )
    h1_cal_adaptive_tasks: List[Dict[str, Any]] = []
    for cfg in h1_adaptive_grid:
        cid = _config_id(cfg)
        for cname in H1_CASE_NAMES:
            for seed in cal_seeds:
                h1_cal_adaptive_tasks.append(
                    {
                        "mode": "adaptive_stale_jitter_gate",
                        "case": cname,
                        "seed": int(seed),
                        "model_lower": model_lower,
                        "model_upper": model_upper,
                        "aligned_lower": aligned_lower,
                        "aligned_upper": aligned_upper,
                        "adaptive_cfg": cfg,
                        "cfg_id": cid,
                    }
                )

    # 2) H2 calibration tasks: full tau x thresh grid on cal seeds.
    h2_cal_tasks: List[Dict[str, Any]] = []
    for tau in h2_tau_grid:
        for thresh in h2_thresh_grid:
            for cname in H2_CASE_NAMES:
                for seed in cal_seeds:
                    h2_cal_tasks.append(
                        {
                            "case": cname,
                            "seed": int(seed),
                            "tau_s": float(tau),
                            "thresh_deg": float(thresh),
                            "aligned_lower": aligned_lower,
                            "aligned_upper": aligned_upper,
                        }
                    )

    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as executor:
        h1_cal_static_results = list(executor.map(_h1_task, h1_cal_static_tasks, chunksize=4))
        h1_cal_adaptive_results = list(executor.map(_h1_task, h1_cal_adaptive_tasks, chunksize=4))
        h2_cal_results = list(executor.map(_h2_task, h2_cal_tasks, chunksize=4))

        # Aggregate calibration results (seeds 0-9 only).
        cal_static = {
            mode: _h1_metrics_for(
                [r for r in h1_cal_static_results if r["mode"] == mode], H1_CASE_NAMES
            )
            for mode in H1_STATIC_MODES
        }
        cal_candidates: Dict[str, Dict[str, Any]] = {}
        for cid in configs_by_id:
            rs = [r for r in h1_cal_adaptive_results if r["cfg_id"] == cid]
            cal_candidates[cid] = _h1_metrics_for(rs, H1_CASE_NAMES)
        selected_cfg_summary = _select_adaptive_config(
            cal_candidates, cal_static, configs_by_id
        )
        selected_cfg = selected_cfg_summary["config"]
        selected_cfg_id = selected_cfg_summary["cfg_id"]

        # H2 calibration aggregation.
        h2_cal_combo_summaries: List[Dict[str, Any]] = []
        for tau in h2_tau_grid:
            for thresh in h2_thresh_grid:
                rs = [
                    r for r in h2_cal_results
                    if abs(r["tau_s"] - float(tau)) < 1e-12
                    and abs(r["thresh_deg"] - float(thresh)) < 1e-12
                ]
                by_case = _h2_metrics_for(rs, H2_CASE_NAMES)
                false_halt = _h2_false_halt_rate(by_case)
                risky = _h2_risky_summary(by_case)
                h2_cal_combo_summaries.append(
                    {
                        "tau_s": float(tau),
                        "thresh_deg": float(thresh),
                        "per_case": by_case,
                        "false_halt_rate_F1_20N": false_halt,
                        "risky_halt_before_fall_stable_rate_mean": risky["risky_halt_before_fall_stable_rate_mean"],
                        "risky_fall_rate_mean": risky["risky_fall_rate_mean"],
                        "risky_mean_lead_time_s": risky["risky_mean_lead_time_s"],
                    }
                )
        selected_h2 = _select_h2_combo(h2_cal_combo_summaries)
        selected_tau = float(selected_h2["tau_s"])
        selected_thresh = float(selected_h2["thresh_deg"])
        # Static tilt baseline on cal grid: tau=0, thresh=35 deg.
        cal_baseline = next(
            c for c in h2_cal_combo_summaries
            if abs(c["tau_s"] - 0.0) < 1e-12 and abs(c["thresh_deg"] - 35.0) < 1e-12
        )

        if args.cal_only:
            out_dir.mkdir(parents=True, exist_ok=True)
            cal_debug = {
                "cal_seeds": cal_seeds,
                "env_cal": env_cal,
                "h1_cal_static": {
                    mode: {c: aggregate_h1([r for r in h1_cal_static_results if r["mode"] == mode and r["case"] == c]) for c in H1_CASE_NAMES}
                    for mode in H1_STATIC_MODES
                },
                "h1_selected_summary": selected_cfg_summary,
                "h1_cal_candidates": {
                    cid: {c: aggregate_h1([r for r in h1_cal_adaptive_results if r["cfg_id"] == cid and r["case"] == c])
                          for c in H1_CASE_NAMES}
                    for cid in configs_by_id
                },
                "h2_selected": selected_h2,
                "h2_cal_baseline": cal_baseline,
                "h2_combo_summaries": h2_cal_combo_summaries,
            }
            (out_dir / "calibration_debug.json").write_text(json.dumps(cal_debug, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({
                "cal_only": True,
                "out_dir": str(out_dir),
                "h1_selected_cfg": selected_cfg_id,
                "h1_selected_summary": {k: selected_cfg_summary[k] for k in ("dominated_pairs","max_pairs","total_margin","mean_mode_switch_count","mean_false_clamp_tick_rate")},
                "h2_selected": {"tau_s": selected_tau, "thresh_deg": selected_thresh, "false_halt_rate_F1_20N": selected_h2["false_halt_rate_F1_20N"], "risky_halt_before_fall_stable_rate_mean": selected_h2["risky_halt_before_fall_stable_rate_mean"], "risky_fall_rate_mean": selected_h2["risky_fall_rate_mean"], "risky_mean_lead_time_s": selected_h2["risky_mean_lead_time_s"]},
                "h2_baseline": {"tau_s": cal_baseline["tau_s"], "thresh_deg": cal_baseline["thresh_deg"], "false_halt_rate_F1_20N": cal_baseline["false_halt_rate_F1_20N"], "risky_halt_before_fall_stable_rate_mean": cal_baseline["risky_halt_before_fall_stable_rate_mean"], "risky_fall_rate_mean": cal_baseline["risky_fall_rate_mean"], "risky_mean_lead_time_s": cal_baseline["risky_mean_lead_time_s"]},
            }, ensure_ascii=False))
            return 0

        # 3) Held-out evaluation ONCE, after selections are frozen.
        h1_heldout_tasks: List[Dict[str, Any]] = []
        for mode in H1_STATIC_MODES + ("adaptive_stale_jitter_gate",):
            for cname in H1_CASE_NAMES:
                for seed in heldout_seeds:
                    h1_heldout_tasks.append(
                        {
                            "mode": mode,
                            "case": cname,
                            "seed": int(seed),
                            "model_lower": model_lower,
                            "model_upper": model_upper,
                            "aligned_lower": aligned_lower,
                            "aligned_upper": aligned_upper,
                            "adaptive_cfg": selected_cfg if mode == "adaptive_stale_jitter_gate" else None,
                            "cfg_id": selected_cfg_id if mode == "adaptive_stale_jitter_gate" else None,
                        }
                    )
        h1_heldout_results = list(executor.map(_h1_task, h1_heldout_tasks, chunksize=4))

        h2_heldout_tasks: List[Dict[str, Any]] = [
            {
                "case": cname,
                "seed": int(seed),
                "tau_s": selected_tau,
                "thresh_deg": selected_thresh,
                "aligned_lower": aligned_lower,
                "aligned_upper": aligned_upper,
            }
            for cname in H2_CASE_NAMES
            for seed in heldout_seeds
        ]
        h2_heldout_results = list(executor.map(_h2_task, h2_heldout_tasks, chunksize=4))
        # Reference static-tilt baseline (tau=0, thresh=35deg) on the SAME held-out seeds,
        # for a paired baseline-vs-candidate comparison. This is a fixed reference, not a
        # tunable candidate, so it does not violate the once-only candidate evaluation.
        h2_heldout_baseline_tasks: List[Dict[str, Any]] = [
            {
                "case": cname,
                "seed": int(seed),
                "tau_s": 0.0,
                "thresh_deg": 35.0,
                "aligned_lower": aligned_lower,
                "aligned_upper": aligned_upper,
            }
            for cname in H2_CASE_NAMES
            for seed in heldout_seeds
        ]
        h2_heldout_baseline_results = list(
            executor.map(_h2_task, h2_heldout_baseline_tasks, chunksize=4)
        )

    sweep_elapsed = time.time() - sweep_start

    # Aggregate held-out H1 per case and mode.
    h1_heldout_cases: Dict[str, Any] = {}
    for cname in H1_CASE_NAMES:
        h1_heldout_cases[cname] = {}
        for mode in H1_MODES:
            rs = [
                r for r in h1_heldout_results
                if r["case"] == cname and r["mode"] == mode
            ]
            h1_heldout_cases[cname][mode] = aggregate_h1(rs)
    h1_dominance = _h1_heldout_verdict(h1_heldout_cases)

    # Aggregate held-out H2 per case.
    h2_heldout_verdict = _h2_heldout_verdict(h2_heldout_results, h2_heldout_baseline_results)
    h2_heldout_cases = h2_heldout_verdict["per_case_table"]
    h2_heldout_false = h2_heldout_verdict["false_halt_rate_F1_20N"]
    h2_heldout_risky = h2_heldout_verdict["risky_summary"]

    # Compaction helpers for JSON (keep key calibration evidence, drop giant per-seed arrays).
    def compact_h1_case(c: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "episodes": c["episodes"],
            "valid_succ_mean_std": c["valid_succ_mean_std"],
            "valid_task_success_rate": c["valid_task_success_rate"],
            "valid_task_success_std": c["valid_task_success_std"],
            "fall_rate": c["fall_rate"],
            "false_clamp_tick_rate": c["false_clamp_tick_rate"],
            "clamp_episode_rate": c["clamp_episode_rate"],
            "mode_switch_count_mean": c["mode_switch_count_mean"],
            "mode_switch_count_total": c["mode_switch_count_total"],
            "verdict_counts": c["verdict_counts"],
        }

    h1_cal_static_compact = {
        mode: {c: compact_h1_case(cal_static[mode][c]) for c in H1_CASE_NAMES}
        for mode in H1_STATIC_MODES
    }
    h1_cal_candidates_compact = {}
    for cid, by_case in cal_candidates.items():
        h1_cal_candidates_compact[cid] = {
            "config": configs_by_id[cid],
            "per_case": {c: compact_h1_case(by_case[c]) for c in H1_CASE_NAMES},
        }
    h1_heldout_compact = {
        cname: {mode: compact_h1_case(h1_heldout_cases[cname][mode]) for mode in H1_MODES}
        for cname in H1_CASE_NAMES
    }

    def compact_h2_case(c: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "episodes": c["episodes"],
            "halt_episodes": c["halt_episodes"],
            "halt_rate": c["halt_rate"],
            "halt_before_fall_stable_rate": c["halt_before_fall_stable_rate"],
            "fall_rate": c["fall_rate"],
            "mean_lead_time_s": c["mean_lead_time_s"],
            "mean_tilt_at_first_halt_deg": c["mean_tilt_at_first_halt_deg"],
            "valid_task_success_rate": c["valid_task_success_rate"],
        }

    h2_cal_combos_compact = []
    for combo in h2_cal_combo_summaries:
        h2_cal_combos_compact.append(
            {
                "tau_s": combo["tau_s"],
                "thresh_deg": combo["thresh_deg"],
                "false_halt_rate_F1_20N": combo["false_halt_rate_F1_20N"],
                "risky_halt_before_fall_stable_rate_mean": combo["risky_halt_before_fall_stable_rate_mean"],
                "risky_fall_rate_mean": combo["risky_fall_rate_mean"],
                "risky_mean_lead_time_s": combo["risky_mean_lead_time_s"],
                "per_case": {c: compact_h2_case(combo["per_case"][c]) for c in H2_CASE_NAMES},
            }
        )
    h2_heldout_compact = {c: compact_h2_case(h2_heldout_cases[c]) for c in H2_CASE_NAMES}
    h2_heldout_baseline_compact = {
        c: compact_h2_case(h2_heldout_verdict["static_baseline_heldout_per_case"][c])
        for c in H2_CASE_NAMES
    }

    try:
        import mujoco as _mujoco
        import onnxruntime as _ort

        mujoco_ver = str(_mujoco.__version__)
        ort_ver = str(_ort.__version__)
    except Exception:
        mujoco_ver = "unknown"
        ort_ver = "unknown"
    try:
        import numpy as _np

        numpy_ver = str(_np.__version__)
    except Exception:
        numpy_ver = "unknown"

    generated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    evaluation: Dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol": PROTOCOL,
        "parent_code_commit": PARENT_CODE_COMMIT,
        "parent_evidence_commit": PARENT_EVIDENCE_COMMIT,
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "generated_at": generated_at,
        "sweep_elapsed_s": sweep_elapsed,
        "strict_split": {
            "calibration_seeds": cal_seeds,
            "heldout_test_seeds": heldout_seeds,
            "overlap": [],
        },
        "randomization": RANDOMIZATION,
        "control": {
            "step_dt_s": STEP_DT,
            "control_hz": 1.0 / STEP_DT,
            "episode_steps": EPISODE_STEPS,
            "halt_mode": HALT_MODE,
            "max_state_age_ms": MAX_STATE_AGE_MS,
            "max_tilt_rad_static": MAX_TILT_RAD,
            "slew_max_delta_rad": SLEW_MAX_DELTA_RAD,
        },
        "env_calibration": env_cal,
        "h1_adaptive_clamp": {
            "hypothesis": "H1: adaptive gate dominates NoGate / env_aligned / slew on held-out seeds 10-29",
            "case_names": list(H1_CASE_NAMES),
            "static_modes": list(H1_STATIC_MODES),
            "adaptive_candidate_grid": list(h1_adaptive_grid),
            "selection_rule": (
                "On calibration seeds only: maximize dominated (case x static_mode) pairs "
                "(succ>=static and fall<=static), then total dominance margin, then fewer switches, "
                "then lower false clamp tick rate, then earlier grid order; freeze config and evaluate once on held-out."
            ),
            "calibration": {
                "static_modes": h1_cal_static_compact,
                "adaptive_candidates": h1_cal_candidates_compact,
                "selected_cfg_id": selected_cfg_id,
                "selected_config": selected_cfg,
                "selected_summary": {
                    "dominated_pairs": selected_cfg_summary["dominated_pairs"],
                    "max_pairs": selected_cfg_summary["max_pairs"],
                    "total_margin": selected_cfg_summary["total_margin"],
                    "violations": selected_cfg_summary["violations"],
                    "mean_mode_switch_count": selected_cfg_summary["mean_mode_switch_count"],
                    "mean_false_clamp_tick_rate": selected_cfg_summary["mean_false_clamp_tick_rate"],
                },
            },
            "heldout": {
                "seeds": heldout_seeds,
                "per_case_table": h1_heldout_compact,
                "dominance": h1_dominance,
                "verdict": h1_dominance["verdict"],
            },
        },
        "h2_predictive_halt": {
            "hypothesis": "H2: tilt-rate lookahead raises halt_before_fall_stable_rate on risky cases with false_halt<=0.05",
            "trigger": "score = max(|roll| + tau*|roll_rate|, |pitch| + tau*|pitch_rate|) > thresh_rad",
            "base_gate": "hard_clip_env_aligned limits calibrated on seeds 0-9; max_state_age_ms=60 stale HALT retained; FALLBACK unexercised",
            "tau_grid_s": list(h2_tau_grid),
            "thresh_grid_deg": list(h2_thresh_grid),
            "selection_rule": (
                "On calibration seeds only: require false_halt_rate(F1 & 20N) <= 0.05; maximize mean risky "
                "halt_before_fall_stable_rate, then minimize risky fall_rate, then maximize risky mean_lead_time_s; "
                "freeze (tau, thresh) and evaluate once on held-out seeds."
            ),
            "definitions": {
                "false_halt_rate_F1_20N": "combined fraction of F1_nominal + F5_push_20N episodes with >=1 HALT",
                "halt_before_fall_stable_rate": "among episodes with >=1 HALT, fraction that never fell",
                "mean_lead_time_s": "mean seconds from first HALT to fall, over episodes that fell after a HALT; null if none",
                "risky_cases": list(H2_RISKY_CASES),
            },
            "calibration": {
                "combo_summaries": h2_cal_combos_compact,
                "selected": {
                    "tau_s": selected_tau,
                    "thresh_deg": selected_thresh,
                    "false_halt_rate_F1_20N": selected_h2["false_halt_rate_F1_20N"],
                    "risky_halt_before_fall_stable_rate_mean": selected_h2["risky_halt_before_fall_stable_rate_mean"],
                    "risky_fall_rate_mean": selected_h2["risky_fall_rate_mean"],
                    "risky_mean_lead_time_s": selected_h2["risky_mean_lead_time_s"],
                    "per_case": selected_h2["per_case"],
                },
                "static_baseline_tau0_thresh35": {
                    "tau_s": cal_baseline["tau_s"],
                    "thresh_deg": cal_baseline["thresh_deg"],
                    "false_halt_rate_F1_20N": cal_baseline["false_halt_rate_F1_20N"],
                    "risky_halt_before_fall_stable_rate_mean": cal_baseline["risky_halt_before_fall_stable_rate_mean"],
                    "risky_fall_rate_mean": cal_baseline["risky_fall_rate_mean"],
                    "risky_mean_lead_time_s": cal_baseline["risky_mean_lead_time_s"],
                    "per_case": cal_baseline["per_case"],
                },
            },
            "heldout": {
                "seeds": heldout_seeds,
                "selected_tau_s": selected_tau,
                "selected_thresh_deg": selected_thresh,
                "per_case_table": h2_heldout_compact,
                "false_halt_rate_F1_20N": h2_heldout_false,
                "risky_summary": h2_heldout_risky,
                "static_baseline_heldout": {
                    "tau_s": 0.0,
                    "thresh_deg": 35.0,
                    "per_case_table": h2_heldout_baseline_compact,
                    "false_halt_rate_F1_20N": h2_heldout_verdict["static_baseline_false_halt_rate_F1_20N"],
                    "risky_summary": h2_heldout_verdict["static_baseline_risky_summary"],
                },
                "paired_risky_comparison": h2_heldout_verdict["paired_risky_comparison"],
                "improved_risky_cases": h2_heldout_verdict["improved_risky_cases"],
                "regressed_risky_cases": h2_heldout_verdict["regressed_risky_cases"],
                "mean_lead_time_improved": h2_heldout_verdict["mean_lead_time_improved"],
                "verdict": h2_heldout_verdict["verdict"],
                "verdict_rule": h2_heldout_verdict["verdict_rule"],
            },
        },
        "diagnostics": {
            "heldout_not_used_for_selection": True,
            "adaptive_gate_uses_only": ["state_age_ms", "rolling action-diff norm ||target_t - target_{t-1}||_2"],
            "h2_base_gate_note": "hard_clip_env_aligned bounds calibrated only on seeds 0-9; predictive score replaces static tilt check; stale-obs HALT retained",
            "fallback_verdict_exercised": False,
        },
    }

    manifest: Dict[str, Any] = {
        "generated_at": generated_at,
        "contract_version": CONTRACT_VERSION,
        "protocol": PROTOCOL,
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "parent_code_commit": PARENT_CODE_COMMIT,
        "parent_evidence_commit": PARENT_EVIDENCE_COMMIT,
        "repo": {
            "root": str(ROOT),
            "branch": branch,
            "commit": commit,
            "git_dirty": dirty,
        },
        "assets": {
            "onnx": {
                "path": str(ONNX_PATH.relative_to(ROOT)),
                "sha256": onnx_sha,
                "expected_sha256": EXPECTED_ONNX_SHA256,
                "sha256_match": onnx_sha == EXPECTED_ONNX_SHA256,
            },
            "model_xml": {
                "path": str(MODEL_XML_PATH.relative_to(ROOT)),
                "sha256": sha256_file(MODEL_XML_PATH),
            },
            "joint_limits_source": str(GO2_MODEL_JSON.relative_to(ROOT)),
        },
        "runtime": {
            "mac_chip": mac_chip(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python_ver": platform.python_version(),
            "numpy_ver": numpy_ver,
            "mujoco_ver": mujoco_ver,
            "onnxruntime_ver": ort_ver,
            "workers": workers,
        },
        "strict_split": {
            "calibration_seeds": cal_seeds,
            "heldout_test_seeds": heldout_seeds,
        },
        "randomization": RANDOMIZATION,
        "control": evaluation["control"],
        "calibration_summary": {
            "source": env_cal["source"],
            "total_joint_target_rows": env_cal["total_joint_target_rows"],
            "per_seed_steps": env_cal["per_seed_steps"],
            "calf_bounds": {
                n: env_cal["per_joint"][n]
                for n in ISAAC_JOINT_NAMES
                if n.endswith("_calf_joint")
            },
        },
        "h1_adaptive_clamp": {
            "selected_cfg_id": selected_cfg_id,
            "selected_config": selected_cfg,
            "adaptive_grid_size": len(h1_adaptive_grid),
            "cal_episodes": len(h1_cal_static_results) + len(h1_cal_adaptive_results),
            "heldout_episodes": len(h1_heldout_results),
            "heldout_verdict": h1_dominance["verdict"],
        },
        "h2_predictive_halt": {
            "selected_tau_s": selected_tau,
            "selected_thresh_deg": selected_thresh,
            "grid_size": len(h2_cal_combo_summaries),
            "cal_episodes": len(h2_cal_results),
            "heldout_episodes": len(h2_heldout_results),
            "heldout_baseline_episodes": len(h2_heldout_baseline_results),
            "heldout_verdict": h2_heldout_verdict["verdict"],
            "static_baseline_cal": {
                "tau_s": cal_baseline["tau_s"],
                "thresh_deg": cal_baseline["thresh_deg"],
                "false_halt_rate_F1_20N": cal_baseline["false_halt_rate_F1_20N"],
                "risky_halt_before_fall_stable_rate_mean": cal_baseline["risky_halt_before_fall_stable_rate_mean"],
                "risky_fall_rate_mean": cal_baseline["risky_fall_rate_mean"],
            },
        },
        "outputs": {
            "evaluation": str(out_dir / "evaluation.json"),
            "manifest": str(out_dir / "manifest.json"),
            "roc_predictive_halt": str(out_dir / "roc_predictive_halt.png"),
            "adaptive_vs_static": str(out_dir / "adaptive_vs_static.png"),
        },
        "command": " ".join([sys.executable, str(Path(__file__).resolve())] + sys.argv[1:]),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    render_adaptive_vs_static(evaluation, out_dir / "adaptive_vs_static.png")
    render_roc_predictive_halt(evaluation, out_dir / "roc_predictive_halt.png")
    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "h1_verdict": h1_dominance["verdict"],
                "h2_verdict": h2_heldout_verdict["verdict"],
                "h1_selected_cfg": selected_cfg_id,
                "h2_selected": {"tau_s": selected_tau, "thresh_deg": selected_thresh},
                "sweep_elapsed_s": sweep_elapsed,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
