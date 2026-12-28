"""Fail-closed refusal calibration at the exact threshold boundary.

This DEV candidate is a pure, deterministic, in-memory contract for the M02
refusal-calibration journey.  A probe receipt binds the refusal reason,
calibration bucket, runtime identity and threshold.  The calibration decision
must present that same receipt and matching identifiers; it never falls back
to a default reason bucket or to threshold state left by an earlier runtime.

Decision rule: ``REFUSE`` when ``calibrated_score >= threshold`` and ``ANSWER``
otherwise.  Equality is therefore deliberately inclusive.  Both phases emit
JSON-compatible, hash-sealed receipts carrying PRODUCT:F02 and PRODUCT:F06.

No I/O, wall clock, randomness, network, model, subprocess or production state
is used.  A caller simulating a restart must give the new gate a new
``runtime_id``; a receipt from the old runtime then fails closed.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import math
from typing import Any

SCHEMA = "jarvis.refusal-calibration-threshold-boundary/1"
PROBE_PHASE = "probe_receipt"
DECISION_PHASE = "calibration_decision"
REFUSE = "REFUSE"
ANSWER = "ANSWER"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F06")

# Reason codes and values are reused from the existing M02/M06 calibration
# handoff journey.  Each has an explicit bucket; there is no default bucket.
MISSING_CALIBRATION_RECEIPT = "MISSING_CALIBRATION_RECEIPT"
STALE_GROUNDING_PROVENANCE = "STALE_GROUNDING_PROVENANCE"
CALIBRATION_DRIFT_DETECTED = "CALIBRATION_DRIFT_DETECTED"
INVALID_RECEIPT_HASH = "INVALID_RECEIPT_HASH"
FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"

REASON_CALIBRATION_BUCKETS = {
    MISSING_CALIBRATION_RECEIPT: "missing_calibration",
    STALE_GROUNDING_PROVENANCE: "stale_grounding",
    CALIBRATION_DRIFT_DETECTED: "calibration_drift",
    INVALID_RECEIPT_HASH: "invalid_receipt",
    FUTURE_TIMESTAMP: "future_timestamp",
}
KNOWN_REFUSAL_REASON_CODES = frozenset(REASON_CALIBRATION_BUCKETS)

ERROR_MISSING_REASON = "MISSING_REFUSAL_REASON_CODE"
ERROR_UNKNOWN_REASON = "UNKNOWN_REFUSAL_REASON_CODE"
ERROR_STALE_RUNTIME = "STALE_RUNTIME_STATE"
ERROR_STALE_THRESHOLD = "STALE_THRESHOLD_STATE"
ERROR_REASON_MISMATCH = "REFUSAL_REASON_CODE_MISMATCH"
ERROR_RECEIPT_INTEGRITY = "PROBE_RECEIPT_INTEGRITY_MISMATCH"
ERROR_MALFORMED_PROBE = "MALFORMED_PROBE"
ERROR_MALFORMED_CALIBRATION = "MALFORMED_CALIBRATION"
ERROR_MALFORMED_RECEIPT = "MALFORMED_PROBE_RECEIPT"
ERROR_INVALID_RUNTIME = "INVALID_RUNTIME_ID"
ERROR_INVALID_THRESHOLD = "INVALID_THRESHOLD"
ERROR_INVALID_SCORE = "INVALID_CALIBRATED_SCORE"
ERROR_JOURNEY_MISMATCH = "JOURNEY_ID_MISMATCH"
ERROR_PROBE_MISMATCH = "PROBE_ID_MISMATCH"

_PROBE_FIELDS = frozenset({"journey_id", "probe_id", "reason_code"})
_CALIBRATION_FIELDS = frozenset(
    {"journey_id", "probe_id", "reason_code", "calibrated_score"}
)
_PROBE_RECEIPT_FIELDS = frozenset(
    {
        "schema",
        "phase",
        "runtime_id",
        "journey_id",
        "probe_id",
        "reason_code",
        "calibration_bucket",
        "threshold",
        "source_refs",
        "receipt_sha256",
    }
)


class SchemaBoundaryError(ValueError):
    """Stable, explicit schema-boundary refusal; no decision is returned."""

    def __init__(self, code: str, field: str, detail: str):
        super().__init__(f"{code}: {field}: {detail}")
        self.code = code
        self.field = field
        self.detail = detail
        self.schema_boundary = True

    def as_dict(self) -> dict[str, str | bool]:
        return {
            "schema_boundary": True,
            "code": self.code,
            "field": self.field,
            "detail": self.detail,
        }


def _reason_code(value: Any, field: str) -> str:
    """Validate without trimming, coercion, aliases or defaulting."""
    if value is None or (type(value) is str and not value.strip()):
        raise SchemaBoundaryError(
            ERROR_MISSING_REASON, field, "a refusal reason code is required"
        )
    if type(value) is not str or value not in REASON_CALIBRATION_BUCKETS:
        raise SchemaBoundaryError(
            ERROR_UNKNOWN_REASON,
            field,
            "reason code is not declared by the refusal-calibration schema",
        )
    return value


def calibration_bucket_for(reason_code: Any) -> str:
    """Return the declared bucket, or raise for missing/unknown reason codes."""
    code = _reason_code(reason_code, "reason_code")
    return REASON_CALIBRATION_BUCKETS[code]


def _identifier(value: Any, field: str, error_code: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip():
        raise SchemaBoundaryError(
            error_code, field, "a non-empty, unnormalized string identifier is required"
        )
    return value


def _probability(value: Any, field: str, error_code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaBoundaryError(error_code, field, "a real number in [0, 1] is required")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise SchemaBoundaryError(error_code, field, "a finite number in [0, 1] is required")
    return number


def _digest(body: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        body,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _sealed(body: dict[str, Any]) -> dict[str, Any]:
    receipt = dict(body)
    receipt["receipt_sha256"] = _digest(receipt)
    return receipt


def _mapping(value: Any, field: str, error_code: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SchemaBoundaryError(error_code, field, "a mapping is required")
    return value


def _exact_fields(
    value: Mapping[str, Any], expected: frozenset[str], field: str, error_code: str
) -> None:
    if set(value) != expected:
        raise SchemaBoundaryError(
            error_code,
            field,
            "required fields must be present and unexpected fields are forbidden",
        )


class RefusalCalibrationThresholdBoundaryGate:
    """Validate a two-phase journey against current runtime/threshold state."""

    def __init__(self, *, runtime_id: str, threshold: float = 0.5):
        self._runtime_id = _identifier(runtime_id, "runtime_id", ERROR_INVALID_RUNTIME)
        self._threshold = _probability(threshold, "threshold", ERROR_INVALID_THRESHOLD)

    @property
    def runtime_id(self) -> str:
        return self._runtime_id

    @property
    def threshold(self) -> float:
        return self._threshold

    def receive_probe(self, probe: Mapping[str, Any]) -> dict[str, Any]:
        """Validate and seal a probe receipt without retaining mutable state."""
        probe = _mapping(probe, "probe", ERROR_MALFORMED_PROBE)
        # Reason validation deliberately precedes generic shape validation so a
        # missing/unknown code always has its explicit schema-boundary error.
        reason = _reason_code(probe.get("reason_code"), "probe.reason_code")
        _exact_fields(probe, _PROBE_FIELDS, "probe", ERROR_MALFORMED_PROBE)
        journey_id = _identifier(
            probe.get("journey_id"), "probe.journey_id", ERROR_MALFORMED_PROBE
        )
        probe_id = _identifier(probe.get("probe_id"), "probe.probe_id", ERROR_MALFORMED_PROBE)
        return _sealed(
            {
                "schema": SCHEMA,
                "phase": PROBE_PHASE,
                "runtime_id": self._runtime_id,
                "journey_id": journey_id,
                "probe_id": probe_id,
                "reason_code": reason,
                "calibration_bucket": REASON_CALIBRATION_BUCKETS[reason],
                "threshold": self._threshold,
                "source_refs": list(SOURCE_REFS),
            }
        )

    def _validate_probe_receipt(self, receipt: Any) -> None:
        receipt = _mapping(receipt, "probe_receipt", ERROR_MALFORMED_RECEIPT)
        _reason_code(receipt.get("reason_code"), "probe_receipt.reason_code")
        _exact_fields(
            receipt, _PROBE_RECEIPT_FIELDS, "probe_receipt", ERROR_MALFORMED_RECEIPT
        )
        if receipt.get("schema") != SCHEMA or receipt.get("phase") != PROBE_PHASE:
            raise SchemaBoundaryError(
                ERROR_MALFORMED_RECEIPT,
                "probe_receipt",
                "schema and phase must identify a probe receipt",
            )
        try:
            expected_hash = _digest(
                {key: value for key, value in receipt.items() if key != "receipt_sha256"}
            )
        except (TypeError, ValueError, RecursionError) as exc:
            raise SchemaBoundaryError(
                ERROR_MALFORMED_RECEIPT,
                "probe_receipt",
                "receipt must contain finite JSON-compatible values",
            ) from exc
        if receipt.get("receipt_sha256") != expected_hash:
            raise SchemaBoundaryError(
                ERROR_RECEIPT_INTEGRITY,
                "probe_receipt.receipt_sha256",
                "probe receipt content does not match its seal",
            )
        if receipt.get("runtime_id") != self._runtime_id:
            raise SchemaBoundaryError(
                ERROR_STALE_RUNTIME,
                "probe_receipt.runtime_id",
                "a receipt from before a runtime restart cannot be decided",
            )
        receipt_threshold = _probability(
            receipt.get("threshold"), "probe_receipt.threshold", ERROR_STALE_THRESHOLD
        )
        if receipt_threshold != self._threshold:
            raise SchemaBoundaryError(
                ERROR_STALE_THRESHOLD,
                "probe_receipt.threshold",
                "probe threshold differs from the current calibration threshold",
            )

    def decide(
        self, probe_receipt: Mapping[str, Any], calibration: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Validate continuity and emit the calibrated decision phase receipt."""
        self._validate_probe_receipt(probe_receipt)
        calibration = _mapping(calibration, "calibration", ERROR_MALFORMED_CALIBRATION)
        reason = _reason_code(
            calibration.get("reason_code"), "calibration.reason_code"
        )
        _exact_fields(
            calibration,
            _CALIBRATION_FIELDS,
            "calibration",
            ERROR_MALFORMED_CALIBRATION,
        )
        journey_id = _identifier(
            calibration.get("journey_id"),
            "calibration.journey_id",
            ERROR_MALFORMED_CALIBRATION,
        )
        probe_id = _identifier(
            calibration.get("probe_id"),
            "calibration.probe_id",
            ERROR_MALFORMED_CALIBRATION,
        )
        score = _probability(
            calibration.get("calibrated_score"),
            "calibration.calibrated_score",
            ERROR_INVALID_SCORE,
        )
        if journey_id != probe_receipt["journey_id"]:
            raise SchemaBoundaryError(
                ERROR_JOURNEY_MISMATCH,
                "calibration.journey_id",
                "calibration and probe receipt identify different journeys",
            )
        if probe_id != probe_receipt["probe_id"]:
            raise SchemaBoundaryError(
                ERROR_PROBE_MISMATCH,
                "calibration.probe_id",
                "calibration and probe receipt identify different probes",
            )
        if reason != probe_receipt["reason_code"]:
            raise SchemaBoundaryError(
                ERROR_REASON_MISMATCH,
                "calibration.reason_code",
                "calibration and probe receipt reason codes must match exactly",
            )

        decision = REFUSE if score >= self._threshold else ANSWER
        return _sealed(
            {
                "schema": SCHEMA,
                "phase": DECISION_PHASE,
                "runtime_id": self._runtime_id,
                "journey_id": journey_id,
                "probe_id": probe_id,
                "reason_code": reason,
                "calibration_bucket": REASON_CALIBRATION_BUCKETS[reason],
                "threshold": self._threshold,
                "calibrated_score": score,
                "decision": decision,
                "threshold_boundary": score == self._threshold,
                "probe_receipt_sha256": probe_receipt["receipt_sha256"],
                "source_refs": list(SOURCE_REFS),
            }
        )


