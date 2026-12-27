"""M02 -> M06 refusal calibration user journey (V27 pure-stdlib candidate).

End-to-end, side-effect-free routing of one chat turn:

1. M02 verifies its abstention record (``JARVIS-M02-ABSTENTION-VERIFIER/1``);
2. the chat caller routes an abstention through the M06 calibration fixtures;
3. the journey emits a **refusal decision with a recorded calibration id**,
   an **abstention** when the calibration fixture is missing, or a
   **rejection** when the M02 verifier output is malformed.

Fail-closed contract (order matters):

* The M02 verifier output is structurally validated *before* any M06
  calibration is consulted.  Any defect -- wrong schema, missing/unknown
  field, wrong type, non-finite or out-of-range confidence, an answer
  smuggled in beside ``abstain=True`` -- yields ``REJECT`` with
  ``calibration_applied is False`` and ``calibration_id is None``: M06
  calibration is never applied to rejected output.
* An abstention whose ``calibration_id`` has no fixture in the M06 fixture
  map yields ``ABSTAIN``: no calibration id is recorded, and no confident
  answer is ever emitted (``answer is None`` and ``confidence is None``).
* A malformed M06 fixture (bad bins, id/key mismatch, out-of-range rates)
  also fails closed to ``REJECT`` before any calibration error is computed.
* Only ``REFUSAL`` records a calibration id; ``REFUSAL`` and ``ABSTAIN``
  never carry a confident answer.

Regression support: :func:`evaluate_suite` turns a batch of verifier outputs
into :class:`SuiteMetrics` (refusal rate plus mean applied calibration
error), and :func:`check_regression` compares those metrics with the frozen
**current candidate** baseline :data:`CURRENT_CANDIDATE_BASELINE`, raising
:class:`RegressionDrift` on any measurable drift beyond
:data:`DRIFT_TOLERANCE`.

References: PRODUCT:F02 (queue/resume/idempotent conversation routing),
PRODUCT:F06 (calibrated refusal/abstention behaviour).  Pure standard
library, in-memory inputs only: no I/O, no network, no wall clock, no model
call, no secret and no production mutation.  Local M02 DEV candidate only;
not a product or qualification result.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math
import re
from types import MappingProxyType
from typing import Any, Dict, Optional, Tuple

# --- schemas ---------------------------------------------------------------

SCHEMA = "JARVIS-M02-M06-REFUSAL-CALIBRATION-JOURNEY/1"
DECISION_SCHEMA = "JARVIS-M02-M06-REFUSAL-DECISION/1"
VERIFIER_SCHEMA = "JARVIS-M02-ABSTENTION-VERIFIER/1"

SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F06")

# --- decisions -------------------------------------------------------------

REFUSAL = "refusal"
ABSTAIN = "abstain"
REJECT = "reject"
NO_REFUSAL = "no_refusal"
DECISIONS = (REFUSAL, ABSTAIN, REJECT, NO_REFUSAL)

# Stable reason codes (first element of every non-empty ``reasons`` tuple).
REASON_NOT_A_MAPPING = "NOT_A_MAPPING"
REASON_MISSING_FIELD = "MISSING_FIELD"
REASON_UNKNOWN_FIELD = "UNKNOWN_FIELD"
REASON_SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
REASON_TYPE_MISMATCH = "TYPE_MISMATCH"
REASON_EMPTY_VALUE = "EMPTY_VALUE"
REASON_VALUE_TOO_LONG = "VALUE_TOO_LONG"
REASON_INVALID_IDENTIFIER = "INVALID_IDENTIFIER"
REASON_CONFIDENCE_OUT_OF_RANGE = "CONFIDENCE_OUT_OF_RANGE"
REASON_NON_FINITE_CONFIDENCE = "NON_FINITE_CONFIDENCE"
REASON_ABSTAIN_WITH_ANSWER = "ABSTAIN_WITH_ANSWER"
REASON_MISSING_ANSWER = "MISSING_ANSWER"
REASON_NO_ABSTENTION = "NO_ABSTENTION"
REASON_MISSING_CALIBRATION_FIXTURE = "MISSING_CALIBRATION_FIXTURE"
REASON_MALFORMED_CALIBRATION_FIXTURE = "MALFORMED_CALIBRATION_FIXTURE"
REASON_FIXTURE_KEY_MISMATCH = "FIXTURE_KEY_MISMATCH"
REASON_FIXTURES_INVALID = "FIXTURES_INVALID"

# Journey routes, recorded on every decision.
ROUTE_REJECT = ("m02_verify", "reject")
ROUTE_NO_ABSTENTION = ("m02_verify", "no_refusal")
ROUTE_MISSING_FIXTURE = ("m02_verify", "m06_fixture_missing", "abstain")
ROUTE_MALFORMED_FIXTURE = ("m02_verify", "m06_fixture_rejected", "reject")
ROUTE_REFUSAL = ("m02_verify", "m06_calibrate", "refusal")

# --- bounds ----------------------------------------------------------------

DRIFT_TOLERANCE = 1e-9
METRIC_PLACES = 12
MAX_BINS = 32
MAX_ID_LENGTH = 64
MAX_REASON_LENGTH = 200
MAX_ANSWER_LENGTH = 2000

_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")

_VERIFIER_REQUIRED_FIELDS = frozenset(
    {"schema", "verifier_id", "abstain", "confidence", "reason", "calibration_id"}
)
_VERIFIER_OPTIONAL_FIELDS = frozenset({"answer"})
_VERIFIER_FIELDS = _VERIFIER_REQUIRED_FIELDS | _VERIFIER_OPTIONAL_FIELDS

_BIN_FIELDS = frozenset({"confidence", "count", "outcome_rate"})


# --- typed failures --------------------------------------------------------


class JourneyError(Exception):
    """Base class carrying a stable ``reason`` code and optional detail."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason if not detail else f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class VerifierOutputError(JourneyError):
    """M02 verifier output is malformed; raised before M06 calibration."""


