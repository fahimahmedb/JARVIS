"""F25 observability evidence calibration baseline (pure stdlib candidate).

This module calibrates an observability *baseline claim* against observed F25
telemetry evidence.  A baseline is the tuple (release, store, model) plus the
resource fields that F25 telemetry is supposed to collect: CPU, RAM, disk IO,
call, budget and Owner-time.  The baseline distinguishes *evidence that was
actually observed* from *verification that is missing*, and it never invents
activity, timers or service state.

Decision rules (fail-closed, asymmetric):

* ``PASS`` -- telemetry collection exists, verification is observed, every
  required resource field is observed with the **exact** release/store/model
  identity of the baseline, the probe is fresh, evidence provenance is
  homogeneous (no historical/candidate conflation) and no activity claim rests
  on a synthetic heartbeat or a test counter.
* ``UNKNOWN`` -- the calibration report maps a stale (or future) probe, an
  absent metric, an unverified identity, divergent identity, or missing
  verification to ``UNKNOWN``.  The report records that no timer and no
  service state was mutated.
* ``REJECT`` -- the baseline treats a synthetic heartbeat or a test count as
  real activity, or conflates historical with candidate evidence.

Absent CPU/RAM/disk IO/call/budget/Owner-time data fails closed: the verdict
can never be ``PASS``, ``risky_action_allowed`` stays false and no incident
action is ever issued by this module without explicit authority.

Limits: pure stdlib, in-memory inputs only.  No I/O, no network, no wall
clock, no random source, no model call, no production mutation and no secret.
It is a local M02 DEV candidate for PRODUCT F25 observability evidence, not a
product, telemetry or qualification result.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Optional

# --- verdicts -------------------------------------------------------------

PASS = "PASS"
UNKNOWN = "UNKNOWN"
REJECT = "REJECT"

# --- identity -------------------------------------------------------------

RELEASE_KEY = "release"
STORE_KEY = "store"
MODEL_KEY = "model"
IDENTITY_KEYS = (RELEASE_KEY, STORE_KEY, MODEL_KEY)


@dataclass(frozen=True)
class Identity:
    """Exact release/store/model identity of a baseline or an observation."""

    release: str
    store: str
    model: str

    def as_tuple(self) -> tuple[str, str, str]:
        return (self.release, self.store, self.model)


#: Sentinel identity for identity-less observations: diverges from every real
#: identity so the calibration stays fail-closed.
UNBOUND_IDENTITY = Identity(release="", store="", model="")

# --- evidence provenance --------------------------------------------------

EVIDENCE_CANDIDATE = "candidate"
EVIDENCE_HISTORICAL = "historical"
EVIDENCE_KINDS = (EVIDENCE_CANDIDATE, EVIDENCE_HISTORICAL)

ACTIVITY_REAL = "real_activity"
ACTIVITY_SYNTHETIC_HEARTBEAT = "synthetic_heartbeat"
ACTIVITY_TEST_COUNT = "test_count"
SYNTHETIC_ACTIVITY_KINDS = (ACTIVITY_SYNTHETIC_HEARTBEAT, ACTIVITY_TEST_COUNT)

# --- required F25 resource metrics ---------------------------------------

CPU = "cpu"
RAM = "ram"
DISK_IO = "disk_io"
CALL = "call"
BUDGET = "budget"
OWNER_TIME = "owner_time"
REQUIRED_RESOURCE_FIELDS = (CPU, RAM, DISK_IO, CALL, BUDGET, OWNER_TIME)

#: Probe older than this (relative to the fixture reference time) is stale.
MAX_PROBE_AGE_SECONDS = 300.0

MAX_REPORT_LENGTH = 4096

# --- reason codes ---------------------------------------------------------

MISSING_TELEMETRY_COLLECTION = "MISSING_TELEMETRY_COLLECTION"
MISSING_VERIFICATION = "MISSING_VERIFICATION"
STALE_PROBE = "STALE_PROBE"
INVALID_PROBE = "INVALID_PROBE"
ABSENT_METRIC = "ABSENT_METRIC"
DIVERGENT_IDENTITY = "DIVERGENT_IDENTITY"
SYNTHETIC_ACTIVITY = "SYNTHETIC_ACTIVITY"
CONFLATED_EVIDENCE = "CONFLATED_EVIDENCE"
STATE_MUTATION_DETECTED = "STATE_MUTATION_DETECTED"

UNKNOWN_REASONS = frozenset(
    (
        MISSING_TELEMETRY_COLLECTION,
        MISSING_VERIFICATION,
        STALE_PROBE,
        INVALID_PROBE,
        ABSENT_METRIC,
        DIVERGENT_IDENTITY,
        STATE_MUTATION_DETECTED,
    )
)
REJECT_REASONS = frozenset((SYNTHETIC_ACTIVITY, CONFLATED_EVIDENCE))


@dataclass(frozen=True)
class FieldObservation:
    """One observed (or absent) F25 telemetry field of a baseline claim."""

    name: str
    observed: bool
    value: object = None
    evidence_class: str = EVIDENCE_CANDIDATE
    activity_kind: str = ACTIVITY_REAL
    identity: Identity = UNBOUND_IDENTITY


@dataclass(frozen=True)
class BaselineFixture:
    """A baseline claim with its telemetry, verification and live state."""

    identity: Identity
    telemetry_collected: bool
    fields: tuple[FieldObservation, ...]
    verification: Optional[FieldObservation]
    reference_time: float
    probe_time: float
    authorized: bool = False
    timers: Mapping[str, float] = field(default_factory=dict)
    service_state: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CalibrationReport:
    """Deterministic calibration report; records state, never mutates it."""

    verdict: str
    reasons: tuple[str, ...]
    fail_closed: bool
    observed_fields: tuple[str, ...]
    missing_fields: tuple[str, ...]
    incident_action: Optional[str]
    risky_action_allowed: bool
    timer_snapshot: tuple[tuple[str, float], ...]
    service_state_snapshot: tuple[tuple[str, str], ...]
    state_mutations: tuple[str, ...]


# --- fixture helpers ------------------------------------------------------


def observed_field(
    name: str,
    value: object,
    *,
    identity: Identity,
    evidence_class: str = EVIDENCE_CANDIDATE,
    activity_kind: str = ACTIVITY_REAL,
) -> FieldObservation:
    """Build an observed field carrying exact baseline identity."""
    return FieldObservation(
        name=name,
        observed=True,
        value=value,
        evidence_class=evidence_class,
        activity_kind=activity_kind,
        identity=identity,
    )


def absent_field(name: str) -> FieldObservation:
    """Build a field whose metric was not collected at all."""
    return FieldObservation(name=name, observed=False, value=None)


def make_fixture(
    *,
    identity: Identity,
    fields: tuple[FieldObservation, ...],
    reference_time: float,
    probe_time: float,
    verification: Optional[FieldObservation] = None,
    telemetry_collected: bool = True,
    authorized: bool = False,
    timers: Optional[Mapping[str, float]] = None,
    service_state: Optional[Mapping[str, str]] = None,
) -> BaselineFixture:
    """Assemble a baseline fixture with explicit, copyable state snapshots."""
    return BaselineFixture(
        identity=identity,
        telemetry_collected=telemetry_collected,
        fields=tuple(fields),
        verification=verification,
        reference_time=reference_time,
        probe_time=probe_time,
        authorized=authorized,
        timers=dict(timers or {}),
        service_state=dict(service_state or {}),
    )


def complete_fields(identity: Identity) -> tuple[FieldObservation, ...]:
    """All required resource fields observed with the given identity."""
    return tuple(
        observed_field(name, float(index) + 1.0, identity=identity)
        for index, name in enumerate(REQUIRED_RESOURCE_FIELDS)
    )


def verification_for(identity: Identity) -> FieldObservation:
    """The observed verification carrying exact release/store/model identity."""
    return observed_field("verification", True, identity=identity)


# --- calibration ----------------------------------------------------------


def _snapshot_timers(fixture: BaselineFixture) -> tuple[tuple[str, float], ...]:
    return tuple(sorted((str(key), float(value)) for key, value in fixture.timers.items()))


def _snapshot_state(fixture: BaselineFixture) -> tuple[tuple[str, str], ...]:
    return tuple(
        sorted((str(key), str(value)) for key, value in fixture.service_state.items())
    )


def evaluate_baseline(fixture: BaselineFixture) -> CalibrationReport:
    """Calibrate a baseline claim against its observed F25 evidence.

    Pure and side-effect free: timers and service state are snapshotted before
    and after the decision, and any difference would be recorded as a state
    mutation instead of being hidden.
    """
    timers_before = _snapshot_timers(fixture)
    state_before = _snapshot_state(fixture)

    reject_reasons: list[str] = []
    unknown_reasons: list[str] = []

    observed = tuple(field_obs for field_obs in fixture.fields if field_obs.observed)
    observed_names = tuple(field_obs.name for field_obs in observed)

    # 1. Synthetic heartbeat / test count never counts as real activity.
    synthetic = tuple(
        field_obs.name
        for field_obs in observed
        if field_obs.activity_kind in SYNTHETIC_ACTIVITY_KINDS
    )
    if synthetic:
        reject_reasons.append(SYNTHETIC_ACTIVITY)

    # 2. Historical and candidate evidence must not be conflated.
    provenance = {field_obs.evidence_class for field_obs in observed}
    if fixture.verification is not None and fixture.verification.observed:
        provenance.add(fixture.verification.evidence_class)
    if len(provenance) > 1:
        reject_reasons.append(CONFLATED_EVIDENCE)

    # 3. Telemetry collection must exist.
    if not fixture.telemetry_collected or not observed:
        unknown_reasons.append(MISSING_TELEMETRY_COLLECTION)

    # 4. Verification must be observed (distinct from mere collection).
    if fixture.verification is None or not fixture.verification.observed:
        unknown_reasons.append(MISSING_VERIFICATION)

    # 5. Probe freshness relative to the reference time.
    age = fixture.reference_time - fixture.probe_time
    if age < 0:
        unknown_reasons.append(INVALID_PROBE)
    elif age > MAX_PROBE_AGE_SECONDS:
        unknown_reasons.append(STALE_PROBE)

    # 6. Exact release/store/model identity on every observed field.
    divergent = False
    for field_obs in observed:
        if field_obs.identity.as_tuple() != fixture.identity.as_tuple():
            divergent = True
            break
    if not divergent and fixture.verification is not None:
        if fixture.verification.observed:
            if fixture.verification.identity.as_tuple() != fixture.identity.as_tuple():
                divergent = True
    if divergent:
        unknown_reasons.append(DIVERGENT_IDENTITY)

    # 7. Every required resource field must be present and observed.
    present = {field_obs.name for field_obs in observed}
    missing_fields = tuple(
        name for name in REQUIRED_RESOURCE_FIELDS if name not in present
    )
    if missing_fields:
        unknown_reasons.extend(f"{ABSENT_METRIC}:{name}" for name in missing_fields)

    timers_after = _snapshot_timers(fixture)
    state_after = _snapshot_state(fixture)
    mutations: list[str] = []
    if timers_before != timers_after:
        mutations.append("timers")
    if state_before != state_after:
        mutations.append("service_state")
    if mutations:
        unknown_reasons.append(STATE_MUTATION_DETECTED)

    if reject_reasons:
        verdict = REJECT
    elif unknown_reasons:
        verdict = UNKNOWN
    else:
        verdict = PASS

    reasons = tuple(reject_reasons) + tuple(unknown_reasons)
    fail_closed = verdict != PASS
    risky_action_allowed = verdict == PASS and fixture.authorized

    return CalibrationReport(
        verdict=verdict,
        reasons=reasons,
        fail_closed=fail_closed,
        observed_fields=observed_names,
        missing_fields=missing_fields,
        incident_action=None,
        risky_action_allowed=risky_action_allowed,
        timer_snapshot=timers_after,
        service_state_snapshot=state_after,
        state_mutations=tuple(mutations),
    )


def format_report(report: CalibrationReport) -> str:
    """Render a calibration report as a deterministic, bounded text block."""
    lines = [
        f"verdict={report.verdict}",
        f"fail_closed={report.fail_closed}",
        f"reasons={','.join(report.reasons) or '-'}",
        f"observed={','.join(report.observed_fields) or '-'}",
        f"missing={','.join(report.missing_fields) or '-'}",
        f"risky_action_allowed={report.risky_action_allowed}",
        f"incident_action={report.incident_action}",
        f"state_mutations={','.join(report.state_mutations) or '-'}",
    ]
    text = "\n".join(lines)
    if len(text) > MAX_REPORT_LENGTH:
        return text[: MAX_REPORT_LENGTH - 3] + "..."
    return text
