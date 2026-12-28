"""M02->M04 grounding provenance conflict quarantine pipeline.

Integration contract with chat.py:
  chat.py calls handle_grounding_query(question, m02_retrieval_results, current_revisions)
  which returns a dict with keys: answer, citations, conflicts, all_quarantined.
  M02 produces retrieval dicts; M04 renders citations; conflicts block stale/unauthorized.
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SourceStatus(Enum):
    CURRENT = "current"
    STALE = "stale"
    UNAUTHORIZED = "unauthorized"
    MISSING = "missing"


class ConflictAction(Enum):
    CITE = "cite"
    QUARANTINE = "quarantine"
    CONFLICT = "conflict"


@dataclass
class RetrievalHit:
    doc_id: str
    text: str
    source_uri: str
    revision: str
    authorized: bool = True
    metadata: Dict[str, str] = field(default_factory=dict)

    @property
    def provenance_hash(self) -> str:
        raw = f"{self.doc_id}|{self.source_uri}|{self.revision}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass
class QuarantineRecord:
    doc_id: str
    reason: str
    source_uri: str
    action: ConflictAction


@dataclass
class GroundedResponse:
    question: str
    answer_text: str
    citations: List[Dict[str, str]]
    conflicts: List[QuarantineRecord]
    all_quarantined: bool = False


class ProvenanceConflictQuarantine:
    """Routes M02 retrieval hits through M04 citation rendering with conflict quarantine."""

    REQUIRED_FIELDS = ("doc_id", "source_uri", "revision")

    def __init__(self, current_revisions: Optional[Dict[str, str]] = None):
        self._current_revisions: Dict[str, str] = dict(current_revisions) if current_revisions else {}

    def register_current(self, doc_id: str, revision: str) -> None:
        self._current_revisions[doc_id] = revision

    def _classify(self, hit: RetrievalHit) -> SourceStatus:
        for f in self.REQUIRED_FIELDS:
            if not getattr(hit, f, None):
                return SourceStatus.MISSING
        if not hit.authorized:
            return SourceStatus.UNAUTHORIZED
        current = self._current_revisions.get(hit.doc_id)
        if current is not None and current != hit.revision:
            return SourceStatus.STALE
        return SourceStatus.CURRENT

    def render(self, question: str, hits: List[RetrievalHit]) -> GroundedResponse:
        citations: List[Dict[str, str]] = []
        conflicts: List[QuarantineRecord] = []
        answer_parts: List[str] = []
        seen_hashes: set = set()
        for hit in hits:
            status = self._classify(hit)
            if status == SourceStatus.MISSING:
                conflicts.append(QuarantineRecord(
                    doc_id=hit.doc_id, reason="missing_provenance",
                    source_uri=hit.source_uri, action=ConflictAction.QUARANTINE))
            elif status == SourceStatus.UNAUTHORIZED:
                conflicts.append(QuarantineRecord(
                    doc_id=hit.doc_id, reason="unauthorized_source",
                    source_uri=hit.source_uri, action=ConflictAction.QUARANTINE))
            elif status == SourceStatus.STALE:
                conflicts.append(QuarantineRecord(
                    doc_id=hit.doc_id, reason="stale_revision",
                    source_uri=hit.source_uri, action=ConflictAction.CONFLICT))
            else:
                h = hit.provenance_hash
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                citations.append({
                    "doc_id": hit.doc_id, "source_uri": hit.source_uri,
                    "revision": hit.revision, "provenance_hash": h,
                })
                answer_parts.append(hit.text)
        if conflicts and not citations:
            answer_text = f"[CONFLICT: provenance quarantine active] {question}"
            all_q = True
        elif conflicts:
            answer_text = " ".join(answer_parts) + " [WARNING: conflicting sources quarantined]"
            all_q = False
        else:
            answer_text = " ".join(answer_parts)
            all_q = False
        return GroundedResponse(
            question=question, answer_text=answer_text,
            citations=citations, conflicts=conflicts, all_quarantined=all_q)


def _coerce_retrieval_results(raw: Any) -> List[Dict[str, Any]]:
    """Safely coerce arbitrary input to a list of dicts; non-list returns []."""
    if isinstance(raw, list):
        return [item if isinstance(item, dict) else {} for item in raw]
    return []


def handle_grounding_query(
    question: str,
    m02_retrieval_results: Any,
    current_revisions: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Integration entrypoint matching chat.py M02->M04 contract.

    Accepts raw M02 retrieval dicts and returns a JSON-serialisable M04 response dict.
    Keys in return dict: answer, citations, conflicts, all_quarantined.
    """
    engine = ProvenanceConflictQuarantine(current_revisions=dict(current_revisions) if current_revisions else {})
    safe_results = _coerce_retrieval_results(m02_retrieval_results)
    hits: List[RetrievalHit] = []
    for r in safe_results:
        hits.append(RetrievalHit(
            doc_id=str(r.get("doc_id", "")),
            text=str(r.get("text", "")),
            source_uri=str(r.get("source_uri", "")),
            revision=str(r.get("revision", "")),
            authorized=bool(r.get("authorized", True)),
            metadata=r.get("metadata", {}) if isinstance(r.get("metadata"), dict) else {},
        ))
    resp = engine.render(question, hits)
    return {
        "answer": resp.answer_text,
        "citations": resp.citations,
        "conflicts": [{"doc_id": c.doc_id, "reason": c.reason,
                       "source_uri": c.source_uri, "action": c.action.value} for c in resp.conflicts],
        "all_quarantined": resp.all_quarantined,
    }


def integrate_with_chat(chat_context: Dict[str, Any], question: str,
                        m02_results: Any, current_revisions: Dict[str, str]) -> Dict[str, Any]:
    """Adapter for chat.py to invoke M02->M04 grounding pipeline.

    Usage in chat.py:
        result = integrate_with_chat(ctx, user_question, m02_hits, revisions_map)
        chat_reply = result["answer"]
        citations = result["citations"]
        conflicts = result["conflicts"]
    """
    return handle_grounding_query(question, m02_results, current_revisions)
