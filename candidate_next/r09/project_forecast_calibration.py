"""R09 project forecast calibration — isolated DEV diagnostic (B226).

Deterministic comparison of precommitted estimate intervals against
verified finishes for synthetic fixtures expressed in relative seconds.

Reported per batch (completed rows only):
  * signed error = actual - estimate, median (``median_signed_error_s``)
  * bias = mean signed error (``mean_signed_error_s``)
  * interval coverage: completed rows whose verified finish falls inside
    the precommitted ``[lower, upper]`` interval, inclusive
    (``coverage_numerator`` / ``coverage_denominator``)

Accounting rules:
  * PENDING (unresolved) rows are counted separately and are never
    counted as coverage misses (not false negatives).
  * CANCELLED rows are counted separately and excluded from every error
    and coverage computation.
  * A VERIFIED_COMPLETE row requires a non-null verified finish, a
    non-null receipt and an estimate issued strictly before the verified
    finish (precommitment); otherwise it is rejected, never guessed.

This module performs no external effect, never mutates its input, never
revises an estimate, never re-forecasts and never claims actual
predictive quality: ``quality_claim`` is always ``SYNTHETIC_ONLY`` and
the embedded fixture ``expected`` block is ignored as a hidden oracle.
Unknowns (no completed row) are preserved as ``None``, not fabricated.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics

FIXTURE_SCHEMA = "R09-PROJECT-FORECAST-CALIBRATION-FIXTURE/1"
RESULT_SCHEMA = "R09-PROJECT-FORECAST-CALIBRATION-RESULT/1"
TIME_UNIT = "relative_seconds"
QUALITY_CLAIM = "SYNTHETIC_ONLY"

STATUS_VERIFIED_COMPLETE = "VERIFIED_COMPLETE"
STATUS_PENDING = "PENDING"
STATUS_CANCELLED = "CANCELLED"
VALID_STATUSES = frozenset(
    {STATUS_VERIFIED_COMPLETE, STATUS_PENDING, STATUS_CANCELLED}
)

REQUIRED_TOP_LEVEL_KEYS = ("schema", "scope", "time_unit", "rows")
ALLOWED_TOP_LEVEL_KEYS = REQUIRED_TOP_LEVEL_KEYS + ("expected",)
REQUIRED_ROW_KEYS = (
    "id",
    "receipt",
    "status",
    "issued",
    "estimate",
    "lower",
    "upper",
    "actual",
)


class CalibrationError(ValueError):
    """Rejection of a fixture that fails an applicability rule."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def canonical_json(value: object) -> str:
    """Canonical compact sorted-key JSON used for fixture pinning."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def fixture_sha256(fixture: dict) -> str:
    """SHA-256 of the canonical JSON form of a parsed fixture."""
    return hashlib.sha256(canonical_json(fixture).encode("utf-8")).hexdigest()


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CalibrationError("invalid_value", f"{where}: numeric value required")
    if isinstance(value, float) and not math.isfinite(value):
        raise CalibrationError("nonfinite_value", f"{where}: non-finite value")
    if value < 0:
        raise CalibrationError("invalid_value", f"{where}: negative time rejected")
    return value


def _identifier(value: object, field: str, where: str, nullable: bool) -> "str | None":
    if value is None:
        if nullable:
            return None
        raise CalibrationError("completed_unknown", f"{where}: {field} required")
    if not isinstance(value, str) or not value:
        raise CalibrationError("invalid_value", f"{where}: {field} must be a string")
    return value


def _validate_row_shape(index: int, row: object) -> dict:
    where = f"rows[{index}]"
    if not isinstance(row, dict):
        raise CalibrationError("invalid_row", f"{where}: object required")
    missing = [key for key in REQUIRED_ROW_KEYS if key not in row]
    if missing:
        raise CalibrationError("missing_field", f"{where}: missing {missing}")
    unknown = sorted(key for key in row if key not in REQUIRED_ROW_KEYS)
    if unknown:
        raise CalibrationError("unknown_field", f"{where}: unknown {unknown}")
    return row


def analyze_project_forecast_calibration(fixture: dict) -> dict:
    """Return calibration metrics for one relative-seconds fixture.

    Raises CalibrationError on any rejected input; never falls back to
    partial or guessed metrics.
    """
    if not isinstance(fixture, dict):
        raise CalibrationError("invalid_fixture", "fixture must be an object")
    missing = [key for key in REQUIRED_TOP_LEVEL_KEYS if key not in fixture]
    if missing:
        raise CalibrationError("missing_field", f"fixture missing {missing}")
    unknown = sorted(key for key in fixture if key not in ALLOWED_TOP_LEVEL_KEYS)
    if unknown:
        raise CalibrationError("unknown_field", f"fixture unknown keys {unknown}")
    if fixture["schema"] != FIXTURE_SCHEMA:
        raise CalibrationError(
            "unsupported_schema", f"schema {fixture['schema']!r} not supported"
        )
    if fixture["time_unit"] != TIME_UNIT:
        raise CalibrationError(
            "unsupported_time_unit",
            f"time_unit {fixture['time_unit']!r}: only {TIME_UNIT!r} accepted",
        )
    scope = fixture["scope"]
    if not isinstance(scope, str) or not scope:
        raise CalibrationError("invalid_value", "scope must be a non-empty string")
    rows = fixture["rows"]
    if not isinstance(rows, list):
        raise CalibrationError("invalid_row", "rows must be a list")

    seen_ids: "dict[str, str | None]" = {}
    seen_receipts: "dict[str, str]" = {}
    signed_errors = []
    absolute_errors = []
    covered = 0
    per_completed_row = []
    pending_count = 0
    cancelled_count = 0

    for index, raw_row in enumerate(rows):
        row = _validate_row_shape(index, raw_row)
        where = f"rows[{index}]"
        row_id = _identifier(row["id"], "id", where, nullable=False)
        status = row["status"]
        if status not in VALID_STATUSES:
            raise CalibrationError(
                "unsupported_status", f"{where}: status {status!r} not supported"
            )
        receipt = _identifier(row["receipt"], "receipt", where, nullable=True)

        if row_id in seen_ids:
            if seen_ids[row_id] == receipt:
                raise CalibrationError("duplicate_id", f"{where}: duplicate id {row_id!r}")
            raise CalibrationError(
                "id_receipt_mismatch",
                f"{where}: id {row_id!r} already seen with another receipt",
            )
        if receipt is not None and receipt in seen_receipts:
            raise CalibrationError(
                "id_receipt_mismatch",
                f"{where}: receipt {receipt!r} already bound to id "
                f"{seen_receipts[receipt]!r}",
            )
        seen_ids[row_id] = receipt
        if receipt is not None:
            seen_receipts[receipt] = row_id

        issued = _number(row["issued"], f"{where}.issued")
        estimate = _number(row["estimate"], f"{where}.estimate")
        lower = _number(row["lower"], f"{where}.lower")
        upper = _number(row["upper"], f"{where}.upper")
        if row["actual"] is None:
            actual = None
        else:
            actual = _number(row["actual"], f"{where}.actual")
        if not lower <= estimate <= upper:
            raise CalibrationError(
                "invalid_interval",
                f"{where}: estimate {estimate!r} outside [{lower!r}, {upper!r}]",
            )

        if status == STATUS_VERIFIED_COMPLETE:
            if actual is None:
                raise CalibrationError(
                    "completed_unknown", f"{where}: verified finish required"
                )
            if receipt is None:
                raise CalibrationError(
                    "completed_unknown", f"{where}: receipt required"
                )
            if issued >= actual:
                raise CalibrationError(
                    "revised_estimate_post_completion",
                    f"{where}: issued {issued!r} is not before finish {actual!r}",
                )
            signed = actual - estimate
            is_covered = lower <= actual <= upper
            signed_errors.append(signed)
            absolute_errors.append(abs(signed))
            if is_covered:
                covered += 1
            per_completed_row.append(
                {
                    "id": row_id,
                    "signed_error_s": signed,
                    "covered": is_covered,
                }
            )
        else:
            if actual is not None:
                raise CalibrationError(
                    "status_actual_mismatch",
                    f"{where}: unresolved/cancelled row must have null actual",
                )
            if status == STATUS_PENDING:
                pending_count += 1
            else:
                cancelled_count += 1

    completed_count = len(signed_errors)
    if completed_count:
        median_signed = statistics.median(signed_errors)
        mean_signed = sum(signed_errors) / completed_count
        median_absolute = statistics.median(absolute_errors)
        coverage_fraction = covered / completed_count
    else:
        median_signed = None
        mean_signed = None
        median_absolute = None
        coverage_fraction = None

    return {
        "schema": RESULT_SCHEMA,
        "time_unit": TIME_UNIT,
        "scope": scope,
        "quality_claim": QUALITY_CLAIM,
        "auto_change": False,
        "auto_reforecast": False,
        "completed_count": completed_count,
        "pending_count": pending_count,
        "cancelled_count": cancelled_count,
        "covered_count": covered,
        "coverage_numerator": covered,
        "coverage_denominator": completed_count,
        "coverage_fraction": coverage_fraction,
        "median_signed_error_s": median_signed,
        "mean_signed_error_s": mean_signed,
        "median_absolute_error_s": median_absolute,
        "per_completed_row": sorted(per_completed_row, key=lambda row: row["id"]),
    }
