import hashlib
import json
import sys
import pathlib
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m04"))
from civil_allocation_residual import PhaseInput, PhaseAllocation, allocate_phases


@dataclass
class HandoffTrace:
    trace_id: str
    m02_receipt_digest: str
    m04_allocations: Tuple[PhaseAllocation, ...]
    m04_remainder: int
    citation_count: int
    allowed: bool
    reason: str


def compute_receipt_digest(receipt: dict) -> str:
    canonical = json.dumps(receipt, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def grounding_citation_count(receipt: dict) -> int:
    points = receipt.get("points", [])
    if isinstance(points, list):
        return len([p for p in points if p.get("tid")])
    return 0


def gate_handoff(receipt: dict, *, expected_digest: Optional[str] = None,
                 currency: str = "USD", source_date: str = "2025-01-01") -> HandoffTrace:
    digest = compute_receipt_digest(receipt)
    citations = grounding_citation_count(receipt)
    if expected_digest is not None and expected_digest != digest:
        return HandoffTrace(trace_id=digest, m02_receipt_digest=digest,
                            m04_allocations=(), m04_remainder=0, citation_count=citations,
                            allowed=False, reason="DIGEST_MISMATCH")
    if citations == 0:
        return HandoffTrace(trace_id=digest, m02_receipt_digest=digest,
                            m04_allocations=(), m04_remainder=0, citation_count=0,
                            allowed=False, reason="ZERO_CITATION_GROUNDING_PROBE")
    phase_id = "{}:{}".format(receipt.get("phase", "unknown"), digest)
    pi = PhaseInput(phase_id=phase_id, weight=Decimal(citations), currency=currency, source_date=source_date)
    allocs, remainder = allocate_phases(citations, [pi])
    return HandoffTrace(trace_id=digest, m02_receipt_digest=digest,
                        m04_allocations=tuple(allocs), m04_remainder=remainder,
                        citation_count=citations, allowed=True, reason="GROUNDED")


def connect_turn(receipt: dict, **kw) -> HandoffTrace:
    return gate_handoff(receipt, **kw)
