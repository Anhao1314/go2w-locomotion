"""统一 Trace 的参考记录器（Evidence 平面的最小实现）。

字段与 docs/ARCHITECTURE_V3.md §7.2 / VHA Contract v1 对齐。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .contracts import CONTRACT_VERSION, ActionProposal, ArbitrationDecision


@dataclass(frozen=True)
class TraceRecord:
    trace_id: str
    step: int
    layer: str
    proposal_source: str
    verdict: str
    triggers: Tuple[str, ...]
    margins: Dict[str, float] = field(default_factory=dict)
    action_out: Optional[Tuple[float, ...]] = None
    contract_version: str = CONTRACT_VERSION
    git_commit: str = ""
    git_dirty: bool = False
    onnx_sha256: str = ""
    eval_seed: Optional[int] = None
    eval_protocol_version: str = ""
    unit_of_analysis: str = ""
    state_age_ms: float = 0.0
    escalation_flag: bool = False
    rule_id: str = "NONE"
    escalation_event: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "trace_id": self.trace_id,
            "step": self.step,
            "layer": self.layer,
            "proposal_source": self.proposal_source,
            "verdict": self.verdict,
            "triggers": list(self.triggers),
            "margins": {k: float(v) for k, v in self.margins.items()},
            "action_out": None if self.action_out is None else list(self.action_out),
            "contract_version": self.contract_version,
            "git_commit": self.git_commit,
            "git_dirty": bool(self.git_dirty),
            "onnx_sha256": self.onnx_sha256,
            "eval_seed": self.eval_seed,
            "eval_protocol_version": self.eval_protocol_version,
            "unit_of_analysis": self.unit_of_analysis,
            "state_age_ms": float(self.state_age_ms),
            "escalation_flag": bool(self.escalation_flag),
            "rule_id": self.rule_id,
            "escalation_event": self.escalation_event,
        }
        return payload


class TraceRecorder:
    """把 ArbitrationDecision 记录为可 JSONL 序列化的 Trace。"""

    def __init__(
        self,
        trace_id: str = "trace",
        *,
        git_commit: str = "",
        git_dirty: bool = False,
        onnx_sha256: str = "",
        eval_seed: Optional[int] = None,
        eval_protocol_version: str = "",
        unit_of_analysis: str = "",
    ) -> None:
        self.trace_id = trace_id
        self.git_commit = git_commit
        self.git_dirty = git_dirty
        self.onnx_sha256 = onnx_sha256
        self.eval_seed = eval_seed
        self.eval_protocol_version = eval_protocol_version
        self.unit_of_analysis = unit_of_analysis
        self._records: List[TraceRecord] = []

    def record(
        self,
        proposal: ActionProposal,
        decision: ArbitrationDecision,
        layer: str = "L1",
    ) -> TraceRecord:
        rec = TraceRecord(
            trace_id=self.trace_id,
            step=proposal.step,
            layer=layer,
            proposal_source=proposal.source,
            verdict=decision.verdict.value,
            triggers=decision.trigger_codes(),
            margins=dict(decision.margins),
            action_out=decision.action_out,
            contract_version=decision.contract_version,
            git_commit=self.git_commit,
            git_dirty=self.git_dirty,
            onnx_sha256=self.onnx_sha256,
            eval_seed=self.eval_seed,
            eval_protocol_version=self.eval_protocol_version,
            unit_of_analysis=self.unit_of_analysis,
            state_age_ms=decision.state_age_ms,
            escalation_flag=decision.escalation_flag,
            rule_id=decision.rule_id,
            escalation_event=(
                None
                if decision.escalation_event is None
                else decision.escalation_event.to_dict()
            ),
        )
        self._records.append(rec)
        return rec

    @property
    def records(self) -> Tuple[TraceRecord, ...]:
        return tuple(self._records)

    def to_jsonl(self, path: str) -> int:
        """写成 JSONL，返回写入条数。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            for rec in self._records:
                fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
        return len(self._records)