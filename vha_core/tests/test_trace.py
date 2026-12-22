from __future__ import annotations

import json
import tempfile
from pathlib import Path
import unittest

from vha_core import (
    ActionProposal,
    Arbiter,
    RobotState,
    SafetyLimits,
    TraceRecorder,
)


class TraceTests(unittest.TestCase):
    def test_record_and_jsonl(self) -> None:
        limits = SafetyLimits(
            joint_lower=(-1.0,) * 12,
            joint_upper=(1.0,) * 12,
            fallback_action=(0.0,) * 12,
        )
        arbiter = Arbiter(limits)
        rec = TraceRecorder("unit-test")
        proposal = ActionProposal((1.5,) + (0.0,) * 11, "unit", step=7)
        decision = arbiter.arbitrate(proposal, RobotState((0.0,) * 12))
        record = rec.record(proposal, decision)

        self.assertEqual(record.step, 7)
        self.assertEqual(record.verdict, "CLAMP")
        self.assertEqual(record.triggers, ("JOINT_LIMIT_CLAMP",))
        self.assertEqual(len(rec.records), 1)

        payload = record.to_dict()
        json.dumps(payload)  # must be JSON serializable

        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "trace.jsonl"
            n = rec.to_jsonl(str(out))
            self.assertEqual(n, 1)
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            loaded = json.loads(lines[0])
            self.assertEqual(loaded["trace_id"], "unit-test")
            self.assertEqual(loaded["proposal_source"], "unit")
            self.assertEqual(loaded["verdict"], "CLAMP")

    def test_halt_records_null_action(self) -> None:
        limits = SafetyLimits(joint_lower=(-1.0,) * 12, joint_upper=(1.0,) * 12)
        arbiter = Arbiter(limits)
        rec = TraceRecorder("halt-test")
        proposal = ActionProposal((0.0,) * 12, "unit", step=0)
        decision = arbiter.arbitrate(proposal, RobotState((0.0,) * 12, fall_detected=True))
        record = rec.record(proposal, decision)
        self.assertEqual(record.verdict, "HALT")
        self.assertIsNone(record.action_out)
        self.assertIsNone(record.to_dict()["action_out"])


if __name__ == "__main__":
    unittest.main()