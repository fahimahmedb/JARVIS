"""M02→M04 grounding provenance span attribution journey."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


@dataclass
class GroundingSpan:
    source_id: str
    revision: str
    byte_start: int
    byte_end: int
    provenance_receipt_id: Optional[str] = None
    text: str = ""


@dataclass
class ProvenanceReceipt:
    receipt_id: str
    source_id: str
    revision: str
    spans: List[GroundingSpan] = field(default_factory=list)


@dataclass
class CitationPayload:
    span: GroundingSpan
    provenance_receipt_id: str
    verified: bool = True
    outcome: str = "cited"


@dataclass
class JourneyResult:
    answer: str
    citations: List[CitationPayload] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    failed_closed: bool = False


def compute_receipt_id(source_id: str, revision: str, spans: List[GroundingSpan]) -> str:
    raw = f"{source_id}:{revision}:" + "|".join(
        f"{s.byte_start}-{s.byte_end}" for s in spans
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def m02_retrieve(query: str, corpus: Dict[str, Any]) -> Optional[ProvenanceReceipt]:
    if query not in corpus:
        return None
    entry = corpus[query]
    source_id = entry["source_id"]
    revision = entry["revision"]
    spans_raw = entry["spans"]
    spans = []
    for s in spans_raw:
        spans.append(GroundingSpan(
            source_id=source_id,
            revision=revision,
            byte_start=s["byte_start"],
            byte_end=s["byte_end"],
            text=s.get("text", ""),
        ))
    rid = compute_receipt_id(source_id, revision, spans)
    receipt = ProvenanceReceipt(receipt_id=rid, source_id=source_id, revision=revision, spans=spans)
    for sp in spans:
        sp.provenance_receipt_id = rid
    return receipt


def m04_cite(receipt: Optional[ProvenanceReceipt], expected_revision: str) -> JourneyResult:
    result = JourneyResult(answer="")
    if receipt is None:
        result.failed_closed = True
        result.errors.append("provenance_missing: no receipt provided")
        return result
    if receipt.revision != expected_revision:
        result.failed_closed = True
        result.errors.append(
            f"provenance_mismatch: expected revision '{expected_revision}', got '{receipt.revision}'"
        )
        return result
    for span in receipt.spans:
        if not span.provenance_receipt_id or span.provenance_receipt_id != receipt.receipt_id:
            result.citations.append(CitationPayload(span=span, provenance_receipt_id="", verified=False, outcome="provenance_missing"))
            continue
        if span.byte_start < 0 or span.byte_end <= span.byte_start:
            result.citations.append(CitationPayload(span=span, provenance_receipt_id=receipt.receipt_id, verified=False, outcome="provenance_missing"))
            continue
        result.citations.append(CitationPayload(span=span, provenance_receipt_id=receipt.receipt_id, verified=True, outcome="cited"))
    result.answer = f"cited {sum(1 for c in result.citations if c.verified)} spans from {receipt.source_id}"
    return result


def journey(query: str, corpus: Dict[str, Any], expected_revision: str) -> JourneyResult:
    receipt = m02_retrieve(query, corpus)
    if receipt is None:
        return JourneyResult(answer="", failed_closed=True, errors=["provenance_missing: query not in corpus"])
    return m04_cite(receipt, expected_revision)