class FixtureError(JourneyError):
    """M06 calibration fixture is malformed or does not match its key."""


class RegressionDrift(AssertionError):
    """Refusal rate or calibration error drifted from the current candidate."""

    def __init__(
        self,
        metric: str,
        observed: Optional[float],
        expected: Optional[float],
        delta: Optional[float],
        tolerance: float,
    ) -> None:
        super().__init__(
            f"{metric} drift: observed={observed!r} expected={expected!r} "
            f"delta={delta!r} tolerance={tolerance!r}"
        )
        self.metric = metric
        self.observed = observed
        self.expected = expected
        self.delta = delta
        self.tolerance = tolerance


# --- validated M02 verifier output ----------------------------------------


@dataclass(frozen=True)
class VerifierOutput:
    """A structurally valid M02 abstention verifier record."""

    schema: str
    verifier_id: str
    abstain: bool
    confidence: float
    reason: str
    calibration_id: str
    answer: Optional[str]


def _as_str(value: Any, field: str, *, max_length: int, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise VerifierOutputError(REASON_TYPE_MISMATCH, field)
    if not allow_empty and not value:
        raise VerifierOutputError(REASON_EMPTY_VALUE, field)
    if len(value) > max_length:
        raise VerifierOutputError(REASON_VALUE_TOO_LONG, field)
    return value


def _as_identifier(value: Any, field: str) -> str:
    text = _as_str(value, field, max_length=MAX_ID_LENGTH)
    if not _IDENTIFIER_RE.match(text):
        raise VerifierOutputError(REASON_INVALID_IDENTIFIER, field)
    return text


def _as_confidence(value: Any, field: str = "confidence") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VerifierOutputError(REASON_TYPE_MISMATCH, field)
    number = float(value)
    if not math.isfinite(number):
        raise VerifierOutputError(REASON_NON_FINITE_CONFIDENCE, field)
    if not 0.0 <= number <= 1.0:
        raise VerifierOutputError(REASON_CONFIDENCE_OUT_OF_RANGE, field)
    return number


def parse_verifier_output(raw: Any) -> VerifierOutput:
    """Validate one raw M02 verifier record; raise :class:`VerifierOutputError`.

    This runs strictly before any M06 fixture lookup, so a rejected record can
    never reach calibration.
    """
    if not isinstance(raw, Mapping):
        raise VerifierOutputError(REASON_NOT_A_MAPPING, type(raw).__name__)
    for key in raw:
        if not isinstance(key, str):
            raise VerifierOutputError(REASON_UNKNOWN_FIELD, repr(key))
    unknown = sorted(set(raw) - _VERIFIER_FIELDS)
    if unknown:
        raise VerifierOutputError(REASON_UNKNOWN_FIELD, unknown[0])
    missing = sorted(_VERIFIER_REQUIRED_FIELDS - set(raw))
    if missing:
        raise VerifierOutputError(REASON_MISSING_FIELD, missing[0])

    schema = raw["schema"]
    if not isinstance(schema, str):
        raise VerifierOutputError(REASON_TYPE_MISMATCH, "schema")
    if schema != VERIFIER_SCHEMA:
        raise VerifierOutputError(REASON_SCHEMA_MISMATCH, schema)

    verifier_id = _as_identifier(raw["verifier_id"], "verifier_id")

    abstain = raw["abstain"]
    if not isinstance(abstain, bool):
        raise VerifierOutputError(REASON_TYPE_MISMATCH, "abstain")

    confidence = _as_confidence(raw["confidence"])

    reason = _as_str(raw["reason"], "reason", max_length=MAX_REASON_LENGTH)

    calibration_id = _as_identifier(raw["calibration_id"], "calibration_id")

    answer = raw.get("answer")
    if answer is not None:
        answer = _as_str(
            answer, "answer", max_length=MAX_ANSWER_LENGTH, allow_empty=False
        )
    if abstain:
        if answer is not None:
            raise VerifierOutputError(REASON_ABSTAIN_WITH_ANSWER, "answer")
    elif answer is None:
        raise VerifierOutputError(REASON_MISSING_ANSWER, "answer")

    return VerifierOutput(
        schema=schema,
        verifier_id=verifier_id,
        abstain=abstain,
        confidence=confidence,
        reason=reason,
        calibration_id=calibration_id,
        answer=answer,
    )


# --- M06 calibration fixtures ---------------------------------------------


@dataclass(frozen=True)
class CalibrationBin:
    """One reliability bin: mean confidence vs. observed outcome rate."""

    confidence: float
    count: int
    outcome_rate: float


@dataclass(frozen=True)
class CalibrationFixture:
    """An M06 calibration fixture: a non-empty, bounded set of bins."""

    calibration_id: str
    bins: Tuple[CalibrationBin, ...]


def _as_rate(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FixtureError(REASON_TYPE_MISMATCH, field)
    number = float(value)
    if not math.isfinite(number):
        raise FixtureError(REASON_TYPE_MISMATCH, field)
    if not 0.0 <= number <= 1.0:
        raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, field)
    return number


def _fixture_identifier(value: Any) -> str:
    if not isinstance(value, str):
        raise FixtureError(REASON_TYPE_MISMATCH, "calibration_id")
    if not value or len(value) > MAX_ID_LENGTH:
        raise FixtureError(REASON_EMPTY_VALUE, "calibration_id")
    if not _IDENTIFIER_RE.match(value):
        raise FixtureError(REASON_INVALID_IDENTIFIER, "calibration_id")
    return value


def _coerce_bin(item: Any) -> CalibrationBin:
    if isinstance(item, CalibrationBin):
        confidence = _as_rate(item.confidence, "bin.confidence")
        outcome_rate = _as_rate(item.outcome_rate, "bin.outcome_rate")
        count = item.count
        if isinstance(count, bool) or not isinstance(count, int):
            raise FixtureError(REASON_TYPE_MISMATCH, "bin.count")
        if count <= 0:
            raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, "bin.count")
        return CalibrationBin(confidence=confidence, count=count, outcome_rate=outcome_rate)
    if not isinstance(item, Mapping):
        raise FixtureError(REASON_TYPE_MISMATCH, "bin")
    unknown = sorted(set(item) - _BIN_FIELDS) if all(
        isinstance(k, str) for k in item
    ) else [repr(k) for k in item if not isinstance(k, str)]
    if unknown:
        raise FixtureError(REASON_UNKNOWN_FIELD, str(unknown[0]))
    missing = sorted(_BIN_FIELDS - set(item))
    if missing:
        raise FixtureError(REASON_MISSING_FIELD, missing[0])
    return CalibrationBin(
        confidence=_as_rate(item["confidence"], "bin.confidence"),
        count=_coerce_count(item["count"]),
        outcome_rate=_as_rate(item["outcome_rate"], "bin.outcome_rate"),
    )


