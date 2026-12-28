"""M02 to M04 corroborated grounding handoff gate.

Integration contract (PRODUCT:F03, PRODUCT:F05):
    M02GroundingPipeline builds HandoffRequest and calls process_handoff.
    M04Consumer validates evidence.file_path binding before accepting.
    Gate rejects when fewer than 2 independent sources agree on content_hash.
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass(frozen=True)
class GroundingSource:
    source_id: str
    content_hash: str
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("source_id must be a non-empty string")
        if not isinstance(self.content_hash, str) or not self.content_hash.strip():
            raise ValueError("content_hash must be a non-empty string")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValueError("confidence must be a numeric value")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError("confidence must be between 0.0 and 1.0")


@dataclass
class HandoffRequest:
    file_path: str
    sources: List[GroundingSource] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CorroborationEvidence:
    file_path: str
    accepted: bool
    reason: str
    corroborated_sources: List[str] = field(default_factory=list)
    source_count: int = 0
    confidence: float = 0.0


class CorroboratedGroundingGate:
    REQUIRED_SOURCES: int = 2

    def __init__(self, min_confidence: float = 0.0) -> None:
        if isinstance(min_confidence, bool) or not isinstance(min_confidence, (int, float)):
            raise ValueError("min_confidence must be a numeric value")
        if not (0.0 <= float(min_confidence) <= 1.0):
            raise ValueError("min_confidence must be between 0.0 and 1.0")
        self.min_confidence = float(min_confidence)
        self.evidence_log: List[CorroborationEvidence] = []

    def _deduplicate(self, sources: List[GroundingSource]) -> List[GroundingSource]:
        best: dict = {}
        for s in sources:
            if s.source_id not in best or s.confidence > best[s.source_id].confidence:
                best[s.source_id] = s
        return sorted(best.values(), key=lambda x: x.source_id)

    def _corroborated_group(self, eligible: List[GroundingSource]) -> Optional[List[GroundingSource]]:
        groups: dict = {}
        for s in eligible:
            groups.setdefault(s.content_hash, []).append(s)
        best: List[GroundingSource] = []
        for key in sorted(groups.keys()):
            g = groups[key]
            if len(g) >= self.REQUIRED_SOURCES and len(g) > len(best):
                best = g
        return best if best else None

    def evaluate(self, request: HandoffRequest) -> CorroborationEvidence:
        if not request.sources:
            ev = CorroborationEvidence(file_path=request.file_path, accepted=False,
                                       reason="no_sources_provided", source_count=0)
        else:
            independent = self._deduplicate(request.sources)
            if len(independent) < self.REQUIRED_SOURCES:
                ev = CorroborationEvidence(file_path=request.file_path, accepted=False,
                                           reason="single_source_only", source_count=len(independent))
            else:
                eligible = [s for s in independent if s.confidence >= self.min_confidence]
                if len(eligible) < self.REQUIRED_SOURCES:
                    ev = CorroborationEvidence(file_path=request.file_path, accepted=False,
                                               reason="below_min_confidence", source_count=len(independent))
                else:
                    group = self._corroborated_group(eligible)
                    if group is None:
                        ev = CorroborationEvidence(file_path=request.file_path, accepted=False,
                                                   reason="contradictory_sources", source_count=len(independent))
                    else:
                        avg = sum(s.confidence for s in group) / len(group)
                        ev = CorroborationEvidence(file_path=request.file_path, accepted=True,
                                                   reason="corroborated",
                                                   corroborated_sources=sorted(s.source_id for s in group),
                                                   source_count=len(independent), confidence=avg)
        self.evidence_log.append(ev)
        return ev


class M02GroundingPipeline:
    """M02 grounding pipeline that submits handoff requests through the corroboration gate."""

    def __init__(self, gate: CorroboratedGroundingGate) -> None:
        self.gate = gate
        self.submitted: List[tuple] = []

    def submit(self, request: HandoffRequest) -> CorroborationEvidence:
        evidence = self.gate.evaluate(request)
        self.submitted.append((request, evidence))
        return evidence


class M04Consumer:
    """M04 consumer: accepts only when evidence.accepted AND evidence.file_path matches request.file_path."""

    def __init__(self) -> None:
        self.consumed: List[str] = []
        self.rejected: List[str] = []

    def accept(self, request: HandoffRequest, evidence: CorroborationEvidence) -> bool:
        if not evidence.accepted:
            self.rejected.append(request.file_path)
            return False
        if evidence.file_path != request.file_path:
            self.rejected.append(request.file_path)
            return False
        self.consumed.append(request.file_path)
        return True


_DEFAULT_GATE = CorroboratedGroundingGate()


def process_handoff(request: HandoffRequest) -> CorroborationEvidence:
    return _DEFAULT_GATE.evaluate(request)


def get_default_gate() -> CorroboratedGroundingGate:
    return _DEFAULT_GATE


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
