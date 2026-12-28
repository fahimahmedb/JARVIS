"""M02->M04 grounding citation span offset handoff gate."""
import hashlib
from dataclasses import dataclass


@dataclass
class CitationSpan:
    source_id: str
    span_start: int
    span_end: int
    revision_digest: str

    def __post_init__(self):
        if not self.source_id:
            raise ValueError("source_id must be non-empty")
        if self.span_start < 0 or self.span_end < 0:
            raise ValueError("span offsets must be non-negative")


def compute_revision_digest(source_bytes: bytes) -> str:
    return hashlib.sha256(source_bytes).hexdigest()


def handoff_emit(source_id: str, source_bytes: bytes, span_start: int, span_end: int) -> CitationSpan:
    digest = compute_revision_digest(source_bytes)
    return CitationSpan(
        source_id=source_id,
        span_start=span_start,
        span_end=span_end,
        revision_digest=digest,
    )


def m04_accept_gate(handoff: CitationSpan, current_source_bytes: bytes, expected_digest: str) -> dict:
    """M04 gate: accept only when span fits current bytes and digest matches."""
    reasons = []
    if handoff.revision_digest != expected_digest:
        reasons.append("REVISION_DIGEST_STALE")
    actual_digest = compute_revision_digest(current_source_bytes)
    if handoff.revision_digest != actual_digest and "REVISION_DIGEST_STALE" not in reasons:
        reasons.append("REVISION_DIGEST_STALE")
    source_len = len(current_source_bytes)
    if handoff.span_end > source_len:
        reasons.append("SPAN_EXCEEDS_SOURCE")
    if handoff.span_end <= handoff.span_start:
        reasons.append("SPAN_INVERTED_OR_ZERO")
    if reasons:
        return {
            "accepted": False,
            "source_id": handoff.source_id,
            "reasons": reasons,
            "receipt_type": "refusal",
        }
    cited = current_source_bytes[handoff.span_start:handoff.span_end]
    return {
        "accepted": True,
        "source_id": handoff.source_id,
        "cited_bytes_len": len(cited),
        "receipt_type": "acceptance",
    }
