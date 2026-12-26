"""Deterministic frozen-baseline regression gate for PRODUCT:F03.

The public entry point, :func:`evaluate_baseline`, compares a JSON-like current
metric mapping with a frozen baseline artifact and returns a JSON-serializable
evidence bundle.  A metric may be higher-is-better or lower-is-better and may
declare a non-negative absolute tolerance.  Equality with the regression
threshold passes; only movement strictly beyond that threshold regresses.

A frozen baseline artifact has this minimal shape::

    {
        "frozen": True,
        "baseline_id": "quality-v1",
        "metrics": {
            "accuracy": {
                "value": 0.90,
                "direction": "higher_is_better",
                "tolerance": 0.01,
            },
            "latency_ms": {
                "value": 120,
                "direction": "lower_is_better",
                "tolerance": 5,
            },
        },
    }

Numeric baseline entries are shorthand for a higher-is-better metric with zero
tolerance.  ``directions`` and ``tolerances`` artifact mappings can qualify
those shorthand entries.  Current metrics can be supplied directly or under a
``metrics`` key.  Missing current metrics fail closed and are distinguished
from measured numeric regressions.

The module is deliberately a pure computation: no clock, randomness, file or
network I/O, subprocess, model invocation, or baseline writer.  In particular,
evaluating a gate can never update the supplied baseline.  Approved baseline
replacement belongs to a separate, explicit artifact-production workflow.
Decimal arithmetic derived from the input text avoids binary floating-point
threshold errors while evidence remains ordinary JSON data.
"""

from decimal import Decimal
import hashlib
import json
import math


BASELINE_SCHEMA = "jarvis.m03.frozen-baseline/1"
EVIDENCE_SCHEMA = "jarvis.m03.baseline-regression-evidence/1"
CRITERION_ID = "V27-AI-M03-M03-EVALUATION-BASELINE-RE-bd8d3a69"
PRODUCT_REF = "PRODUCT:F03"
PASS = "PASS"
FAIL = "FAIL"
HIGHER_IS_BETTER = "higher_is_better"
LOWER_IS_BETTER = "lower_is_better"

_DIRECTION_ALIASES = {
    "higher": HIGHER_IS_BETTER,
    "maximize": HIGHER_IS_BETTER,
    HIGHER_IS_BETTER: HIGHER_IS_BETTER,
    "lower": LOWER_IS_BETTER,
    "minimize": LOWER_IS_BETTER,
    LOWER_IS_BETTER: LOWER_IS_BETTER,
}


class BaselineGateError(ValueError):
    """Malformed gate input, with stable machine-readable error details."""

    def __init__(self, code, metric=None):
        super().__init__(code)
        self.code = code
        self.metric = metric

    def as_dict(self):
        """Return error details suitable for a surrounding CLI/API envelope."""
        return {
            "code": self.code,
            "metric": self.metric,
            "message": str(self),
        }


class BaselineRegressionError(RuntimeError):
    """Raised by :func:`enforce_baseline`; carries the complete evidence."""

    def __init__(self, evidence):
        super().__init__("BASELINE_REGRESSION_GATE_FAILED")
        self.code = "BASELINE_REGRESSION_GATE_FAILED"
        self.evidence = evidence


def canonical_json(value):
    """Return strict, deterministic JSON (NaN and Infinity are refused)."""
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise BaselineGateError("JSON_SERIALIZATION_INVALID") from exc


