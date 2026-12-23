"""vha_core：契约门控的可验证分层具身架构（工作名 VHA）的 L1 参考实现。

零第三方依赖；纯函数仲裁门 + Trace 记录。详见 README.md 与 docs/ARCHITECTURE_V3.md。
"""

from .arbiter import Arbiter
from .contracts import (
    CONTRACT_VERSION,
    ActionProposal,
    ArbitrationDecision,
    CircleObstacle,
    EscalationEvent,
    GateVerdict,
    GroundedPlan,
    GroundedStep,
    MissionConstraints,
    MissionIR,
    MissionStep,
    Pose2D,
    RectGeofence,
    RobotState,
    SafetyLimits,
    Trigger,
    Verdict,
)
from .mission_gate import MissionGate
from .trace import TraceRecord, TraceRecorder

__all__ = [
    "CONTRACT_VERSION",
    "ActionProposal",
    "Arbiter",
    "ArbitrationDecision",
    "CircleObstacle",
    "EscalationEvent",
    "GateVerdict",
    "GroundedPlan",
    "GroundedStep",
    "MissionConstraints",
    "MissionGate",
    "MissionIR",
    "MissionStep",
    "Pose2D",
    "RectGeofence",
    "RobotState",
    "SafetyLimits",
    "TraceRecord",
    "TraceRecorder",
    "Trigger",
    "Verdict",
]
__version__ = "0.1.0"