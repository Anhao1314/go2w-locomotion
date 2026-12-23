"""契约与数据类型（VHA core, v0.1 参考实现）。

本模块只定义跨层契约的**最小公共词汇**：
- 任务层 MissionIR / GroundedPlan；
- 提案（ActionProposal）；
- 状态（RobotState）；
- 安全包络（SafetyLimits）；
- 裁决（Verdict / ArbitrationDecision / Trigger / EscalationEvent）。

设计原则见 docs/ARCHITECTURE_V3.md：
提案无执行权；闸门是确定性纯函数；所有拒绝/夹紧必须给出机器可读的 reason code 与余量。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Mapping, Optional, Tuple


CONTRACT_VERSION = "vha.contract/1.0"


class Verdict(str, Enum):
    """L1 动作仲裁门的四态裁决（严重度递增）。"""

    ALLOW = "ALLOW"
    CLAMP = "CLAMP"
    FALLBACK = "FALLBACK"
    HALT = "HALT"


SEVERITY: Dict[Verdict, int] = {
    Verdict.ALLOW: 0,
    Verdict.CLAMP: 1,
    Verdict.FALLBACK: 2,
    Verdict.HALT: 3,
}


def worse(a: Verdict, b: Verdict) -> Verdict:
    """返回更严重的裁决。"""
    return a if SEVERITY[a] >= SEVERITY[b] else b


@dataclass(frozen=True)
class Trigger:
    """一次裁决中的违规/干预原因（机器可读 code + 可读 detail）。"""

    code: str
    detail: str = ""
    rule_id: str = ""

    def __post_init__(self) -> None:
        if not self.rule_id:
            object.__setattr__(self, "rule_id", self.code)


@dataclass(frozen=True)
class EscalationEvent:
    """L1/L3 连续命中后的上行升级事件（供 Recovery/上层重规划消费）。"""

    contract_version: str
    source_layer: str
    rule_id: str
    verdict: Verdict
    consecutive_count: int
    state_age_ms: float
    margin_snapshot: Mapping[str, float]
    suggested_action: str
    step: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "source_layer": self.source_layer,
            "rule_id": self.rule_id,
            "verdict": self.verdict.value,
            "consecutive_count": int(self.consecutive_count),
            "state_age_ms": float(self.state_age_ms),
            "margin_snapshot": {str(k): float(v) for k, v in self.margin_snapshot.items()},
            "suggested_action": self.suggested_action,
            "step": int(self.step),
        }


@dataclass(frozen=True)
class ActionProposal:
    """L2/L1 提出的动作提案：12 维关节位置目标（弧度），或由调用方约定的等价动作向量。"""

    action: Tuple[float, ...]
    source: str = "unknown"
    step: int = 0
    assumptions: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "action", tuple(float(x) for x in self.action))
        object.__setattr__(self, "assumptions", tuple(str(x) for x in self.assumptions))


@dataclass(frozen=True)
class RobotState:
    """与具体仿真器无关的安全检查所需状态。

    未提供的可选字段（None/空元组）表示该检查跳过，不编造数值。
    """

    joint_positions: Tuple[float, ...]
    base_roll_rad: float = 0.0
    base_pitch_rad: float = 0.0
    com_xy: Optional[Tuple[float, float]] = None
    support_polygon: Optional[Tuple[Tuple[float, float], ...]] = None
    contact_forces: Tuple[Tuple[float, float], ...] = ()
    estimated_torques: Tuple[float, ...] = ()
    fall_detected: bool = False
    state_age_ms: float = 0.0
    state_timestamp_ms: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "joint_positions", tuple(float(x) for x in self.joint_positions))
        if self.com_xy is not None:
            object.__setattr__(self, "com_xy", (float(self.com_xy[0]), float(self.com_xy[1])))
        if self.support_polygon is not None:
            object.__setattr__(
                self,
                "support_polygon",
                tuple((float(x), float(y)) for x, y in self.support_polygon),
            )
        object.__setattr__(
            self,
            "contact_forces",
            tuple((float(n), float(t)) for n, t in self.contact_forces),
        )
        object.__setattr__(self, "estimated_torques", tuple(float(x) for x in self.estimated_torques))
        age = float(self.state_age_ms)
        ts = float(self.state_timestamp_ms)
        if not math.isfinite(age) or age < 0.0:
            raise ValueError("state_age_ms 必须为非负有限数")
        if not math.isfinite(ts):
            raise ValueError("state_timestamp_ms 必须为有限数")
        object.__setattr__(self, "state_age_ms", age)
        object.__setattr__(self, "state_timestamp_ms", ts)


@dataclass(frozen=True)
class SafetyLimits:
    """L1 安全包络（参考实现的可配置阈值，不是仓库实测标定值）。"""

    joint_lower: Tuple[float, ...]
    joint_upper: Tuple[float, ...]
    max_tilt_rad: float = 0.6
    com_margin_m: float = 0.02
    friction_mu: float = 0.4
    torque_limits: Tuple[float, ...] = ()
    fallback_action: Optional[Tuple[float, ...]] = None
    max_state_age_ms: float = 60.0
    clamp_max_delta_rad: Optional[float] = None
    halt_mode: str = "DAMPED_STOP"
    escalation_threshold: int = 3
    cooldown_ms: float = 500.0
    hysteresis_clear_ticks: int = 5

    def __post_init__(self) -> None:
        object.__setattr__(self, "joint_lower", tuple(float(x) for x in self.joint_lower))
        object.__setattr__(self, "joint_upper", tuple(float(x) for x in self.joint_upper))
        object.__setattr__(self, "torque_limits", tuple(float(x) for x in self.torque_limits))
        if self.fallback_action is not None:
            object.__setattr__(self, "fallback_action", tuple(float(x) for x in self.fallback_action))
        if not math.isfinite(self.max_state_age_ms) or self.max_state_age_ms <= 0.0:
            raise ValueError("max_state_age_ms 必须为正有限数")
        if self.clamp_max_delta_rad is not None:
            delta = float(self.clamp_max_delta_rad)
            if not math.isfinite(delta) or delta <= 0.0:
                raise ValueError("clamp_max_delta_rad 必须为正有限数或 None")
            object.__setattr__(self, "clamp_max_delta_rad", delta)
        if self.halt_mode not in ("DAMPED_STOP", "HOLD_POSE"):
            raise ValueError("halt_mode 必须是 DAMPED_STOP 或 HOLD_POSE")
        if int(self.escalation_threshold) < 1:
            raise ValueError("escalation_threshold 必须 >= 1")
        if not math.isfinite(self.cooldown_ms) or self.cooldown_ms < 0.0:
            raise ValueError("cooldown_ms 必须为非负有限数")
        if int(self.hysteresis_clear_ticks) < 0:
            raise ValueError("hysteresis_clear_ticks 必须 >= 0")


@dataclass(frozen=True)
class ArbitrationDecision:
    """L1 闸门输出（GateVerdict）。action_out=None 仅表示 HALT。"""

    verdict: Verdict
    action_out: Optional[Tuple[float, ...]]
    triggers: Tuple[Trigger, ...] = ()
    margins: Mapping[str, float] = field(default_factory=dict)
    contract_version: str = CONTRACT_VERSION
    rule_id: str = "NONE"
    constraint_margin: float = 0.0
    state_age_ms: float = 0.0
    max_state_age_ms: float = 60.0
    consecutive_count: int = 0
    cooldown_ms: float = 500.0
    hysteresis_clear_ticks: int = 5
    escalation_flag: bool = False
    escalation_event: Optional[EscalationEvent] = None

    @property
    def can_dispatch(self) -> bool:
        # ALLOW / CLAMP / FALLBACK all carry action_out for execution;
        # HALT is the only verdict that forbids dispatch and engages halt_mode.
        return self.verdict in (Verdict.ALLOW, Verdict.CLAMP, Verdict.FALLBACK)

    def trigger_codes(self) -> Tuple[str, ...]:
        return tuple(t.code for t in self.triggers)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "verdict": self.verdict.value,
            "action_out": None if self.action_out is None else list(self.action_out),
            "triggers": [
                {"code": t.code, "detail": t.detail, "rule_id": t.rule_id} for t in self.triggers
            ],
            "margins": {str(k): float(v) for k, v in self.margins.items()},
            "rule_id": self.rule_id,
            "constraint_margin": float(self.constraint_margin),
            "state_age_ms": float(self.state_age_ms),
            "max_state_age_ms": float(self.max_state_age_ms),
            "consecutive_count": int(self.consecutive_count),
            "cooldown_ms": float(self.cooldown_ms),
            "hysteresis_clear_ticks": int(self.hysteresis_clear_ticks),
            "escalation_flag": bool(self.escalation_flag),
            "escalation_event": (
                None if self.escalation_event is None else self.escalation_event.to_dict()
            ),
            "can_dispatch": self.can_dispatch,
        }


# Protocol alias: GateVerdict is the public name of ArbitrationDecision.
GateVerdict = ArbitrationDecision


@dataclass(frozen=True)
class Pose2D:
    x: float = 0.0
    y: float = 0.0
    yaw_deg: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {"x": float(self.x), "y": float(self.y), "yaw_deg": float(self.yaw_deg)}


@dataclass(frozen=True)
class RectGeofence:
    xmin: float
    xmax: float
    ymin: float
    ymax: float

    def to_dict(self) -> Dict[str, float]:
        return {
            "xmin": float(self.xmin),
            "xmax": float(self.xmax),
            "ymin": float(self.ymin),
            "ymax": float(self.ymax),
        }


@dataclass(frozen=True)
class CircleObstacle:
    x: float
    y: float
    radius_m: float

    def to_dict(self) -> Dict[str, float]:
        return {"x": float(self.x), "y": float(self.y), "radius_m": float(self.radius_m)}


@dataclass(frozen=True)
class MissionStep:
    id: str
    skill: str
    distance_m: Optional[float] = None
    angle_deg: Optional[float] = None
    target: Optional[Pose2D] = None
    duration_s: Optional[float] = None
    vx_max_mps: Optional[float] = None
    wz_max_degps: Optional[float] = None
    tol_distance_m: float = 0.10
    tol_angle_deg: float = 5.0
    timeout_s: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "id": self.id,
            "skill": self.skill,
            "tol_distance_m": float(self.tol_distance_m),
            "tol_angle_deg": float(self.tol_angle_deg),
        }
        if self.distance_m is not None:
            payload["distance_m"] = float(self.distance_m)
        if self.angle_deg is not None:
            payload["angle_deg"] = float(self.angle_deg)
        if self.target is not None:
            payload["target"] = self.target.to_dict()
        if self.duration_s is not None:
            payload["duration_s"] = float(self.duration_s)
        if self.vx_max_mps is not None:
            payload["vx_max_mps"] = float(self.vx_max_mps)
        if self.wz_max_degps is not None:
            payload["wz_max_degps"] = float(self.wz_max_degps)
        if self.timeout_s is not None:
            payload["timeout_s"] = float(self.timeout_s)
        return payload


@dataclass(frozen=True)
class MissionConstraints:
    geofence: Optional[RectGeofence] = None
    obstacles: Tuple[CircleObstacle, ...] = ()
    max_total_distance_m: float = 20.0
    max_duration_s: float = 120.0
    required_final_stop: bool = True
    allow_replan: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "obstacles", tuple(self.obstacles))

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "obstacles": [o.to_dict() for o in self.obstacles],
            "max_total_distance_m": float(self.max_total_distance_m),
            "max_duration_s": float(self.max_duration_s),
            "required_final_stop": bool(self.required_final_stop),
            "allow_replan": bool(self.allow_replan),
        }
        if self.geofence is not None:
            payload["geofence"] = self.geofence.to_dict()
        return payload


@dataclass(frozen=True)
class MissionIR:
    mission_id: str
    contract_version: str = CONTRACT_VERSION
    robot_id: str = "go2_sim"
    frame: str = "odom"
    initial_pose: Pose2D = field(default_factory=Pose2D)
    steps: Tuple[MissionStep, ...] = ()
    constraints: MissionConstraints = field(default_factory=MissionConstraints)

    def __post_init__(self) -> None:
        object.__setattr__(self, "steps", tuple(self.steps))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "mission_id": self.mission_id,
            "robot_id": self.robot_id,
            "frame": self.frame,
            "initial_pose": self.initial_pose.to_dict(),
            "steps": [s.to_dict() for s in self.steps],
            "constraints": self.constraints.to_dict(),
        }


@dataclass(frozen=True)
class GroundedStep:
    index: int
    source_id: str
    skill: str
    start_pose: Pose2D
    end_pose: Pose2D
    distance_m: float = 0.0
    angle_deg: float = 0.0
    duration_s: float = 0.0
    vx_used_mps: Optional[float] = None
    wz_used_degps: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": int(self.index),
            "source_id": self.source_id,
            "skill": self.skill,
            "start_pose": self.start_pose.to_dict(),
            "end_pose": self.end_pose.to_dict(),
            "distance_m": float(self.distance_m),
            "angle_deg": float(self.angle_deg),
            "duration_s": float(self.duration_s),
            "vx_used_mps": self.vx_used_mps,
            "wz_used_degps": self.wz_used_degps,
        }


@dataclass(frozen=True)
class GroundedPlan:
    mission_id: str
    verdict: str
    reason_codes: Tuple[str, ...] = ()
    steps: Tuple[GroundedStep, ...] = ()
    total_distance_m: float = 0.0
    total_duration_s: float = 0.0
    end_pose: Pose2D = field(default_factory=Pose2D)
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "reason_codes", tuple(self.reason_codes))
        object.__setattr__(self, "steps", tuple(self.steps))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "mission_id": self.mission_id,
            "verdict": self.verdict,
            "reason_codes": list(self.reason_codes),
            "steps": [s.to_dict() for s in self.steps],
            "total_distance_m": float(self.total_distance_m),
            "total_duration_s": float(self.total_duration_s),
            "end_pose": self.end_pose.to_dict(),
        }


def is_finite_tuple(values: Tuple[float, ...]) -> bool:
    return all(math.isfinite(v) for v in values)