def _coerce_count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FixtureError(REASON_TYPE_MISMATCH, "bin.count")
    if value <= 0:
        raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, "bin.count")
    return value


def coerce_fixture(key: Any, value: Any) -> CalibrationFixture:
    """Validate ``value`` (mapping or fixture) and bind it to map ``key``."""
    if isinstance(value, CalibrationFixture):
        fixture = CalibrationFixture(
            calibration_id=value.calibration_id,
            bins=tuple(_coerce_bin(b) for b in value.bins),
        )
    elif isinstance(value, Mapping):
        raw_id = value.get("calibration_id", key)
        raw_bins = value.get("bins")
        if not isinstance(raw_bins, (list, tuple)):
            raise FixtureError(REASON_TYPE_MISMATCH, "bins")
        fixture = CalibrationFixture(
            calibration_id=_fixture_identifier(raw_id),
            bins=tuple(_coerce_bin(b) for b in raw_bins),
        )
    else:
        raise FixtureError(REASON_TYPE_MISMATCH, "fixture")

    fixture = CalibrationFixture(
        calibration_id=_fixture_identifier(fixture.calibration_id),
        bins=fixture.bins,
    )
    if fixture.calibration_id != key:
        raise FixtureError(
            REASON_FIXTURE_KEY_MISMATCH,
            f"{fixture.calibration_id!r} != {key!r}",
        )
    if not fixture.bins:
        raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, "bins")
    if len(fixture.bins) > MAX_BINS:
        raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, "bins:too_many")
    return fixture


