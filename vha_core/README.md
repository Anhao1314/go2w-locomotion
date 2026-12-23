# vha_core（v0.1.0 参考实现）

**契约门控的可验证分层具身架构（工作名 VHA）——L1 动作仲裁门（VAL）的最小可运行参考实现。**

零第三方依赖 ｜ Python ≥3.9 ｜ 仅标准库 ｜ MIT（随主仓）

> 一句话：任何 L2 策略/阶段机提出的动作只是 Proposal；`Arbiter` 用确定性检查给出
> `ALLOW / CLAMP / FALLBACK / HALT` 四态裁决，`HALT` 时禁止下发（`action_out=None`）。

**边界**：这是 contract-level 参考实现，不包含 RNID 逆动力学、完整 Go2 支撑多边形生成、C++ 状态机/pybind，
也**尚未接入 MuJoCo / Isaac 闭环**。默认阈值不是仓库实测标定值。

## 1. 包含什么

| 文件 | 内容 |
|---|---|
| `contracts.py` | `Verdict`、`Trigger`、`EscalationEvent`、`ActionProposal`、`RobotState`、`SafetyLimits`、`GateVerdict`（`ArbitrationDecision`）、`MissionIR`/`GroundedPlan` |
| `geometry.py` | 点到多边形的带符号距离（支撑多边形判定） |
| `arbiter.py` | 确定性 `Arbiter.arbitrate(proposal, state)`：摔倒/姿态 → CoM/支撑 → 摩擦锥 → 力矩 → 关节夹紧 |
| `trace.py` | `TraceRecorder`：把裁决记成 JSONL 可序列化的统一 Trace（含 contract_version/git/onnx/seed 字段） |
| `mission_gate.py` | 最小 L3 静态门：`MissionGate.validate(MissionIR) -> GroundedPlan`（仅 ACCEPT/REJECT） |
| `tests/` | 纯标准库单测（四态裁决、严重度、几何、Trace、确定性；主仓另见 `tests/test_vha_contract_v1.py`） |

## 2. 快速开始

```bash
# 在仓库根（或本包上级目录）
python3 -m unittest discover -s vha_core/tests -t .
python3 -m vha_core
```

输出示例：

```text
nominal      -> ALLOW    dispatch=True  triggers=()
joint clamp  -> CLAMP    dispatch=True  triggers=('JOINT_LIMIT_CLAMP',)
com outside  -> FALLBACK dispatch=True  triggers=('COM_OUTSIDE_SUPPORT',)
tilt halt    -> HALT     dispatch=False triggers=('TILT_LIMIT',)
```

## 3. 最小用法

```python
from vha_core import ActionProposal, Arbiter, RobotState, SafetyLimits

limits = SafetyLimits(
    joint_lower=(-1.0,) * 12,
    joint_upper=(1.0,) * 12,
    max_tilt_rad=0.6,
    com_margin_m=0.02,
    friction_mu=0.4,
    fallback_action=(0.0,) * 12,
)
arbiter = Arbiter(limits)

state = RobotState(
    joint_positions=(0.0,) * 12,
    com_xy=(0.0, 0.0),
    support_polygon=((-0.3, -0.1), (0.3, -0.1), (0.3, 0.1), (-0.3, 0.1)),
)
decision = arbiter.arbitrate(ActionProposal((1.5,) + (0.0,) * 11, "s1_policy", step=42), state)
assert decision.verdict.value == "CLAMP"
assert decision.action_out == (1.0,) + (0.0,) * 11
```

## 4. 检查顺序与严重度

严重度：`HALT > FALLBACK > CLAMP > ALLOW`（取所有命中检查中最严重者；所有 trigger 与 margin 均保留）。

1. `fall_detected` → `HALT`（`FALL_DETECTED`）
2. 动作/状态含非有限值 → `HALT`（`NON_FINITE_INPUT`）
3. 姿态倾角超阈 → `HALT`（`TILT_LIMIT`）
4. CoM 在支撑多边形外 → `FALLBACK`（`COM_OUTSIDE_SUPPORT`）；余量不足 → `FALLBACK`（`COM_MARGIN_LOW`）
5. 接触力摩擦锥违反 `|t| > μ·n` → `FALLBACK`（`FRICTION_CONE`）
6. 估计力矩超限 → `FALLBACK`（`TORQUE_LIMIT`）
7. 关节位置越界 → 夹紧到 `[lower, upper]` → `CLAMP`（`JOINT_LIMIT_CLAMP`）
8. 否则 `ALLOW`

`FALLBACK` 动作：优先 `SafetyLimits.fallback_action`，否则保持当前 `joint_positions`（参考语义）；`can_dispatch=True`。
`HALT`：`action_out=None`，`can_dispatch=False`；物理执行器必须使用锁定的 `halt_mode`（默认 `DAMPED_STOP`，可选 `HOLD_POSE`，禁止 `ZERO_TORQUE`）。

新鲜度：`RobotState.state_age_ms > SafetyLimits.max_state_age_ms` 时跳过 CLAMP，直接 `HALT`（`STATE_STALE`）。
连续严重度 >= CLAMP 达到 `escalation_threshold` 且不在 `cooldown_ms` 内时发出 `EscalationEvent`；`FALLBACK` 需连续 `hysteresis_clear_ticks` 个干净 tick 才降级。

## 5. 与主仓的关系

- 设计依据：`docs/ARCHITECTURE_V3.md`（元模式与分层栈）、`docs/ARCHITECTURE_V2.md`（L1 VAL 原始设计细节）。
- 下一步（Windows/仿真阶段）：`vha_core` ↔ MuJoCo 闭环适配器、C++ 同语义实现与 pybind、RNID 与真实支撑多边形、
  Evidence JSON 增加 `checkpoint_sha256/git_commit/eval_seed_set`。
- 状态：已在本机通过全部单测（2026-12-23），已入库主仓 `vha_core/`。