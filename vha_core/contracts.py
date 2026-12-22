"""契约与数据类型（VHA core, v0.1 参考实现）。

本模块只定义跨层契约的**最小公共词汇**：
- 提案（ActionProposal）;
- 状态（RobotState）;
- 安全包络（SafetyLimits）;
- 裁决（Verdict / ArbitrationDecision / Trigger）。

设计原则见 docs/ARCHITECTURE_V3.md：
提案无执行权；闸门是确定性纯函数；所有拒绝/夹紧必须给出机器可读的 reason code 与余量。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Mapping, Optional, Tuple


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

    def __post_init__(self) -> None:
        object.__setattr__(self, "joint_lower", tuple(float(x) for x in self.joint_lower))
        object.__setattr__(self, "joint_upper", tuple(float(x) for x in self.joint_upper))
        object.__setattr__(self, "torque_limits", tuple(float(x) for x in self.torque_limits))
        if self.fallback_action is not None:
            object.__setattr__(self, "fallback_action", tuple(float(x) for x in self.fallback_action))


@dataclass(frozen=True)
class ArbitrationDecision:
    """L1 闸门输出。action_out=None 表示禁止下发（HALT）。"""

    verdict: Verdict
    action_out: Optional[Tuple[float, ...]]
    triggers: Tuple[Trigger, ...] = ()
    margins: Mapping[str, float] = field(default_factory=dict)

    @property
    def can_dispatch(self) -> bool:
        return self.verdict in (Verdict.ALLOW, Verdict.CLAMP)

    def trigger_codes(self) -> Tuple[str, ...]:
        return tuple(t.code for t in self.triggers)


def is_finite_tuple(values: Tuple[float, ...]) -> bool:
    return all(math.isfinite(v) for v in values)