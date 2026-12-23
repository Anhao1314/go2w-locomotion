#!/usr/bin/env python3
"""Convert an existing evaluation.json (or nested evidence JSON) to VHA EpisodeRecord JSON.

P0 scope: this is a read-only adapter for the self-evolution `vha-evolve`
input schema. It does not alter the source evidence.

Example:
    python3 scripts/vha_evolve_adapter.py \
      --input reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json \
      --task-family sequence_single --agent-version mujoco-single-A \
      --split regression --failure-class skill --failure-code sequence_not_completed \
      --out /tmp/episodes.json
"""

from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any, Dict, Iterable, List, Optional

EPISODE_SCHEMA_VERSION = "vha.episode/v0.1"
FILE_SCHEMA_VERSION = "vha.episode_file/v0.1"


def _nested(data: Any, key: Optional[str]) -> Any:
    if key is None:
        return data
    current = data
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            raise ValueError(f"key not found: {key}")
        current = current[part]
    return current


def convert(
    data: Any,
    *,
    task_family: str,
    agent_version: str = "unknown",
    split: str = "regression",
    key: Optional[str] = None,
    failure_class: Optional[str] = None,
    failure_code: Optional[str] = None,
) -> Dict[str, Any]:
    payload = _nested(data, key)
    episodes = payload.get("episodes") if isinstance(payload, dict) else payload
    if not isinstance(episodes, list):
        raise ValueError("input must be a list of episodes or an object with 'episodes'")

    records: List[Dict[str, Any]] = []
    for index, episode in enumerate(episodes):
        if not isinstance(episode, dict):
            raise ValueError(f"episode[{index}] is not an object")
        seed = int(episode.get("seed", index))
        success = bool(episode["success"]) if "success" in episode else not bool(episode.get("fall", False))
        fell = bool(episode.get("fall", False))
        if success:
            f_class = None
            f_code = None
        else:
            f_class = failure_class or ("safety_intervention" if fell else "skill")
            if failure_code:
                f_code = failure_code
            elif fell:
                f_code = "fall"
            elif episode.get("within_target") is False:
                f_code = "within_target_false"
            else:
                f_code = "incomplete"
        records.append(
            {
                "schema_version": EPISODE_SCHEMA_VERSION,
                "episode_id": f"{task_family}:{agent_version}:{seed}",
                "mission_id": f"{task_family}:{agent_version}",
                "task_family": task_family,
                "agent_version": agent_version,
                "scenario_seed": seed,
                "success": success,
                "failure_class": f_class,
                "failure_code": f_code,
                "recovery_attempts": int(episode.get("recovery_attempts", 0)),
                "recovery_success": bool(episode.get("recovery_success", False)),
                "safety_interventions": int(episode.get("safety_interventions", 1 if fell else 0)),
                "steps": int(episode.get("steps", 0)),
                "wall_time_ms": episode.get("wall_time_ms"),
                "token_cost": episode.get("token_cost"),
                "eval_split": split,
                "notes": "Converted read-only from existing evaluation JSON; source semantics unchanged.",
            }
        )
    return {"schema_version": FILE_SCHEMA_VERSION, "episodes": records}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--input", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--task-family", required=True)
    parser.add_argument("--agent-version", default="unknown")
    parser.add_argument("--split", default="regression", choices=["regression", "independent", "holdout", "smoke", "unknown"])
    parser.add_argument("--key", default=None, help="optional dot-path to nested evaluation object")
    parser.add_argument("--failure-class", default=None)
    parser.add_argument("--failure-code", default=None)
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    source = json.loads(args.input.read_text(encoding="utf-8"))
    converted = convert(
        source,
        task_family=args.task_family,
        agent_version=args.agent_version,
        split=args.split,
        key=args.key,
        failure_class=args.failure_class,
        failure_code=args.failure_code,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(converted, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    failures = sum(1 for ep in converted["episodes"] if not ep["success"])
    print(
        f"episodes={len(converted['episodes'])} failures={failures} "
        f"task_family={args.task_family} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())