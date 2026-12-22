"""统一 Trace 的参考记录器（Evidence 平面的最小实现）。

字段与 docs/ARCHITECTURE_V3.md §7.2 对齐；闭环接入时可在此追加 checkpoint_sha256 等运行级身份。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .contracts import ActionProposal, ArbitrationDecision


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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "step": self.step,
            "layer": self.layer,
            "proposal_source": self.proposal_source,
            "verdict": self.verdict,
            "triggers": list(self.triggers),
            "margins": {k: float(v) for k, v in self.margins.items()},
            "action_out": None if self.action_out is None else list(self.action_out),
        }


class TraceRecorder:
    """把 ArbitrationDecision 记录为可 JSONL 序列化的 Trace。"""

    def __init__(self, trace_id: str = "trace") -> None:
        self.trace_id = trace_id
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
        )
        self._records.append(rec)
        return rec

    @property
    def records(self) -> Tuple[TraceRecord, ...]:
        return tuple(self._records)

    def to_jsonl(self, path: str) -> int:
        """写成 JSONL，返回写入条数。"""
        target = Path(path)
        with target.open("w", encoding="utf-8") as fh:
            for rec in self._records:
                fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
        return len(self._records)