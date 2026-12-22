"""最小的 L1 仲裁门演示：四种裁决各跑一遍。"""

from . import ActionProposal, Arbiter, RobotState, SafetyLimits


def _limits() -> SafetyLimits:
    return SafetyLimits(
        joint_lower=(-1.0,) * 12,
        joint_upper=(1.0,) * 12,
        max_tilt_rad=0.6,
        com_margin_m=0.02,
        friction_mu=0.4,
        fallback_action=(0.0,) * 12,
    )


def main() -> None:
    arbiter = Arbiter(_limits())
    zero = (0.0,) * 12
    polygon = ((-0.3, -0.1), (0.3, -0.1), (0.3, 0.1), (-0.3, 0.1))

    cases = [
        ("nominal", ActionProposal(zero, "demo"), RobotState(zero)),
        ("joint clamp", ActionProposal((1.5,) + (0.0,) * 11, "demo"), RobotState(zero)),
        (
            "com outside",
            ActionProposal(zero, "demo"),
            RobotState(zero, com_xy=(0.6, 0.0), support_polygon=polygon),
        ),
        (
            "tilt halt",
            ActionProposal(zero, "demo"),
            RobotState(zero, base_roll_rad=0.9),
        ),
    ]
    for name, proposal, state in cases:
        decision = arbiter.arbitrate(proposal, state)
        print(
            f"{name:12s} -> {decision.verdict.value:8s} "
            f"dispatch={decision.can_dispatch} triggers={decision.trigger_codes()}"
        )


if __name__ == "__main__":
    main()