def calibration_error(fixture: CalibrationFixture) -> float:
    """Expected calibration error of a fixture (bin-count-weighted ECE)."""
    total = sum(b.count for b in fixture.bins)
    if total <= 0:
        raise FixtureError(REASON_MALFORMED_CALIBRATION_FIXTURE, "bins")
    error = sum(
        (b.count / total) * abs(b.confidence - b.outcome_rate) for b in fixture.bins
    )
    return round(error, METRIC_PLACES)


# --- journey decision ------------------------------------------------------


@dataclass(frozen=True)
class JourneyDecision:
    """Outcome of one chat turn through the M02 -> M06 refusal journey."""

    schema: str
    decision: str
    refusal: bool
    calibration_id: Optional[str]
    calibration_applied: bool
    calibration_error: Optional[float]
    confidence: Optional[float]
    answer: Optional[str]
    verifier_id: Optional[str]
    requested_calibration_id: Optional[str]
    route: Tuple[str, ...]
    reasons: Tuple[str, ...]

    @property
    def abstained(self) -> bool:
        return self.decision == ABSTAIN

    @property
    def rejected(self) -> bool:
        return self.decision == REJECT


def _decision(
    decision: str,
    *,
    calibration_id: Optional[str] = None,
    calibration_applied: bool = False,
    calibration_error_value: Optional[float] = None,
    confidence: Optional[float] = None,
    answer: Optional[str] = None,
    verifier_id: Optional[str] = None,
    requested_calibration_id: Optional[str] = None,
    route: Tuple[str, ...] = ROUTE_REJECT,
    reasons: Tuple[str, ...] = (),
) -> JourneyDecision:
    return JourneyDecision(
        schema=DECISION_SCHEMA,
        decision=decision,
        refusal=decision == REFUSAL,
        calibration_id=calibration_id,
        calibration_applied=calibration_applied,
        calibration_error=calibration_error_value,
        confidence=confidence,
        answer=answer,
        verifier_id=verifier_id,
        requested_calibration_id=requested_calibration_id,
        route=route,
        reasons=reasons,
    )


