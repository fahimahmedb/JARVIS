"""M02->M04 negative-evidence non-waiver handoff gate.

Pure stdlib. A negative evidence receipt can never be waived by an empty
receipt list, a missing receipt id, or a caller-supplied override.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

NEGATIVE_EVIDENCE = "negative_evidence"
NEGATIVE_EVIDENCE_MISSING_ID = "negative_evidence_missing_id"


@dataclass(frozen=True)
class EvidenceReceipt:
    receipt_id: str
    reason: str
    negative: bool = True

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "EvidenceReceipt":
        rid = value.get("receipt_id", value.get("id", ""))
        reason = value.get("reason", value.get("message", ""))
        negative = value.get("negative", value.get("status") == "negative")
        return cls(
            receipt_id="" if rid is None else str(rid),
            reason="" if reason is None else str(reason),
            negative=bool(negative),
        )


@dataclass(frozen=True)
class NegativeEvidenceError:
    code: str
    receipt_id: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "receipt_id": self.receipt_id, "reason": self.reason}


@dataclass(frozen=True)
class HandoffDecision:
    allowed: bool
    error: Optional[NegativeEvidenceError]
    trace: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    grounding_qualified: bool = False
    file_acceptance_confirmed: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "error": None if self.error is None else self.error.as_dict(),
            "trace": [dict(item) for item in self.trace],
            "grounding_qualified": self.grounding_qualified,
            "file_acceptance_confirmed": self.file_acceptance_confirmed,
        }


def _coerce(receipts: Iterable[Any]) -> list[EvidenceReceipt]:
    out: list[EvidenceReceipt] = []
    for item in receipts or ():
        if isinstance(item, EvidenceReceipt):
            out.append(item)
        elif isinstance(item, Mapping):
            out.append(EvidenceReceipt.from_mapping(item))
    return out


def evaluate_handoff(
    receipts: Iterable[Any],
    override: Optional[Mapping[str, Any]] = None,
) -> HandoffDecision:
    """M02 gate. Blocks every negative receipt regardless of caller override."""
    coerced = _coerce(receipts)
    negative = [r for r in coerced if r.negative]
    if not negative:
        return HandoffDecision(
            allowed=True,
            error=None,
            trace=({"event": "handoff_allowed", "negative_count": 0},),
            grounding_qualified=True,
        )
    missing_id = any(not r.receipt_id for r in negative)
    reason = next((r.reason for r in negative if r.reason), "negative evidence recorded")
    receipt_id = next((r.receipt_id for r in negative if r.receipt_id), "")
    error = NegativeEvidenceError(
        code=NEGATIVE_EVIDENCE_MISSING_ID if missing_id else NEGATIVE_EVIDENCE,
        receipt_id=receipt_id,
        reason=reason,
    )
    trace = tuple(
        {
            "event": "negative_evidence_blocked",
            "receipt_id": r.receipt_id,
            "reason": r.reason,
            "override_attempted": override is not None,
            "override_honored": False,
        }
        for r in negative
    )
    return HandoffDecision(
        allowed=False,
        error=error,
        trace=trace,
        grounding_qualified=False,
        file_acceptance_confirmed=False,
    )


def m04_grounding_response(decision: HandoffDecision) -> dict[str, Any]:
    """M04 side: typed error, never a qualified grounding on negative evidence."""
    if decision.allowed and decision.error is None:
        return {
            "status": "qualified",
            "grounding_qualified": True,
            "file_acceptance_confirmed": False,
            "error": None,
        }
    err = decision.error or NegativeEvidenceError(
        code=NEGATIVE_EVIDENCE, receipt_id="", reason="negative evidence recorded"
    )
    return {
        "status": "error",
        "grounding_qualified": False,
        "file_acceptance_confirmed": False,
        "error": err.as_dict(),
        "trace": [dict(t) for t in decision.trace],
    }


def chat_handoff(
    receipts: Iterable[Any],
    override: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Entry point used by a chat.py caller before M04 grounding."""
    decision = evaluate_handoff(receipts, override=override)
    response = m04_grounding_response(decision)
    response["handoff"] = decision.as_dict()
    return response
