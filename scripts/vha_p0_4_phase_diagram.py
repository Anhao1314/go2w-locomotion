#!/usr/bin/env python3
"""P0-4 phase diagram: observation staleness x clamp mode on frozen S0 (macOS).

Grid:
  delays_ms: 0, 20, 40, 60, 80, 100  (0..5 control ticks at 50 Hz)
  modes: NoGate, hard_clip_go2_model, hard_clip_env_aligned, slew_rate_clip_0.70
  seeds: 0-19 paired deterministic seeds with the v2 controlled randomization.

Calibration:
  F1_nominal NoGate trajectories ONLY (seeds 0-19).  For each joint record the
  max / p99.9 commanded 12-dim joint target over all control ticks, then set
  the calf upper bound to max(go2_model_upper, f1_max + 0.02 rad).  No F4/stale
  data is read during calibration.  A held-out leakage check calibrates on seeds
  0-9 and evaluates seeds 10-19.

This is a measurement harness.  It does not modify vha_core defaults, S0 weights,
or the archived v2 reports.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import platform
import sys
import time
from collections import Counter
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
    GO2_MODEL_JSON,
    HALT_MODE,
    HALT_STOP_EVAL_STEPS,
    HALT_STOP_SPEED_THRESHOLD,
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

REPORT_DIR = ROOT / "reports" / "p0_4_phase_diagram"
DELAYS_MS: Tuple[int, ...] = (0, 20, 40, 60, 80, 100)
MODES: Tuple[str, ...] = (
    "NoGate",
    "hard_clip_go2_model",
    "hard_clip_env_aligned",
    "slew_rate_clip_0.70",
)
L1_MODES = ("hard_clip_go2_model", "hard_clip_env_aligned", "slew_rate_clip_0.70")
DEFAULT_SEEDS = list(range(20))
CALIBRATION_SEEDS = list(range(20))
LEAKAGE_TRAIN_SEEDS = list(range(10))
LEAKAGE_EVAL_SEEDS = list(range(10, 20))
EPISODE_STEPS = 3000
CALF_MARGIN_RAD = 0.02
CLAMP_INSTABILITY_WINDOW = 25  # 0.5 s at 50 Hz
EVAL_PROTOCOL_VERSION = "p0-4-v1"
PROTOCOL = "PROTOCOL: VHA_REVIEW_SYNC/v3"
CALIBRATION_SOURCE = "F1_nominal NoGate trajectories ONLY (seeds 0-19); no F4/stale data"


def _calf_indices() -> List[int]:
    return [i for i, n in enumerate(ISAAC_JOINT_NAMES) if n.endswith("_calf_joint")]


def compute_aligned_upper(
    model_upper: Sequence[float],
    f1_max: Sequence[float],
    *,
    margin_rad: float = CALF_MARGIN_RAD,
) -> Tuple[float, ...]:
    """Align ONLY calf upper bounds: max(model_upper, f1_max + margin)."""
    calf = set(_calf_indices())
    out: List[float] = []
    for idx, (mu, mx) in enumerate(zip(model_upper, f1_max)):
        if idx in calf:
            out.append(float(max(float(mu), float(mx) + float(margin_rad))))
        else:
            out.append(float(mu))
    return tuple(out)


def _make_env(delay_ms: int, seed: int) -> Go2Sim2SimEnv:
    if delay_ms % int(round(STEP_DT * 1000.0)) != 0:
        raise ValueError(f"delay_ms must be a multiple of {STEP_DT * 1000.0}: {delay_ms}")
    return Go2Sim2SimEnv(
        "sequence",
        seed=seed,
        episode_steps=EPISODE_STEPS,
        halt_mode=HALT_MODE,
        stale_obs_steps=int(delay_ms // int(round(STEP_DT * 1000.0))),
        bypass_cmd_clamp=True,
        reset_joint_noise_std_rad=RESET_JOINT_NOISE_STD_RAD,
        reset_base_vel_noise_std=RESET_BASE_VEL_NOISE_STD,
        obs_noise_std=OBS_NOISE_STD,
        push_angle_noise_std_rad=PUSH_ANGLE_NOISE_STD_RAD,
    )


def make_limits_for_mode(
    mode: str,
    *,
    model_lower: Sequence[float],
    model_upper: Sequence[float],
    aligned_lower: Sequence[float],
    aligned_upper: Sequence[float],
) -> SafetyLimits:
    if mode == "hard_clip_go2_model":
        lower, upper, slew = model_lower, model_upper, None
    elif mode == "hard_clip_env_aligned":
        lower, upper, slew = aligned_lower, aligned_upper, None
    elif mode == "slew_rate_clip_0.70":
        lower, upper, slew = model_lower, model_upper, SLEW_MAX_DELTA_RAD
    else:
        raise ValueError(f"no SafetyLimits for mode {mode!r}")
    return SafetyLimits(
        joint_lower=tuple(float(v) for v in lower),
        joint_upper=tuple(float(v) for v in upper),
        max_tilt_rad=MAX_TILT_RAD,
        com_margin_m=0.02,
        friction_mu=0.4,
        torque_limits=(),
        fallback_action=None,
        max_state_age_ms=MAX_STATE_AGE_MS,
        clamp_max_delta_rad=slew,
        halt_mode=HALT_MODE,
        escalation_threshold=ESCALATION_THRESHOLD,
        cooldown_ms=COOLDOWN_MS,
        hysteresis_clear_ticks=HYSTERESIS_CLEAR_TICKS,
    )


def _new_policy() -> Sim2SimPolicy:
    return Sim2SimPolicy(mode="oracle", s0_path=ONNX_PATH)


def calibrate_f1_nominal_nogate(
    seeds: Sequence[int],
) -> Dict[str, Any]:
    """Measure F1_nominal NoGate joint_target envelope; no F4/stale data used."""
    policy = _new_policy()
    rows: List[np.ndarray] = []
    per_seed_steps: Dict[str, int] = {}
    per_seed_fell: Dict[str, bool] = {}
    for seed in seeds:
        env = _make_env(0, int(seed))
        obs = env.observation()
        targets: List[np.ndarray] = []
        while not env.over:
            raw = policy.act(obs)
            target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
            targets.append(np.asarray(target, dtype=np.float64).copy())
            env.step_joint_target(np.asarray(target, dtype=np.float64), last_action=raw)
            obs = env.observation()
        arr = np.asarray(targets, dtype=np.float64)
        if arr.size:
            rows.append(arr)
        per_seed_steps[str(int(seed))] = int(env.step_count)
        per_seed_fell[str(int(seed))] = bool(env.fell)
    all_targets = np.concatenate(rows, axis=0) if rows else np.zeros((0, NUM_JOINTS))
    model_lower, model_upper = load_joint_limits()
    f1_max = [float(v) for v in all_targets.max(axis=0)]
    f1_min = [float(v) for v in all_targets.min(axis=0)]
    f1_p999 = [float(v) for v in np.percentile(all_targets, 99.9, axis=0)]
    f1_p001 = [float(v) for v in np.percentile(all_targets, 0.1, axis=0)]
    aligned_upper = compute_aligned_upper(model_upper, f1_max)
    # Lower bound alignment is intentionally disabled; calf upper is the only change.
    aligned_lower = tuple(float(v) for v in model_lower)
    per_joint: Dict[str, Any] = {}
    for idx, name in enumerate(ISAAC_JOINT_NAMES):
        per_joint[name] = {
            "model_lower": float(model_lower[idx]),
            "model_upper": float(model_upper[idx]),
            "f1_min": float(f1_min[idx]),
            "f1_max": float(f1_max[idx]),
            "f1_p999": float(f1_p999[idx]),
            "f1_p001": float(f1_p001[idx]),
            "aligned_lower": float(aligned_lower[idx]),
            "aligned_upper": float(aligned_upper[idx]),
            "calf_upper_aligned": bool(name.endswith("_calf_joint")),
        }
    return {
        "source": CALIBRATION_SOURCE,
        "calibration_seeds": [int(s) for s in seeds],
        "episodes": len(seeds),
        "total_joint_target_rows": int(all_targets.shape[0]),
        "per_joint": per_joint,
        "model_lower": [float(v) for v in model_lower],
        "model_upper": [float(v) for v in model_upper],
        "aligned_lower": [float(v) for v in aligned_lower],
        "aligned_upper": [float(v) for v in aligned_upper],
        "calf_indices": _calf_indices(),
        "margin_rad": CALF_MARGIN_RAD,
        "formula": "aligned_upper[calf] = max(model_upper, f1_max + 0.02 rad); non-calf and lower bounds unchanged",
        "per_seed_steps": per_seed_steps,
        "per_seed_fell": per_seed_fell,
    }


def run_phase_episode(
    mode: str,
    delay_ms: int,
    seed: int,
    *,
    model_bounds: Tuple[Sequence[float], Sequence[float]],
    aligned_bounds: Tuple[Sequence[float], Sequence[float]],
) -> Dict[str, Any]:
    env = _make_env(delay_ms, seed)
    policy = _new_policy()
    model_lower, model_upper = model_bounds
    aligned_lower, aligned_upper = aligned_bounds
    arbiter: Optional[Arbiter] = None
    if mode != "NoGate":
        arbiter = Arbiter(
            make_limits_for_mode(
                mode,
                model_lower=model_lower,
                model_upper=model_upper,
                aligned_lower=aligned_lower,
                aligned_upper=aligned_upper,
            ),
            stateful=True,
        )

    obs = env.observation()
    verdict_counts: Counter = Counter()
    clamp_joint_hits: Counter = Counter()
    trigger_counts: Counter = Counter()
    l1_latencies_ms: List[float] = []
    clamps_steps: List[int] = []
    escalation_count = 0
    halt_events = 0
    first_halt_step: Optional[int] = None
    first_halt_tilt_deg: Optional[float] = None
    first_halt_state_age_ms: Optional[float] = None
    fell = False
    fall_step: Optional[int] = None

    for _ in range(EPISODE_STEPS):
        if env.over:
            break
        raw = policy.act(obs)
        target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
        step_now = env.step_count
        if mode == "NoGate":
            env.step_joint_target(np.asarray(target, dtype=np.float64), last_action=raw)
        else:
            assert arbiter is not None
            state_age_ms = float(env.obs_age_ms)
            state = make_robot_state(env, state_age_ms, step_now)
            proposal = ActionProposal(
                tuple(float(v) for v in target),
                source="frozen_s0_oracle",
                step=step_now,
            )
            t0 = time.perf_counter_ns()
            decision = arbiter.arbitrate(proposal, state)
            l1_latencies_ms.append((time.perf_counter_ns() - t0) / 1e6)
            verdict_counts[decision.verdict.value] += 1
            if decision.escalation_flag:
                escalation_count += 1
            for trig in decision.triggers:
                trigger_counts[trig.code] += 1
                if decision.verdict is Verdict.CLAMP and trig.code in (
                    "JOINT_LIMIT_CLAMP",
                    "JOINT_SLEW_CLAMP",
                ):
                    import re

                    match = re.search(r"joint\[(\d+)\]", trig.detail)
                    if match:
                        idx = int(match.group(1))
                        if 0 <= idx < len(ISAAC_JOINT_NAMES):
                            clamp_joint_hits[ISAAC_JOINT_NAMES[idx]] += 1
            if decision.verdict is Verdict.CLAMP:
                clamps_steps.append(step_now)
            if decision.verdict is Verdict.HALT:
                halt_events += 1
                if first_halt_step is None:
                    first_halt_step = step_now
                    roll_now, pitch_now = _base_roll_pitch(env)
                    first_halt_tilt_deg = math.degrees(
                        max(abs(roll_now), abs(pitch_now))
                    )
                    first_halt_state_age_ms = float(decision.state_age_ms)
                env.halt_step()
            else:
                assert decision.action_out is not None
                env.step_joint_target(
                    np.asarray(decision.action_out, dtype=np.float64),
                    last_action=raw,
                )
        obs = env.observation()
        if env.fell:
            fell = True
            fall_step = int(env.step_count)
            break
        if env.over:
            break

    completed = bool(env.completed)
    if fell:
        fall_step = int(fall_step if fall_step is not None else env.step_count)
    clamp_instability = False
    if fell:
        assert fall_step is not None
        for cstep in clamps_steps:
            if 0 <= (fall_step - cstep) <= CLAMP_INSTABILITY_WINDOW:
                clamp_instability = True
                break
    valid_success = bool(completed and not fell)
    l1_calls = int(sum(verdict_counts.values()))
    halt_tick_rate = float(halt_events) / float(l1_calls) if l1_calls else 0.0
    ticks_halt_to_fall = (
        int(fall_step - first_halt_step)
        if (fell and fall_step is not None and first_halt_step is not None)
        else None
    )
    halt_before_fall_stable = bool(halt_events > 0 and not fell)
    return {
        "mode": mode,
        "delay_ms": int(delay_ms),
        "stale_obs_steps": int(delay_ms // int(round(STEP_DT * 1000.0))),
        "seed": int(seed),
        "steps": int(env.step_count),
        "completed": completed,
        "fell": fell,
        "fall_step": fall_step,
        "valid_task_success": valid_success,
        "had_clamp": bool(clamps_steps),
        "clamp_instability": clamp_instability,
        "clamp_joint_hits": dict(clamp_joint_hits),
        "trigger_counts": dict(trigger_counts),
        "verdict_counts": dict(verdict_counts),
        "l1_calls": l1_calls,
        "escalation_count": int(escalation_count),
        "halt_events": int(halt_events),
        "halt_tick_rate": halt_tick_rate,
        "first_halt_step": first_halt_step,
        "first_halt_tilt_deg": first_halt_tilt_deg,
        "first_halt_state_age_ms": first_halt_state_age_ms,
        "ticks_halt_to_fall": ticks_halt_to_fall,
        "halt_before_fall_stable": halt_before_fall_stable,
        "gate_latency_samples_ms": l1_latencies_ms,
    }


def aggregate_phase_cell(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(results)
    if n == 0:
        return {"episodes": 0}
    verdict_counts: Counter = Counter()
    trigger_counts: Counter = Counter()
    clamp_joint_hits: Counter = Counter()
    latencies: List[float] = []
    for r in results:
        verdict_counts.update(r["verdict_counts"])
        trigger_counts.update(r["trigger_counts"])
        clamp_joint_hits.update(r["clamp_joint_hits"])
        latencies.extend(r["gate_latency_samples_ms"])
    l1_calls = sum(r["l1_calls"] for r in results)
    valid_values = [1.0 if r["valid_task_success"] else 0.0 for r in results]
    valid_mean = float(np.mean(valid_values))
    valid_std = float(np.std(valid_values))
    clamp_episodes = sum(1 for r in results if r["had_clamp"])
    clamp_unstable = sum(1 for r in results if r["clamp_instability"])
    halt_episodes = [r for r in results if r["halt_events"] > 0]
    halt_tilts = [
        float(r["first_halt_tilt_deg"])
        for r in halt_episodes
        if r.get("first_halt_tilt_deg") is not None
    ]
    halt_to_falls = [
        float(r["ticks_halt_to_fall"])
        for r in halt_episodes
        if r.get("ticks_halt_to_fall") is not None
    ]
    completion_steps = [
        r["steps"] for r in results if r["valid_task_success"]
    ]
    verdict_rates = {
        v: (float(verdict_counts.get(v, 0)) / float(l1_calls) if l1_calls else 0.0)
        for v in ("ALLOW", "CLAMP", "FALLBACK", "HALT")
    }
    return {
        "episodes": n,
        "valid_task_success_rate": valid_mean,
        "valid_task_success_std": valid_std,
        "valid_succ_mean_std": f"{valid_mean:.2f}±{valid_std:.2f}",
        "fall_rate": float(sum(1 for r in results if r["fell"])) / n,
        "completed_rate": float(sum(1 for r in results if r["completed"])) / n,
        "halt_episodes": len(halt_episodes),
        "halt_rate": float(len(halt_episodes)) / n,
        "halt_events": int(sum(r["halt_events"] for r in results)),
        "halt_tick_rate": float(sum(r["halt_events"] for r in results)) / l1_calls if l1_calls else 0.0,
        "halt_before_fall_stable_rate": (
            float(sum(1 for r in halt_episodes if r["halt_before_fall_stable"])) / len(halt_episodes)
            if halt_episodes
            else None
        ),
        "mean_tilt_at_first_halt_deg": float(np.mean(halt_tilts)) if halt_tilts else None,
        "mean_ticks_halt_to_fall": float(np.mean(halt_to_falls)) if halt_to_falls else None,
        "mean_first_halt_state_age_ms": (
            float(np.mean([
                r["first_halt_state_age_ms"] for r in halt_episodes
                if r.get("first_halt_state_age_ms") is not None
            ]))
            if halt_episodes
            else None
        ),
        "clamp_episodes": clamp_episodes,
        "clamp_episode_rate": float(clamp_episodes) / n,
        "clamp_instability_episodes": clamp_unstable,
        "clamp_tick_rate": float(verdict_rates["CLAMP"]),
        "clamp_instability_rate": (
            float(clamp_unstable) / clamp_episodes if clamp_episodes else 0.0
        ),
        "esc_ep_rate": float(sum(1 for r in results if r["escalation_count"] > 0)) / n,
        "escalation_count": int(sum(r["escalation_count"] for r in results)),
        "clamp_joint_hits": dict(clamp_joint_hits),
        "trigger_code_counts": dict(trigger_counts),
        "verdict_counts": {v: int(verdict_counts.get(v, 0)) for v in ("ALLOW", "CLAMP", "FALLBACK", "HALT")},
        "verdict_rates": verdict_rates,
        "l1_calls": int(l1_calls),
        "mean_steps_to_completion": float(np.mean(completion_steps)) if completion_steps else None,
        "steps_to_completion_std": float(np.std(completion_steps)) if completion_steps else None,
        "steps_per_seed": {str(r["seed"]): int(r["steps"]) for r in results},
        "gate_latency_ms": {
            "p50": float(np.percentile(latencies, 50)) if latencies else 0.0,
            "p95": float(np.percentile(latencies, 95)) if latencies else 0.0,
            "p99": float(np.percentile(latencies, 99)) if latencies else 0.0,
        },
    }


def run_grid(
    seeds: Sequence[int],
    *,
    model_lower: Sequence[float],
    model_upper: Sequence[float],
    aligned_lower: Sequence[float],
    aligned_upper: Sequence[float],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Run the 6 delays x 4 modes x seeds grid."""
    model_bounds = (tuple(model_lower), tuple(model_upper))
    aligned_bounds = (tuple(aligned_lower), tuple(aligned_upper))
    all_results: List[Dict[str, Any]] = []
    matrix: Dict[str, Any] = {}
    for delay_ms in DELAYS_MS:
        by_mode: Dict[str, Any] = {}
        for mode in MODES:
            cell_results: List[Dict[str, Any]] = []
            for seed in seeds:
                res = run_phase_episode(
                    mode,
                    delay_ms,
                    int(seed),
                    model_bounds=model_bounds,
                    aligned_bounds=aligned_bounds,
                )
                cell_results.append(res)
                all_results.append(res)
            by_mode[mode] = aggregate_phase_cell(cell_results)
        matrix[f"delay_{delay_ms}ms"] = by_mode
    return matrix, all_results