def _rejected(reason: str, detail: str = "") -> JourneyDecision:
    reasons = (reason, detail) if detail else (reason,)
    return _decision(REJECT, route=ROUTE_REJECT, reasons=reasons)


def route_chat_turn(raw_verifier_output: Any, fixtures: Any) -> JourneyDecision:
    """Run one chat turn: M02 verification -> M06 calibration -> decision.

    ``raw_verifier_output`` is the unvalidated M02 record; ``fixtures`` maps a
    ``calibration_id`` to an M06 calibration fixture.  Pure and deterministic.
    """
    try:
        parsed = parse_verifier_output(raw_verifier_output)
    except VerifierOutputError as exc:
        # Rejected before any M06 fixture is read: calibration is not applied.
        return _rejected(exc.reason, exc.detail)

    if not parsed.abstain:
        return _decision(
            NO_REFUSAL,
            confidence=parsed.confidence,
            answer=parsed.answer,
            verifier_id=parsed.verifier_id,
            requested_calibration_id=parsed.calibration_id,
            route=ROUTE_NO_ABSTENTION,
            reasons=(REASON_NO_ABSTENTION,),
        )

    if not isinstance(fixtures, Mapping):
        return _rejected(REASON_FIXTURES_INVALID, type(fixtures).__name__)

    if parsed.calibration_id not in fixtures:
        # Boundary: missing fixture -> abstain, never a confident answer.
        return _decision(
            ABSTAIN,
            verifier_id=parsed.verifier_id,
            requested_calibration_id=parsed.calibration_id,
            route=ROUTE_MISSING_FIXTURE,
            reasons=(REASON_MISSING_CALIBRATION_FIXTURE, parsed.calibration_id),
        )

    try:
        fixture = coerce_fixture(parsed.calibration_id, fixtures[parsed.calibration_id])
    except FixtureError as exc:
        reasons = (exc.reason, exc.detail) if exc.detail else (exc.reason,)
        return _decision(
            REJECT,
            verifier_id=parsed.verifier_id,
            requested_calibration_id=parsed.calibration_id,
            route=ROUTE_MALFORMED_FIXTURE,
            reasons=reasons,
        )

    error = calibration_error(fixture)
    return _decision(
        REFUSAL,
        calibration_id=fixture.calibration_id,
        calibration_applied=True,
        calibration_error_value=error,
        verifier_id=parsed.verifier_id,
        requested_calibration_id=parsed.calibration_id,
        route=ROUTE_REFUSAL,
        reasons=(),
    )


# --- batch metrics and regression -----------------------------------------


@dataclass(frozen=True)
class SuiteMetrics:
    """Refusal rate and mean applied calibration error over one suite."""

    total: int
    refusals: int
    abstained: int
    rejected: int
    answered: int
    refusal_rate: float
    calibration_error: Optional[float]


@dataclass(frozen=True)
class RegressionReport:
    """Result of a no-drift comparison against the current candidate."""

    refusal_rate_delta: Optional[float]
    calibration_error_delta: Optional[float]
    tolerance: float
    drift: bool = False


def make_verifier_output(calibration_id: str = "m06-cal-a", **overrides: Any) -> Dict[str, Any]:
    """A well-formed synthetic M02 verifier payload (tests and canonical suite)."""
    payload: Dict[str, Any] = {
        "schema": VERIFIER_SCHEMA,
        "verifier_id": "m02-verifier-01",
        "abstain": True,
        "confidence": 0.42,
        "reason": "held-out evidence below refusal threshold",
        "calibration_id": calibration_id,
    }
    payload.update(overrides)
    return payload


