"""R09 pure isolated DEV diagnostic: eligible per-route supply forecast.

Computes, per route, (a) the eligibility status of the supply and (b) a
leadtime/runway forecast, strictly from *measured* actual stock, arrival or
preparation fields of discrete observations.  Deterministic, side-effect free,
stdlib only.  This is a DEV diagnostic on historical fixtures, nothing else.

Measured supply inputs (the only inputs to any supply arithmetic):
  * actual stock  -- ``eligible_ready``
  * arrival       -- ``manifest``, ``terminal``, ``active``, ``waiting``
                     (measured pipeline counts), ``admission_rate`` (measured
                     arrival rate), ``lead_time_s`` (measured arrival lead time)
  * preparation   -- ``parked_last_three``, ``planned_last_three``
                     (measured preparation samples)

Never conflated with supply (echoed in ``quota_ignored`` / ``ignored_fields``
only, never counted):
  * temporary quota -- ``analytical_slots_free``, ``analytical_slots_total``
  * budget quota    -- ``headroom_usd``
  * any unrecognized field (e.g. synthetic or fake task claims)

Historical semantics: ``fixture_scope`` must be
``HISTORICAL_OBSERVATION_NOT_LIVE``; the diagnostic classifies discrete
historical observations only.

Hard scope guarantees (asserted by test_eligible_supply_forecast.py):
  * no runtime alteration or admission -- pure functions, frozen results,
    inputs never mutated, and no admission/alteration decision is produced;
  * no continuous telemetry claim -- no clock reads, no I/O, no network, no
    polling.  UNKNOWN is preserved whenever a measurement is absent (``None``
    in Python objects, rendered ``"UNKNOWN"`` by ``to_dict``);
  * horizon UNKNOWN absent arrival rates -- with ``admission_rate`` null the
    forecast horizon is not computable and stays UNKNOWN;
  * the staleness threshold is SYNTHETIC (explicit caller parameter or the
    explicit module default), never derived from telemetry or the wall clock.

Status vocabulary (per route, in fixture order):
  * ``READY_SUPPLY``     -- measured ready stock > 0.
  * ``NO_READY_BUFFER``  -- ready stock 0 while the measured arrival backlog
                            or the measured preparation signal is positive.
  * ``SOURCE_EXHAUSTED`` -- ready stock 0, backlog 0 and preparation measured
                            at zero: the measured source is dry.
  * ``SUPPLY_UNKNOWN``   -- ready stock 0, backlog 0 and preparation
                            unmeasured: exhaustion cannot be claimed, UNKNOWN
                            is preserved instead of inventing a zero.

Rejection vocabulary (raised as ``RejectedInput``):
  ``INCOMPATIBLE_SCHEMA``, ``INVALID_OBSERVATION``, ``TERMINAL_INCONSISTENCY``,
  ``DUPLICATE_OBSERVATION``, ``STALE_OBSERVATION``.

Forecast semantics (per route):
  * ``arrival_backlog`` = (manifest - terminal) - eligible_ready: measured
    non-terminal work that is not yet ready.
  * ``runway_s`` = seconds until the measured source dries up at the measured
    arrival pace: 0.0 when the backlog is already 0, else backlog divided by
    ``admission_rate``.  UNKNOWN when the arrival rate is absent or measured
    at zero (the backlog cannot be paced).
  * ``horizon_s`` = ``lead_time_s + runway_s`` and only when the arrival rate
    is measured positive and the lead time is measured.  Absent arrival rates
    the horizon is UNKNOWN (see acceptance).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from datetime import datetime
from typing import Any, Mapping, Optional, Sequence, Tuple

# --- scope guarantees -------------------------------------------------------

NO_RUNTIME_ALTERATION_OR_ADMISSION = True
CONTINUOUS_TELEMETRY_CLAIM = False

# --- schema -----------------------------------------------------------------

SCHEMA_ID = "R09-ELIGIBLE-SUPPLY-FIXTURE/1"
FIXTURE_SCOPE_HISTORICAL = "HISTORICAL_OBSERVATION_NOT_LIVE"

FIXTURE_KEYS = ("actual", "expected", "fixture_scope", "schema", "time_horizon")
REQUIRED_OBSERVATION_KEYS = (
    "active",
    "admission_rate",
    "eligible_ready",
    "headroom_usd",
    "lead_time_s",
    "manifest",
    "observed_at",
    "terminal",
    "waiting",
)
SUPPLY_MEASURED_KEYS = frozenset(
    (
        "active",
        "admission_rate",
        "eligible_ready",
        "lead_time_s",
        "manifest",
        "observed_at",
        "terminal",
        "waiting",
        "parked_last_three",
        "planned_last_three",
    )
)
QUOTA_KEYS = ("analytical_slots_free", "analytical_slots_total", "headroom_usd")

# --- statuses ---------------------------------------------------------------

STATUS_READY_SUPPLY = "READY_SUPPLY"
STATUS_NO_READY_BUFFER = "NO_READY_BUFFER"
STATUS_SOURCE_EXHAUSTED = "SOURCE_EXHAUSTED"
STATUS_SUPPLY_UNKNOWN = "SUPPLY_UNKNOWN"
KNOWN_STATUSES = (
    STATUS_READY_SUPPLY,
    STATUS_NO_READY_BUFFER,
    STATUS_SOURCE_EXHAUSTED,
    STATUS_SUPPLY_UNKNOWN,
)

UNKNOWN = "UNKNOWN"

# --- rejection codes --------------------------------------------------------

REJECT_INCOMPATIBLE = "INCOMPATIBLE_SCHEMA"
REJECT_INVALID = "INVALID_OBSERVATION"
REJECT_TERMINAL = "TERMINAL_INCONSISTENCY"
REJECT_DUPLICATE = "DUPLICATE_OBSERVATION"
REJECT_STALE = "STALE_OBSERVATION"
REJECT_CODES = (
    REJECT_INCOMPATIBLE,
    REJECT_INVALID,
    REJECT_TERMINAL,
    REJECT_DUPLICATE,
    REJECT_STALE,
)

# SYNTHETIC staleness threshold: an explicit caller parameter (or this explicit
# default), in seconds.  Never derived from telemetry; pass ``None`` to leave
# freshness UNKNOWN (no staleness claim at all).
SYNTHETIC_MAX_AGE_S = 3600.0

_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class RejectedInput(ValueError):
    """An observation/fixture that failed a negative check.

    ``code`` is one of :data:`REJECT_CODES`; ``detail`` is a plain explanation.
    Rejection is a diagnostic output of this module, never an admission or a
    runtime alteration.
    """

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


# --- canonical digests (evidence pinning) -----------------------------------


def canonical_json(obj: Any) -> str:
    """Canonical compact sorted JSON text used for evidence digests."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def canonical_sha256(obj: Any) -> str:
    """SHA-256 of :func:`canonical_json` (fixture evidence pinning)."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


# --- raw field validation ---------------------------------------------------


def _reject(code: str, detail: str) -> "RejectedInput":
    return RejectedInput(code, detail)


def _parse_ts(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not _TS_RE.fullmatch(value):
        raise _reject(REJECT_INVALID, f"{label} must be YYYY-MM-DDTHH:MM:SSZ, got {value!r}")
    try:
        return datetime.strptime(value, _TS_FORMAT)
    except ValueError:
        raise _reject(REJECT_INVALID, f"{label} is not a real timestamp: {value!r}")


def _require_count(raw: Mapping[str, Any], key: str) -> int:
    if key not in raw:
        raise _reject(REJECT_INVALID, f"missing required field {key!r}")
    value = raw[key]
    if type(value) is not int or value < 0:
        raise _reject(REJECT_INVALID, f"{key} must be a non-negative integer, got {value!r}")
    return value


def _optional_rate(raw: Mapping[str, Any], key: str) -> Optional[float]:
    value = raw.get(key)
    if value is None:
        return None  # unmeasured: UNKNOWN preserved
    if type(value) not in (int, float) or value < 0 or value != value or value == float("inf"):
        raise _reject(REJECT_INVALID, f"{key} must be null or a finite non-negative number, got {value!r}")
    return float(value)


def _optional_count(raw: Mapping[str, Any], key: str) -> Optional[int]:
    if key not in raw:
        return None
    value = raw[key]
    if type(value) is not int or value < 0:
        raise _reject(REJECT_INVALID, f"{key} must be a non-negative integer, got {value!r}")
    return value


def _preparation_samples(raw: Mapping[str, Any], key: str) -> Optional[Tuple[int, int, int]]:
    if key not in raw:
        return None
    value = raw[key]
    if type(value) is not list or len(value) != 3:
        raise _reject(REJECT_INVALID, f"{key} must be a list of exactly 3 counts, got {value!r}")
    out = []
    for item in value:
        if type(item) is not int or item < 0:
            raise _reject(REJECT_INVALID, f"{key} entries must be non-negative integers, got {value!r}")
        out.append(item)
    return (out[0], out[1], out[2])


def _headroom_echo(raw: Mapping[str, Any]) -> str:
    value = raw.get("headroom_usd")
    if type(value) not in (str, int, float) or isinstance(value, bool):
        raise _reject(REJECT_INVALID, f"headroom_usd must be a decimal string or number, got {value!r}")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation:
        raise _reject(REJECT_INVALID, f"headroom_usd is not a decimal, got {value!r}")
    if not parsed.is_finite() or parsed < 0:
        raise _reject(REJECT_INVALID, f"headroom_usd must be finite and non-negative, got {value!r}")
    return str(value)


# --- observation ------------------------------------------------------------


@dataclass(frozen=True)
class Observation:
    """One measured per-route snapshot.  Frozen: no runtime alteration."""

    route: str
    observed_at: str
    active: int
    waiting: int
    manifest: int
    terminal: int
    eligible_ready: int
    admission_rate: Optional[float]
    lead_time_s: Optional[float]
    headroom_usd: str
    analytical_slots_free: Optional[int]
    analytical_slots_total: Optional[int]
    parked_last_three: Optional[Tuple[int, int, int]]
    planned_last_three: Optional[Tuple[int, int, int]]
    ignored_fields: Tuple[str, ...] = field(default=())

    @property
    def in_pipeline(self) -> int:
        """Measured non-terminal work (arrival side of the source)."""
        return self.manifest - self.terminal

    @property
    def arrival_backlog(self) -> int:
        """Measured non-terminal work not yet ready (arrival backlog)."""
        return self.in_pipeline - self.eligible_ready

    @property
    def preparation_signal(self) -> Optional[int]:
        """Measured preparation activity, or None when preparation is unmeasured."""
        if self.parked_last_three is None or self.planned_last_three is None:
            return None
        return sum(self.parked_last_three) + sum(self.planned_last_three)

    @property
    def quota_ignored(self) -> Mapping[str, Any]:
        """Temporary quota echoes: measured, but never supply."""
        return {
            "analytical_slots_free": self.analytical_slots_free,
            "analytical_slots_total": self.analytical_slots_total,
            "headroom_usd": self.headroom_usd,
        }


def parse_observation(
    raw: Any,
    *,
    reference_at: Optional[str] = None,
    max_age_s: Optional[float] = SYNTHETIC_MAX_AGE_S,
    route_default: str = "route[0]",
) -> Observation:
    """Validate one raw measured snapshot (negative checks raise ``RejectedInput``).

    ``reference_at`` + ``max_age_s`` enforce the SYNTHETIC staleness window;
    with ``reference_at=None`` freshness stays UNKNOWN for this standalone
    parse.  ``max_age_s=None`` disables the staleness claim entirely.
    """
    if not isinstance(raw, Mapping):
        raise _reject(REJECT_INCOMPATIBLE, f"observation must be a mapping, got {type(raw).__name__}")
    for key in REQUIRED_OBSERVATION_KEYS:
        if key not in raw:
            raise _reject(REJECT_INVALID, f"missing required field {key!r}")

    route = raw.get("route", route_default)
    if not isinstance(route, str) or not route:
        raise _reject(REJECT_INVALID, f"route must be a non-empty string, got {route!r}")

    observed_at = raw.get("observed_at")
    _parse_ts(observed_at, "observed_at")

    active = _require_count(raw, "active")
    waiting = _require_count(raw, "waiting")
    manifest = _require_count(raw, "manifest")
    terminal = _require_count(raw, "terminal")
    eligible_ready = _require_count(raw, "eligible_ready")

    admission_rate = _optional_rate(raw, "admission_rate")
    lead_time_s = _optional_rate(raw, "lead_time_s")
    headroom_usd = _headroom_echo(raw)
    slots_free = _optional_count(raw, "analytical_slots_free")
    slots_total = _optional_count(raw, "analytical_slots_total")
    if slots_free is not None and slots_total is not None and slots_free > slots_total:
        raise _reject(REJECT_INVALID, "analytical_slots_free exceeds analytical_slots_total")

    parked = _preparation_samples(raw, "parked_last_three")
    planned = _preparation_samples(raw, "planned_last_three")
    if (parked is None) != (planned is None):
        raise _reject(REJECT_INVALID, "parked_last_three and planned_last_three must be measured together")

    # Cross-field terminal accounting: the measured pipeline cannot exceed the
    # measured manifest, and terminal cannot overrun it.
    in_pipeline = manifest - terminal
    if terminal > manifest:
        raise _reject(
            REJECT_TERMINAL,
            f"terminal {terminal} overruns manifest {manifest}",
        )
    if active + waiting + eligible_ready > in_pipeline:
        raise _reject(
            REJECT_TERMINAL,
            "measured active+waiting+eligible_ready exceeds manifest-terminal "
            f"({active}+{waiting}+{eligible_ready} > {in_pipeline})",
        )

    ignored = tuple(sorted(set(raw) - SUPPLY_MEASURED_KEYS - set(QUOTA_KEYS) - {"route"}))

    observation = Observation(
        route=route,
        observed_at=observed_at,
        active=active,
        waiting=waiting,
        manifest=manifest,
        terminal=terminal,
        eligible_ready=eligible_ready,
        admission_rate=admission_rate,
        lead_time_s=lead_time_s,
        headroom_usd=headroom_usd,
        analytical_slots_free=slots_free,
        analytical_slots_total=slots_total,
        parked_last_three=parked,
        planned_last_three=planned,
        ignored_fields=ignored,
    )
    if reference_at is not None:
        _check_window(observation, reference_at, max_age_s)
    return observation


def _check_window(
    observation: Observation,
    reference_at: str,
    max_age_s: Optional[float],
) -> None:
    """SYNTHETIC freshness window: rejects stale or future-of-reference rows."""
    ref_dt = _parse_ts(reference_at, "reference_at")
    obs_dt = _parse_ts(observation.observed_at, "observed_at")
    age_s = (ref_dt - obs_dt).total_seconds()
    if age_s < 0:
        raise _reject(
            REJECT_INVALID,
            f"observation {observation.observed_at} is in the future of reference {reference_at}",
        )
    if max_age_s is not None and age_s > max_age_s:
        raise _reject(
            REJECT_STALE,
            f"observation {observation.observed_at} is {age_s}s old vs synthetic "
            f"threshold {max_age_s}s (reference {reference_at})",
        )


# --- fixture ----------------------------------------------------------------


@dataclass(frozen=True)
class Fixture:
    """Parsed historical fixture.  Frozen: no runtime alteration."""

    schema: str
    fixture_scope: str
    declared_time_horizon_s: Optional[float]
    observations: Tuple[Observation, ...]
    expected: Tuple[str, ...]
    raw: Mapping[str, Any]


def parse_fixture(
    raw: Any,
    *,
    reference_at: Optional[str] = None,
    max_age_s: Optional[float] = SYNTHETIC_MAX_AGE_S,
) -> Fixture:
    """Validate a whole fixture.  Negative checks raise ``RejectedInput``.

    Deterministic check order: envelope compatibility, per-entry parse
    (invalid/terminal), duplicates, then the SYNTHETIC staleness window against
    ``reference_at`` or the fixture's own newest ``observed_at`` (never the
    wall clock).
    """
    if not isinstance(raw, Mapping):
        raise _reject(REJECT_INCOMPATIBLE, f"fixture must be a mapping, got {type(raw).__name__}")
    for key in FIXTURE_KEYS:
        if key not in raw:
            raise _reject(REJECT_INCOMPATIBLE, f"missing fixture key {key!r}")
    if raw.get("schema") != SCHEMA_ID:
        raise _reject(REJECT_INCOMPATIBLE, f"unsupported schema {raw.get('schema')!r}")
    if raw.get("fixture_scope") != FIXTURE_SCOPE_HISTORICAL:
        raise _reject(
            REJECT_INCOMPATIBLE,
            f"unsupported fixture_scope {raw.get('fixture_scope')!r}: "
            "only discrete historical observations are in scope",
        )

    actual = raw.get("actual")
    if type(actual) is not list:
        raise _reject(REJECT_INCOMPATIBLE, f"actual must be a list, got {type(actual).__name__}")
    expected = raw.get("expected")
    if type(expected) is not list or any(not isinstance(item, str) for item in expected):
        raise _reject(REJECT_INCOMPATIBLE, "expected must be a list of status strings")

    time_horizon = raw.get("time_horizon")
    if time_horizon is not None and (
        type(time_horizon) not in (int, float)
        or time_horizon < 0
        or time_horizon != time_horizon
        or time_horizon == float("inf")
    ):
        raise _reject(REJECT_INVALID, f"time_horizon must be null or a non-negative number, got {time_horizon!r}")

    observations = tuple(
        parse_observation(entry, route_default=f"route[{index}]")
        for index, entry in enumerate(actual)
    )

    if len(expected) != len(observations):
        raise _reject(
            REJECT_INVALID,
            f"expected has {len(expected)} statuses for {len(observations)} routes",
        )
    for status in expected:
        if status not in KNOWN_STATUSES:
            raise _reject(REJECT_INVALID, f"unknown expected status {status!r}")

    # Duplicates: one current measured snapshot per route identity; an exact
    # repeated anonymous row is a duplicated ingestion.
    seen_routes = set()
    seen_rows = set()
    for entry, observation in zip(actual, observations):
        if "route" in entry:
            if observation.route in seen_routes:
                raise _reject(REJECT_DUPLICATE, f"route {observation.route!r} observed more than once")
            seen_routes.add(observation.route)
        else:
            row_key = (observation.observed_at, canonical_json(entry))
            if row_key in seen_rows:
                raise _reject(REJECT_DUPLICATE, f"identical anonymous row at {observation.observed_at} observed twice")
            seen_rows.add(row_key)

    if reference_at is None and observations:
        reference_at = max(observation.observed_at for observation in observations)
    if reference_at is not None:
        for observation in observations:
            _check_window(observation, reference_at, max_age_s)

    return Fixture(
        schema=str(raw["schema"]),
        fixture_scope=str(raw["fixture_scope"]),
        declared_time_horizon_s=None if time_horizon is None else float(time_horizon),
        observations=observations,
        expected=tuple(expected),
        raw=raw,
    )


# --- forecast ---------------------------------------------------------------


def _unknown(value: Any) -> Any:
    return UNKNOWN if value is None else value


@dataclass(frozen=True)
class RouteForecast:
    """Per-route eligible supply status and leadtime/runway forecast."""

    route: str
    observed_at: str
    status: str
    eligible_supply_ready: int
    arrival_backlog: int
    preparation_signal: Optional[int]
    arrival_rate_s: Optional[float]
    lead_time_s: Optional[float]
    runway_s: Optional[float]
    horizon_s: Optional[float]
    quota_ignored: Mapping[str, Any]
    ignored_fields: Tuple[str, ...]

    def to_dict(self) -> dict:
        """JSON-ready view; unmeasured quantities render as ``"UNKNOWN"``."""
        return {
            "route": self.route,
            "observed_at": self.observed_at,
            "status": self.status,
            "eligible_supply_ready": self.eligible_supply_ready,
            "arrival_backlog": self.arrival_backlog,
            "preparation_signal": _unknown(self.preparation_signal),
            "arrival_rate_s": _unknown(self.arrival_rate_s),
            "lead_time_s": _unknown(self.lead_time_s),
            "runway_s": _unknown(self.runway_s),
            "horizon_s": _unknown(self.horizon_s),
            "quota_ignored": {key: _unknown(value) for key, value in self.quota_ignored.items()},
            "ignored_fields": list(self.ignored_fields),
        }


def forecast_route(observation: Observation) -> RouteForecast:
    """Pure per-route forecast from measured stock/arrival/preparation only."""
    backlog = observation.arrival_backlog
    preparation = observation.preparation_signal

    if observation.eligible_ready > 0:
        status = STATUS_READY_SUPPLY
    elif backlog > 0 or (preparation is not None and preparation > 0):
        status = STATUS_NO_READY_BUFFER
    elif preparation is None:
        status = STATUS_SUPPLY_UNKNOWN
    else:
        status = STATUS_SOURCE_EXHAUSTED

    if backlog <= 0:
        runway_s = 0.0
    elif observation.admission_rate is None or observation.admission_rate <= 0:
        runway_s = None  # arrival rate absent or zero: UNKNOWN, never invented
    else:
        runway_s = backlog / observation.admission_rate

    if (
        observation.admission_rate is not None
        and observation.admission_rate > 0
        and observation.lead_time_s is not None
    ):
        horizon_s = observation.lead_time_s + (runway_s if runway_s is not None else 0.0)
    else:
        horizon_s = None  # horizon UNKNOWN absent arrival rates

    return RouteForecast(
        route=observation.route,
        observed_at=observation.observed_at,
        status=status,
        eligible_supply_ready=observation.eligible_ready,
        arrival_backlog=backlog,
        preparation_signal=preparation,
        arrival_rate_s=observation.admission_rate,
        lead_time_s=observation.lead_time_s,
        runway_s=runway_s,
        horizon_s=horizon_s,
        quota_ignored=observation.quota_ignored,
        ignored_fields=observation.ignored_fields,
    )


@dataclass(frozen=True)
class FixtureReport:
    """Fixture-level diagnostic report.  Frozen: no runtime alteration."""

    schema: str
    fixture_scope: str
    fixture_sha256: str
    declared_time_horizon_s: Optional[float]
    reference_observed_at: Optional[str]
    expected: Tuple[str, ...]
    routes: Tuple[RouteForecast, ...]
    matches_expected: bool
    overall_runway_s: Optional[float]
    overall_horizon_s: Optional[float]

    def to_dict(self) -> dict:
        """JSON-ready view; unmeasured quantities render as ``"UNKNOWN"``."""
        return {
            "schema": self.schema,
            "fixture_scope": self.fixture_scope,
            "fixture_sha256": self.fixture_sha256,
            "declared_time_horizon_s": _unknown(self.declared_time_horizon_s),
            "reference_observed_at": _unknown(self.reference_observed_at),
            "expected": list(self.expected),
            "routes": [route.to_dict() for route in self.routes],
            "matches_expected": self.matches_expected,
            "overall_runway_s": _unknown(self.overall_runway_s),
            "overall_horizon_s": _unknown(self.overall_horizon_s),
        }


def analyze_fixture(
    raw: Any,
    *,
    reference_at: Optional[str] = None,
    max_age_s: Optional[float] = SYNTHETIC_MAX_AGE_S,
) -> FixtureReport:
    """One-shot diagnostic: validate, forecast every route, compare to expected.

    Pure and deterministic; unmeasured quantities stay UNKNOWN.  This function
    performs no admission, no runtime alteration and no telemetry.
    """
    fixture = parse_fixture(raw, reference_at=reference_at, max_age_s=max_age_s)
    routes = tuple(forecast_route(observation) for observation in fixture.observations)
    statuses = tuple(route.status for route in routes)

    runways = [route.runway_s for route in routes]
    horizons = [route.horizon_s for route in routes]
    overall_runway_s = min(runways) if runways and all(r is not None for r in runways) else None
    overall_horizon_s = min(horizons) if horizons and all(h is not None for h in horizons) else None

    return FixtureReport(
        schema=fixture.schema,
        fixture_scope=fixture.fixture_scope,
        fixture_sha256=canonical_sha256(fixture.raw),
        declared_time_horizon_s=fixture.declared_time_horizon_s,
        reference_observed_at=(
            reference_at
            if reference_at is not None
            else (max((o.observed_at for o in fixture.observations), default=None))
        ),
        expected=fixture.expected,
        routes=routes,
        matches_expected=statuses == fixture.expected,
        overall_runway_s=overall_runway_s,
        overall_horizon_s=overall_horizon_s,
    )
