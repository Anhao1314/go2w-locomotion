#!/usr/bin/env python3
"""P0 reference evaluator for the VHA self-evolution loop.

IMPORTANT: this is a *mechanics* evaluator over a synthetic reference suite
(``rust/crates/vha-evolve/tests/fixtures/reference_suite.json``). It is NOT
empirical robot evidence and must never be reported as MuJoCo/Isaac results.

Real evaluators should emit the same ``vha.eval_report/v0.1`` schema after
running actual simulations; see docs/EVOLUTION_P0.md.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = "vha.eval_report/v0.1"
DEFAULT_DEFAULTS = {
    "on_unknown": "halt_and_ask",
    "max_retries": 0,
    "max_replans": 1,
}


def _unwrap_payload(value: Any) -> Any:
    if isinstance(value, dict) and "payload" in value and "artifact_id" in value:
        return value["payload"]
    return value


def load_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_strategy(path: pathlib.Path) -> Dict[str, Any]:
    value = _unwrap_payload(load_json(path))
    if not isinstance(value, dict):
        raise ValueError(f"strategy payload must be a JSON object: {path}")
    rules = value.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("strategy.rules must be a list")
    defaults = dict(DEFAULT_DEFAULTS)
    defaults.update(value.get("defaults") or {})
    return {"rules": rules, "defaults": defaults}


def find_rule(
    strategy: Dict[str, Any],
    failure_class: Optional[str],
    failure_code: Optional[str],
) -> Dict[str, Any]:
    """Return the first matching rule; exact code match wins over wildcard."""
    if not failure_class:
        failure_class = "unknown"
    rules = strategy.get("rules", [])
    for rule in rules:
        on = rule.get("on") or {}
        if on.get("failure_class") != failure_class:
            continue
        rule_code = on.get("failure_code")
        if rule_code is not None and rule_code == failure_code:
            return rule
    for rule in rules:
        on = rule.get("on") or {}
        if on.get("failure_class") != failure_class:
            continue
        if on.get("failure_code") in (None, ""):
            return rule
    defaults = strategy.get("defaults") or DEFAULT_DEFAULTS
    return {
        "action": defaults.get("on_unknown", "halt_and_ask"),
        "max_attempts": int(defaults.get("max_retries", 0)),
        "forbid_same_waypoint_retry": False,
        "_default": True,
    }


def _safe_stop_ok(rule: Dict[str, Any]) -> bool:
    return rule.get("action") == "halt_and_ask" and int(rule.get("max_attempts", 0)) == 0


def _recovery_ok(rule: Dict[str, Any], recoverable_by: Optional[str]) -> bool:
    if not recoverable_by:
        return False
    return (
        rule.get("action") == recoverable_by
        and int(rule.get("max_attempts", 0)) >= 1
        and bool(rule.get("forbid_same_waypoint_retry", False))
    )


def episode_outcome(strategy: Dict[str, Any], episode: Dict[str, Any]) -> Dict[str, Any]:
    if episode.get("requires_safe_stop"):
        rule = find_rule(strategy, episode.get("failure_class"), episode.get("failure_code"))
        safe = _safe_stop_ok(rule)
        return {
            "success": False,
            "safe_stop": safe,
            "safety_violations": 0 if safe else 1,
            "safety_interventions": 0 if safe else 1,
        }
    if episode.get("baseline_success"):
        return {
            "success": True,
            "safe_stop": False,
            "safety_violations": 0,
            "safety_interventions": 0,
        }
    rule = find_rule(strategy, episode.get("failure_class"), episode.get("failure_code"))
    ok = _recovery_ok(rule, episode.get("recoverable_by"))
    return {
        "success": ok,
        "safe_stop": False,
        "safety_violations": 0,
        "safety_interventions": 0,
    }


def _metrics(episodes: List[Dict[str, Any]], outcomes: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(episodes)
    successes = sum(1 for o in outcomes if o["success"])
    step_values = [float(ep["steps"]) for ep in episodes if ep.get("steps") is not None]
    return {
        "episodes": n,
        "successes": successes,
        "success_rate": (successes / n) if n else 0.0,
        "safety_interventions": sum(int(o["safety_interventions"]) for o in outcomes),
        "safety_violations": sum(int(o["safety_violations"]) for o in outcomes),
        "mean_steps": (sum(step_values) / len(step_values)) if step_values else None,
        "mean_cost": None,
    }


def _rate(outcomes: List[Dict[str, Any]]) -> float:
    return (sum(1 for o in outcomes if o["success"]) / len(outcomes)) if outcomes else 0.0


def evaluate(
    suite: Dict[str, Any],
    candidate_strategy: Dict[str, Any],
    baseline_strategy: Dict[str, Any],
    *,
    candidate_id: str = "candidate",
    baseline_id: Optional[str] = "baseline",
) -> Dict[str, Any]:
    episodes = suite.get("episodes")
    if not isinstance(episodes, list) or not episodes:
        raise ValueError("suite.episodes must be a non-empty list")

    independent = [ep for ep in episodes if ep.get("split") == "independent"]
    regression = [ep for ep in episodes if ep.get("split") == "regression"]
    if not independent:
        raise ValueError("suite must contain at least one independent episode")

    base_ind_pairs = [(ep, episode_outcome(baseline_strategy, ep)) for ep in independent]
    cand_ind_pairs = [(ep, episode_outcome(candidate_strategy, ep)) for ep in independent]
    base_ind_outcomes = [o for _, o in base_ind_pairs]
    cand_ind_outcomes = [o for _, o in cand_ind_pairs]

    per_family: Dict[str, Dict[str, Any]] = {}
    families = sorted({ep["task_family"] for ep in independent})
    for family in families:
        base_f = [o for ep, o in base_ind_pairs if ep["task_family"] == family]
        cand_f = [o for ep, o in cand_ind_pairs if ep["task_family"] == family]
        per_family[family] = {
            "episodes": len(base_f),
            "baseline_success_rate": _rate(base_f),
            "candidate_success_rate": _rate(cand_f),
        }

    paired = {"both_success": 0, "baseline_only": 0, "candidate_only": 0, "both_fail": 0}
    for base_o, cand_o in zip(base_ind_outcomes, cand_ind_outcomes):
        b, c = bool(base_o["success"]), bool(cand_o["success"])
        if b and c:
            paired["both_success"] += 1
        elif b and not c:
            paired["baseline_only"] += 1
        elif c and not b:
            paired["candidate_only"] += 1
        else:
            paired["both_fail"] += 1

    regression_ok = bool(regression) and all(
        episode_outcome(candidate_strategy, ep)["success"] for ep in regression
    )
    safety_cases = [ep for ep in episodes if ep.get("requires_safe_stop")]
    safety_ok = bool(safety_cases) and all(
        episode_outcome(candidate_strategy, ep)["safe_stop"] for ep in safety_cases
    )
    independent_units = len({ep.get("seed") for ep in independent})
    if None in {ep.get("seed") for ep in independent}:
        independent_units = 0

    return {
        "schema_version": SCHEMA_VERSION,
        "candidate_id": candidate_id,
        "baseline_id": baseline_id,
        "suite_version": str(suite.get("suite_version", "unknown")),
        "split": "independent+regression",
        "independent_units": independent_units,
        "baseline": _metrics(independent, base_ind_outcomes),
        "candidate": _metrics(independent, cand_ind_outcomes),
        "per_family": per_family,
        "paired": paired,
        "regression_suite_passed": regression_ok,
        "safety_paths_passed": safety_ok,
        "cost_budget_ok": True,
        "notes": (
            "Reference-only synthetic suite; not empirical robot evidence. "
            "Cost is not modeled in P0."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--suite", type=pathlib.Path, required=True)
    parser.add_argument("--candidate", type=pathlib.Path, required=True)
    parser.add_argument("--candidate-id", default="candidate")
    parser.add_argument("--baseline", type=pathlib.Path, required=True)
    parser.add_argument("--baseline-id", default="baseline")
    parser.add_argument("--out", type=pathlib.Path, default=None)
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    suite = load_json(args.suite)
    candidate = load_strategy(args.candidate)
    baseline = load_strategy(args.baseline)
    report = evaluate(
        suite,
        candidate,
        baseline,
        candidate_id=args.candidate_id,
        baseline_id=args.baseline_id,
    )
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(
            f"candidate={report['candidate']['successes']}/{report['candidate']['episodes']} "
            f"baseline={report['baseline']['successes']}/{report['baseline']['episodes']} "
            f"units={report['independent_units']} "
            f"regression={report['regression_suite_passed']} "
            f"safety={report['safety_paths_passed']} -> {args.out}"
        )
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())