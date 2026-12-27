"""Civil project phase allocation with exact decimal arithmetic and largest-remainder residual audit."""
from decimal import Decimal, ROUND_FLOOR
from dataclasses import dataclass
from typing import List, Tuple

__all__ = ["PhaseInput", "PhaseAllocation", "allocate_phases"]


@dataclass
class PhaseInput:
    phase_id: str
    weight: Decimal
    currency: str
    source_date: str


@dataclass
class PhaseAllocation:
    phase_id: str
    unrounded_share: Decimal
    allocated_units: int
    residual: int


def allocate_phases(total_minor_units: int, phases: List[PhaseInput]) -> Tuple[List[PhaseAllocation], int]:
    """Allocate total_minor_units across phases using largest-remainder method.

    Residual units (total - sum_of_floors) are assigned to phases with the
    largest fractional parts first. Ties on fractional part are broken by
    ascending phase_id for determinism.
    """
    if total_minor_units < 0:
        raise ValueError("total_minor_units must be non-negative")
    if not phases:
        raise ValueError("phases list must not be empty")
    ids = [p.phase_id for p in phases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate phase IDs detected")
    currencies = set(p.currency for p in phases)
    if len(currencies) != 1:
        raise ValueError(f"mixed currencies not allowed: {currencies}")
    for p in phases:
        if not p.source_date:
            raise ValueError(f"missing source_date for phase {p.phase_id}")
        if not p.phase_id:
            raise ValueError("empty phase_id")
        if p.weight == 0:
            raise ValueError(f"zero weight for phase {p.phase_id}")
        if p.weight < 0:
            raise ValueError(f"negative weight for phase {p.phase_id}")
        if not p.weight.is_finite():
            raise ValueError(f"non-finite weight for phase {p.phase_id}")
    weights = [p.weight for p in phases]
    total_weight = sum(weights)
    if total_weight <= 0 or not total_weight.is_finite():
        raise ValueError("invalid denominator: total weight must be positive and finite")

    # Compute unrounded shares and floor values
    rows = []
    for p in phases:
        unrounded = Decimal(total_minor_units) * p.weight / total_weight
        floor_val = int(unrounded.to_integral_value(rounding=ROUND_FLOOR))
        frac = unrounded - Decimal(floor_val)
        rows.append([p.phase_id, unrounded, floor_val, frac])

    # Sort by (-fractional_part, phase_id) for largest-remainder assignment
    rows.sort(key=lambda r: (-r[3], r[0]))
    floor_sum = sum(r[2] for r in rows)
    remainder = total_minor_units - floor_sum

    # Assign extras to top-remainder entries
    allocations = []
    for rank, (pid, unrounded, floor_val, frac) in enumerate(rows):
        extra = 1 if rank < remainder else 0
        allocations.append(PhaseAllocation(
            phase_id=pid,
            unrounded_share=unrounded,
            allocated_units=floor_val + extra,
            residual=extra,
        ))

    # Return sorted by phase_id for deterministic output
    allocations.sort(key=lambda a: a.phase_id)
    return allocations, remainder
