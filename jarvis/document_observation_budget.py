"""An explicit budget for M04 observations in one DEV fixture pass.

One unit is one bounded M04 page or grouped search observation. Local Git
preflight, verification, wall time, tokens, cost and system RAM are not
measured here. The reserved units are withheld, not an assurance of runtime
capacity. A failure never returns its charged allowance to the next task.
"""
from __future__ import annotations

from dataclasses import dataclass

from .core import MAX_BYTES, digest
from .document_bundle_fixture import D04_PROFILE_SHA256, encoded, need
from .memory import HEX64


@dataclass(frozen=True)
class ObservationBudget:
    total: int
    reserved: int

    def __post_init__(self):
        need(type(self.total) is int and type(self.reserved) is int
             and 0 <= self.reserved <= self.total <= 25_600, "BATCH_OBSERVATION_BUDGET")

    @property
    def usable(self):
        return self.total - self.reserved


@dataclass(frozen=True)
class ObservationAllowance:
    planned: int
    compatibility_sha256: str

    def __post_init__(self):
        need(type(self.planned) is int and 1 <= self.planned <= 128
             and type(self.compatibility_sha256) is str
             and HEX64.fullmatch(self.compatibility_sha256), "BATCH_ALLOWANCE_SCHEMA")


def plan_fixture_observations(memory, *, auth, order, grant, specs):
    """Count pinned UTF-8 geometry, without claiming or calling a reader."""
    from . import m04_mission as m04

    plan = m04.query_plan(auth, project=order.project, task_id=order.task_id)
    need(grant.project == memory.project == order.project and memory.head() == grant.commit
         and plan["envelope_sha256"] == order.envelope_sha256, "BATCH_BUDGET_PLAN_CHANGED")
    safe = {}
    for spec in specs:
        oid, raw = memory._blob(grant.commit, spec.path, MAX_BYTES, nested=True)
        need(oid == spec.blob_oid and digest(raw) == spec.sha256, "BATCH_BUDGET_PLAN_CHANGED")
        safe[spec.path] = raw
    counted = m04.observation_plan(plan, auth, project=order.project, task_id=order.task_id,
                                   verified_source_bytes=safe)
    need(counted["status"] == "FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED"
         and counted["authority_granted"] is False
         and counted["profile_sha256"] == D04_PROFILE_SHA256
         and memory.head() == grant.commit, "BATCH_BUDGET_PLAN_CHANGED")
    compatibility = encoded(dict(counted, envelope_sha256=plan["envelope_sha256"]))
    return ObservationAllowance(counted["observations"], digest(compatibility))
