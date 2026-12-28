"""M01/M04 inventory allocation residual gate.

Validates M01 rollback evidence before permitting M04 civil_allocation_residual.
Refuses allocation when evidence digest is absent or mismatched.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, List, Tuple


class RollbackEvidenceError(RuntimeError):
    """Raised when M01 rollback evidence is missing or invalid."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def compute_rollback_evidence(inventory: Mapping) -> str:
    """Compute the canonical rollback evidence digest from an M01 inventory."""
    if not isinstance(inventory, Mapping):
        raise RollbackEvidenceError("INVALID_INVENTORY", "inventory must be a mapping")
    source_version = inventory.get("source_version")
    if not source_version:
        raise RollbackEvidenceError("MISSING_SOURCE_VERSION", "inventory.source_version is required")
    files = inventory.get("files", [])
    payload = {"source_version": source_version, "files": list(files)}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_rollback_evidence(
    inventory: Mapping,
    expected_digest: str | None,
    provided_digest: str | None,
) -> str:
    """Validate that M01 rollback evidence is present and matches expected.

    Returns the computed digest on success. Raises RollbackEvidenceError otherwise.
    """
    if provided_digest is None or provided_digest == "":
        raise RollbackEvidenceError("MISSING_ROLLBACK_EVIDENCE", "M04 residual requires M01 rollback evidence digest")
    if not isinstance(provided_digest, str):
        raise RollbackEvidenceError("INVALID_DIGEST_TYPE", f"digest must be str, got {type(provided_digest).__name__}")
    computed = compute_rollback_evidence(inventory)
    if provided_digest != computed:
        raise RollbackEvidenceError(
            "MISMATCHED_ROLLBACK_EVIDENCE",
            f"provided digest {provided_digest[:16]}... != computed {computed[:16]}...",
        )
    if expected_digest is not None and provided_digest != expected_digest:
        raise RollbackEvidenceError(
            "MISMATCHED_ROLLBACK_EVIDENCE",
            "provided digest does not match expected release digest",
        )
    return computed


def gated_allocate(
    inventory: Mapping,
    rollback_evidence_digest: str | None,
    total_minor_units: int,
    phases: List[Any],
    expected_digest: str | None = None,
) -> Tuple[List[Any], int]:
    """Gate M04 allocation on valid M01 rollback evidence.

    Calls allocate_phases only if evidence passes validation.
    """
    validate_rollback_evidence(inventory, expected_digest, rollback_evidence_digest)
    from candidate_next.m04.civil_allocation_residual import allocate_phases
    return allocate_phases(total_minor_units, phases)
