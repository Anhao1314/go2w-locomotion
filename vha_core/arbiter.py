"""L1 动作仲裁门（VAL）参考实现。

语义：Proposal → (Contract=limits, State) → Verdict → {ALLOW|CLAMP|FALLBACK|HALT}。
实现是确定性的，不依赖仿真器/训练框架；用于契约单测与后续闭环接入的对照实现。

注意：这是 contract-level 参考实现，不包含 RNID 逆动力学、完整 Go2 支撑多边形生成，
也尚未接入 MuJoCo/Isaac；阈值默认值不是仓库实测标定值。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .contracts import (
    CONTRACT_VERSION,
    ActionProposal,
    ArbitrationDecision,
    EscalationEvent,
    RobotState,
    SafetyLimits,
    Trigger,
    Verdict,
    is_finite_tuple,
    worse,
)
from .geometry import signed_distance_to_polygon


_MARGIN_KEYS = ("tilt_margin_rad", "com_support_margin_remaining_m", "state_age_margin_norm")


def _min_constraint_margin(margins: Dict[str, float]) -> float:
    values: List[float] = []
    for key, value in margins.items():
        if key in _MARGIN_KEYS or key.startswith("friction_margin_") or key == "torque_margin_min":
            if math.isfinite(value):
                values.append(float(value))
    return min(values) if values else 0.0


def _suggested_action(verdict: Verdict) -> str:
    if verdict is Verdict.HALT:
        return "HOLD_AND_ASK"
    if verdict is Verdict.FALLBACK:
        return "REPLAN"
    if verdict is Verdict.CLAMP:
        return "PHASE_ROLLBACK"
    return "NONE"


class Arbiter:
    """确定性 L1 仲裁门（可选 stateful 升级/滞回模式）。"""

    def __init__(self, limits: SafetyLimits, *, stateful: bool = False) -> None:
        self._limits = limits
        n = len(limits.joint_lower)
        if n == 0:
            raise ValueError("joint_lower 不能为空")
        if len(limits.joint_upper) != n:
            raise ValueError("joint_lower 与 joint_upper 长度不一致")
        for lo, hi in zip(limits.joint_lower, limits.joint_upper):
            if not (math.isfinite(lo) and math.isfinite(hi)):
                raise ValueError("关节限位必须是有限数")
            if lo > hi:
                raise ValueError("关节下限不能大于上限")
        if not (math.isfinite(limits.max_tilt_rad) and limits.max_tilt_rad > 0):
            raise ValueError("max_tilt_rad 必须为正有限数")
        if not (math.isfinite(limits.com_margin_m) and limits.com_margin_m >= 0):
            raise ValueError("com_margin_m 必须为非负有限数")
        if not (math.isfinite(limits.friction_mu) and limits.friction_mu > 0):
            raise ValueError("friction_mu 必须为正有限数")
        if limits.torque_limits:
            if len(limits.torque_limits) != n:
                raise ValueError("torque_limits 长度必须与关节数一致")
            if any((not math.isfinite(x)) or x <= 0 for x in limits.torque_limits):
                raise ValueError("torque_limits 必须为正有限数")
        if limits.fallback_action is not None and len(limits.fallback_action) != n:
            raise ValueError("fallback_action 长度必须与关节数一致")
        self._stateful = bool(stateful)
        self.reset()

    @property
    def limits(self) -> SafetyLimits:
        return self._limits

    def reset(self) -> None:
        """清空 stateful 升级/滞回状态（每个 episode 开始前调用）。"""
        self._prev_verdict = Verdict.ALLOW
        self._consecutive_count = 0
        self._clean_ticks = 0
        self._last_escalation_ms: Optional[float] = None
        self._last_rule_id = "NONE"

    def _make_decision(
        self,
        raw_verdict: Verdict,
        raw_action: Optional[Tuple[float, ...]],
        triggers: List[Trigger],
        margins: Dict[str, float],
        proposal: ActionProposal,
        state: RobotState,
    ) -> ArbitrationDecision:
        limits = self._limits
        raw_severity = {
            Verdict.ALLOW: 0,
            Verdict.CLAMP: 1,
            Verdict.FALLBACK: 2,
            Verdict.HALT: 3,
        }[raw_verdict]

        final_verdict = raw_verdict
        final_action = raw_action

        if self._stateful:
            if raw_severity >= 1:
                self._consecutive_count += 1
                self._clean_ticks = 0
            else:
                self._consecutive_count = 0
                if self._prev_verdict is Verdict.FALLBACK:
                    self._clean_ticks += 1
                else:
                    self._clean_ticks = 0

            if (
                self._prev_verdict is Verdict.FALLBACK
                and raw_verdict in (Verdict.ALLOW, Verdict.CLAMP)
                and self._clean_ticks < limits.hysteresis_clear_ticks
            ):
                final_verdict = Verdict.FALLBACK
                final_action = (
                    limits.fallback_action
                    if limits.fallback_action is not None
                    else state.joint_positions
                )
                if not any(t.code == "HYSTERESIS_HOLD" for t in triggers):
                    triggers.append(
                        Trigger(
                            "HYSTERESIS_HOLD",
                            f"clean_ticks={self._clean_ticks} < "
                            f"hysteresis_clear_ticks={limits.hysteresis_clear_ticks}",
                        )
                    )
            consecutive_count = self._consecutive_count
        else:
            consecutive_count = 1 if raw_severity >= 1 else 0

        if raw_verdict is Verdict.HALT:
            final_action = None
        elif final_verdict is Verdict.HALT:
            final_action = None

        if triggers:
            rule_id = triggers[0].rule_id
            self._last_rule_id = rule_id
        else:
            rule_id = self._last_rule_id if self._stateful else "NONE"

        constraint_margin = _min_constraint_margin(margins)
        state_age_ms = float(state.state_age_ms)

        escalation_flag = False
        escalation_event: Optional[EscalationEvent] = None
        if self._stateful and consecutive_count >= limits.escalation_threshold:
            now_ms = (
                float(state.state_timestamp_ms)
                if state.state_timestamp_ms > 0.0
                else float(proposal.step) * 20.0
            )
            in_cooldown = (
                self._last_escalation_ms is not None
                and (now_ms - self._last_escalation_ms) < limits.cooldown_ms
            )
            if not in_cooldown:
                escalation_flag = True
                escalation_event = EscalationEvent(
                    contract_version=CONTRACT_VERSION,
                    source_layer="L1",
                    rule_id=rule_id,
                    verdict=final_verdict,
                    consecutive_count=consecutive_count,
                    state_age_ms=state_age_ms,
                    margin_snapshot=dict(margins),
                    suggested_action=_suggested_action(final_verdict),
                    step=int(proposal.step),
                )
                self._last_escalation_ms = now_ms

        self._prev_verdict = final_verdict

        return ArbitrationDecision(
            verdict=final_verdict,
            action_out=final_action,
            triggers=tuple(triggers),
            margins=dict(margins),
            contract_version=CONTRACT_VERSION,
            rule_id=rule_id,
            constraint_margin=float(constraint_margin),
            state_age_ms=state_age_ms,
            max_state_age_ms=float(limits.max_state_age_ms),
            consecutive_count=int(consecutive_count),
            cooldown_ms=float(limits.cooldown_ms),
            hysteresis_clear_ticks=int(limits.hysteresis_clear_ticks),
            escalation_flag=bool(escalation_flag),
            escalation_event=escalation_event,
        )

    def arbitrate(self, proposal: ActionProposal, state: RobotState) -> ArbitrationDecision:
        limits = self._limits
        n = len(limits.joint_lower)

        # ---- 形状与有限性（结构错误直接抛出；运行时非有限值按 HALT 处理）----
        if len(proposal.action) != n:
            raise ValueError(f"动作维度 {len(proposal.action)} != 关节数 {n}")
        if len(state.joint_positions) != n:
            raise ValueError(f"joint_positions 维度 {len(state.joint_positions)} != 关节数 {n}")
        if limits.torque_limits and state.estimated_torques and len(state.estimated_torques) != n:
            raise ValueError(
                f"estimated_torques 维度 {len(state.estimated_torques)} != 关节数 {n}"
            )

        triggers: List[Trigger] = []
        margins: Dict[str, float] = {}

        # ---- 1. 摔倒 / 姿态安全（HALT 级）----
        if state.fall_detected:
            triggers.append(Trigger("FALL_DETECTED", "state.fall_detected=True"))
            return self._make_decision(Verdict.HALT, None, triggers, margins, proposal, state)

        state_finite = (
            is_finite_tuple(state.joint_positions)
            and math.isfinite(state.base_roll_rad)
            and math.isfinite(state.base_pitch_rad)
            and is_finite_tuple(state.estimated_torques)
            and all(math.isfinite(n_) and math.isfinite(t_) for n_, t_ in state.contact_forces)
            and (state.com_xy is None or all(math.isfinite(v) for v in state.com_xy))
            and (
                state.support_polygon is None
                or all(math.isfinite(x) and math.isfinite(y) for x, y in state.support_polygon)
            )
        )
        if not is_finite_tuple(proposal.action) or not state_finite:
            triggers.append(Trigger("NON_FINITE_INPUT", "null/nan/inf 出现在动作或状态中"))
            return self._make_decision(Verdict.HALT, None, triggers, margins, proposal, state)

        # ---- 2. 状态新鲜度（HALT 级，跳过 CLAMP）----
        age = float(state.state_age_ms)
        margins["state_age_margin_ms"] = limits.max_state_age_ms - age
        margins["state_age_margin_norm"] = (limits.max_state_age_ms - age) / limits.max_state_age_ms
        if age > limits.max_state_age_ms:
            triggers.append(
                Trigger(
                    "STATE_STALE",
                    f"state_age_ms={age:.3f} > max_state_age_ms={limits.max_state_age_ms:.3f}",
                )
            )
            return self._make_decision(Verdict.HALT, None, triggers, margins, proposal, state)

        worst = Verdict.ALLOW

        # ---- 3. 姿态倾角（HALT 级）----
        tilt = max(abs(state.base_roll_rad), abs(state.base_pitch_rad))
        margins["tilt_margin_rad"] = limits.max_tilt_rad - tilt
        if tilt > limits.max_tilt_rad:
            triggers.append(
                Trigger(
                    "TILT_LIMIT",
                    f"max(|roll|,|pitch|)={tilt:.4f} rad > {limits.max_tilt_rad:.4f}",
                )
            )
            worst = worse(worst, Verdict.HALT)

        # ---- 4. CoM / 支撑多边形（FALLBACK 级）----
        if state.support_polygon is not None and state.com_xy is not None:
            d = signed_distance_to_polygon(state.com_xy, state.support_polygon)
            margins["com_support_distance_m"] = d
            margins["com_support_margin_remaining_m"] = d - limits.com_margin_m
            if d < 0.0:
                triggers.append(
                    Trigger("COM_OUTSIDE_SUPPORT", f"CoM 到支撑多边形距离 {d:.4f} m < 0")
                )
                worst = worse(worst, Verdict.FALLBACK)
            elif d < limits.com_margin_m:
                triggers.append(
                    Trigger(
                        "COM_MARGIN_LOW",
                        f"CoM 余量 {d:.4f} m < 要求 {limits.com_margin_m:.4f} m",
                    )
                )
                worst = worse(worst, Verdict.FALLBACK)

        # ---- 5. 摩擦锥（FALLBACK 级）----
        for idx, (normal, tangent) in enumerate(state.contact_forces):
            if normal <= 0.0:
                continue
            ratio = abs(tangent) / normal
            margins[f"friction_margin_{idx}"] = limits.friction_mu - ratio
            if ratio > limits.friction_mu:
                triggers.append(
                    Trigger(
                        "FRICTION_CONE",
                        f"contact[{idx}] |t|/n={ratio:.4f} > mu={limits.friction_mu:.4f}",
                    )
                )
                worst = worse(worst, Verdict.FALLBACK)

        # ---- 6. 估计力矩（FALLBACK 级；参考实现不做力矩重分配）----
        if limits.torque_limits and state.estimated_torques:
            max_util = 0.0
            for idx, (tau, lim) in enumerate(zip(state.estimated_torques, limits.torque_limits)):
                util = abs(tau) / lim
                max_util = max(max_util, util)
                if util > 1.0:
                    triggers.append(
                        Trigger(
                            "TORQUE_LIMIT",
                            f"joint[{idx}] |tau|={abs(tau):.3f} > limit={lim:.3f}",
                        )
                    )
                    worst = worse(worst, Verdict.FALLBACK)
            margins["torque_utilization_max"] = max_util
            margins["torque_margin_min"] = 1.0 - max_util

        # ---- 7. 关节限位/变化率夹紧（CLAMP 级；硬限位先于 slew）----
        clamped: List[float] = []
        clamp_hit = False
        slew_hit = False
        for idx, (a, lo, hi, current) in enumerate(
            zip(
                proposal.action,
                limits.joint_lower,
                limits.joint_upper,
                state.joint_positions,
            )
        ):
            target = a
            if a < lo:
                target = lo
                clamp_hit = True
                triggers.append(Trigger("JOINT_LIMIT_CLAMP", f"joint[{idx}] {a:.4f} < {lo:.4f}"))
            elif a > hi:
                target = hi
                clamp_hit = True
                triggers.append(Trigger("JOINT_LIMIT_CLAMP", f"joint[{idx}] {a:.4f} > {hi:.4f}"))

            if limits.clamp_max_delta_rad is not None:
                max_delta = limits.clamp_max_delta_rad
                slew_target = min(max(target, current - max_delta), current + max_delta)
                if abs(slew_target - target) > 1e-12:
                    slew_hit = True
                    triggers.append(
                        Trigger(
                            "JOINT_SLEW_CLAMP",
                            f"joint[{idx}] delta={slew_target - current:+.4f} rad "
                            f"clamped to +/-{max_delta:.4f}",
                        )
                    )
                target = min(max(slew_target, lo), hi)

            clamped.append(target)

        if clamp_hit or slew_hit:
            worst = worse(worst, Verdict.CLAMP)

        # ---- 8. 输出动作 ----
        if worst is Verdict.HALT:
            action_out: Optional[Tuple[float, ...]] = None
        elif worst is Verdict.FALLBACK:
            if limits.fallback_action is not None:
                action_out = limits.fallback_action
            else:
                # 参考语义：保持当前关节位置（非最终策略）。
                action_out = state.joint_positions
        else:
            action_out = tuple(clamped)

        return self._make_decision(worst, action_out, triggers, margins, proposal, state)