"""Deterministic, source-bound worker footprint measurement fixture (DEV only).

Lot ``B190-R09-WORKER-FOOTPRINT-EVIDENCE`` - role R09 - scope ``DEV_CANDIDATE_ONLY``.

Purpose
-------
Turn the *actual aggregate* worker footprint observations into an exact,
reproducible measurement fixture, and keep every derivation that those
aggregates cannot support explicitly unusable.

Observed figures carried by this fixture (actual aggregates):

=====================  =====================  ====================================
observation            observed memory        note
=====================  =====================  ====================================
``idle``               9637.05 MiB / 0 wkr    host floor (zero-worker measurement)
``active8``            7463.77 MiB / 8 wkr    ``CONFOUNDED`` aggregate
naive per worker       271.66 MiB / worker    ``NOT_ACTUAL_PSS`` ((idle-active8)/8)
``active3``            8755.22 MiB / 3 wkr    aggregate, no per-worker attribution
``launcher``           RSS 195.6 MiB only     ``PSS_UNKNOWN``
=====================  =====================  ====================================

Observed hardware: 2 physical cores (``OBSERVED_PHYSICAL_CORES``), therefore a
CPU-heavy bound is at most 2 workers.

Rules enforced here
-------------------
1. Measurement input is exact: ``profile``, ``cgroup``, ``host``, ``t_s``,
   ``observed_memory_mib``, ``pss_mib``, ``cpu_delta_s``, ``elapsed_s``
   (+ worker count and evidence provenance). Any malformed field is rejected.
2. ``MeasurementLedger`` rejects ``DUPLICATE``, ``OVERLAP`` and ``STALE``
   readings: same source identity twice, intersecting measurement windows on
   the same (profile, cgroup, host) channel, or a reading that does not advance
   the channel / falls outside the configured freshness window.
3. Missing PSS or missing independent evidence => verdict ``UNKNOWN``
   (never silently estimated). Aggregate-scope and ``NOT_ACTUAL_PSS`` records
   are never per-worker PSS.
4. ``p95_from_aggregate`` is forbidden and always refuses: no percentile (P95
   or other) is estimated from aggregate data. ``percentile_per_worker_mib``
   accepts valid measured per-profile samples only (strict).
5. ``conservative_capacity_bound`` is computed only from valid measured
   per-profile samples and a measured host floor. It is advisory: the returned
   record carries ``runtime_action == "NONE"`` and this module exposes no
   admission, downscale, resize or kill capability of any kind.

Fixture and tests
-----------------
The fixture is explicitly labelled ``SYNTHETIC_FIXTURE``: it is a synthetic,
local, fully deterministic scenario that records the actual aggregate figures
above. Pure in-memory computation only: no network, no files, no processes, no
external effect. DEV candidate only: no product qualification, no deployment.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# Scope / labels
# --------------------------------------------------------------------------

SCOPE = "DEV_CANDIDATE_ONLY"
SYNTHETIC_FIXTURE_LABEL = "SYNTHETIC_FIXTURE"
PROHIBITED = ("production", "native qualification without native test",
              "paid beyond watchdog", "legacy replay")

# No runtime action is ever taken or requested by this module.
RUNTIME_ACTION = "NONE"
ADMISSIBLE_RUNTIME_ACTIONS = ("NONE",)

PER_PROFILE_SCOPE = "per_profile"
AGGREGATE_SCOPE = "aggregate"

FLAG_SYNTHETIC = "SYNTHETIC_FIXTURE"
FLAG_CONFOUNDED = "CONFOUNDED"
FLAG_NOT_ACTUAL_PSS = "NOT_ACTUAL_PSS"
FLAG_RSS_ONLY = "RSS_ONLY"
FLAG_PSS_UNKNOWN = "PSS_UNKNOWN"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_REJECTED = "REJECTED"
REASON_INVALID_FIELD = "INVALID_FIELD"
REASON_DUPLICATE = "DUPLICATE"
REASON_OVERLAP = "OVERLAP"
REASON_STALE = "STALE"

STATUS_VALID = "VALID"
STATUS_UNKNOWN = "UNKNOWN"
REASON_NOT_ACTUAL_PSS = "NOT_ACTUAL_PSS"
REASON_AGGREGATE_SCOPE = "AGGREGATE_SCOPE_CONFOUNDED"
REASON_MISSING_PSS = "MISSING_PSS"
REASON_MISSING_INDEPENDENT_EVIDENCE = "MISSING_INDEPENDENT_EVIDENCE"

STATUS_BOUND = "BOUND"

# --------------------------------------------------------------------------
# Actual observed figures (aggregates), recorded verbatim.
# --------------------------------------------------------------------------

IDLE_MIB = 9637.05          # 0 workers
ACTIVE8_MIB = 7463.77       # 8 workers, confounded aggregate
ACTIVE3_MIB = 8755.22       # 3 workers aggregate
NAIVE_PER_WORKER_MIB = 271.66  # NOT actual PSS: (idle - active8) / 8
LAUNCHER_RSS_MIB = 195.6    # RSS only, PSS unknown
OBSERVED_PHYSICAL_CORES = 2


class Refusal(RuntimeError):
    """A forbidden derivation or a malformed measurement input."""


# --------------------------------------------------------------------------
# Exact measurement input
# --------------------------------------------------------------------------

# Identity of a measurement: the exact observed fields only (no label, no
# evidence token), mirroring the canonical source identity used elsewhere.
SAMPLE_IDENTITY_FIELDS = (
    "profile", "cgroup", "host", "t_s", "observed_memory_mib", "pss_mib",
    "cpu_delta_s", "elapsed_s",
)


@dataclass(frozen=True)
class MeasurementSample:
    """One exact worker footprint measurement.

    ``t_s`` is the end of the measurement window, ``elapsed_s`` its length, so
    the window is ``[t_s - elapsed_s, t_s]``. ``pss_mib`` may be ``None`` when
    PSS was not measured (that sample is then evidence ``UNKNOWN``).
    """

    profile: str
    cgroup: str
    host: str
    t_s: float
    observed_memory_mib: float
    pss_mib: Optional[float]
    cpu_delta_s: float
    elapsed_s: float
    workers: int = 1
    independent_evidence: Optional[str] = None
    scope: str = PER_PROFILE_SCOPE
    flags: Tuple[str, ...] = ()


def _finite_non_negative(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value)) and float(value) >= 0.0


def field_problems(sample: Any) -> Tuple[str, ...]:
    """Return the exact-field problems of a measurement (empty tuple = exact)."""
    problems = []
    for name in ("profile", "cgroup", "host"):
        value = getattr(sample, name, None)
        if not isinstance(value, str) or not value.strip():
            problems.append(name.upper() + "_EMPTY")
    for name in ("t_s", "observed_memory_mib", "cpu_delta_s"):
        if not _finite_non_negative(getattr(sample, name, None)):
            problems.append(name.upper() + "_INVALID")
    pss = getattr(sample, "pss_mib", None)
    if pss is not None and not _finite_non_negative(pss):
        problems.append("PSS_MIB_INVALID")
    elapsed = getattr(sample, "elapsed_s", None)
    if not _finite_non_negative(elapsed) or float(elapsed or 0) <= 0.0:
        problems.append("ELAPSED_S_INVALID")
    workers = getattr(sample, "workers", None)
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 0:
        problems.append("WORKERS_INVALID")
    return tuple(problems)


def _number(value: Optional[float]) -> str:
    return "UNKNOWN" if value is None else repr(float(value))


def source_digest(sample: Any) -> str:
    """SHA256 of the exact measurement identity (source-bound, deterministic)."""
    parts = []
    for name in SAMPLE_IDENTITY_FIELDS:
        value = getattr(sample, name, None)
        if name in ("profile", "cgroup", "host"):
            parts.append("" if value is None else str(value))
        else:
            parts.append(_number(value))
    return sha256("|".join(parts).encode("utf-8")).hexdigest()


def observation_source(record: Any) -> str:
    """SHA256 identity of an aggregate / launcher observation."""
    name = getattr(record, "name", None) or getattr(record, "profile", "")
    parts = [str(name), str(getattr(record, "workers", "")),
             _number(getattr(record, "observed_memory_mib", None)),
             _number(getattr(record, "rss_mib", None)),
             ",".join(sorted(getattr(record, "flags", ()) or ()))]
    return sha256("|".join(parts).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Evidence verdicts
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceVerdict:
    status: str
    reason: Optional[str]
    pss_mib: Optional[float]


def evidence_verdict(record: Any) -> EvidenceVerdict:
    """VALID only for a measured per-profile sample with PSS *and* independent
    evidence. Missing PSS or missing independent evidence => UNKNOWN. Naive
    derivations and aggregate scopes are never per-worker PSS."""
    flags = tuple(getattr(record, "flags", ()) or ())
    if FLAG_NOT_ACTUAL_PSS in flags:
        return EvidenceVerdict(STATUS_UNKNOWN, REASON_NOT_ACTUAL_PSS, None)
    if getattr(record, "scope", PER_PROFILE_SCOPE) != PER_PROFILE_SCOPE:
        return EvidenceVerdict(STATUS_UNKNOWN, REASON_AGGREGATE_SCOPE, None)
    pss = getattr(record, "pss_mib", None)
    if pss is None:
        return EvidenceVerdict(STATUS_UNKNOWN, REASON_MISSING_PSS, None)
    if not getattr(record, "independent_evidence", None):
        return EvidenceVerdict(STATUS_UNKNOWN,
                               REASON_MISSING_INDEPENDENT_EVIDENCE, None)
    return EvidenceVerdict(STATUS_VALID, None, float(pss))


# --------------------------------------------------------------------------
# Ledger: reject stale / overlap / duplicate
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    status: str
    reason: Optional[str]
    source_digest: Optional[str]


class MeasurementLedger:
    """In-memory acceptance ledger for exact measurements.

    Rejections: ``INVALID_FIELD`` (malformed exact input), ``DUPLICATE`` (same
    source identity already accepted), ``STALE`` (window does not advance the
    channel, or older than ``max_age_s`` relative to ``clock_s``) and
    ``OVERLAP`` (window intersects an accepted window on the same
    ``(profile, cgroup, host)`` channel). Different channels are independent.
    """

    def __init__(self, max_age_s: Optional[float] = None,
                 clock_s: Optional[float] = None) -> None:
        if (max_age_s is None) != (clock_s is None):
            raise Refusal("STALENESS_WINDOW_REQUIRES_MAX_AGE_AND_CLOCK")
        self._max_age_s = max_age_s
        self._clock_s = clock_s
        self._samples = []
        self._digests = set()

    @staticmethod
    def _channel(sample: Any) -> Tuple[str, str, str]:
        return (sample.profile, sample.cgroup, sample.host)

    @staticmethod
    def _window(sample: Any) -> Tuple[float, float]:
        return (float(sample.t_s) - float(sample.elapsed_s), float(sample.t_s))

    def add(self, sample: Any) -> Decision:
        problems = field_problems(sample)
        if problems:
            return Decision(STATUS_REJECTED,
                            REASON_INVALID_FIELD + ":" + "|".join(problems), None)
        digest = source_digest(sample)
        if digest in self._digests:
            return Decision(STATUS_REJECTED, REASON_DUPLICATE, digest)
        start, end = self._window(sample)
        prior = [s for s in self._samples if self._channel(s) == self._channel(sample)]
        if (self._max_age_s is not None
                and (self._clock_s - end) > self._max_age_s):
            return Decision(STATUS_REJECTED, REASON_STALE, digest)
        if any(s.t_s >= end for s in prior):
            return Decision(STATUS_REJECTED, REASON_STALE, digest)
        for other in prior:
            other_start, other_end = self._window(other)
            if start < other_end and other_start < end:
                return Decision(STATUS_REJECTED, REASON_OVERLAP, digest)
        self._samples.append(sample)
        self._digests.add(digest)
        return Decision(STATUS_ACCEPTED, None, digest)

    def samples(self) -> Tuple[Any, ...]:
        return tuple(self._samples)

    def valid_per_profile_samples(self) -> Tuple[Any, ...]:
        """Accepted measurements usable as per-worker PSS evidence."""
        return tuple(
            s for s in self._samples
            if s.scope == PER_PROFILE_SCOPE
            and evidence_verdict(s).status == STATUS_VALID
        )


# --------------------------------------------------------------------------
# Aggregate observations and the naive per-worker derivation
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class AggregateObservation:
    """Aggregate (host/cgroup-wide) memory observation: never per-worker PSS."""

    name: str
    workers: int
    observed_memory_mib: float
    pss_mib: Optional[float] = None
    independent_evidence: Optional[str] = None
    scope: str = AGGREGATE_SCOPE
    flags: Tuple[str, ...] = ()


@dataclass(frozen=True)
class LauncherObservation:
    """Launcher footprint with RSS only: PSS unknown => evidence UNKNOWN."""

    profile: str
    rss_mib: float
    pss_mib: Optional[float] = None
    independent_evidence: Optional[str] = None
    scope: str = PER_PROFILE_SCOPE
    flags: Tuple[str, ...] = (FLAG_RSS_ONLY, FLAG_PSS_UNKNOWN)


@dataclass(frozen=True)
class NaiveDerivation:
    """Arithmetic per-worker split of an aggregate delta.

    Explicitly ``NOT_ACTUAL_PSS``: it is not a proportional set measurement and
    must never be used as PSS or as a capacity basis.
    """

    per_worker_mib: float
    workers: int
    numerator_mib: float
    baseline_mib: float
    active_mib: float
    kind: str = FLAG_NOT_ACTUAL_PSS
    usable_as_pss: bool = False
    usable_for_capacity: bool = False
    flags: Tuple[str, ...] = (FLAG_NOT_ACTUAL_PSS,)
    scope: str = AGGREGATE_SCOPE
    pss_mib: Optional[float] = None
    independent_evidence: Optional[str] = None

    def as_pss(self) -> float:
        raise Refusal("NOT_ACTUAL_PSS: naive per-worker split is not PSS")


def naive_per_worker(baseline: AggregateObservation,
                     active: AggregateObservation) -> NaiveDerivation:
    """Record the naive aggregate split ``(baseline - active) / workers``.

    Provided only to keep the historical 271.66 MiB/worker figure explicit and
    quarantined; see :meth:`NaiveDerivation.as_pss`.
    """
    if active.workers <= 0:
        raise Refusal("NAIVE_SPLIT_REQUIRES_ACTIVE_WORKERS")
    numerator = round(float(baseline.observed_memory_mib)
                      - float(active.observed_memory_mib), 2)
    return NaiveDerivation(
        per_worker_mib=round(numerator / active.workers, 2),
        workers=active.workers,
        numerator_mib=numerator,
        baseline_mib=float(baseline.observed_memory_mib),
        active_mib=float(active.observed_memory_mib),
    )


def p95_from_aggregate(aggregates: Sequence[Any]) -> float:
    """Forbidden by the mandate: no P95 (or any percentile) from aggregates."""
    raise Refusal("P95_FROM_AGGREGATE_FORBIDDEN: aggregate data is confounded "
                  "and cannot yield a per-worker percentile (n=%d)"
                  % len(tuple(aggregates)))


def percentile_per_worker_mib(records: Sequence[Any], quantile: float) -> float:
    """Nearest-rank percentile over *valid measured per-profile* PSS samples.

    Strict: every supplied record must itself be valid measured per-profile
    evidence (PSS and independent evidence present). Aggregates, naive splits
    and RSS-only records raise :class:`Refusal` instead of being estimated.
    """
    if not 0.0 < float(quantile) <= 1.0:
        raise Refusal("INVALID_QUANTILE")
    values = []
    for record in records:
        verdict = evidence_verdict(record)
        if verdict.status != STATUS_VALID:
            raise Refusal("PERCENTILE_REQUIRES_VALID_PER_PROFILE_SAMPLE:%s"
                          % (verdict.reason or "UNKNOWN_RECORD"))
        values.append(verdict.pss_mib)
    if not values:
        raise Refusal("PERCENTILE_REQUIRES_VALID_PER_PROFILE_SAMPLE:EMPTY")
    values.sort()
    rank = max(1, int(math.ceil(float(quantile) * len(values))))
    return values[rank - 1]


# --------------------------------------------------------------------------
# Conservative capacity bound (advisory only, never a runtime action)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class HostFloor:
    """Measured zero-worker host memory floor (not a derived figure)."""

    mib: float
    measured: bool
    source: str


def host_floor_from(record: Any) -> HostFloor:
    """Host floor from an actual zero-worker measurement."""
    flags = tuple(getattr(record, "flags", ()) or ())
    if FLAG_NOT_ACTUAL_PSS in flags:
        raise Refusal("HOST_FLOOR_MUST_BE_MEASURED")
    if getattr(record, "workers", None) != 0:
        raise Refusal("HOST_FLOOR_REQUIRES_ZERO_WORKER_MEASUREMENT")
    memory = getattr(record, "observed_memory_mib", None)
    if not _finite_non_negative(memory):
        raise Refusal("HOST_FLOOR_MEASUREMENT_MISSING")
    return HostFloor(mib=float(memory), measured=True,
                     source=observation_source(record))


def cpu_heavy_worker_limit(physical_cores: int) -> int:
    """CPU-heavy workloads: at most one worker per observed physical core
    (2 observed physical cores => limit 2)."""
    if not isinstance(physical_cores, int) or isinstance(physical_cores, bool):
        raise Refusal("INVALID_PHYSICAL_CORES")
    if physical_cores < 0:
        raise Refusal("INVALID_PHYSICAL_CORES")
    return physical_cores


@dataclass(frozen=True)
class CapacityBound:
    """Advisory conservative bound. Never admits, downscales or stops anything."""

    status: str
    max_workers: Optional[int]
    memory_max_workers: Optional[int]
    cpu_heavy_max_workers: Optional[int]
    pss_basis_mib: Optional[float]
    host_floor_mib: Optional[float]
    host_total_mib: Optional[float]
    physical_cores: int
    cpu_heavy: bool
    reason: Optional[str]
    basis: Tuple[str, ...] = ()
    excluded: Tuple[str, ...] = ()
    runtime_action: str = RUNTIME_ACTION

    @property
    def advisory_only(self) -> bool:
        return True


def _unknown_bound(reason: str, cpu_limit: Optional[int], host_floor: HostFloor,
                   host_total_mib: Optional[float], physical_cores: int,
                   cpu_heavy: bool, basis: Tuple[str, ...] = (),
                   excluded: Tuple[str, ...] = ()) -> CapacityBound:
    return CapacityBound(
        status=STATUS_UNKNOWN, max_workers=None, memory_max_workers=None,
        cpu_heavy_max_workers=cpu_limit,
        pss_basis_mib=None,
        host_floor_mib=(host_floor.mib if host_floor.measured else None),
        host_total_mib=host_total_mib, physical_cores=physical_cores,
        cpu_heavy=cpu_heavy, reason=reason, basis=basis, excluded=excluded,
    )


def conservative_capacity_bound(
    records: Sequence[Any],
    *,
    host_floor: HostFloor,
    host_total_mib: Optional[float],
    physical_cores: int,
    cpu_heavy: bool = True,
) -> CapacityBound:
    """Conservative worker capacity bound, from valid measured per-profile
    samples and the measured host floor only.

    - Basis is the *worst observed* per-worker PSS (maximum, not an average).
    - Memory bound is ``floor((host_total - host_floor) / pss_basis)``.
    - CPU-heavy bound is at most one worker per observed physical core
      (2 observed physical cores => 2).
    - Any per-profile record with unknown footprint (missing PSS or missing
      independent evidence) makes the bound ``UNKNOWN``: an unbounded sample
      cannot be bounded away.
    - Aggregates and naive splits are excluded (never per-worker PSS) and
      reported in ``excluded``.
    - Pure function: no admission, no downscale, ``runtime_action == "NONE"``.
    """
    cpu_limit = cpu_heavy_worker_limit(physical_cores) if cpu_heavy else None
    if not isinstance(host_floor, HostFloor) or not host_floor.measured:
        return _unknown_bound("MISSING_MEASURED_HOST_FLOOR", cpu_limit,
                             host_floor, host_total_mib, physical_cores,
                             cpu_heavy)
    if not _finite_non_negative(host_total_mib) or float(host_total_mib) <= 0.0:
        return _unknown_bound("MISSING_MEASURED_HOST_TOTAL", cpu_limit,
                              host_floor, host_total_mib, physical_cores,
                              cpu_heavy)

    valid = []
    unknown_footprint = []
    excluded = []
    for record in records:
        verdict = evidence_verdict(record)
        if verdict.status == STATUS_VALID:
            valid.append(record)
        elif getattr(record, "scope", PER_PROFILE_SCOPE) == PER_PROFILE_SCOPE:
            unknown_footprint.append(record)
        else:
            excluded.append(observation_source(record) + ":"
                            + (verdict.reason or STATUS_UNKNOWN))
    if unknown_footprint:
        return _unknown_bound("UNKNOWN_FOOTPRINT_SAMPLE_PRESENT", cpu_limit,
                              host_floor, host_total_mib, physical_cores,
                              cpu_heavy, excluded=tuple(excluded))
    if not valid:
        return _unknown_bound("NO_VALID_PER_PROFILE_PSS_SAMPLE", cpu_limit,
                              host_floor, host_total_mib, physical_cores,
                              cpu_heavy, excluded=tuple(excluded))

    pss_basis = max(evidence_verdict(record).pss_mib for record in valid)
    if not _finite_non_negative(pss_basis) or float(pss_basis) <= 0.0:
        return _unknown_bound("INVALID_PSS_BASIS", cpu_limit, host_floor,
                              host_total_mib, physical_cores, cpu_heavy,
                              excluded=tuple(excluded))
    headroom = float(host_total_mib) - float(host_floor.mib)
    memory_max = 0 if headroom <= 0.0 else int(math.floor(headroom / pss_basis))
    max_workers = memory_max if cpu_limit is None else min(memory_max, cpu_limit)
    return CapacityBound(
        status=STATUS_BOUND, max_workers=max_workers,
        memory_max_workers=memory_max, cpu_heavy_max_workers=cpu_limit,
        pss_basis_mib=pss_basis, host_floor_mib=host_floor.mib,
        host_total_mib=float(host_total_mib), physical_cores=physical_cores,
        cpu_heavy=cpu_heavy, reason=None,
        basis=tuple(sorted(source_digest(record) for record in valid)),
        excluded=tuple(sorted(excluded)),
    )


# --------------------------------------------------------------------------
# Explicitly labelled synthetic fixture
# --------------------------------------------------------------------------


def synthetic_measurement(profile: str, cgroup: str, host: str, t_s: float,
                         observed_memory_mib: float,
                         pss_mib: Optional[float], cpu_delta_s: float,
                         elapsed_s: float, workers: int = 1,
                         independent_evidence: Optional[str] = None,
                         scope: str = PER_PROFILE_SCOPE,
                         flags: Tuple[str, ...] = ()) -> MeasurementSample:
    """Build an explicitly labelled synthetic measurement row."""
    return MeasurementSample(
        profile=profile, cgroup=cgroup, host=host, t_s=t_s,
        observed_memory_mib=observed_memory_mib, pss_mib=pss_mib,
        cpu_delta_s=cpu_delta_s, elapsed_s=elapsed_s, workers=workers,
        independent_evidence=independent_evidence, scope=scope,
        flags=tuple(flags) + (FLAG_SYNTHETIC,),
    )


@dataclass(frozen=True)
class SyntheticFixture:
    """Explicitly labelled synthetic fixture carrying the actual aggregates."""

    label: str
    idle: AggregateObservation
    active8: AggregateObservation
    active3: AggregateObservation
    naive: NaiveDerivation
    launcher: LauncherObservation
    physical_cores: int
    host_floor: HostFloor

    def records(self) -> Tuple[Any, ...]:
        return (self.idle, self.active8, self.active3, self.naive,
                self.launcher)

    def describe(self) -> Tuple[Tuple[str, Any], ...]:
        return (
            ("label", self.label),
            ("scope", SCOPE),
            ("idle_mib", self.idle.observed_memory_mib),
            ("idle_workers", self.idle.workers),
            ("active8_mib", self.active8.observed_memory_mib),
            ("active8_workers", self.active8.workers),
            ("active3_mib", self.active3.observed_memory_mib),
            ("active3_workers", self.active3.workers),
            ("naive_per_worker_mib", self.naive.per_worker_mib),
            ("naive_kind", self.naive.kind),
            ("launcher_rss_mib", self.launcher.rss_mib),
            ("launcher_pss_mib", self.launcher.pss_mib),
            ("physical_cores", self.physical_cores),
            ("host_floor_mib", self.host_floor.mib),
            ("runtime_action", RUNTIME_ACTION),
        )


def build_synthetic_fixture() -> SyntheticFixture:
    """Deterministic fixture: actual aggregate figures, explicitly labelled."""
    idle = AggregateObservation("idle", 0, IDLE_MIB,
                                flags=(FLAG_SYNTHETIC,))
    active8 = AggregateObservation("active8", 8, ACTIVE8_MIB,
                                   flags=(FLAG_SYNTHETIC, FLAG_CONFOUNDED))
    active3 = AggregateObservation("active3", 3, ACTIVE3_MIB,
                                   flags=(FLAG_SYNTHETIC,))
    naive = replace(naive_per_worker(idle, active8),
                    flags=(FLAG_SYNTHETIC, FLAG_NOT_ACTUAL_PSS))
    launcher = LauncherObservation(
        "launcher", rss_mib=LAUNCHER_RSS_MIB, pss_mib=None,
        flags=(FLAG_SYNTHETIC, FLAG_RSS_ONLY, FLAG_PSS_UNKNOWN))
    return SyntheticFixture(
        label=SYNTHETIC_FIXTURE_LABEL,
        idle=idle,
        active8=active8,
        active3=active3,
        naive=naive,
        launcher=launcher,
        physical_cores=OBSERVED_PHYSICAL_CORES,
        host_floor=host_floor_from(idle),
    )


__all__ = [
    "SCOPE", "SYNTHETIC_FIXTURE_LABEL", "PROHIBITED", "RUNTIME_ACTION",
    "ADMISSIBLE_RUNTIME_ACTIONS", "PER_PROFILE_SCOPE", "AGGREGATE_SCOPE",
    "FLAG_SYNTHETIC", "FLAG_CONFOUNDED", "FLAG_NOT_ACTUAL_PSS", "FLAG_RSS_ONLY",
    "FLAG_PSS_UNKNOWN", "STATUS_ACCEPTED", "STATUS_REJECTED",
    "REASON_INVALID_FIELD", "REASON_DUPLICATE", "REASON_OVERLAP", "REASON_STALE",
    "STATUS_VALID", "STATUS_UNKNOWN", "STATUS_BOUND",
    "IDLE_MIB", "ACTIVE8_MIB", "ACTIVE3_MIB", "NAIVE_PER_WORKER_MIB",
    "LAUNCHER_RSS_MIB", "OBSERVED_PHYSICAL_CORES",
    "Refusal", "MeasurementSample", "field_problems", "source_digest",
    "observation_source", "EvidenceVerdict", "evidence_verdict", "Decision",
    "MeasurementLedger", "AggregateObservation", "LauncherObservation",
    "NaiveDerivation", "naive_per_worker", "p95_from_aggregate",
    "percentile_per_worker_mib", "HostFloor", "host_floor_from",
    "cpu_heavy_worker_limit", "CapacityBound", "conservative_capacity_bound",
    "synthetic_measurement", "SyntheticFixture", "build_synthetic_fixture",
]