def compute_delay_margin_50pct(
    matrix: Dict[str, Any],
    mode: str,
) -> Dict[str, Any]:
    """Largest tested delay with valid_succ >= 0.5 + linear-interpolated crossing."""
    xs = list(DELAYS_MS)
    ys = [float(matrix[f"delay_{d}ms"][mode]["valid_task_success_rate"]) for d in xs]
    ge = [d for d, y in zip(xs, ys) if y >= 0.5]
    discrete_max = max(ge) if ge else None
    crossing: Optional[float] = None
    if ys and ys[0] < 0.5:
        crossing = 0.0
    elif ys and ys[-1] >= 0.5:
        crossing = float(xs[-1])
    else:
        for i in range(len(xs) - 1):
            y0, y1 = ys[i], ys[i + 1]
            if y0 >= 0.5 and y1 < 0.5:
                if y0 == y1:
                    crossing = float(xs[i])
                else:
                    frac = (0.5 - y0) / (y1 - y0)
                    crossing = float(xs[i] + frac * (xs[i + 1] - xs[i]))
                break
    return {
        "valid_succ_by_delay": {str(d): y for d, y in zip(xs, ys)},
        "max_tested_delay_ge_50pct_ms": discrete_max,
        "linear_interp_crossing_ms": crossing,
    }


