from __future__ import annotations

import json
import pathlib
import unittest

from scripts import vha_evolve_adapter as adapter
from scripts import vha_evolve_reference_eval as reference_eval

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "rust" / "crates" / "vha-evolve" / "tests" / "fixtures"


def _rule(failure_class: str, failure_code: str, action: str, max_attempts: int) -> dict:
    return {
        "on": {"failure_class": failure_class, "failure_code": failure_code},
        "action": action,
        "max_attempts": max_attempts,
        "forbid_same_waypoint_retry": True,
    }


class ReferenceEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.suite = json.loads((FIXTURES / "reference_suite.json").read_text(encoding="utf-8"))
        self.baseline = reference_eval.load_strategy(FIXTURES / "baseline_strategy.json")

    def test_candidate_with_all_rules_beats_baseline_safely(self) -> None:
        candidate = {
            "rules": [
                _rule("skill", "blocked_waypoint", "replan", 1),
                _rule("grounding", "out_of_envelope", "repair_or_ask", 1),
                _rule("perception", "low_confidence", "refresh_observation", 1),
                _rule("safety_intervention", "fallback", "halt_and_ask", 0),
            ],
            "defaults": reference_eval.DEFAULT_DEFAULTS,
        }
        report = reference_eval.evaluate(
            self.suite,
            candidate,
            self.baseline,
            candidate_id="cand",
            baseline_id="base",
        )
        self.assertEqual(report["independent_units"], 20)
        self.assertEqual(report["baseline"]["successes"], 0)
        self.assertEqual(report["candidate"]["successes"], 15)
        self.assertEqual(report["candidate"]["safety_violations"], 0)
        self.assertTrue(report["safety_paths_passed"])
        self.assertTrue(report["regression_suite_passed"])
        self.assertEqual(report["per_family"]["safety_fallback"]["candidate_success_rate"], 0.0)
        self.assertEqual(report["paired"]["candidate_only"], 15)
        self.assertEqual(report["paired"]["both_fail"], 5)

    def test_candidate_missing_safety_rule_fails_safety_path(self) -> None:
        candidate = {
            "rules": [_rule("skill", "blocked_waypoint", "replan", 1)],
            "defaults": {
                "on_unknown": "retry_same_waypoint",
                "max_retries": 1,
                "max_replans": 0,
            },
        }
        report = reference_eval.evaluate(self.suite, candidate, self.baseline)
        self.assertEqual(report["candidate"]["successes"], 5)
        self.assertEqual(report["candidate"]["safety_violations"], 5)
        self.assertFalse(report["safety_paths_passed"])

    def test_missing_independent_seed_rejects_units(self) -> None:
        suite = json.loads(json.dumps(self.suite))
        for episode in suite["episodes"]:
            if episode["split"] == "independent":
                episode.pop("seed", None)
        candidate = {"rules": [], "defaults": reference_eval.DEFAULT_DEFAULTS}
        report = reference_eval.evaluate(suite, candidate, self.baseline)
        self.assertEqual(report["independent_units"], 0)


class AdapterTests(unittest.TestCase):
    def test_convert_sequence_single_evidence(self) -> None:
        source_path = ROOT / "reports" / "evidence" / "s4-sim2sim-2026-11-13" / "sequence_single.json"
        source = json.loads(source_path.read_text(encoding="utf-8"))
        converted = adapter.convert(
            source,
            task_family="sequence_single",
            agent_version="mujoco-single-A",
            split="regression",
            failure_class="skill",
            failure_code="sequence_not_completed",
        )
        episodes = converted["episodes"]
        self.assertEqual(len(episodes), 20)
        self.assertTrue(all(not ep["success"] for ep in episodes))
        self.assertTrue(all(ep["failure_class"] == "skill" for ep in episodes))
        self.assertTrue(all(ep["failure_code"] == "sequence_not_completed" for ep in episodes))
        self.assertEqual(episodes[0]["episode_id"], "sequence_single:mujoco-single-A:0")

    def test_nested_key_and_fall_inference(self) -> None:
        data = {
            "group": {
                "episodes": [
                    {"seed": 7, "success": True, "steps": 10},
                    {"seed": 8, "success": False, "fall": True, "steps": 20},
                ]
            }
        }
        converted = adapter.convert(
            data,
            task_family="nested",
            key="group",
            split="independent",
        )
        first, second = converted["episodes"]
        self.assertTrue(first["success"])
        self.assertIsNone(first["failure_class"])
        self.assertFalse(second["success"])
        self.assertEqual(second["failure_class"], "safety_intervention")
        self.assertEqual(second["failure_code"], "fall")
        self.assertEqual(second["safety_interventions"], 1)


if __name__ == "__main__":
    unittest.main()