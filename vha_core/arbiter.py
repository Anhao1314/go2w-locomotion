"""L1 动作仲裁门（VAL）参考实现。

语义：Proposal → (Contract=limits, State) → Verdict → {ALLOW|CLAMP|FALLBACK|HALT}。
实现是确定性的，不依赖仿真器/训练框架；用于契约单测与后续闭环接入的对照实现。

注意：这是 contract-level 参考实现，不包含 RNID 逆动力学、完整 Go2 支撑多边形生成，
也尚未接入 MuJoCo/Isaac；阈值默认值不是仓库实测标定值。
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .contracts import (
    ActionProposal,
    ArbitrationDecision,
    RobotState,
    SafetyLimits,
    Trigger,
    Verdict,
    is_finite_tuple,
    worse,
)
from .geometry import signed_distance_to_polygon


class Arbiter:
    """确定性 L1 仲裁门。"""

    def __init__(self, limits: SafetyLimits) -> None:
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

    @property
    def limits(self) -> SafetyLimits:
        return self._limits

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
        margins = {}

        # ---- 1. 摔倒 / 姿态安全（HALT 级）----
        if state.fall_detected:
            triggers.append(Trigger("FALL_DETECTED", "state.fall_detected=True"))
            return ArbitrationDecision(Verdict.HALT, None, tuple(triggers), margins)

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
            return ArbitrationDecision(Verdict.HALT, None, tuple(triggers), margins)

        worst = Verdict.ALLOW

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

        # ---- 2. CoM / 支撑多边形（FALLBACK 级）----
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

        # ---- 3. 摩擦锥（FALLBACK 级）----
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

        # ---- 4. 估计力矩（FALLBACK 级；参考实现不做力矩重分配）----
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

        # ---- 5. 关节限位夹紧（CLAMP 级）----
        clamped: List[float] = []
        clamp_hit = False
        for idx, (a, lo, hi) in enumerate(
            zip(proposal.action, limits.joint_lower, limits.joint_upper)
        ):
            if a < lo:
                clamped.append(lo)
                clamp_hit = True
                triggers.append(Trigger("JOINT_LIMIT_CLAMP", f"joint[{idx}] {a:.4f} < {lo:.4f}"))
            elif a > hi:
                clamped.append(hi)
                clamp_hit = True
                triggers.append(Trigger("JOINT_LIMIT_CLAMP", f"joint[{idx}] {a:.4f} > {hi:.4f}"))
            else:
                clamped.append(a)
        if clamp_hit:
            worst = worse(worst, Verdict.CLAMP)

        # ---- 6. 输出动作 ----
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

        return ArbitrationDecision(
            verdict=worst,
            action_out=action_out,
            triggers=tuple(triggers),
            margins=dict(margins),
        )