from __future__ import annotations

import math
import unittest

from vha_core import ActionProposal, Arbiter, RobotState, SafetyLimits, Verdict
from vha_core.geometry import signed_distance_to_polygon

POLYGON = ((-0.3, -0.1), (0.3, -0.1), (0.3, 0.1), (-0.3, 0.1))


def make_limits(with_fallback: bool = True) -> SafetyLimits:
    return SafetyLimits(
        joint_lower=(-1.0,) * 12,
        joint_upper=(1.0,) * 12,
        max_tilt_rad=0.6,
        com_margin_m=0.02,
        friction_mu=0.4,
        torque_limits=(50.0,) * 12,
        fallback_action=(0.2,) * 12 if with_fallback else None,
    )


def make_state(**kwargs) -> RobotState:
    base = dict(joint_positions=(0.0,) * 12)
    base.update(kwargs)
    return RobotState(**base)


class ArbiterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.arbiter = Arbiter(make_limits())

    def test_allow(self) -> None:
        action = (0.1,) * 12
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), make_state())
        self.assertIs(d.verdict, Verdict.ALLOW)
        self.assertTrue(d.can_dispatch)
        self.assertEqual(d.action_out, action)
        self.assertEqual(d.trigger_codes(), ())
        self.assertIn("tilt_margin_rad", d.margins)

    def test_clamp_high(self) -> None:
        action = (1.5,) + (0.0,) * 11
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), make_state())
        self.assertIs(d.verdict, Verdict.CLAMP)
        self.assertTrue(d.can_dispatch)
        self.assertEqual(d.action_out, (1.0,) + (0.0,) * 11)
        self.assertIn("JOINT_LIMIT_CLAMP", d.trigger_codes())

    def test_clamp_low(self) -> None:
        action = (-2.0,) + (0.0,) * 11
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), make_state())
        self.assertIs(d.verdict, Verdict.CLAMP)
        self.assertEqual(d.action_out, (-1.0,) + (0.0,) * 11)

    def test_fallback_com_outside(self) -> None:
        state = make_state(com_xy=(0.6, 0.0), support_polygon=POLYGON)
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertFalse(d.can_dispatch)
        self.assertEqual(d.action_out, (0.2,) * 12)
        self.assertIn("COM_OUTSIDE_SUPPORT", d.trigger_codes())
        self.assertLess(d.margins["com_support_distance_m"], 0.0)

    def test_fallback_com_margin_low(self) -> None:
        state = make_state(com_xy=(0.29, 0.0), support_polygon=POLYGON)
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertIn("COM_MARGIN_LOW", d.trigger_codes())

    def test_friction_cone_violation(self) -> None:
        state = make_state(contact_forces=((100.0, 45.0),))
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertIn("FRICTION_CONE", d.trigger_codes())
        self.assertAlmostEqual(d.margins["friction_margin_0"], -0.05)

    def test_friction_within_limit(self) -> None:
        state = make_state(contact_forces=((100.0, 10.0),))
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.ALLOW)

    def test_fallback_torque(self) -> None:
        torques = (60.0,) + (0.0,) * 11
        state = make_state(estimated_torques=torques)
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertIn("TORQUE_LIMIT", d.trigger_codes())
        self.assertAlmostEqual(d.margins["torque_utilization_max"], 1.2)

    def test_halt_tilt(self) -> None:
        state = make_state(base_roll_rad=0.61)
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.HALT)
        self.assertFalse(d.can_dispatch)
        self.assertIsNone(d.action_out)
        self.assertIn("TILT_LIMIT", d.trigger_codes())

    def test_halt_fall(self) -> None:
        state = make_state(fall_detected=True)
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.HALT)
        self.assertEqual(d.trigger_codes(), ("FALL_DETECTED",))

    def test_halt_beats_clamp(self) -> None:
        state = make_state(base_pitch_rad=0.9)
        action = (1.5,) + (0.0,) * 11
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), state)
        self.assertIs(d.verdict, Verdict.HALT)
        self.assertIsNone(d.action_out)
        self.assertIn("TILT_LIMIT", d.trigger_codes())
        self.assertIn("JOINT_LIMIT_CLAMP", d.trigger_codes())

    def test_fallback_beats_clamp(self) -> None:
        state = make_state(com_xy=(0.6, 0.0), support_polygon=POLYGON)
        action = (1.5,) + (0.0,) * 11
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertEqual(d.action_out, (0.2,) * 12)
        self.assertIn("COM_OUTSIDE_SUPPORT", d.trigger_codes())
        self.assertIn("JOINT_LIMIT_CLAMP", d.trigger_codes())

    def test_non_finite_action(self) -> None:
        action = (float("nan"),) + (0.0,) * 11
        d = self.arbiter.arbitrate(ActionProposal(action, "test"), make_state())
        self.assertIs(d.verdict, Verdict.HALT)
        self.assertIn("NON_FINITE_INPUT", d.trigger_codes())

    def test_no_com_no_support_skips(self) -> None:
        d = self.arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), make_state())
        self.assertIs(d.verdict, Verdict.ALLOW)
        self.assertNotIn("com_support_distance_m", d.margins)

    def test_default_fallback_holds_position(self) -> None:
        arbiter = Arbiter(make_limits(with_fallback=False))
        state = make_state(joint_positions=(0.1,) * 12, com_xy=(0.6, 0.0), support_polygon=POLYGON)
        d = arbiter.arbitrate(ActionProposal((0.0,) * 12, "test"), state)
        self.assertIs(d.verdict, Verdict.FALLBACK)
        self.assertEqual(d.action_out, (0.1,) * 12)

    def test_shape_mismatch_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.arbiter.arbitrate(ActionProposal((0.0,) * 11, "test"), make_state())

    def test_deterministic(self) -> None:
        proposal = ActionProposal((0.5,) * 12, "test")
        state = make_state(base_roll_rad=0.1)
        self.assertEqual(
            self.arbiter.arbitrate(proposal, state),
            self.arbiter.arbitrate(proposal, state),
        )


class GeometryTests(unittest.TestCase):
    def test_inside_distance(self) -> None:
        self.assertAlmostEqual(signed_distance_to_polygon((0.0, 0.0), POLYGON), 0.1)

    def test_outside_distance(self) -> None:
        self.assertAlmostEqual(signed_distance_to_polygon((0.6, 0.0), POLYGON), -0.3)

    def test_corner_distance(self) -> None:
        self.assertAlmostEqual(
            signed_distance_to_polygon((0.4, 0.2), POLYGON), -math.hypot(0.1, 0.1)
        )

    def test_invalid_polygon(self) -> None:
        with self.assertRaises(ValueError):
            signed_distance_to_polygon((0.0, 0.0), ((0.0, 0.0), (1.0, 1.0)))


if __name__ == "__main__":
    unittest.main()