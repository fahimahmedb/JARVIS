"""M03 grounding provenance handoff gate: validates M02 results before orchestration."""
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, List


@dataclass
class GroundingProvenance:
    source_refs: List[str] = field(default_factory=list)
    revision: str = ""
    content: str = ""

    def hash(self) -> str:
        canonical = json.dumps(
            {"source_refs": sorted(self.source_refs), "revision": self.revision,
             "content": self.content},
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class HandoffResult:
    accepted: bool
    reason: str
    provenance_hash: str = ""
    payload: Any = None


class HandoffGate:
    """Validates M02 provenance freshness before M03 orchestration consumes it."""

    def __init__(self, expected_revision: str, current_revision: int, freshness_threshold: int = 5):
        self.expected_revision = expected_revision
        self.current_revision = current_revision
        self.freshness_threshold = freshness_threshold
        self.quarantine: List[GroundingProvenance] = []

    def process(self, prov: GroundingProvenance) -> HandoffResult:
        if not prov.source_refs:
            return HandoffResult(accepted=False, reason="missing_source_refs")
        if not self.expected_revision:
            self.quarantine.append(prov)
            return HandoffResult(accepted=False, reason="empty_expected_revision")
        if not prov.revision:
            self.quarantine.append(prov)
            return HandoffResult(accepted=False, reason="empty_provenance_revision")
        if prov.revision != self.expected_revision:
            return HandoffResult(accepted=False, reason="revision_mismatch")
        try:
            rev_int = int(prov.revision)
        except (ValueError, TypeError):
            return HandoffResult(accepted=False, reason="invalid_revision")
        if rev_int > self.current_revision:
            self.quarantine.append(prov)
            return HandoffResult(accepted=False, reason="negative_derivation")
        if self.current_revision - rev_int > self.freshness_threshold:
            self.quarantine.append(prov)
            return HandoffResult(accepted=False, reason="stale_provenance")
        h = prov.hash()
        return HandoffResult(accepted=True, reason="ok", provenance_hash=h, payload=prov)


def handoff(
    m02_result: dict,
    expected_revision: str,
    current_revision: int,
    freshness_threshold: int = 5,
) -> HandoffResult:
    """Entry point: validates M02 grounding output for M03 orchestration."""
    raw_rev = m02_result.get("revision")
    revision = raw_rev if isinstance(raw_rev, str) else ("" if raw_rev is None else str(raw_rev))
    prov = GroundingProvenance(
        source_refs=list(m02_result.get("source_refs") or []),
        revision=revision,
        content=str(m02_result.get("content", "")),
    )
    gate = HandoffGate(
        expected_revision=expected_revision,
        current_revision=current_revision,
        freshness_threshold=freshness_threshold,
    )
    return gate.process(prov)


def m03_orchestrate(handoff_result: HandoffResult) -> dict:
    """M03 orchestration gate: refuses to emit when provenance is absent or stale."""
    if not handoff_result.accepted:
        return {"status": "quarantine", "reason": handoff_result.reason}
    return {"status": "emit", "provenance_hash": handoff_result.provenance_hash, "payload": handoff_result.payload}
