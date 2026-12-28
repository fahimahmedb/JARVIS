"""Isolated DEV candidate: local ObservationAllowance projection boundary.

Reuses the exact versioned schema from ``jarvis.document_observation_budget``:
``planned`` is a real ``int`` in ``1..128`` and ``compatibility_sha256`` is a
lowercase 64-hex SHA-256 over canonical compatibility bytes. Building or
verifying this local representation never grants observation/call authority
and never invokes a reader, model or network.
"""
from __future__ import annotations

from dataclasses import dataclass

from jarvis.core import Refusal, digest
from jarvis.document_bundle_fixture import encoded, need
from jarvis.document_observation_budget import ObservationAllowance
from jarvis.memory import HEX64

ALLOWANCE_REASON = "BATCH_ALLOWANCE_SCHEMA"
PLAN_CHANGED_REASON = "BATCH_BUDGET_PLAN_CHANGED"
MIN_PLANNED = 1
MAX_PLANNED = 128


def validate_planned(planned):
    """Accept only a real int in the inclusive 1..128 boundary (no bool)."""
    need(type(planned) is int and MIN_PLANNED <= planned <= MAX_PLANNED, ALLOWANCE_REASON)
    return planned


def validate_compatibility_sha256(value):
    """Accept only the exact canonical lowercase 64-hex fingerprint."""
    need(type(value) is str and HEX64.fullmatch(value) is not None, ALLOWANCE_REASON)
    return value


@dataclass(frozen=True)
class LocalObservationAllowance:
    """Local representation compatible with the versioned ObservationAllowance."""

    planned: int
    compatibility_sha256: str

    def __post_init__(self):
        validate_planned(self.planned)
        validate_compatibility_sha256(self.compatibility_sha256)

    @property
    def authority_granted(self):
        return False

    @property
    def call_authorized(self):
        return False

    @property
    def planned_observations(self):
        return self.planned

    def as_observation_allowance(self):
        """Return the exact versioned contract object with identical fields."""
        return ObservationAllowance(self.planned, self.compatibility_sha256)


def project_observation_allowance(planned, compatibility):
    """Project a planned observation count plus canonical compatibility digest.

    ``compatibility`` is the already-pinned planning mapping whose
    ``observations`` member equals ``planned`` (as in ``document_observation_budget``).
    The digest binds the full canonical mapping, not just the planned integer.
    """
    validate_planned(planned)
    need(type(compatibility) is dict
         and type(compatibility.get("observations")) is int
         and compatibility.get("observations") == planned,
         PLAN_CHANGED_REASON)
    try:
        payload = encoded(compatibility)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Refusal(PLAN_CHANGED_REASON) from exc
    return LocalObservationAllowance(planned, digest(payload))


def verify_local_allowance(allowance, compatibility):
    """Confirm an allowance matches the exact canonical compatibility mapping."""
    need(type(allowance) is LocalObservationAllowance, ALLOWANCE_REASON)
    expected = project_observation_allowance(allowance.planned, compatibility)
    need(allowance.compatibility_sha256 == expected.compatibility_sha256,
         "D04_ALLOWANCE_CHANGED")
    return True
