"""File acceptance residual refusal receipt handoff for M04.

Integrates with civil_allocation_residual to compute residual allocations
and gate file acceptance on sufficient residual capacity.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import List

from civil_allocation_residual import (
    PhaseInput, PhaseAllocation, allocate_phases,
)

_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


@dataclass
class FileAcceptanceRequest:
    file_id: str
    content_bytes: int
    content_digest: str  # hex sha256 of file content
    required_residual: int


@dataclass
class Receipt:
    receipt_id: str
    file_id: str
    accepted: bool
    residual_bytes: int
    digest: str

    def verify_digest(self) -> bool:
        payload = _canonical_payload(self.receipt_id, self.file_id,
                                     self.accepted, self.residual_bytes)
        return hashlib.sha256(payload.encode()).hexdigest() == self.digest


def _is_valid_hex64(s: str) -> bool:
    return isinstance(s, str) and bool(_HEX_RE.match(s))


def _canonical_payload(receipt_id: str, file_id: str,
                       accepted: bool, residual_bytes: int) -> str:
    return json.dumps(
        {"receipt_id": receipt_id, "file_id": file_id,
         "accepted": accepted, "residual_bytes": residual_bytes},
        sort_keys=True, separators=(",", ":"))


def _make_receipt(receipt_id: str, file_id: str,
                  accepted: bool, residual_bytes: int) -> Receipt:
    payload = _canonical_payload(receipt_id, file_id, accepted, residual_bytes)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return Receipt(receipt_id=receipt_id, file_id=file_id,
                   accepted=accepted, residual_bytes=residual_bytes,
                   digest=digest)


def compute_residual_allocation(
    total_units: int,
    phases: List[PhaseInput],
) -> int:
    """Return total residual (unallocated units) from phase allocation."""
    allocations, remainder = allocate_phases(total_units, phases)
    return sum(a.residual for a in allocations)


def process_file_acceptance(request: FileAcceptanceRequest,
                            available_residual: int,
                            receipt_id: str) -> Receipt:
    """Attempt file acceptance against available residual allocation."""
    if not request.file_id:
        raise ValueError("file_id must not be empty")
    if request.content_bytes < 0:
        raise ValueError("content_bytes must be non-negative")
    if request.required_residual < 0:
        raise ValueError("required_residual must be non-negative")
    if available_residual < 0:
        raise ValueError("available_residual must be non-negative")
    if not _is_valid_hex64(request.content_digest):
        raise ValueError("content_digest must be a 64-char hex string")

    sufficient = available_residual >= request.required_residual
    residual_bytes = request.required_residual if sufficient else 0
    return _make_receipt(receipt_id, request.file_id, sufficient, residual_bytes)


def validate_refusal_receipt(receipt: Receipt, expected_digest: str) -> bool:
    """Validate refusal receipt digest. Returns True on match, False on mismatch."""
    if receipt.accepted:
        raise ValueError("cannot validate refusal on an acceptance receipt")
    if not _is_valid_hex64(expected_digest):
        raise ValueError("expected_digest must be a 64-char hex string")
    return receipt.digest == expected_digest
