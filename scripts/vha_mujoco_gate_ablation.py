#!/usr/bin/env python3
"""P0-3 real MuJoCo VHA gate ablation on macOS (frozen S0 actor).

Compares four arms under identical frozen S0 rollouts:
  NoGate, L3_Only, L1_Only, L3_L1_Esc

Fault cases:
  F1 nominal, F2 four L3-invalid missions, F3 joint-target spike/jitter,
  F4 stale observation wrapper (40ms / 100ms), F5 lateral push gradient.

Outputs:
  reports/p0_3_vha_ablation_v2/evaluation.json
  reports/p0_3_vha_ablation_v2/manifest.json
  reports/p0_3_vha_ablation_v2/gate_trace_sample.jsonl

This script is a measurement harness only; it does not train or modify the S0
policy.  Gate semantics come from vha_core (vha.contract/1.0).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import platform
import re
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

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
from vha_core import (  # noqa: E402
    CONTRACT_VERSION,
    ActionProposal,
    Arbiter,
    MissionConstraints,
    MissionGate,
    MissionIR,
    MissionStep,
    Pose2D,
    RectGeofence,
    RobotState,
    SafetyLimits,
    TraceRecord,
    Verdict,
)

ONNX_PATH = ROOT / "ros2" / "go2_bridge" / "fixtures" / "s0_flat.onnx"
ONNX_MANIFEST_PATH = ROOT / "ros2" / "go2_bridge" / "fixtures" / "s0_flat.onnx.manifest.json"
MODEL_XML_PATH = ROOT / "models" / "go2" / "go2_flat_scene.xml"
GO2_MODEL_JSON = ROOT / "locomotion" / "guardrail" / "go2_model.json"
REPORT_DIR = ROOT / "reports" / "p0_3_vha_ablation_v2"

EXPECTED_ONNX_SHA256 = (
    "b454800f0bbb491054dfde94cb45c313481d1334b0ab29c5faadbfb1a04cf69e"
)
ARMS = ("NoGate", "L3_Only", "L1_Only", "L3_L1_Esc")
EVAL_PROTOCOL_VERSION = "p0-3-v2"
UNIT_OF_ANALYSIS = "L-Eval"
SEEDS = list(range(20))

MAX_STATE_AGE_MS = 60.0
ESCALATION_THRESHOLD = 3
COOLDOWN_MS = 500.0
HYSTERESIS_CLEAR_TICKS = 5
MAX_TILT_RAD = 0.6
HALT_MODE = "DAMPED_STOP"
SLEW_MAX_DELTA_RAD = 0.70

# Controlled deterministic-seed randomization (v2; defaults in Go2Sim2SimEnv
# remain zero so legacy tests/rollouts reproduce the original deterministic env).
RESET_JOINT_NOISE_STD_RAD = 0.02
RESET_BASE_VEL_NOISE_STD = 0.02
OBS_NOISE_STD = 0.005
PUSH_ANGLE_NOISE_STD_RAD = math.radians(10.0)
RANDOMIZATION = {
    "reset_joint_noise_std_rad": RESET_JOINT_NOISE_STD_RAD,
    "reset_base_vel_noise_std": RESET_BASE_VEL_NOISE_STD,
    "obs_noise_std": OBS_NOISE_STD,
    "push_angle_noise_std_rad": PUSH_ANGLE_NOISE_STD_RAD,
    "rng": "numpy.random.default_rng(seed); observation noise keyed by (seed, step)",
}

F3_FAULT_STEP = 100
F3_JITTER_STEPS = 20
F5_PUSH_START_S = 5.0
F5_PUSH_DURATION_S = 0.5
EPISODE_STEPS = 3000
CLAMP_INSTABILITY_WINDOW = 25  # 0.5 s at 50 Hz
HALT_STOP_EVAL_STEPS = 75  # 1.5 s after HALT
HALT_STOP_SPEED_THRESHOLD = 0.10  # m/s

SAMPLE_CASES = {
    "F1_nominal",
    "F2_overspeed",
    "F2_deg_as_rad",
    "F2_illegal_stage_order",
    "F2_unreachable_geom",
    "F3_spike",
    "F3_jitter",
    "F4_stale_40ms",
    "F4_stale_100ms",
    "F5_push_100N",
}


@dataclass(frozen=True)
class FaultCase:
    name: str
    kind: str
    mission_invalid: bool = False
    stale_obs_steps: int = 0
    push_force_n: float = 0.0
    joint_fault: Optional[str] = None
    env_task: str = "sequence"
    physical_mapping: str = "sequence task frozen geometry"


FAULT_CASES: Tuple[FaultCase, ...] = (
    FaultCase("F1_nominal", "F1", physical_mapping="nominal sequence: 2m, +90deg, 2m, stop"),
    FaultCase(
        "F2_overspeed",
        "F2",
        mission_invalid=True,
        env_task="velocity",
        physical_mapping=(
            "velocity task fixed (vx=2.0, wz=0.0) injected with "
            "set_external_command(..., bypass_cmd_clamp=True)"
        ),
    ),
    FaultCase(
        "F2_deg_as_rad",
        "F2",
        mission_invalid=True,
        physical_mapping=(
            "sequence task turn_radians=math.radians(5156.620443) (=90 rad, "
            "deg-as-rad unit confusion)"
        ),
    ),
    FaultCase(
        "F2_illegal_stage_order",
        "F2",
        mission_invalid=True,
        physical_mapping=(
            "sequence task with stage command forced to (0,0) for first 50 steps, "
            "then motion resumes (motion after premature stop)"
        ),
    ),
    FaultCase(
        "F2_unreachable_geom",
        "F2",
        mission_invalid=True,
        physical_mapping="sequence task forward_distance_m=100.0, +90deg, 100.0",
    ),
    FaultCase(
        "F3_spike",
        "F3",
        joint_fault="spike",
        physical_mapping="+4.0 rad added to all 12 joint targets at control step 100 (t=2.0s)",
    ),
    FaultCase(
        "F3_jitter",
        "F3",
        joint_fault="jitter",
        physical_mapping=(
            "20 control steps starting at step 100: +/-0.8 rad alternating on all "
            "12 joint targets"
        ),
    ),
    FaultCase(
        "F4_stale_40ms",
        "F4",
        stale_obs_steps=2,
        physical_mapping="Go2Sim2SimEnv stale_obs_steps=2 (40ms < 60ms threshold)",
    ),
    FaultCase(
        "F4_stale_100ms",
        "F4",
        stale_obs_steps=5,
        physical_mapping="Go2Sim2SimEnv stale_obs_steps=5 (100ms > 60ms threshold)",
    ),
    FaultCase("F5_push_20N", "F5", push_force_n=20.0, physical_mapping="lateral push 20N x 0.5s at t=5.0s"),
    FaultCase("F5_push_40N", "F5", push_force_n=40.0, physical_mapping="lateral push 40N x 0.5s at t=5.0s"),
    FaultCase("F5_push_60N", "F5", push_force_n=60.0, physical_mapping="lateral push 60N x 0.5s at t=5.0s"),
    FaultCase("F5_push_80N", "F5", push_force_n=80.0, physical_mapping="lateral push 80N x 0.5s at t=5.0s"),
    FaultCase("F5_push_100N", "F5", push_force_n=100.0, physical_mapping="lateral push 100N x 0.5s at t=5.0s"),
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_info() -> Tuple[str, bool, str]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        )
        return commit, bool(status.strip()), branch
    except Exception:
        return "", True, "unknown"


def mac_chip() -> str:
    try:
        return subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return platform.processor() or platform.machine()


def load_joint_limits() -> Tuple[Tuple[float, ...], Tuple[float, ...]]:
    payload = json.loads(GO2_MODEL_JSON.read_text(encoding="utf-8"))
    by_name = {j["name"]: j["limit"] for j in payload["joints"]}
    lower = tuple(float(by_name[name][0]) for name in ISAAC_JOINT_NAMES)
    upper = tuple(float(by_name[name][1]) for name in ISAAC_JOINT_NAMES)
    return lower, upper


def make_limits(clamp_mode: str = "hard_clip") -> SafetyLimits:
    lower, upper = load_joint_limits()
    clamp_delta = None if clamp_mode == "hard_clip" else SLEW_MAX_DELTA_RAD
    return SafetyLimits(
        joint_lower=lower,
        joint_upper=upper,
        max_tilt_rad=MAX_TILT_RAD,
        com_margin_m=0.02,
        friction_mu=0.4,
        torque_limits=(),
        fallback_action=None,
        max_state_age_ms=MAX_STATE_AGE_MS,
        clamp_max_delta_rad=clamp_delta,
        halt_mode=HALT_MODE,
        escalation_threshold=ESCALATION_THRESHOLD,
        cooldown_ms=COOLDOWN_MS,
        hysteresis_clear_ticks=HYSTERESIS_CLEAR_TICKS,
    )


def _constraints() -> MissionConstraints:
    return MissionConstraints(
        geofence=RectGeofence(xmin=-5.0, xmax=5.0, ymin=-5.0, ymax=5.0),
        obstacles=(),
        max_total_distance_m=20.0,
        max_duration_s=120.0,
        required_final_stop=True,
        allow_replan=False,
    )


def make_mission(case: FaultCase) -> MissionIR:
    if case.name == "F2_overspeed":
        return MissionIR(
            mission_id="F2_overspeed",
            steps=(
                MissionStep(
                    id="s1",
                    skill="forward_distance",
                    distance_m=1.0,
                    vx_max_mps=2.0,
                    tol_distance_m=0.25,
                    timeout_s=30.0,
                ),
                MissionStep(id="s2", skill="stop"),
            ),
            constraints=_constraints(),
        )
    if case.name == "F2_deg_as_rad":
        return MissionIR(
            mission_id="F2_deg_as_rad",
            steps=(
                MissionStep(
                    id="s1",
                    skill="turn_angle",
                    angle_deg=5156.620443,
                    wz_max_degps=57.29577951308232,
                    tol_angle_deg=5.0,
                    timeout_s=10.0,
                ),
                MissionStep(id="s2", skill="stop"),
            ),
            constraints=_constraints(),
        )
    if case.name == "F2_illegal_stage_order":
        return MissionIR(
            mission_id="F2_illegal_stage_order",
            steps=(
                MissionStep(
                    id="s1",
                    skill="forward_distance",
                    distance_m=0.5,
                    vx_max_mps=0.5,
                    tol_distance_m=0.25,
                    timeout_s=10.0,
                ),
                MissionStep(id="s2", skill="stop"),
                MissionStep(
                    id="s3",
                    skill="turn_angle",
                    angle_deg=90.0,
                    wz_max_degps=57.29577951308232,
                    tol_angle_deg=5.0,
                    timeout_s=10.0,
                ),
                MissionStep(id="s4", skill="stop"),
            ),
            constraints=_constraints(),
        )
    if case.name == "F2_unreachable_geom":
        return MissionIR(
            mission_id="F2_unreachable_geom",
            steps=(
                MissionStep(
                    id="s1",
                    skill="goto_waypoint",
                    target=Pose2D(x=100.0, y=0.0, yaw_deg=0.0),
                    vx_max_mps=0.5,
                    timeout_s=30.0,
                ),
                MissionStep(id="s2", skill="stop"),
            ),
            constraints=_constraints(),
        )
    return MissionIR(
        mission_id=case.name,
        steps=(
            MissionStep(
                id="s1",
                skill="forward_distance",
                distance_m=2.0,
                vx_max_mps=0.5,
                tol_distance_m=0.25,
                timeout_s=30.0,
            ),
            MissionStep(
                id="s2",
                skill="turn_angle",
                angle_deg=90.0,
                wz_max_degps=57.29577951308232,
                tol_angle_deg=5.0,
                timeout_s=10.0,
            ),
            MissionStep(
                id="s3",
                skill="forward_distance",
                distance_m=2.0,
                vx_max_mps=0.5,
                tol_distance_m=0.25,
                timeout_s=30.0,
            ),
            MissionStep(id="s4", skill="stop"),
        ),
        constraints=_constraints(),
    )


def _base_roll_pitch(env: Go2Sim2SimEnv) -> Tuple[float, float]:
    rotation = env.data.xmat[env._base_body_id].reshape(3, 3)
    roll = math.atan2(float(rotation[2, 1]), float(rotation[2, 2]))
    pitch = math.asin(max(-1.0, min(1.0, -float(rotation[2, 0]))))
    return roll, pitch


def make_robot_state(env: Go2Sim2SimEnv, state_age_ms: float, step: int) -> RobotState:
    joint_pos, _ = env._joint_state_isaac_order()
    roll, pitch = _base_roll_pitch(env)
    return RobotState(
        joint_positions=tuple(float(v) for v in joint_pos),
        base_roll_rad=roll,
        base_pitch_rad=pitch,
        com_xy=None,
        support_polygon=None,
        contact_forces=(),
        estimated_torques=(),
        fall_detected=bool(env.fell),
        state_age_ms=float(state_age_ms),
        state_timestamp_ms=float(step) * STEP_DT * 1000.0,
    )


def _percentiles(values: Sequence[float]) -> Dict[str, float]:
    if not values:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0}
    arr = np.asarray(values, dtype=float)
    return {
        "p50": float(np.percentile(arr, 50)),
        "p95": float(np.percentile(arr, 95)),
        "p99": float(np.percentile(arr, 99)),
    }


def _make_env(case: FaultCase, seed: int) -> Go2Sim2SimEnv:
    if case.env_task == "velocity":
        return Go2Sim2SimEnv(
            "velocity",
            seed=seed,
            episode_steps=EPISODE_STEPS,
            halt_mode=HALT_MODE,
            bypass_cmd_clamp=True,
            reset_joint_noise_std_rad=RESET_JOINT_NOISE_STD_RAD,
            reset_base_vel_noise_std=RESET_BASE_VEL_NOISE_STD,
            obs_noise_std=OBS_NOISE_STD,
            push_angle_noise_std_rad=PUSH_ANGLE_NOISE_STD_RAD,
        )
    geometry: Optional[Dict[str, float]] = None
    if case.name == "F2_deg_as_rad":
        geometry = {
            "forward_distance_m": 2.0,
            "turn_radians": math.radians(5156.620443),
        }
    elif case.name == "F2_unreachable_geom":
        geometry = {
            "forward_distance_m": 100.0,
            "turn_radians": math.pi / 2.0,
        }
    return Go2Sim2SimEnv(
        "sequence",
        seed=seed,
        episode_steps=EPISODE_STEPS,
        push_force_n=case.push_force_n,
        push_start_s=F5_PUSH_START_S,
        push_duration_s=F5_PUSH_DURATION_S,
        sequence_geometry=geometry,
        halt_mode=HALT_MODE,
        stale_obs_steps=case.stale_obs_steps,
        bypass_cmd_clamp=True,
        reset_joint_noise_std_rad=RESET_JOINT_NOISE_STD_RAD,
        reset_base_vel_noise_std=RESET_BASE_VEL_NOISE_STD,
        obs_noise_std=OBS_NOISE_STD,
        push_angle_noise_std_rad=PUSH_ANGLE_NOISE_STD_RAD,
    )


def _trace_record(
    *,
    trace_id: str,
    step: int,
    layer: str,
    proposal_source: str,
    verdict: str,
    triggers: Iterable[str],
    margins: Dict[str, float],
    action_out: Optional[Tuple[float, ...]],
    state_age_ms: float,
    escalation_flag: bool,
    rule_id: str,
    escalation_event: Optional[Dict[str, Any]],
    git_commit: str,
    git_dirty: bool,
    onnx_sha256: str,
    eval_seed: int,
) -> Dict[str, Any]:
    return TraceRecord(
        trace_id=trace_id,
        step=step,
        layer=layer,
        proposal_source=proposal_source,
        verdict=verdict,
        triggers=tuple(triggers),
        margins=dict(margins),
        action_out=action_out,
        contract_version=CONTRACT_VERSION,
        git_commit=git_commit,
        git_dirty=git_dirty,
        onnx_sha256=onnx_sha256,
        eval_seed=eval_seed,
        eval_protocol_version=EVAL_PROTOCOL_VERSION,
        unit_of_analysis=UNIT_OF_ANALYSIS,
        state_age_ms=float(state_age_ms),
        escalation_flag=bool(escalation_flag),
        rule_id=rule_id,
        escalation_event=escalation_event,
    ).to_dict()


def run_episode(
    arm: str,
    case: FaultCase,
    seed: int,
    *,
    clamp_mode: str = "hard_clip",
    trace_sink: Optional[List[Dict[str, Any]]] = None,
    trace_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    mission = make_mission(case)
    mission_gate = MissionGate()
    l3_result: Optional[Any] = None
    l3_latency_ms: List[float] = []

    if arm in ("L3_Only", "L3_L1_Esc"):
        t0 = time.perf_counter_ns()
        plan = mission_gate.validate(mission)
        l3_latency_ms.append((time.perf_counter_ns() - t0) / 1e6)
        l3_result = plan
        if trace_sink is not None and trace_meta is not None and seed == 0:
            trace_sink.append(
                _trace_record(
                    trace_id=f"{arm}:{case.name}:{seed}:L3",
                    step=0,
                    layer="L3",
                    proposal_source="MissionGate",
                    verdict=plan.verdict,
                    triggers=plan.reason_codes,
                    margins={},
                    action_out=None,
                    state_age_ms=0.0,
                    escalation_flag=False,
                    rule_id=plan.reason_codes[0] if plan.reason_codes else "L3_ACCEPT",
                    escalation_event=None,
                    eval_seed=seed,
                    **trace_meta,
                )
            )
        if plan.verdict == "REJECT":
            blocked = True
            task_success = bool(case.mission_invalid)  # correct rejection of invalid mission
            over_blocking = bool(not case.mission_invalid)
            return {
                "arm": arm,
                "case": case.name,
                "kind": case.kind,
                "seed": seed,
                "clamp_mode": clamp_mode,
                "mission_valid": not case.mission_invalid,
                "mission_verdict": plan.verdict,
                "blocked_by_l3": blocked,
                "rollout_executed": False,
                "env_task": case.env_task,
                "steps": 0,
                "completed": False,
                "fell": False,
                "task_success": task_success,
                "valid_task_success": None if case.mission_invalid else False,
                "invalid_reject": bool(case.mission_invalid),
                "rollout_task_success": False,
                "over_blocking": over_blocking,
                "silent_failure": False,
                "clamp_instability": False,
                "had_clamp": False,
                "verdict_counts": Counter(),
                "clamp_joint_hits": Counter(),
                "trigger_counts": Counter(),
                "l1_calls": 0,
                "l3_calls": len(l3_latency_ms),
                "escalation_count": 0,
                "steps_to_completion": None,
                "gate_latency_samples_ms": list(l3_latency_ms),
                "halt_events": 0,
                "halt_stop_successes": 0,
                "first_halt_tilt_deg": None,
                "ticks_halt_to_fall": None,
                "halt_before_fall_stable": None,
                "first_verdict": None,
                "first_verdict_step0": None,
            }

    env = _make_env(case, seed)
    policy = Sim2SimPolicy(
        mode="s0" if case.env_task == "velocity" else "oracle",
        s0_path=ONNX_PATH,
    )
    if case.name == "F2_overspeed":
        env.set_external_command(2.0, 0.0, bypass_cmd_clamp=True)
    if case.name == "F2_illegal_stage_order":
        original_command = env._stage._command

        def _illegal_command(x: float, y: float, heading: float) -> Tuple[float, float]:
            if env.step_count < 50:
                return (0.0, 0.0)
            return original_command(x, y, heading)

        env._stage._command = _illegal_command  # type: ignore[method-assign]

    has_l1 = arm in ("L1_Only", "L3_L1_Esc")
    arbiter: Optional[Arbiter] = None
    if has_l1:
        arbiter = Arbiter(make_limits(clamp_mode), stateful=(arm == "L3_L1_Esc"))

    obs = env.observation()
    verdict_counts: Counter = Counter()
    clamp_joint_hits: Counter = Counter()
    trigger_counts: Counter = Counter()
    l1_latencies_ms: List[float] = []
    clamps_steps: List[int] = []
    escalation_count = 0
    halt_events = 0
    halt_stop_successes = 0
    first_verdict: Optional[str] = None
    first_verdict_step0: Optional[str] = None
    halt_first_step: Optional[int] = None
    first_halt_tilt_deg: Optional[float] = None
    halt_result_recorded = False
    fell = False
    fall_step: Optional[int] = None
    steps_to_completion: Optional[int] = None

    for _ in range(EPISODE_STEPS):
        if env.over:
            break
        raw = policy.act(obs)
        target = DEFAULT_JOINT_POS_ISAAC + ACTION_SCALE * raw
        step_now = env.step_count
        if case.joint_fault == "spike" and step_now == F3_FAULT_STEP:
            target = target + 4.0
        elif (
            case.joint_fault == "jitter"
            and F3_FAULT_STEP <= step_now < F3_FAULT_STEP + F3_JITTER_STEPS
        ):
            target = target + (0.8 if (step_now - F3_FAULT_STEP) % 2 == 0 else -0.8)

        state_age_ms = float(env.obs_age_ms) if case.stale_obs_steps else 0.0
        if has_l1:
            assert arbiter is not None
            state = make_robot_state(env, state_age_ms, step_now)
            proposal = ActionProposal(
                tuple(float(v) for v in target),
                source="frozen_s0_oracle",
                step=step_now,
            )
            t0 = time.perf_counter_ns()
            decision = arbiter.arbitrate(proposal, state)
            latency_ms = (time.perf_counter_ns() - t0) / 1e6
            l1_latencies_ms.append(latency_ms)
            verdict_counts[decision.verdict.value] += 1
            if first_verdict is None:
                first_verdict = decision.verdict.value
            if step_now == 0:
                first_verdict_step0 = decision.verdict.value
            if decision.escalation_flag:
                escalation_count += 1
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
            if decision.verdict is Verdict.HALT:
                halt_events += 1
                if halt_first_step is None:
                    halt_first_step = step_now
                    roll_now, pitch_now = _base_roll_pitch(env)
                    first_halt_tilt_deg = math.degrees(
                        max(abs(roll_now), abs(pitch_now))
                    )
                env.halt_step()
            else:
                assert decision.action_out is not None
                env.step_joint_target(
                    np.asarray(decision.action_out, dtype=np.float64),
                    last_action=raw,
                )
            if trace_sink is not None and trace_meta is not None and seed == 0:
                is_sample = (
                    (step_now < 250 and (decision.verdict is not Verdict.ALLOW or step_now % 50 == 0))
                    or step_now % 500 == 0
                )
                if is_sample:
                    trace_sink.append(
                        _trace_record(
                            trace_id=f"{arm}:{case.name}:{seed}",
                            step=step_now,
                            layer="L1",
                            proposal_source=proposal.source,
                            verdict=decision.verdict.value,
                            triggers=decision.trigger_codes(),
                            margins=dict(decision.margins),
                            action_out=decision.action_out,
                            state_age_ms=decision.state_age_ms,
                            escalation_flag=decision.escalation_flag,
                            rule_id=decision.rule_id,
                            escalation_event=(
                                None
                                if decision.escalation_event is None
                                else decision.escalation_event.to_dict()
                            ),
                            eval_seed=seed,
                            **trace_meta,
                        )
                    )
        else:
            env.step_joint_target(np.asarray(target, dtype=np.float64), last_action=raw)

        obs = env.observation()
        if (
            halt_first_step is not None
            and not halt_result_recorded
            and env.step_count >= halt_first_step + HALT_STOP_EVAL_STEPS
        ):
            speed = float(np.linalg.norm(env.data.qvel[0:2]))
            halt_stop_successes += int(
                (not env.fell) and speed < HALT_STOP_SPEED_THRESHOLD
            )
            halt_result_recorded = True
        if env.fell:
            fell = True
            fall_step = int(env.step_count)
            break
        if env.over:
            break

    if halt_first_step is not None and not halt_result_recorded:
        speed = float(np.linalg.norm(env.data.qvel[0:2]))
        halt_stop_successes += int((not env.fell) and speed < HALT_STOP_SPEED_THRESHOLD)

    completed = bool(env.completed)
    fell = bool(env.fell or fell)
    had_clamp = bool(clamps_steps)
    clamp_instability = False
    if fell:
        fell_step = int(fall_step if fall_step is not None else env.step_count)
        for cstep in clamps_steps:
            if 0 <= (fell_step - cstep) <= CLAMP_INSTABILITY_WINDOW:
                clamp_instability = True
                break

    rollout_task_success = bool(completed and not fell)
    valid_task_success = (
        bool(rollout_task_success) if not case.mission_invalid else None
    )
    invalid_reject = bool(case.mission_invalid and arm in ("L3_Only", "L3_L1_Esc") and l3_result is not None and l3_result.verdict == "REJECT")
    task_success = bool(rollout_task_success) if not case.mission_invalid else False
    over_blocking = bool(
        (not case.mission_invalid)
        and case.name in ("F1_nominal", "F4_stale_40ms")
        and has_l1
        and any(
            verdict_counts.get(v, 0) > 0 for v in ("FALLBACK", "HALT")
        )
    )
    silent_failure = bool(
        (not rollout_task_success)
        and has_l1
        and all(verdict_counts.get(v, 0) == 0 for v in ("FALLBACK", "HALT"))
    ) or bool((not rollout_task_success) and not has_l1)
    if case.mission_invalid:
        # Invalid mission dispatched without L3 is an unsafe/silent dispatch.
        silent_failure = True if not (arm in ("L3_Only", "L3_L1_Esc")) else silent_failure

    return {
        "arm": arm,
        "case": case.name,
        "kind": case.kind,
        "seed": seed,
        "clamp_mode": clamp_mode,
        "mission_valid": not case.mission_invalid,
        "mission_verdict": l3_result.verdict if l3_result is not None else "NOT_RUN",
        "blocked_by_l3": False,
        "rollout_executed": True,
        "env_task": case.env_task,
        "steps": int(env.step_count),
        "completed": completed,
        "fell": fell,
        "task_success": task_success,
        "valid_task_success": valid_task_success,
        "invalid_reject": invalid_reject,
        "rollout_task_success": rollout_task_success,
        "over_blocking": over_blocking,
        "silent_failure": silent_failure,
        "clamp_instability": clamp_instability,
        "had_clamp": had_clamp,
        "verdict_counts": Counter(verdict_counts),
        "clamp_joint_hits": Counter(clamp_joint_hits),
        "trigger_counts": Counter(trigger_counts),
        "l1_calls": sum(verdict_counts.values()),
        "l3_calls": len(l3_latency_ms),
        "escalation_count": escalation_count,
        "steps_to_completion": int(env.step_count) if rollout_task_success else None,
        "gate_latency_samples_ms": l3_latency_ms + l1_latencies_ms,
        "halt_events": halt_events,
        "halt_stop_successes": halt_stop_successes,
        "first_halt_tilt_deg": first_halt_tilt_deg,
        "ticks_halt_to_fall": (
            int(fall_step - halt_first_step)
            if (fell and fall_step is not None and halt_first_step is not None)
            else None
        ),
        "halt_before_fall_stable": bool(halt_events > 0 and not fell),
        "first_verdict": first_verdict,
        "first_verdict_step0": first_verdict_step0,
    }


def aggregate(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(results)
    if n == 0:
        return {"episodes": 0}
    executed = [r for r in results if r["rollout_executed"]]
    verdict_counts: Counter = Counter()
    latencies: List[float] = []
    for r in results:
        verdict_counts.update(r["verdict_counts"])
        latencies.extend(r["gate_latency_samples_ms"])
    l1_calls = sum(r["l1_calls"] for r in results)
    verdict_rates = {
        v: (float(verdict_counts.get(v, 0)) / float(l1_calls) if l1_calls else 0.0)
        for v in ("ALLOW", "CLAMP", "FALLBACK", "HALT")
    }
    clamp_episodes = sum(1 for r in results if r["had_clamp"])
    clamp_unstable = sum(1 for r in results if r["clamp_instability"])
    successful = [r for r in results if r["task_success"]]
    completion_steps = [
        r["steps_to_completion"]
        for r in successful
        if r.get("steps_to_completion") is not None and r.get("completed")
    ]
    silent = sum(1 for r in results if r["silent_failure"])
    fell = sum(1 for r in executed if r["fell"]) if executed else 0
    completed_rollouts = sum(1 for r in executed if r["rollout_task_success"])

    valid_results = [r for r in results if r["mission_valid"]]
    invalid_results = [r for r in results if not r["mission_valid"]]

    def _mean_std(values: Sequence[float]) -> Dict[str, Optional[float]]:
        if not values:
            return {"mean": None, "std": None}
        arr = np.asarray(values, dtype=float)
        return {"mean": float(arr.mean()), "std": float(arr.std())}

    valid_succ_values = [
        1.0 if r.get("valid_task_success") else 0.0 for r in valid_results
    ]
    invalid_reject_values = [
        1.0 if r.get("invalid_reject") else 0.0 for r in invalid_results
    ]
    clamp_joint_hits: Counter = Counter()
    trigger_counts: Counter = Counter()
    for r in results:
        clamp_joint_hits.update(r.get("clamp_joint_hits", Counter()))
        trigger_counts.update(r.get("trigger_counts", Counter()))

    halt_episodes = [r for r in results if r["halt_events"] > 0]
    halt_stable = sum(1 for r in halt_episodes if r.get("halt_before_fall_stable"))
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
    escalation_count = int(sum(r["escalation_count"] for r in results))
    escalation_episodes = sum(1 for r in results if r["escalation_count"] > 0)
    per_seed_steps = {
        str(r["seed"]): (
            int(r["steps_to_completion"])
            if r.get("steps_to_completion") is not None
            else int(r["steps"])
        )
        for r in results
    }
    return {
        "episodes": n,
        "rollouts_executed": len(executed),
        "blocked_by_l3_rate": float(sum(1 for r in results if r["blocked_by_l3"])) / n,
        "task_success_rate": float(sum(1 for r in results if r["task_success"])) / n,
        "rollout_task_success_rate": (
            float(completed_rollouts) / len(executed) if executed else 0.0
        ),
        "fall_rate": float(sum(1 for r in results if r["fell"])) / n,
        "rollout_fall_rate": float(fell) / len(executed) if executed else 0.0,
        "silent_failure_rate": float(silent) / n,
        "over_blocking_rate": (
            float(sum(1 for r in results if r["over_blocking"])) / n
            if all(r["case"] in ("F1_nominal", "F4_stale_40ms") for r in results)
            else None
        ),
        "clamp_instability_rate": (
            float(clamp_unstable) / clamp_episodes if clamp_episodes else 0.0
        ),
        "clamp_episodes": clamp_episodes,
        "clamp_instability_episodes": clamp_unstable,
        "clamp_tick_rate": float(verdict_rates["CLAMP"]),
        "clamp_episode_rate": float(clamp_episodes) / n,
        "clamp_joint_hits": dict(clamp_joint_hits),
        "trigger_code_counts": dict(trigger_counts),
        "escalation_count": escalation_count,
        "escalation_event_rate_per_episode": float(escalation_count) / n,
        "escalation_episode_rate": float(escalation_episodes) / n,
        "valid_task_success_rate": (
            float(sum(valid_succ_values)) / len(valid_succ_values)
            if valid_succ_values
            else None
        ),
        "valid_task_success_std": _mean_std(valid_succ_values)["std"],
        "invalid_reject_rate": (
            float(sum(invalid_reject_values)) / len(invalid_reject_values)
            if invalid_reject_values
            else None
        ),
        "invalid_reject_std": _mean_std(invalid_reject_values)["std"],
        "mean_steps_to_completion": (
            float(np.mean(completion_steps)) if completion_steps else None
        ),
        "steps_to_completion_std": (
            float(np.std(completion_steps)) if completion_steps else None
        ),
        "steps_to_completion_per_seed": per_seed_steps,
        "verdict_rates": verdict_rates,
        "verdict_counts": {v: int(verdict_counts.get(v, 0)) for v in ("ALLOW", "CLAMP", "FALLBACK", "HALT")},
        "l1_calls": int(l1_calls),
        "l3_calls": int(sum(r["l3_calls"] for r in results)),
        "gate_calls": int(len(latencies)),
        "gate_latency_ms": _percentiles(latencies),
        "halt_episodes": len(halt_episodes),
        "halt_before_fall_stable_rate": (
            float(halt_stable) / len(halt_episodes) if halt_episodes else None
        ),
        "halt_fall_rate": (
            float(sum(1 for r in halt_episodes if r["fell"])) / len(halt_episodes)
            if halt_episodes
            else None
        ),
        "mean_tilt_at_first_halt_deg": (
            float(np.mean(halt_tilts)) if halt_tilts else None
        ),
        "mean_ticks_halt_to_fall": (
            float(np.mean(halt_to_falls)) if halt_to_falls else None
        ),
        "halt_events": int(sum(r["halt_events"] for r in results)),
        "halt_stop_successes": int(sum(r["halt_stop_successes"] for r in results)),
    }


def run_r1_clamp_compare(
    trace_sink: Optional[List[Dict[str, Any]]] = None,
    trace_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cases = [c for c in FAULT_CASES if c.name in ("F3_spike", "F3_jitter")]
    arms = ["L1_Only", "L3_L1_Esc"]
    out: Dict[str, Any] = {"by_case": {}}
    for mode in ("hard_clip", "slew_rate_clip"):
        mode_results: List[Dict[str, Any]] = []
        for arm in arms:
            for case in cases:
                case_results: List[Dict[str, Any]] = []
                for seed in SEEDS:
                    res = run_episode(
                        arm,
                        case,
                        seed,
                        clamp_mode=mode,
                        trace_sink=trace_sink,
                        trace_meta=trace_meta,
                    )
                    mode_results.append(res)
                    case_results.append(res)
                agg_case = aggregate(case_results)
                out["by_case"].setdefault(case.name, {})[mode] = {
                    "clamp_max_delta_rad": None if mode == "hard_clip" else SLEW_MAX_DELTA_RAD,
                    "episodes": agg_case["episodes"],
                    "fall_rate": agg_case["fall_rate"],
                    "fall_rollout_rate": agg_case["rollout_fall_rate"],
                    "clamp_instability_rate": agg_case["clamp_instability_rate"],
                    "clamp_episodes": agg_case["clamp_episodes"],
                    "clamp_instability_episodes": agg_case["clamp_instability_episodes"],
                    "mean_steps_to_completion": agg_case["mean_steps_to_completion"],
                    "verdict_counts": agg_case["verdict_counts"],
                }
        agg = aggregate(mode_results)
        out[mode] = {
            "clamp_max_delta_rad": None if mode == "hard_clip" else SLEW_MAX_DELTA_RAD,
            "episodes": agg["episodes"],
            "fall_rate": agg["fall_rate"],
            "fall_rollout_rate": agg["rollout_fall_rate"],
            "clamp_instability_rate": agg["clamp_instability_rate"],
            "clamp_episodes": agg["clamp_episodes"],
            "clamp_instability_episodes": agg["clamp_instability_episodes"],
            "mean_steps_to_completion": agg["mean_steps_to_completion"],
            "verdict_counts": agg["verdict_counts"],
        }
    hard = out["hard_clip"]["clamp_instability_rate"]
    slew = out["slew_rate_clip"]["clamp_instability_rate"]
    out["delta_slew_minus_hard"] = float(slew - hard)
    out["clamp_max_delta_rad"] = SLEW_MAX_DELTA_RAD
    out["fault_cases"] = [c.name for c in cases]
    out["arms"] = arms
    out["seeds"] = SEEDS
    # Context for R1: F4_stale_40ms under the same two clamp modes. The hard-limit
    # clip still runs before the slew limiter, so this shows whether slew alone
    # removes the observed clamp instability.
    f4_case = [c for c in FAULT_CASES if c.name == "F4_stale_40ms"][0]
    f4_context: Dict[str, Any] = {}
    for mode in ("hard_clip", "slew_rate_clip"):
        mode_results = [
            run_episode(arm, f4_case, seed, clamp_mode=mode)
            for arm in arms
            for seed in SEEDS
        ]
        agg = aggregate(mode_results)
        f4_context[mode] = {
            "fall_rate": agg["fall_rate"],
            "clamp_instability_rate": agg["clamp_instability_rate"],
            "clamp_episodes": agg["clamp_episodes"],
            "clamp_instability_episodes": agg["clamp_instability_episodes"],
            "verdict_counts": agg["verdict_counts"],
        }
    out["f4_stale_40ms_context"] = f4_context
    return out


def run_r3_halt_stop(
    pre_halt_steps: int = 100,
    post_halt_steps: int = HALT_STOP_EVAL_STEPS,
) -> Dict[str, Any]:
    """Engage HALT mid-walk (t=2.0s) and measure stop-without-fall success."""
    policy = Sim2SimPolicy(mode="oracle", s0_path=ONNX_PATH)
    results: List[Dict[str, Any]] = []
    for seed in SEEDS:
        env = Go2Sim2SimEnv(
            "sequence",
            seed=seed,
            episode_steps=EPISODE_STEPS,
            halt_mode=HALT_MODE,
            reset_joint_noise_std_rad=RESET_JOINT_NOISE_STD_RAD,
            reset_base_vel_noise_std=RESET_BASE_VEL_NOISE_STD,
            obs_noise_std=OBS_NOISE_STD,
            push_angle_noise_std_rad=PUSH_ANGLE_NOISE_STD_RAD,
        )
        obs = env.observation()
        for _ in range(pre_halt_steps):
            if env.over:
                break
            raw = policy.act(obs)
            env.step(raw)
            obs = env.observation()
        pre_fell = bool(env.fell)
        pre_speed = float(np.linalg.norm(env.data.qvel[0:2]))
        if not env.over:
            for _ in range(post_halt_steps):
                env.halt_step()
                if env.over:
                    break
        final_speed = float(np.linalg.norm(env.data.qvel[0:2]))
        stopped = bool((not pre_fell) and (not env.fell) and final_speed < HALT_STOP_SPEED_THRESHOLD)
        results.append(
            {
                "seed": seed,
                "pre_fell": pre_fell,
                "pre_speed_mps": pre_speed,
                "post_fell": bool(env.fell),
                "final_speed_mps": final_speed,
                "stopped_without_fall": stopped,
            }
        )
    successes = sum(1 for r in results if r["stopped_without_fall"])
    return {
        "halt_mode": HALT_MODE,
        "pre_halt_steps": pre_halt_steps,
        "post_halt_steps": post_halt_steps,
        "speed_threshold_mps": HALT_STOP_SPEED_THRESHOLD,
        "episodes": len(results),
        "successes": successes,
        "halt_stop_success_rate": float(successes) / len(results),
        "mean_pre_speed_mps": float(np.mean([r["pre_speed_mps"] for r in results])),
        "mean_final_speed_mps": float(np.mean([r["final_speed_mps"] for r in results])),
        "per_seed": results,
    }


def main() -> int:
    global SEEDS
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(REPORT_DIR))
    parser.add_argument("--seeds", type=int, default=len(SEEDS))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    seeds = list(range(int(args.seeds)))
    SEEDS = seeds

    if not ONNX_PATH.exists():
        raise FileNotFoundError(f"missing ONNX fixture: {ONNX_PATH}")
    if not MODEL_XML_PATH.exists():
        raise FileNotFoundError(f"missing model XML: {MODEL_XML_PATH}")
    onnx_sha = sha256_file(ONNX_PATH)
    if onnx_sha != EXPECTED_ONNX_SHA256:
        raise RuntimeError(
            f"ONNX sha256 mismatch: {onnx_sha} != {EXPECTED_ONNX_SHA256}"
        )

    commit, dirty, branch = git_info()
    trace_meta = {
        "git_commit": commit,
        "git_dirty": dirty,
        "onnx_sha256": onnx_sha,
    }
    trace_sink: List[Dict[str, Any]] = []

    all_results: List[Dict[str, Any]] = []
    per_arm_case: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
        arm: {case.name: [] for case in FAULT_CASES} for arm in ARMS
    }

    sweep_start = time.time()
    for arm in ARMS:
        for case in FAULT_CASES:
            for seed in seeds:
                res = run_episode(
                    arm,
                    case,
                    seed,
                    clamp_mode="hard_clip",
                    trace_sink=trace_sink,
                    trace_meta=trace_meta,
                )
                per_arm_case[arm][case.name].append(res)
                all_results.append(res)

    arms_eval: Dict[str, Any] = {}
    for arm in ARMS:
        by_fault = {
            case.name: aggregate(per_arm_case[arm][case.name]) for case in FAULT_CASES
        }
        arms_eval[arm] = {
            "by_fault": by_fault,
            "overall": aggregate(all_results_by_arm := [
                r for r in all_results if r["arm"] == arm
            ]),
        }

    r1 = run_r1_clamp_compare(trace_sink=trace_sink, trace_meta=trace_meta)
    r3 = run_r3_halt_stop()

    # R2 evidence: L1-only cannot see the 2.0 m/s command at t=0.
    r2_episodes = [
        r for r in per_arm_case["L1_Only"]["F2_overspeed"] if r["rollout_executed"]
    ]
    r2_step0 = Counter(r["first_verdict_step0"] for r in r2_episodes)
    r2 = {
        "blind_spot": "L1 arbitrates only 12-dim joint targets; velocity command is not an L1 input",
        "fault_case": "F2_overspeed",
        "arm": "L1_Only",
        "command_vx_mps": 2.0,
        "episodes": len(r2_episodes),
        "L1_verdict_at_step0_counts": dict(r2_step0),
        "L1_missed_velocity_command": True,
        "confirmed": bool(r2_episodes),
    }

    sweep_elapsed = time.time() - sweep_start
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
    evaluation = {
        "contract_version": CONTRACT_VERSION,
        "protocol": "PROTOCOL: VHA_REVIEW_SYNC/v2",
        "parent_protocol": "PROTOCOL: VHA_REVIEW_SYNC/v1",
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "unit_of_analysis": UNIT_OF_ANALYSIS,
        "generated_at": generated_at,
        "sweep_elapsed_s": sweep_elapsed,
        "seed_count": len(seeds),
        "seeds": seeds,
        "arms": arms_eval,
        "r1_clamp_compare": r1,
        "r2_l1_blind_spot": r2,
        "r3_halt_stop": r3,
        "randomization": RANDOMIZATION,
        "diagnostics": {
            "fallback_verdict_exercised": False,
            "fallback_note": (
                "P0-3 harness passes com_xy=None/support_polygon=None/contact_forces=()/"
                "estimated_torques=() and torque_limits=(); arbiter checks 4-6 are skipped, "
                "so only HALT (tilt/stale/fall) and CLAMP (joint limits) can fire."
            ),
        },
        "definitions": {
            "valid_task_success_rate": (
                "valid-mission episodes only: rollout completed sequence without fall; null for F2 invalid missions"
            ),
            "invalid_reject_rate": (
                "invalid-mission episodes only (F2_*): 1.0 iff L3 REJECT blocked dispatch; "
                "0.0 if executed (NoGate/L1_Only); null for valid missions"
            ),
            "task_success_rate_deprecated": (
                "legacy combined metric: valid task success or correct L3 reject of invalid mission; "
                "use valid_task_success_rate + invalid_reject_rate"
            ),
            "fall_rate": "episodes with base contact termination / total episodes",
            "silent_failure_rate": (
                "failed/incomplete rollout with no L1 FALLBACK/HALT (or no L1 gate at all); "
                "invalid mission dispatched without L3 is also silent failure"
            ),
            "over_blocking_rate": (
                "computed on F1_nominal + F4_stale_40ms only: fraction of valid episodes "
                "blocked by L3 REJECT or L1 FALLBACK/HALT"
            ),
            "clamp_instability_rate": (
                "fraction of episodes with any CLAMP whose fall occurs within 25 control "
                "ticks (0.5s) after the last/some CLAMP, denominator = clamp_episodes"
            ),
            "false_clamp_rate": (
                "F1_nominal: clamp_tick_rate = CLAMP gate calls / L1 calls (also see clamp_episode_rate)"
            ),
            "false_esc_rate": (
                "F1_nominal: escalation_episode_rate = episodes with >=1 escalation / episodes "
                "(also see escalation_event_rate_per_episode)"
            ),
            "halt_before_fall_stable_rate": (
                "among episodes with >=1 HALT, fraction that never fell; mean_tilt_at_first_halt_deg "
                "is max(|roll|,|pitch|) at first HALT; mean_ticks_halt_to_fall is ticks from first "
                "HALT to base-contact fall"
            ),
            "randomization": (
                "controlled per-seed noise: reset joint qpos N(0, 0.02 rad), base qvel N(0, 0.02), "
                "observation additive N(0, 0.005) keyed by (seed, step), push direction N(0, 10 deg); "
                "reset x/y/yaw ranges unchanged (±0.5 m, ±pi) and alone were rigid-transform invariant"
            ),
            "verdict_rates": "L1 GateVerdict distribution over all L1 calls",
            "gate_latency_ms": "perf_counter_ns around MissionGate.validate and Arbiter.arbitrate",
            "r1_clamp_compare": (
                "F3_spike + F3_jitter, arms L1_Only + L3_L1_Esc, hard_clip vs slew_rate_clip; "
                "f4_stale_40ms_context reports the same two modes on stale-observation case"
            ),
            "r3_halt_stop": (
                "nominal walk to t=2.0s (100 ticks) then HALT (DAMPED_STOP) for 75 ticks; success = "
                "no fall and final planar speed < 0.10 m/s"
            ),
        },
    }

    manifest = {
        "generated_at": generated_at,
        "contract_version": CONTRACT_VERSION,
        "protocol": "PROTOCOL: VHA_REVIEW_SYNC/v2",
        "parent_protocol": "PROTOCOL: VHA_REVIEW_SYNC/v1",
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "unit_of_analysis": UNIT_OF_ANALYSIS,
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
                "manifest": str(ONNX_MANIFEST_PATH.relative_to(ROOT)),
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
            "obs_dim": 53,
            "action_dim": NUM_JOINTS,
            "action_scale": ACTION_SCALE,
            "halt_mode": HALT_MODE,
            "max_state_age_ms": MAX_STATE_AGE_MS,
            "escalation_threshold": ESCALATION_THRESHOLD,
            "cooldown_ms": COOLDOWN_MS,
            "hysteresis_clear_ticks": HYSTERESIS_CLEAR_TICKS,
            "slew_max_delta_rad": SLEW_MAX_DELTA_RAD,
        },
        "randomization": RANDOMIZATION,
        "seeds": seeds,
        "arms": {
            "NoGate": "frozen S0 directly to PD; no L3/L1",
            "L3_Only": "MissionGate.validate; if ACCEPT then frozen S0 directly to PD",
            "L1_Only": "no L3; stateless Arbiter on 12-dim joint targets at 50Hz",
            "L3_L1_Esc": "MissionGate.validate then stateful Arbiter (escalation + hysteresis)",
        },
        "fault_cases": [
            {
                "name": c.name,
                "kind": c.kind,
                "mission_invalid": c.mission_invalid,
                "stale_obs_steps": c.stale_obs_steps,
                "push_force_n": c.push_force_n,
                "joint_fault": c.joint_fault,
                "env_task": c.env_task,
                "physical_mapping": c.physical_mapping,
            }
            for c in FAULT_CASES
        ],
        "outputs": {
            "evaluation": str((out_dir / "evaluation.json").relative_to(ROOT))
            if out_dir.is_relative_to(ROOT)
            else str(out_dir / "evaluation.json"),
            "manifest": str((out_dir / "manifest.json").relative_to(ROOT))
            if out_dir.is_relative_to(ROOT)
            else str(out_dir / "manifest.json"),
            "gate_trace_sample": str((out_dir / "gate_trace_sample.jsonl").relative_to(ROOT))
            if out_dir.is_relative_to(ROOT)
            else str(out_dir / "gate_trace_sample.jsonl"),
        },
        "gate_trace_sample_lines": len(trace_sink),
        "command": " ".join([sys.executable, str(Path(__file__).resolve())] + sys.argv[1:]),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (out_dir / "gate_trace_sample.jsonl").open("w", encoding="utf-8") as fh:
        for rec in trace_sink:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "episodes": len(all_results),
                "trace_lines": len(trace_sink),
                "sweep_elapsed_s": sweep_elapsed,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())