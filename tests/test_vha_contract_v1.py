from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping

import jsonschema
from jsonschema import Draft202012Validator

from vha_core import (
    CONTRACT_VERSION,
    ActionProposal,
    Arbiter,
    ArbitrationDecision,
    CircleObstacle,
    EscalationEvent,
    GateVerdict,
    GroundedPlan,
    MissionConstraints,
    MissionGate,
    MissionIR,
    MissionStep,
    Pose2D,
    RectGeofence,
    RobotState,
    SafetyLimits,
    TraceRecorder,
    Trigger,
    Verdict,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "vha_contract_v1.json"
GOLDEN_PATH = ROOT / "schemas" / "vha_contract_v1_golden.json"
POLYGON = ((-0.3, -0.1), (0.3, -0.1), (0.3, 0.1), (-0.3, 0.1))


def make_limits(**kwargs: Any) -> SafetyLimits:
    base: Dict[str, Any] = dict(
        joint_lower=(-1.0,) * 12,
        joint_upper=(1.0,) * 12,
        max_tilt_rad=0.6,
        com_margin_m=0.02,
        friction_mu=0.4,
        torque_limits=(50.0,) * 12,
        fallback_action=(0.2,) * 12,
    )
    base.update(kwargs)
    return SafetyLimits(**base)


def parse_mission(payload: Mapping[str, Any]) -> MissionIR:
    pose = Pose2D(**payload["initial_pose"])
    steps = tuple(
        MissionStep(
            id=s["id"],
            skill=s["skill"],
            **{
                k: v
                for k, v in s.items()
                if k not in {"id", "skill"} and k != "target"
            },
            target=Pose2D(**s["target"]) if "target" in s else None,
        )
        for s in payload["steps"]
    )
    c_raw = payload["constraints"]
    constraints = MissionConstraints(
        geofence=RectGeofence(**c_raw["geofence"]) if "geofence" in c_raw else None,
        obstacles=tuple(CircleObstacle(**o) for o in c_raw.get("obstacles", [])),
        max_total_distance_m=c_raw.get("max_total_distance_m", 20.0),
        max_duration_s=c_raw.get("max_duration_s", 120.0),
        required_final_stop=c_raw.get("required_final_stop", True),
        allow_replan=c_raw.get("allow_replan", True),
    )
    return MissionIR(
        mission_id=payload["mission_id"],
        contract_version=payload["contract_version"],
        robot_id=payload["robot_id"],
        frame=payload["frame"],
        initial_pose=pose,
        steps=steps,
        constraints=constraints,
    )


class ContractV1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        cls.validator_cls = Draft202012Validator

    def validate_def(self, def_name: str, instance: Mapping[str, Any]) -> None:
        wrapper = {
            "$schema": self.schema["$schema"],
            "$defs": self.schema["$defs"],
            "$ref": f"#/$defs/{def_name}",
        }
        self.validator_cls.check_schema(wrapper)
        self.validator_cls(wrapper).validate(instance)

    def assert_subset(self, actual: Any, expected: Any, path: str = "$") -> None:
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, f"{path}: expected dict")
            for key, val in expected.items():
                self.assertIn(key, actual, f"{path}: missing {key}")
                self.assert_subset(actual[key], val, f"{path}.{key}")
            return
        if isinstance(expected, list):
            self.assertIsInstance(actual, list, f"{path}: expected list")
            self.assertEqual(len(actual), len(expected), f"{path}: list length")
            for i, (a, e) in enumerate(zip(actual, expected)):
                self.assert_subset(a, e, f"{path}[{i}]")
            return
        if isinstance(expected, float):
            self.assertIsInstance(actual, (int, float), f"{path}: expected number")
            self.assertAlmostEqual(float(actual), expected, places=6, msg=path)
            return
        self.assertEqual(actual, expected, f"{path}: value mismatch")

    def test_schema_and_contract_version(self) -> None:
        self.assertEqual(CONTRACT_VERSION, "vha.contract/1.0")
        self.assertEqual(self.golden["contract_version"], CONTRACT_VERSION)
        self.assertIn("MissionIR", self.schema["$defs"])
        self.assertIn("GroundedPlan", self.schema["$defs"])
        self.assertIn("GateVerdict", self.schema["$defs"])
        self.assertIn("EscalationEvent", self.schema["$defs"])
        self.assertIs(GateVerdict, ArbitrationDecision)

    def test_mission_gate_golden_vectors(self) -> None:
        gate = MissionGate()
        for key in ("mission_accept", "mission_reject_overspeed", "mission_reject_deg_as_rad"):
            vector = self.golden[key]
            self.validate_def("MissionIR", vector["input"])
            mission = parse_mission(vector["input"])
            plan = gate.validate(mission)
            self.validate_def("GroundedPlan", plan.to_dict())
            self.assert_subset(plan.to_dict(), vector["expected"], key)

    def test_mission_gate_illegal_stage_order_and_unreachable(self) -> None:
        gate = MissionGate()
        illegal = MissionIR(
            mission_id="F2_illegal_stage_order",
            steps=(
                MissionStep(id="s1", skill="forward_distance", distance_m=0.5, vx_max_mps=0.5),
                MissionStep(id="s2", skill="stop"),
                MissionStep(id="s3", skill="turn_angle", angle_deg=90.0),
                MissionStep(id="s4", skill="stop"),
            ),
            constraints=MissionConstraints(required_final_stop=True),
        )
        plan = gate.validate(illegal)
        self.assertEqual(plan.verdict, "REJECT")
        self.assertIn("MOTION_AFTER_STOP", plan.reason_codes)

        unreachable = MissionIR(
            mission_id="F2_unreachable_geom",
            steps=(
                MissionStep(
                    id="s1",
                    skill="goto_waypoint",
                    target=Pose2D(x=100.0, y=0.0, yaw_deg=0.0),
                    vx_max_mps=0.5,
                ),
                MissionStep(id="s2", skill="stop"),
            ),
            constraints=MissionConstraints(
                geofence=RectGeofence(xmin=-5.0, xmax=5.0, ymin=-5.0, ymax=5.0),
                max_total_distance_m=20.0,
                required_final_stop=True,
            ),
        )
        plan2 = gate.validate(unreachable)
        self.assertEqual(plan2.verdict, "REJECT")
        self.assertIn("GEOFENCE_VIOLATION", plan2.reason_codes)
        self.assertIn("TOTAL_DISTANCE_LIMIT", plan2.reason_codes)

    def test_gate_verdict_golden_and_d1_dispatch(self) -> None:
        allow_vec = self.golden["gate_verdict_allow"]
        arbiter = Arbiter(make_limits())
        decision = arbiter.arbitrate(
            ActionProposal(tuple(allow_vec["input"]["action"]), "golden"),
            RobotState(tuple(allow_vec["input"]["joint_positions"])),
        )
        self.validate_def("GateVerdict", decision.to_dict())
        self.assert_subset(decision.to_dict(), allow_vec["expected"], "allow")

        fb_vec = self.golden["gate_verdict_fallback"]
        fb_state = RobotState(
            tuple(fb_vec["input"]["joint_positions"]),
            com_xy=tuple(fb_vec["input"]["com_xy"]),
            support_polygon=tuple(tuple(p) for p in fb_vec["input"]["support_polygon"]),
        )
        fb = arbiter.arbitrate(ActionProposal(tuple(fb_vec["input"]["action"]), "golden"), fb_state)
        self.validate_def("GateVerdict", fb.to_dict())
        self.assert_subset(fb.to_dict(), fb_vec["expected"], "fallback")
        self.assertTrue(fb.can_dispatch)

        halt = arbiter.arbitrate(
            ActionProposal((0.0,) * 12, "golden"),
            RobotState((0.0,) * 12, fall_detected=True),
        )
        self.assertIs(halt.verdict, Verdict.HALT)
        self.assertFalse(halt.can_dispatch)
        self.validate_def("GateVerdict", halt.to_dict())

        clamp = arbiter.arbitrate(
            ActionProposal((1.5,) + (0.0,) * 11, "golden"),
            RobotState((0.0,) * 12),
        )
        self.assertIs(clamp.verdict, Verdict.CLAMP)
        self.assertTrue(clamp.can_dispatch)

    def test_action_state_limits_schema_defs(self) -> None:
        proposal = ActionProposal((0.0,) * 12, "unit", step=1)
        self.validate_def(
            "ActionProposal",
            {
                "action": list(proposal.action),
                "source": proposal.source,
                "step": proposal.step,
                "assumptions": list(proposal.assumptions),
            },
        )
        state = RobotState((0.0,) * 12, state_age_ms=40.0, state_timestamp_ms=20.0)
        self.validate_def(
            "RobotState",
            {
                "joint_positions": list(state.joint_positions),
                "base_roll_rad": state.base_roll_rad,
                "base_pitch_rad": state.base_pitch_rad,
                "state_age_ms": state.state_age_ms,
                "state_timestamp_ms": state.state_timestamp_ms,
                "fall_detected": state.fall_detected,
                "contact_forces": [],
                "estimated_torques": [],
            },
        )
        limits = make_limits()
        self.validate_def(
            "SafetyLimits",
            {
                "joint_lower": list(limits.joint_lower),
                "joint_upper": list(limits.joint_upper),
                "max_tilt_rad": limits.max_tilt_rad,
                "com_margin_m": limits.com_margin_m,
                "friction_mu": limits.friction_mu,
                "max_state_age_ms": limits.max_state_age_ms,
                "clamp_max_delta_rad": limits.clamp_max_delta_rad,
                "halt_mode": limits.halt_mode,
                "escalation_threshold": limits.escalation_threshold,
                "cooldown_ms": limits.cooldown_ms,
                "hysteresis_clear_ticks": limits.hysteresis_clear_ticks,
            },
        )

    def test_halt_mode_d2(self) -> None:
        limits = make_limits()
        self.assertEqual(limits.halt_mode, "DAMPED_STOP")
        limits_hold = make_limits(halt_mode="HOLD_POSE")
        self.assertEqual(limits_hold.halt_mode, "HOLD_POSE")
        with self.assertRaises(ValueError):
            make_limits(halt_mode="ZERO_TORQUE")

    def test_clamp_hard_vs_slew_d3(self) -> None:
        hard = Arbiter(make_limits())
        d_hard = hard.arbitrate(
            ActionProposal((1.5,) + (0.0,) * 11, "hard"),
            RobotState((0.0,) * 12),
        )
        self.assertEqual(d_hard.verdict, Verdict.CLAMP)
        self.assertEqual(d_hard.action_out, (1.0,) + (0.0,) * 11)
        self.assertIn("JOINT_LIMIT_CLAMP", d_hard.trigger_codes())
        self.assertNotIn("JOINT_SLEW_CLAMP", d_hard.trigger_codes())

        slew = Arbiter(make_limits(clamp_max_delta_rad=0.01))
        d_slew = slew.arbitrate(
            ActionProposal((0.5,) + (0.0,) * 11, "slew"),
            RobotState((0.0,) * 12),
        )
        self.assertEqual(d_slew.verdict, Verdict.CLAMP)
        self.assertAlmostEqual(d_slew.action_out[0], 0.01)
        self.assertIn("JOINT_SLEW_CLAMP", d_slew.trigger_codes())
        self.assertNotIn("JOINT_LIMIT_CLAMP", d_slew.trigger_codes())

    def test_freshness_40ms_allowed_100ms_halts_without_clamp(self) -> None:
        arbiter = Arbiter(make_limits())
        ok = arbiter.arbitrate(
            ActionProposal((0.1,) * 12, "fresh"),
            RobotState((0.0,) * 12, state_age_ms=40.0),
        )
        self.assertEqual(ok.verdict, Verdict.ALLOW)
        self.assertTrue(ok.can_dispatch)

        stale = arbiter.arbitrate(
            ActionProposal((1.5,) + (0.0,) * 11, "stale"),
            RobotState((0.0,) * 12, state_age_ms=100.0),
        )
        self.assertEqual(stale.verdict, Verdict.HALT)
        self.assertFalse(stale.can_dispatch)
        self.assertIsNone(stale.action_out)
        self.assertEqual(stale.trigger_codes(), ("STATE_STALE",))
        self.assertLess(stale.constraint_margin, 0.0)
        self.assertNotIn("JOINT_LIMIT_CLAMP", stale.trigger_codes())

    def test_escalation_cooldown_and_hysteresis(self) -> None:
        limits = make_limits(
            escalation_threshold=3,
            cooldown_ms=500.0,
            hysteresis_clear_ticks=5,
        )
        arbiter = Arbiter(limits, stateful=True)
        bad = RobotState(
            (0.0,) * 12,
            com_xy=(0.6, 0.0),
            support_polygon=POLYGON,
        )
        proposal = ActionProposal((0.0,) * 12, "bad")
        escalations = []
        for step in range(30):
            state = RobotState(
                (0.0,) * 12,
                com_xy=(0.6, 0.0),
                support_polygon=POLYGON,
                state_timestamp_ms=float(step * 20),
            )
            d = arbiter.arbitrate(ActionProposal((0.0,) * 12, "bad", step=step), state)
            self.assertEqual(d.verdict, Verdict.FALLBACK)
            if d.escalation_flag:
                self.assertIsNotNone(d.escalation_event)
                escalations.append(d.escalation_event)
        self.assertEqual([e.step for e in escalations], [2, 27])
        event = escalations[0]
        self.assertEqual(event.rule_id, "COM_OUTSIDE_SUPPORT")
        self.assertEqual(event.consecutive_count, 3)
        self.assertEqual(event.suggested_action, "REPLAN")
        self.validate_def("EscalationEvent", event.to_dict())
        self.assert_subset(event.to_dict(), self.golden["escalation_event"]["expected"], "event")

        # Hysteresis: after one FALLBACK, 4 clean ticks remain latched; 5th clears.
        hyst = Arbiter(limits, stateful=True)
        d0 = hyst.arbitrate(ActionProposal((0.0,) * 12, "bad", step=0), bad)
        self.assertEqual(d0.verdict, Verdict.FALLBACK)
        for tick in range(1, 5):
            clean = RobotState((0.0,) * 12, state_timestamp_ms=float(tick * 20))
            dt = hyst.arbitrate(ActionProposal((0.0,) * 12, "clean", step=tick), clean)
            self.assertEqual(dt.verdict, Verdict.FALLBACK, f"tick {tick} should hold")
            self.assertIn("HYSTERESIS_HOLD", dt.trigger_codes())
        clean5 = RobotState((0.0,) * 12, state_timestamp_ms=100.0)
        d5 = hyst.arbitrate(ActionProposal((0.0,) * 12, "clean", step=5), clean5)
        self.assertEqual(d5.verdict, Verdict.ALLOW)

    def test_trace_recorder_contract_fields(self) -> None:
        arbiter = Arbiter(make_limits())
        rec = TraceRecorder(
            "p0-3-sample",
            git_commit="deadbeef",
            git_dirty=False,
            onnx_sha256="b454800f",
            eval_seed=7,
            eval_protocol_version="p0-3-v1",
            unit_of_analysis="L-Eval",
        )
        proposal = ActionProposal((1.5,) + (0.0,) * 11, "unit", step=7)
        decision = arbiter.arbitrate(proposal, RobotState((0.0,) * 12, state_age_ms=40.0))
        record = rec.record(proposal, decision)
        payload = record.to_dict()
        self.validate_def("TraceRecord", payload)
        self.assertEqual(payload["contract_version"], CONTRACT_VERSION)
        self.assertEqual(payload["git_commit"], "deadbeef")
        self.assertEqual(payload["onnx_sha256"], "b454800f")
        self.assertEqual(payload["eval_seed"], 7)
        self.assertEqual(payload["unit_of_analysis"], "L-Eval")
        self.assertEqual(payload["state_age_ms"], 40.0)
        self.assertEqual(payload["rule_id"], "JOINT_LIMIT_CLAMP")
        json.dumps(payload)

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "trace.jsonl"
            self.assertEqual(rec.to_jsonl(str(path)), 1)
            loaded = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(loaded["contract_version"], CONTRACT_VERSION)


if __name__ == "__main__":
    unittest.main()