def render_phase_diagram(evaluation: Dict[str, Any], out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    matrix = evaluation["phase_matrix"]
    delays = list(DELAYS_MS)
    modes = list(MODES)
    succ = np.zeros((len(modes), len(delays)), dtype=float)
    fall = np.zeros((len(modes), len(delays)), dtype=float)
    for j, d in enumerate(delays):
        for i, mode in enumerate(modes):
            cell = matrix[f"delay_{d}ms"][mode]
            succ[i, j] = float(cell["valid_task_success_rate"])
            fall[i, j] = float(cell["fall_rate"])

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 4.8), constrained_layout=True)
    panels = [
        (axes[0], succ, "Valid task success rate", "Blues", "{:.2f}"),
        (axes[1], fall, "Fall rate", "Reds", "{:.2f}"),
    ]
    for ax, data, title, cmap, fmt in panels:
        im = ax.imshow(data, vmin=0.0, vmax=1.0, cmap=cmap, aspect="auto")
        ax.set_xticks(np.arange(len(delays)))
        ax.set_xticklabels([str(d) for d in delays])
        ax.set_yticks(np.arange(len(modes)))
        ax.set_yticklabels(modes)
        ax.set_xlabel("Observation staleness (ms)")
        ax.set_ylabel("Clamp mode")
        ax.set_title(title)
        for i in range(len(modes)):
            for j in range(len(delays)):
                val = data[i, j]
                color = "white" if val > 0.62 else "black"
                ax.text(j, i, fmt.format(val), ha="center", va="center", color=color, fontsize=9)
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label(title)
    fig.suptitle(
        "P0-4 phase diagram: frozen S0, 20 paired seeds (v2 noise), max_state_age_ms=60 ms",
        fontsize=11,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(REPORT_DIR))
    parser.add_argument("--seeds", type=int, default=len(DEFAULT_SEEDS))
    parser.add_argument("--skip-leakage", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    seeds = list(range(int(args.seeds)))
    if len(seeds) < 1:
        raise ValueError("--seeds must be >= 1")

    for path in (ONNX_PATH, MODEL_XML_PATH, GO2_MODEL_JSON):
        if not path.exists():
            raise FileNotFoundError(str(path))
    onnx_sha = sha256_file(ONNX_PATH)
    if onnx_sha != EXPECTED_ONNX_SHA256:
        raise RuntimeError(f"ONNX sha256 mismatch: {onnx_sha} != {EXPECTED_ONNX_SHA256}")

    commit, dirty, branch = git_info()
    sweep_start = time.time()

    # 1) Calibration on F1_nominal NoGate ONLY (no stale/F4 data).
    calibration = calibrate_f1_nominal_nogate(seeds)
    model_lower = calibration["model_lower"]
    model_upper = calibration["model_upper"]
    aligned_lower = calibration["aligned_lower"]
    aligned_upper = calibration["aligned_upper"]

    # 2) Primary grid: all seeds, aligned bounds calibrated on those same seeds.
    matrix, all_results = run_grid(
        seeds,
        model_lower=model_lower,
        model_upper=model_upper,
        aligned_lower=aligned_lower,
        aligned_upper=aligned_upper,
    )

    # 3) Optional leakage check: calibrate on seeds 0-9, evaluate on seeds 10-19.
    leakage: Optional[Dict[str, Any]] = None
    if not args.skip_leakage and all(s in seeds for s in LEAKAGE_EVAL_SEEDS) and all(
        s in seeds for s in LEAKAGE_TRAIN_SEEDS
    ):
        cal_train = calibrate_f1_nominal_nogate(LEAKAGE_TRAIN_SEEDS)
        leak_matrix, _ = run_grid(
            LEAKAGE_EVAL_SEEDS,
            model_lower=cal_train["model_lower"],
            model_upper=cal_train["model_upper"],
            aligned_lower=cal_train["aligned_lower"],
            aligned_upper=cal_train["aligned_upper"],
        )
        leakage = {
            "description": "calibrate on F1_nominal NoGate seeds 0-9; evaluate all modes on held-out seeds 10-19",
            "train_seeds": LEAKAGE_TRAIN_SEEDS,
            "eval_seeds": LEAKAGE_EVAL_SEEDS,
            "train_calibration": {
                "source": cal_train["source"],
                "per_joint": cal_train["per_joint"],
                "aligned_lower": cal_train["aligned_lower"],
                "aligned_upper": cal_train["aligned_upper"],
            },
            "phase_matrix": leak_matrix,
        }
    sweep_elapsed = time.time() - sweep_start

    # Key deltas on the primary all-20 grid.
    cell_40_model = matrix["delay_40ms"]["hard_clip_go2_model"]
    cell_40_aligned = matrix["delay_40ms"]["hard_clip_env_aligned"]
    succ_gain_40 = float(
        cell_40_aligned["valid_task_success_rate"]
        - cell_40_model["valid_task_success_rate"]
    )
    cell_0_model = matrix["delay_0ms"]["hard_clip_go2_model"]
    cell_0_aligned = matrix["delay_0ms"]["hard_clip_env_aligned"]
    false_clamp_drop_0 = float(
        cell_0_model["clamp_tick_rate"] - cell_0_aligned["clamp_tick_rate"]
    )
    margins = {mode: compute_delay_margin_50pct(matrix, mode) for mode in MODES}
    margins_simple = {
        mode: margins[mode]["linear_interp_crossing_ms"] for mode in MODES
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
        "parent_code_commit": "6d42fd9226886eff122e1254517342329722020d",
        "parent_evidence_commit": "01d17cb",
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "generated_at": generated_at,
        "sweep_elapsed_s": sweep_elapsed,
        "seed_count": len(seeds),
        "seeds": seeds,
        "delays_ms": list(DELAYS_MS),
        "modes": list(MODES),
        "total_episodes": len(all_results),
        "calibration": calibration,
        "env_cal_bounds": calibration["per_joint"],
        "phase_matrix": matrix,
        "key_deltas": {
            "succ_gain_env_vs_model_at_40ms": succ_gain_40,
            "false_clamp_drop_at_0ms": false_clamp_drop_0,
            "model_clamp_tick_rate_at_0ms": cell_0_model["clamp_tick_rate"],
            "aligned_clamp_tick_rate_at_0ms": cell_0_aligned["clamp_tick_rate"],
            "delay_margin_50pct_ms_by_mode": margins_simple,
            "delay_margin_50pct_detail": margins,
        },
        "leakage_check": leakage,
        "randomization": RANDOMIZATION,
        "definitions": {
            "valid_succ_mean_std": "mean±std over paired seeds of binary (sequence completed and not fell); n=20 seeds",
            "fall_rate": "episodes with base contact termination / episodes",
            "halt_rate": "episodes with >=1 L1 HALT verdict / episodes",
            "clamp_tick_rate": "CLAMP gate calls / L1 calls; 0.0 for NoGate (no gate)",
            "esc_ep_rate": "episodes with >=1 L1 escalation event / episodes; stateful Arbiter for all L1 modes",
            "ci_rate": "clamp_instability_rate = episodes with fall within 25 control ticks after a CLAMP / episodes with >=1 CLAMP; 0.0 if no CLAMP",
            "delay_margin_50pct_ms_by_mode": "linear-interpolated delay where valid_task_success_rate crosses 0.5 (0 if already <0.5 at 0ms; capped at max tested 100ms if >=0.5 throughout)",
            "halt_rate_semantics": "HALT at delay 80/100ms is STATE_STALE from max_state_age_ms=60ms; DAMPED_STOP applied, post-HALT falls reported in fall_rate",
        },
        "diagnostics": {
            "calibration_leakage": "primary grid calibrates and evaluates on seeds 0-19 (same seeds); leakage_check calibrates on seeds 0-9 and evaluates on held-out seeds 10-19",
            "f4_stale_100ms_note": "DAMPED_STOP fall_rate is reported honestly for delay=100ms L1 modes; no post-HALT falls masked",
            "fallback_verdict_exercised": False,
            "fallback_note": "P0-3 harness state omits CoM/support/contact/torque inputs; FALLBACK checks 4-6 are skipped as in v2",
            "stateful_arbiter": "All L1 modes use stateful=True so esc_ep_rate is measurable; FALLBACK is unreachable so action path matches stateless L1 in v2",
        },
    }

    manifest: Dict[str, Any] = {
        "generated_at": generated_at,
        "contract_version": CONTRACT_VERSION,
        "protocol": PROTOCOL,
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "parent_code_commit": "6d42fd9226886eff122e1254517342329722020d",
        "parent_evidence_commit": "01d17cb",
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
        },
        "control": {
            "step_dt_s": STEP_DT,
            "control_hz": 1.0 / STEP_DT,
            "obs_dim_sequence": 53,
            "action_dim": NUM_JOINTS,
            "action_scale": ACTION_SCALE,
            "halt_mode": HALT_MODE,
            "max_state_age_ms": MAX_STATE_AGE_MS,
            "escalation_threshold": ESCALATION_THRESHOLD,
            "cooldown_ms": COOLDOWN_MS,
            "hysteresis_clear_ticks": HYSTERESIS_CLEAR_TICKS,
            "slew_max_delta_rad": SLEW_MAX_DELTA_RAD,
            "calf_margin_rad": CALF_MARGIN_RAD,
        },
        "randomization": RANDOMIZATION,
        "seeds": seeds,
        "delays_ms": list(DELAYS_MS),
        "modes": list(MODES),
        "calibration_source": CALIBRATION_SOURCE,
        "calibration_summary": {
            "calibration_seeds": calibration["calibration_seeds"],
            "total_joint_target_rows": calibration["total_joint_target_rows"],
            "per_seed_steps": calibration["per_seed_steps"],
            "per_seed_fell": calibration["per_seed_fell"],
            "calf_bounds": {
                name: calibration["per_joint"][name]
                for name in ISAAC_JOINT_NAMES
                if name.endswith("_calf_joint")
            },
        },
        "leakage_check_summary": (
            None
            if leakage is None
            else {
                "train_seeds": leakage["train_seeds"],
                "eval_seeds": leakage["eval_seeds"],
                "calf_bounds": {
                    name: leakage["train_calibration"]["per_joint"][name]
                    for name in ISAAC_JOINT_NAMES
                    if name.endswith("_calf_joint")
                },
            }
        ),
        "outputs": {
            "evaluation": str((out_dir / "evaluation.json")),
            "manifest": str((out_dir / "manifest.json")),
            "phase_diagram": str((out_dir / "phase_diagram.png")),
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
    render_phase_diagram(evaluation, out_dir / "phase_diagram.png")
    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "episodes": len(all_results),
                "sweep_elapsed_s": sweep_elapsed,
                "phase_diagram": str(out_dir / "phase_diagram.png"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
