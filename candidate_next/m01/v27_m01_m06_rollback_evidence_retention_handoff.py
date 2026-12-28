"""M01 to M06 rollback evidence retention handoff.

Provides a pure in-memory evidence store keyed by turn identity.
Rollback retains evidence content AND its canonical digest; M06 readback
observes both unchanged across retry. Fail-closed on missing evidence,
digest mismatch, or duplicate replay.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


class Refusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
REASON_DIGEST_MISMATCH = "DIGEST_MISMATCH"
REASON_DUPLICATE_REPLAY = "DUPLICATE_REPLAY"
REASON_EMPTY_EVIDENCE = "EMPTY_EVIDENCE"


class _Record:
    __slots__ = ("payload", "digest")

    def __init__(self, payload: str, digest: str) -> None:
        self.payload = payload
        self.digest = digest


class EvidenceStore:
    """Pure in-memory store retaining evidence content and digest by turn identity."""

    def __init__(self) -> None:
        self._records: dict[str, _Record] = {}

    def retain(self, turn_id: str, evidence: dict[str, Any]) -> str:
        if not turn_id:
            raise Refusal(REASON_EMPTY_EVIDENCE, "turn_id must be non-empty")
        if not evidence:
            raise Refusal(REASON_EMPTY_EVIDENCE, f"evidence for {turn_id!r} is empty")
        if turn_id in self._records:
            raise Refusal(
                REASON_DUPLICATE_REPLAY,
                f"evidence already retained for {turn_id!r}; replay refused",
            )
        payload = canonical_json(evidence)
        digest = sha256_text(payload)
        self._records[turn_id] = _Record(payload, digest)
        return digest

    def readback(self, turn_id: str, expected_digest: str) -> dict[str, Any]:
        if turn_id not in self._records:
            raise Refusal(
                REASON_MISSING_EVIDENCE,
                f"no retained evidence for {turn_id!r}",
            )
        rec = self._records[turn_id]
        if rec.digest != expected_digest:
            raise Refusal(
                REASON_DIGEST_MISMATCH,
                f"turn {turn_id!r}: expected {expected_digest}, got {rec.digest}",
            )
        return {
            "turn_id": turn_id,
            "digest": rec.digest,
            "payload_sha256": sha256_text(rec.payload),
            "content": json.loads(rec.payload),
            "status": "OBSERVED_UNCHANGED",
        }

    def has(self, turn_id: str) -> bool:
        return turn_id in self._records

    def record_count(self) -> int:
        return len(self._records)


def rollback_and_retain(
    store: EvidenceStore, turn_id: str, evidence: dict[str, Any]
) -> str:
    return store.retain(turn_id, evidence)


def m06_digest_readback(
    store: EvidenceStore, turn_id: str, expected_digest: str
) -> dict[str, Any]:
    return store.readback(turn_id, expected_digest)