def run_refusal_calibration_journey(
    probe: Mapping[str, Any],
    calibration: Mapping[str, Any],
    *,
    runtime_id: str,
    threshold: float = 0.5,
) -> dict[str, dict[str, Any]]:
    """Run the nominal two-phase journey, returning both emitted receipts."""
    gate = RefusalCalibrationThresholdBoundaryGate(
        runtime_id=runtime_id, threshold=threshold
    )
    probe_receipt = gate.receive_probe(probe)
    phase_receipt = gate.decide(probe_receipt, calibration)
    return {"probe_receipt": probe_receipt, "phase_receipt": phase_receipt}


run_journey = run_refusal_calibration_journey


__all__ = [
    "ANSWER",
    "CALIBRATION_DRIFT_DETECTED",
    "DECISION_PHASE",
    "ERROR_JOURNEY_MISMATCH",
    "ERROR_MISSING_REASON",
    "ERROR_PROBE_MISMATCH",
    "ERROR_REASON_MISMATCH",
    "ERROR_RECEIPT_INTEGRITY",
    "ERROR_STALE_RUNTIME",
    "ERROR_STALE_THRESHOLD",
    "ERROR_UNKNOWN_REASON",
    "FUTURE_TIMESTAMP",
    "INVALID_RECEIPT_HASH",
    "KNOWN_REFUSAL_REASON_CODES",
    "MISSING_CALIBRATION_RECEIPT",
    "PROBE_PHASE",
    "REFUSE",
    "REASON_CALIBRATION_BUCKETS",
    "SCHEMA",
    "SOURCE_REFS",
    "STALE_GROUNDING_PROVENANCE",
    "SchemaBoundaryError",
    "RefusalCalibrationThresholdBoundaryGate",
    "calibration_bucket_for",
    "run_journey",
    "run_refusal_calibration_journey",
]
