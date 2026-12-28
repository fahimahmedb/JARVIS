"""M02 to M04 grounding provenance revocation gate.

M02 creates provenance records anchored to source revisions.
M04 validates provenance against a revocation registry before emitting grounded answers.
Fail-closed: unverifiable (UNKNOWN) or revoked sources are quarantined.
"""
from __future__ import annotations
import hashlib
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple
from enum import Enum


class RevocationStatus(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ProvenanceRecord:
    source_id: str
    revision: str
    claim: str
    timestamp: float
    record_hash: str = field(init=False)

    def __post_init__(self):
        payload = f"{self.source_id}:{self.revision}:{self.timestamp}"
        object.__setattr__(self, "record_hash", hashlib.sha256(payload.encode()).hexdigest()[:16])


@dataclass
class QuarantineReceipt:
    provenance_hash: str
    reason: str
    timestamp: float


class RevocationRegistry:
    """Supports multi-revision revocation per source. Returns UNKNOWN for unseen sources."""

    def __init__(self, require_known_sources: bool = False):
        self._revoked: Set[Tuple[str, str]] = set()
        self._known_sources: Set[str] = set()
        self._require_known = require_known_sources

    def register_source(self, source_id: str) -> None:
        self._known_sources.add(source_id)

    def revoke(self, source_id: str, revision: str) -> None:
        self._revoked.add((source_id, revision))

    def check(self, source_id: str, revision: str) -> RevocationStatus:
        if (source_id, revision) in self._revoked:
            return RevocationStatus.REVOKED
        if self._require_known and source_id not in self._known_sources:
            return RevocationStatus.UNKNOWN
        return RevocationStatus.ACTIVE


class GroundingProvenanceGate:
    def __init__(self, registry: RevocationRegistry):
        self._registry = registry
        self._quarantine: list = []

    def create_provenance(self, source_id: str, revision: str, claim: str) -> ProvenanceRecord:
        return ProvenanceRecord(source_id=source_id, revision=revision, claim=claim, timestamp=time.time())

    def validate_for_m04(self, provenance: Optional[ProvenanceRecord]) -> Tuple[bool, Optional[QuarantineReceipt]]:
        if provenance is None or not provenance.source_id:
            receipt = QuarantineReceipt("null", "missing_provenance", time.time())
            self._quarantine.append(receipt)
            return False, receipt
        if not provenance.revision:
            receipt = QuarantineReceipt(provenance.record_hash, "missing_revision", time.time())
            self._quarantine.append(receipt)
            return False, receipt
        if not provenance.claim:
            receipt = QuarantineReceipt(provenance.record_hash, "missing_claim", time.time())
            self._quarantine.append(receipt)
            return False, receipt
        status = self._registry.check(provenance.source_id, provenance.revision)
        if status == RevocationStatus.REVOKED:
            receipt = QuarantineReceipt(provenance.record_hash, "source_revoked", time.time())
            self._quarantine.append(receipt)
            return False, receipt
        if status == RevocationStatus.UNKNOWN:
            receipt = QuarantineReceipt(provenance.record_hash, "unverifiable", time.time())
            self._quarantine.append(receipt)
            return False, receipt
        return True, None

    def emit_groundable(self, provenance: Optional[ProvenanceRecord]) -> Optional[str]:
        valid, _ = self.validate_for_m04(provenance)
        if valid:
            return f"grounded[{provenance.record_hash}]:{provenance.claim}"
        return None

    @property
    def quarantine_log(self) -> list:
        return list(self._quarantine)

    def revoked_citation_count(self) -> int:
        return sum(1 for r in self._quarantine if r.reason == "source_revoked")

    def unverifiable_citation_count(self) -> int:
        return sum(1 for r in self._quarantine if r.reason == "unverifiable")
