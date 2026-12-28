"""Grounding provenance residual rollback gate – M04/F04."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class GateVerdict(Enum):
    ACCEPTED = "accepted"
    REFUSED = "refused"


@dataclass(frozen=True)
class ProvenanceReceipt:
    provenance_digest: str
    allocation_counts: tuple  # canonical ordered counts

    @staticmethod
    def from_counts(counts: List[int]) -> "ProvenanceReceipt":
        digest = hashlib.sha256(str(counts).encode()).hexdigest()[:16]
        return ProvenanceReceipt(provenance_digest=digest, allocation_counts=tuple(counts))


@dataclass(frozen=True)
class ResidualAllocation:
    span_id: str
    count: int


@dataclass
class RollbackGateResult:
    verdict: GateVerdict
    reason: str
    accepted_residuals: List[ResidualAllocation] = field(default_factory=list)


class GroundingProvenanceResidualRollbackGate:
    def __init__(self) -> None:
        self._receipts: Dict[str, ProvenanceReceipt] = {}
        self._applied: Dict[str, RollbackGateResult] = {}

    def register_receipt(self, receipt_id: str, receipt: ProvenanceReceipt) -> None:
        self._receipts[receipt_id] = receipt

    def get_receipt(self, receipt_id: str) -> Optional[ProvenanceReceipt]:
        return self._receipts.get(receipt_id)

    def evaluate(self, request_id: str, receipt_id: str, residuals: List[ResidualAllocation]) -> RollbackGateResult:
        if request_id in self._applied:
            return self._applied[request_id]
        result = self._evaluate_inner(receipt_id, residuals)
        self._applied[request_id] = result
        return result

    def _evaluate_inner(self, receipt_id: str, residuals: List[ResidualAllocation]) -> RollbackGateResult:
        receipt = self._receipts.get(receipt_id)
        if receipt is None or not receipt.provenance_digest:
            return RollbackGateResult(GateVerdict.REFUSED, "missing_provenance_digest", [])
        if not residuals:
            return RollbackGateResult(GateVerdict.ACCEPTED, "empty_residuals", [])
        counts = [r.count for r in residuals]
        if not self._is_monotonic_non_decreasing(counts):
            return RollbackGateResult(GateVerdict.REFUSED, "non_monotonic_counts", [])
        if self._has_duplicates(counts):
            return RollbackGateResult(GateVerdict.REFUSED, "duplicated_counts", [])
        if len(residuals) > len(receipt.allocation_counts):
            return RollbackGateResult(GateVerdict.REFUSED, "residual_count_exceeds_provenance", [])
        if not self._reconcilable(residuals, receipt):
            return RollbackGateResult(GateVerdict.REFUSED, "unreconcilable_to_provenance", [])
        return RollbackGateResult(GateVerdict.ACCEPTED, "reconciled", list(residuals))

    @staticmethod
    def _is_monotonic_non_decreasing(counts: List[int]) -> bool:
        return all(counts[i] <= counts[i + 1] for i in range(len(counts) - 1))

    @staticmethod
    def _has_duplicates(counts: List[int]) -> bool:
        return len(counts) != len(set(counts))

    @staticmethod
    def _reconcilable(residuals: List[ResidualAllocation], receipt: ProvenanceReceipt) -> bool:
        residual_total = sum(r.count for r in residuals)
        provenance_total = sum(receipt.allocation_counts)
        return residual_total <= provenance_total


def PRODUCT_F04(gate: GroundingProvenanceResidualRollbackGate, request_id: str, receipt_id: str, residuals: List[ResidualAllocation]) -> RollbackGateResult:
    return gate.evaluate(request_id, receipt_id, residuals)
