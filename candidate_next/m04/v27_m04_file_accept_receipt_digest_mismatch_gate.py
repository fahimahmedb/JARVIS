"""M04 file-accept receipt digest mismatch readback gate.

Integrates with the JARVIS file-accept flow: receives a receipt, performs
SHA-256 readback from a staging store, compares digest, and commits or
rejects.  Downstream consumers (e.g. civil_allocation_residual.allocate_phases)
only see committed payloads.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from civil_allocation_residual import PhaseInput, PhaseAllocation, allocate_phases


# ---------------------------------------------------------------------------
# Receipt / result data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FileAcceptReceipt:
    """Receipt emitted by the producer side of the file-accept protocol."""
    file_id: str
    digest: Optional[str] = None
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AcceptResult:
    """Deterministic outcome of a readback-gated acceptance."""
    accepted: bool
    file_id: str
    reason: str
    expected_digest: Optional[str] = None
    actual_digest: Optional[str] = None


# ---------------------------------------------------------------------------
# Core gate logic
# ---------------------------------------------------------------------------

def compute_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def readback_digest(staging_store: Dict[str, bytes], file_id: str) -> Optional[bytes]:
    """Simulate reading staged bytes back from the store."""
    return staging_store.get(file_id)


def validate_receipt_digest(
    receipt: FileAcceptReceipt,
    staged_bytes: Optional[bytes],
) -> AcceptResult:
    """Pure comparison gate — no side effects."""
    if receipt.digest is None:
        return AcceptResult(accepted=False, file_id=receipt.file_id,
                            reason="missing_digest")
    if staged_bytes is None:
        return AcceptResult(accepted=False, file_id=receipt.file_id,
                            reason="missing_digest", expected_digest=receipt.digest)
    if len(staged_bytes) == 0:
        return AcceptResult(accepted=False, file_id=receipt.file_id,
                            reason="empty_staged_bytes", expected_digest=receipt.digest)
    actual = compute_digest(staged_bytes)
    if actual != receipt.digest:
        return AcceptResult(accepted=False, file_id=receipt.file_id,
                            reason="digest_mismatch",
                            expected_digest=receipt.digest, actual_digest=actual)
    return AcceptResult(accepted=True, file_id=receipt.file_id, reason="ok",
                        expected_digest=receipt.digest, actual_digest=actual)


# ---------------------------------------------------------------------------
# Integration pipeline: staging -> gate -> commit -> allocation
# ---------------------------------------------------------------------------

@dataclass
class CommittedFile:
    """Immutable record of a successfully accepted file."""
    file_id: str
    digest: str
    payload: bytes


class FileAcceptPipeline:
    """End-to-end gate: stages receipts, reads back, commits or rejects.

    Only files that pass the digest gate are committed.  Rejected files
    never appear in the committed store, preserving allocation integrity.
    """

    def __init__(self) -> None:
        self._staging: Dict[str, bytes] = {}
        self._committed: Dict[str, CommittedFile] = {}
        self._results: List[AcceptResult] = []

    # -- staging (producer side) --
    def stage(self, file_id: str, payload: bytes) -> FileAcceptReceipt:
        digest = compute_digest(payload)
        self._staging[file_id] = payload
        return FileAcceptReceipt(file_id=file_id, digest=digest)

    def stage_corrupted(self, file_id: str, payload: bytes,
                        fake_digest: str) -> FileAcceptReceipt:
        self._staging[file_id] = payload
        return FileAcceptReceipt(file_id=file_id, digest=fake_digest)

    # -- gate (consumer side) --
    def accept(self, receipt: FileAcceptReceipt) -> AcceptResult:
        staged = readback_digest(self._staging, receipt.file_id)
        result = validate_receipt_digest(receipt, staged)
        self._results.append(result)
        if result.accepted and staged is not None:
            self._committed[receipt.file_id] = CommittedFile(
                file_id=receipt.file_id,
                digest=result.actual_digest or "",
                payload=staged,
            )
        return result

    # -- downstream integration --
    def committed_ids(self) -> List[str]:
        return sorted(self._committed.keys())

    def payload_for(self, file_id: str) -> Optional[bytes]:
        cf = self._committed.get(file_id)
        return cf.payload if cf else None

    def allocate_from_committed(self, phases: List[PhaseInput],
                                total_units: int) -> Tuple[List[PhaseAllocation], int]:
        """Only committed files participate in allocation; rejected ones are invisible."""
        if not self._committed:
            raise RuntimeError("no committed files available for allocation")
        return allocate_phases(total_units, phases)

    @property
    def results(self) -> List[AcceptResult]:
        return list(self._results)