def artifact_sha256(value):
    """Hash the canonical JSON representation, not an unstable object repr."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _is_number(value):
    # bool is an int subclass but is never a measured numeric metric.  Checking
    # ints directly also avoids math.isfinite overflowing on very large ints.
    if type(value) is int:
        return True
    return type(value) is float and math.isfinite(value)


def _require_number(value, code, metric):
    if not _is_number(value):
        raise BaselineGateError(code, metric)
    return value


def _decimal(value):
    return Decimal(str(value))


def _decimal_text(value):
    """Exact signed decimal text for audit, without scientific ambiguity."""
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _decimal_output(value):
    """Use a JSON number normally; retain an exact string on float overflow."""
    if value == value.to_integral_value() and abs(value) <= 9007199254740991:
        return int(value)
    converted = float(value)
    if math.isfinite(converted):
        return converted
    return _decimal_text(value)


def _validate_metric_name(name, code):
    if not isinstance(name, str) or not name.strip() or name != name.strip():
        raise BaselineGateError(code)
    if any(ord(character) < 32 for character in name):
        raise BaselineGateError(code)


def _validate_override_mapping(value, code):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise BaselineGateError(code)
    return value


def _normalize_direction(value, metric):
    if not isinstance(value, str) or value not in _DIRECTION_ALIASES:
        raise BaselineGateError("METRIC_DIRECTION_INVALID", metric)
    return _DIRECTION_ALIASES[value]


def _normalize_baseline_metrics(metrics, directions=None, tolerances=None):
    if not isinstance(metrics, dict) or not metrics:
        raise BaselineGateError("BASELINE_METRICS_INVALID")
    directions = _validate_override_mapping(
        directions, "BASELINE_DIRECTIONS_INVALID"
    )
    tolerances = _validate_override_mapping(
        tolerances, "BASELINE_TOLERANCES_INVALID"
    )

    for name in metrics:
        _validate_metric_name(name, "BASELINE_METRIC_NAME_INVALID")
    for mapping in (directions, tolerances):
        for name in mapping:
            _validate_metric_name(name, "BASELINE_OVERRIDE_UNKNOWN_METRIC")
    unknown_directions = sorted(set(directions) - set(metrics))
    unknown_tolerances = sorted(set(tolerances) - set(metrics))
    if unknown_directions or unknown_tolerances:
        raise BaselineGateError("BASELINE_OVERRIDE_UNKNOWN_METRIC")

    normalized = {}
    for name in sorted(metrics):
        raw = metrics[name]
        if isinstance(raw, dict):
            if "value" not in raw:
                raise BaselineGateError("BASELINE_METRIC_VALUE_MISSING", name)
            value = raw["value"]
            raw_direction = raw.get(
                "direction", directions.get(name, HIGHER_IS_BETTER)
            )
            tolerance = raw.get("tolerance", tolerances.get(name, 0))
        else:
            value = raw
            raw_direction = directions.get(name, HIGHER_IS_BETTER)
            tolerance = tolerances.get(name, 0)

        _require_number(value, "BASELINE_METRIC_VALUE_INVALID", name)
        _require_number(tolerance, "BASELINE_TOLERANCE_INVALID", name)
        if _decimal(tolerance) < 0:
            raise BaselineGateError("BASELINE_TOLERANCE_INVALID", name)
        normalized[name] = {
            "value": value,
            "direction": _normalize_direction(raw_direction, name),
            "tolerance": tolerance,
        }
    return normalized


def _normalize_current_metrics(current_metrics):
    if not isinstance(current_metrics, dict):
        raise BaselineGateError("CURRENT_METRICS_INVALID")
    if "metrics" in current_metrics and isinstance(
        current_metrics["metrics"], dict
    ):
        current_metrics = current_metrics["metrics"]

    for name in current_metrics:
        _validate_metric_name(name, "CURRENT_METRIC_NAME_INVALID")
    normalized = {}
    for name in sorted(current_metrics):
        value = current_metrics[name]
        if isinstance(value, dict) and "value" in value:
            value = value["value"]
        _require_number(value, "CURRENT_METRIC_VALUE_INVALID", name)
        normalized[name] = value
    return normalized


def _comparison(name, specification, current_metrics):
    baseline = specification["value"]
    tolerance = specification["tolerance"]
    direction = specification["direction"]
    baseline_decimal = _decimal(baseline)
    tolerance_decimal = _decimal(tolerance)
    if direction == HIGHER_IS_BETTER:
        threshold_decimal = baseline_decimal - tolerance_decimal
    else:
        threshold_decimal = baseline_decimal + tolerance_decimal

    result = {
        "metric": name,
        "baseline": baseline,
        "current": None,
        "direction": direction,
        "tolerance": tolerance,
        "regression_threshold": _decimal_output(threshold_decimal),
        "regression_threshold_exact": _decimal_text(threshold_decimal),
        "delta": None,
        "delta_exact": None,
        "status": FAIL,
        "passed": False,
        "regressed": False,
        "missing": False,
        "reason": None,
    }
    if name not in current_metrics:
        result["missing"] = True
        result["reason"] = "MISSING_CURRENT_METRIC"
        return result

    current = current_metrics[name]
    current_decimal = _decimal(current)
    delta_decimal = current_decimal - baseline_decimal
    result["current"] = current
    result["delta"] = _decimal_output(delta_decimal)
    result["delta_exact"] = _decimal_text(delta_decimal)

    if direction == HIGHER_IS_BETTER:
        regressed = current_decimal < threshold_decimal
        reason = "BELOW_REGRESSION_THRESHOLD"
    else:
        regressed = current_decimal > threshold_decimal
        reason = "ABOVE_REGRESSION_THRESHOLD"

    result["regressed"] = regressed
    result["passed"] = not regressed
    result["status"] = FAIL if regressed else PASS
    result["reason"] = reason if regressed else None
    return result


def compare_metrics(baseline_metrics, current_metrics, directions=None,
                    tolerances=None):
    """Compare metric mappings and return deterministic comparison records.

    This lower-level API is useful when artifact freezing is authenticated by a
    caller.  Most integrations should use :func:`evaluate_baseline`, which also
    enforces the frozen artifact envelope and emits the complete bundle.
    """
    baseline = _normalize_baseline_metrics(
        baseline_metrics, directions=directions, tolerances=tolerances
    )
    current = _normalize_current_metrics(current_metrics)
    return [_comparison(name, baseline[name], current) for name in baseline]


def evaluate_baseline(baseline_artifact, current_metrics, evaluation_id=None):
    """Evaluate current metrics against an explicitly frozen baseline.

    The returned dictionary is the machine-readable regression evidence bundle.
    It contains every comparison, all failures, and the subset that are measured
    numeric regressions.  The function never mutates either input and never
    writes a baseline.  No timestamp is added, preserving byte-for-byte
    determinism for identical inputs.
    """
    if not isinstance(baseline_artifact, dict):
        raise BaselineGateError("BASELINE_ARTIFACT_INVALID")
    if baseline_artifact.get("frozen") is not True:
        raise BaselineGateError("BASELINE_NOT_FROZEN")
    if baseline_artifact.get("schema", BASELINE_SCHEMA) != BASELINE_SCHEMA:
        raise BaselineGateError("BASELINE_SCHEMA_INVALID")
    baseline_id = baseline_artifact.get("baseline_id", "baseline")
    if not isinstance(baseline_id, str) or not baseline_id.strip():
        raise BaselineGateError("BASELINE_ID_INVALID")
    if evaluation_id is not None and (
        not isinstance(evaluation_id, str) or not evaluation_id.strip()
    ):
        raise BaselineGateError("EVALUATION_ID_INVALID")

    # Canonicalization validates the complete artifact, including metadata that
    # does not participate in comparisons, before its digest enters evidence.
    baseline_digest = artifact_sha256(baseline_artifact)
    baseline = _normalize_baseline_metrics(
        baseline_artifact.get("metrics"),
        directions=baseline_artifact.get("directions"),
        tolerances=baseline_artifact.get("tolerances"),
    )
    current = _normalize_current_metrics(current_metrics)
    current_digest = artifact_sha256(current)
    comparisons = [
        _comparison(name, baseline[name], current) for name in baseline
    ]
    failures = [dict(item) for item in comparisons if not item["passed"]]
    regressions = [dict(item) for item in comparisons if item["regressed"]]
    missing = [item["metric"] for item in comparisons if item["missing"]]

    return {
        "schema": EVIDENCE_SCHEMA,
        "criterion_id": CRITERION_ID,
        "product_ref": PRODUCT_REF,
        "evaluation_id": evaluation_id,
        "status": FAIL if failures else PASS,
        "passed": not failures,
        "baseline_id": baseline_id,
        "baseline_frozen": True,
        "baseline_sha256": baseline_digest,
        "current_metrics_sha256": current_digest,
        "comparisons": comparisons,
        "failures": failures,
        "regressions": regressions,
        "summary": {
            "total": len(comparisons),
            "passed": len(comparisons) - len(failures),
            "failed": len(failures),
            "regressions": len(regressions),
            "missing_current_metrics": missing,
        },
        "uncompared_current_metrics": sorted(set(current) - set(baseline)),
        "baseline_updated": False,
        "deterministic": True,
        "model_calls": 0,
        "paid_model_calls": 0,
    }


def evaluate_gate(baseline_artifact, current_metrics, evaluation_id=None):
    """Integration-friendly synonym for :func:`evaluate_baseline`."""
    return evaluate_baseline(baseline_artifact, current_metrics, evaluation_id)


def enforce_baseline(baseline_artifact, current_metrics, evaluation_id=None):
    """Return passing evidence or raise with the failing evidence attached."""
    evidence = evaluate_baseline(baseline_artifact, current_metrics, evaluation_id)
    if not evidence["passed"]:
        raise BaselineRegressionError(evidence)
    return evidence


__all__ = [
    "BASELINE_SCHEMA",
    "EVIDENCE_SCHEMA",
    "FAIL",
    "HIGHER_IS_BETTER",
    "LOWER_IS_BETTER",
    "PASS",
    "BaselineGateError",
    "BaselineRegressionError",
    "artifact_sha256",
    "canonical_json",
    "compare_metrics",
    "enforce_baseline",
    "evaluate_baseline",
    "evaluate_gate",
]
