"""M02 to M04 provenance ledger handoff revalidation.

Pure Python, stdlib-only. Fail-closed sink. No side effects.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

# Optional wiring to real M04 entry point (read-only, never written here).
try:
    from deploy.conversation.chat import perform_file_update as _default_m04_write
except Exception:
    _default_m04_write = None


class HandoffStatus(Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class RejectionReason(Enum):
    MISSING_LEDGER_HASH = "missing_ledger_hash"
    STALE_SOURCE_SNAPSHOT = "stale_source_snapshot"
    LEDGER_HASH_MISMATCH = "ledger_hash_mismatch"
    NO_SINK_AVAILABLE = "no_sink_available"


@dataclass(frozen=True)
class ProvenanceLedger:
    file_path: str
    source_hash: str
    ledger_hash: str
    timestamp: float
    metadata: dict = field(default_factory=dict)


@dataclass
class HandoffResult:
    status: HandoffStatus
    reason: Optional[RejectionReason] = None
    ledger: Optional[ProvenanceLedger] = None
    write_result: Optional[Any] = None

    @property
    def accepted(self) -> bool:
        return self.status is HandoffStatus.ACCEPTED


def compute_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _ledger_hash(file_path: str, source_hash: str, timestamp: float) -> str:
    return compute_hash(
        f"{file_path}:{source_hash}:{timestamp}".encode("utf-8")
    )


def emit_ledger(
    file_path: str,
    source_content: bytes,
    timestamp: Optional[float] = None,
) -> ProvenanceLedger:
    ts = time.time() if timestamp is None else timestamp
    source_hash = compute_hash(source_content)
    return ProvenanceLedger(
        file_path=file_path,
        source_hash=source_hash,
        ledger_hash=_ledger_hash(file_path, source_hash, ts),
        timestamp=ts,
    )


def revalidate_handoff(
    ledger: ProvenanceLedger,
    current_source: bytes,
    max_age_seconds: float = 300.0,
    current_time: Optional[float] = None,
) -> HandoffResult:
    now = time.time() if current_time is None else current_time
    if not ledger.ledger_hash:
        return HandoffResult(
            HandoffStatus.REJECTED, RejectionReason.MISSING_LEDGER_HASH
        )
    expected = _ledger_hash(ledger.file_path, ledger.source_hash, ledger.timestamp)
    if ledger.ledger_hash != expected:
        return HandoffResult(
            HandoffStatus.REJECTED, RejectionReason.LEDGER_HASH_MISMATCH
        )
    if compute_hash(current_source) != ledger.source_hash:
        return HandoffResult(
            HandoffStatus.REJECTED, RejectionReason.STALE_SOURCE_SNAPSHOT
        )
    if max_age_seconds < 0 or (now - ledger.timestamp) > max_age_seconds:
        return HandoffResult(
            HandoffStatus.REJECTED, RejectionReason.STALE_SOURCE_SNAPSHOT
        )
    return HandoffResult(HandoffStatus.ACCEPTED, ledger=ledger)


def gated_m04_handoff(
    ledger: ProvenanceLedger,
    file_path: str,
    content: bytes,
    current_source: bytes,
    write_fn: Optional[Callable[[str, bytes], Any]] = None,
    max_age_seconds: float = 300.0,
    current_time: Optional[float] = None,
) -> HandoffResult:
    """Validates provenance, then calls M04 sink. Fail-closed if no sink."""
    result = revalidate_handoff(
        ledger, current_source, max_age_seconds, current_time
    )
    if not result.accepted:
        return result
    fn = write_fn if write_fn is not None else _default_m04_write
    if fn is None:
        return HandoffResult(
            HandoffStatus.REJECTED,
            RejectionReason.NO_SINK_AVAILABLE,
            ledger=ledger,
        )
    result.write_result = fn(file_path, content)
    return result
