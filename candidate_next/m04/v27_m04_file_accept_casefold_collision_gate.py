"""M04 file acceptance with casefold collision gate and M06 readback."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class AcceptanceReceipt:
    accepted_count: int
    rejected_count: int
    accepted_digests: Tuple[str, ...]
    rejection_log: Tuple[str, ...]


class FileAcceptanceGate:
    def __init__(self) -> None:
        self._seen: Dict[str, str] = {}
        self._accepted_digests: List[str] = []
        self._rejection_log: List[str] = []

    def _casefold_key(self, filename: str) -> str:
        return filename.casefold()

    def accept(self, filename: str, content: bytes) -> Tuple[bool, str]:
        if not filename:
            raise ValueError("filename must be non-empty")
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("content must be bytes")
        key = self._casefold_key(filename)
        if key in self._seen:
            digest = hashlib.sha256(content).hexdigest()
            reason = f"COLLISION:casefold({key}) matches existing accepted file digest={self._seen[key]}"
            self._rejection_log.append(reason)
            return (False, reason)
        digest = hashlib.sha256(content).hexdigest()
        self._seen[key] = digest
        self._accepted_digests.append(digest)
        return (True, digest)

    def receipt(self) -> AcceptanceReceipt:
        return AcceptanceReceipt(
            accepted_count=len(self._accepted_digests),
            rejected_count=len(self._rejection_log),
            accepted_digests=tuple(self._accepted_digests),
            rejection_log=tuple(self._rejection_log),
        )


def readback(receipt: AcceptanceReceipt) -> Dict[str, int]:
    return {
        "accepted_count": receipt.accepted_count,
        "rejected_count": receipt.rejected_count,
        "total_processed": receipt.accepted_count + receipt.rejected_count,
    }


def replay(gate: FileAcceptanceGate, receipts: List[AcceptanceReceipt]) -> Dict[str, int]:
    counts = {"accepted_count": 0, "rejected_count": 0, "total_processed": 0}
    for r in receipts:
        counts["accepted_count"] += r.accepted_count
        counts["rejected_count"] += r.rejected_count
        counts["total_processed"] += r.accepted_count + r.rejected_count
    return counts