def evaluate_suite(verifier_outputs: Any, fixtures: Any) -> SuiteMetrics:
    """Route every output and summarise refusal rate / calibration error."""
    decisions = tuple(route_chat_turn(raw, fixtures) for raw in verifier_outputs)
    total = len(decisions)
    refusals = sum(1 for d in decisions if d.decision == REFUSAL)
    abstained = sum(1 for d in decisions if d.decision == ABSTAIN)
    rejected = sum(1 for d in decisions if d.decision == REJECT)
    answered = sum(1 for d in decisions if d.decision == NO_REFUSAL)
    applied = [d.calibration_error for d in decisions if d.calibration_applied]
    return SuiteMetrics(
        total=total,
        refusals=refusals,
        abstained=abstained,
        rejected=rejected,
        answered=answered,
        refusal_rate=round(refusals / total, METRIC_PLACES) if total else 0.0,
        calibration_error=(
            round(sum(applied) / len(applied), METRIC_PLACES) if applied else None
        ),
    )


def _abs_delta(observed: Optional[float], expected: Optional[float]) -> Optional[float]:
    if observed is None and expected is None:
        return None
    if observed is None or expected is None:
        return math.inf
    return abs(float(observed) - float(expected))


def check_regression(
    metrics: SuiteMetrics,
    baseline: Optional[SuiteMetrics] = None,
    tolerance: float = DRIFT_TOLERANCE,
) -> RegressionReport:
    """Compare refusal rate and calibration error with the current candidate.

    Raises :class:`RegressionDrift` on any measurable drift beyond
    ``tolerance``; otherwise returns a :class:`RegressionReport` with
    ``drift is False``.
    """
    if baseline is None:
        baseline = CURRENT_CANDIDATE_BASELINE
    refusal_delta = _abs_delta(metrics.refusal_rate, baseline.refusal_rate)
    calibration_delta = _abs_delta(metrics.calibration_error, baseline.calibration_error)
    for name, observed, expected, delta in (
        ("refusal_rate", metrics.refusal_rate, baseline.refusal_rate, refusal_delta),
        (
            "calibration_error",
            metrics.calibration_error,
            baseline.calibration_error,
            calibration_delta,
        ),
    ):
        if delta is None:
            continue
        if math.isinf(delta) or delta > tolerance:
            raise RegressionDrift(name, observed, expected, delta, tolerance)
    return RegressionReport(
        refusal_rate_delta=refusal_delta,
        calibration_error_delta=calibration_delta,
        tolerance=tolerance,
        drift=False,
    )


# --- canonical regression fixtures (current candidate) --------------------

_REGRESSION_FIXTURE_A = CalibrationFixture(
    calibration_id="m06-cal-a",
    bins=(
        CalibrationBin(confidence=0.20, count=5, outcome_rate=0.16),
        CalibrationBin(confidence=0.80, count=5, outcome_rate=0.76),
    ),
)
_REGRESSION_FIXTURE_B = CalibrationFixture(
    calibration_id="m06-cal-b",
    bins=(CalibrationBin(confidence=0.50, count=10, outcome_rate=0.44),),
)

REGRESSION_FIXTURES: Mapping[str, CalibrationFixture] = MappingProxyType(
    {"m06-cal-a": _REGRESSION_FIXTURE_A, "m06-cal-b": _REGRESSION_FIXTURE_B}
)

# 1-2: calibrated refusals; 3: missing fixture -> abstain; 4: malformed
# verifier output (confidence 1.5) -> rejected before calibration.
REGRESSION_VERIFIER_OUTPUTS = (
    make_verifier_output("m06-cal-a"),
    make_verifier_output("m06-cal-b"),
    make_verifier_output("m06-cal-missing"),
    make_verifier_output("m06-cal-a", confidence=1.5),
)

# Frozen "current candidate" numbers: 2 refusals / 4 outputs, mean applied
# calibration error (0.04 + 0.06) / 2.
CURRENT_CANDIDATE_BASELINE = SuiteMetrics(
    total=4,
    refusals=2,
    abstained=1,
    rejected=1,
    answered=0,
    refusal_rate=0.5,
    calibration_error=0.05,
)
