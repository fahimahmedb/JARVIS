"""M04 File Acceptance Residual Boundary Handoff.

Emits a residual boundary receipt when file acceptance meets threshold,
then packages a replayable handoff record for M06 consumption.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, Tuple

from civil_allocation_residual import PhaseInput, PhaseAllocation, allocate_phases

BOUNDARY_THRESHOLD = 0


@dataclass(frozen=True)
class ResidualBoundaryReceipt:
    total_minor_units: int
    allocations: Tuple[PhaseAllocation, ...]
    total_residual: int
    boundary_met: bool


@dataclass(frozen=True)
class HandoffRecord:
    receipt: ResidualBoundaryReceipt
    accepted: bool
    rejection_reason: Optional[str] = None


def perform_acceptance(
    total_minor_units: int,
    phases: List[PhaseInput],
    boundary_threshold: int = BOUNDARY_THRESHOLD,
) -> HandoffRecord:
    """Run file acceptance and emit residual boundary receipt or reject."""
    if not phases:
        return HandoffRecord(
            receipt=_empty_receipt(), accepted=False,
            rejection_reason="missing residual evidence: no phases provided",
        )
    try:
        allocations, remainder = allocate_phases(total_minor_units, phases)
    except (ValueError, ArithmeticError) as exc:
        return HandoffRecord(
            receipt=_empty_receipt(), accepted=False,
            rejection_reason=f"missing residual evidence: {exc}",
        )
    boundary_met = remainder >= boundary_threshold
    receipt = ResidualBoundaryReceipt(
        total_minor_units=total_minor_units,
        allocations=tuple(allocations),
        total_residual=remainder,
        boundary_met=boundary_met,
    )
    if not boundary_met:
        return HandoffRecord(
            receipt=receipt, accepted=False,
            rejection_reason=(
                f"residual below boundary: {remainder} < {boundary_threshold}"
            ),
        )
    return HandoffRecord(receipt=receipt, accepted=True)


def replay_handoff(record: HandoffRecord) -> ResidualBoundaryReceipt:
    """M06 replays the receipt from the handoff without recomputing acceptance."""
    if not record.accepted:
        raise ValueError(
            f"cannot replay rejected handoff: {record.rejection_reason}"
        )
    return record.receipt


def _empty_receipt() -> ResidualBoundaryReceipt:
    return ResidualBoundaryReceipt(
        total_minor_units=0, allocations=(), total_residual=0, boundary_met=False
    )
