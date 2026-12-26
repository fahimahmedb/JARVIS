"""Deterministic reconciliation of contradictory evidence claims.

A claim is a JSON-compatible mapping with these required fields::

    id, value, unit, source, revision, observed_at, permission

``source_sha256`` is optional but, when present, is part of the exact source
identity. ``observed_at`` must be a timezone-aware ISO-8601 timestamp with at
most microsecond precision. ``status="revoked"`` or ``revoked=true`` vetoes a
claim; neither duplication nor a newer timestamp can waive that veto.

Selection criteria are explicit. The supported exact filters are ``unit``,
``source``, ``source_sha256``, ``revision``, ``observed_at`` and ``permission``.
``as_of`` excludes later observations, while ``selection="latest_observed"``
can break a timing tie only inside one identical source/revision/unit/
permission scope. ``max_decimal_places`` rejects overstated numeric precision.
There is no implicit clock, source authority, majority vote or unit conversion.

This component does not decide freshness (B42), does not synthesize a narrative
or combine values (B56), and does not grant permission. It only selects a
primary claim when the remaining evidence and the supplied criteria make that
choice determinate. Otherwise every admissible alternative is preserved and a
discriminating question is returned.

B27-M02-SOURCE-ADAPTER is represented by a receipt only at the mission base;
its source artifact is absent. This module is therefore tested independently
on synthetic fixtures and its integration status remains UNKNOWN.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Any, Mapping

SCHEMA = "jarvis.m02.evidence-contradiction-resolution.v1"
SCOPE = "DEV_CANDIDATE_ONLY"
INTEGRATION_STATUS = "UNKNOWN"
SOURCE_REFS = (
    "PRODUCT:F04",
    "PRODUCT:F05",
    "PRODUCT:F09",
    "PRODUCT:F16",
    "PRODUCT:F17",
    "INT:INT01",
    "INT:INT02",
)
BOUNDARIES = {
    "B42": "freshness is a separate decision; as_of is only an explicit cutoff",
    "B56": "synthesis is separate; values are never merged or narratively combined",
}

_FILTER_FIELDS = (
    "unit",
    "source",
    "source_sha256",
    "revision",
    "observed_at",
    "permission",
)
_CRITERIA_FIELDS = frozenset(
    _FILTER_FIELDS + ("as_of", "selection", "max_decimal_places")
)
_TIMESTAMP = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
    r"(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _timestamp(value: Any) -> tuple[datetime, str]:
    """Return a comparable instant and its canonical representation."""
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
        raise ValueError("timezone-aware ISO-8601 with at most 6 fractional digits required")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timezone required")
    instant = parsed.astimezone(timezone.utc)
    canonical = instant.isoformat(timespec="microseconds").replace("+00:00", "Z")
    return instant, canonical


def _number(value: Any) -> Decimal | None:
    """Read a JSON number or numeric string without binary float arithmetic."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        number = Decimal(str(value))
    elif isinstance(value, str) and value.strip() == value and value:
        try:
            number = Decimal(value)
        except InvalidOperation:
            return None
    else:
        return None
    if not number.is_finite():
        raise ValueError("non-finite numbers are not evidence")
    return number


def _json_claim(claim: Any) -> bool:
    try:
        json.dumps(claim, allow_nan=False, sort_keys=True)
    except (TypeError, ValueError):
        return False
    return True


def _token(value: Any) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _validate_claim(claim: Any, max_decimal_places: int | None) -> dict[str, Any]:
    record: dict[str, Any] = {
        "claim": claim if isinstance(claim, Mapping) else None,
        "id": claim.get("id") if isinstance(claim, Mapping) else None,
        "reasons": [],
    }
    reasons = record["reasons"]
    if not isinstance(claim, Mapping):
        reasons.append("INVALID_CLAIM")
        return record
    if not _json_claim(claim):
        reasons.append("INVALID_JSON")
    if not _is_text(claim.get("id")):
        reasons.append("INVALID_ID")
    for field in ("unit", "source", "revision", "permission"):
        if not _is_text(claim.get(field)):
            reasons.append("INVALID_" + field.upper())
    if "source_sha256" in claim and not (
        isinstance(claim["source_sha256"], str)
        and _SHA256.fullmatch(claim["source_sha256"])
    ):
        reasons.append("INVALID_SOURCE_SHA256")
    try:
        record["instant"], record["observed_key"] = _timestamp(claim.get("observed_at"))
    except (ValueError, TypeError):
        reasons.append("INVALID_OBSERVED_AT")

    value = claim.get("value")
    if not isinstance(value, (str, int, float, bool)) or value is None:
        reasons.append("INVALID_VALUE")
    else:
        try:
            number = _number(value)
        except (ValueError, InvalidOperation):
            reasons.append("INVALID_VALUE")
        else:
            if number is not None and max_decimal_places is not None:
                exponent = number.as_tuple().exponent
                places = max(0, -exponent) if isinstance(exponent, int) else 0
                if places > max_decimal_places:
                    reasons.append("FALSE_PRECISION")

    revoked = claim.get("revoked", False)
    status = claim.get("status", "active")
    if not isinstance(revoked, bool):
        reasons.append("INVALID_REVOKED")
    if status not in ("active", "revoked"):
        reasons.append("INVALID_STATUS")
    if revoked is True or status == "revoked":
        reasons.append("REVOKED")
    return record


def _validate_criteria(criteria: Mapping[str, Any] | None) -> dict[str, Any]:
    if criteria is None:
        criteria = {}
    if not isinstance(criteria, Mapping):
        raise ValueError("criteria must be a mapping")
    unknown = sorted(set(criteria) - _CRITERIA_FIELDS)
    if unknown:
        raise ValueError("unsupported criteria: " + ", ".join(unknown))
    normalized = dict(criteria)
    for field in ("unit", "source", "revision", "permission"):
        if field in criteria and not _is_text(criteria[field]):
            raise ValueError(field + " criterion must be non-empty text")
    if "source_sha256" in criteria and not (
        isinstance(criteria["source_sha256"], str)
        and _SHA256.fullmatch(criteria["source_sha256"])
    ):
        raise ValueError("source_sha256 criterion must be 64 lowercase hex digits")
    for field in ("observed_at", "as_of"):
        if field in criteria:
            try:
                _timestamp(criteria[field])
            except (ValueError, TypeError) as exc:
                raise ValueError("invalid " + field + " criterion") from exc
    if criteria.get("selection", "latest_observed") != "latest_observed":
        raise ValueError("selection must be latest_observed when supplied")
    if "max_decimal_places" in criteria:
        places = criteria["max_decimal_places"]
        if isinstance(places, bool) or not isinstance(places, int) or places < 0:
            raise ValueError("max_decimal_places must be a non-negative integer")
    return normalized


def _mismatches(record: Mapping[str, Any], criteria: Mapping[str, Any]) -> list[str]:
    claim = record["claim"]
    differences = []
    for field in _FILTER_FIELDS:
        if field not in criteria:
            continue
        if field == "observed_at":
            expected = _timestamp(criteria[field])[1]
            matches = record.get("observed_key") == expected
        else:
            matches = claim.get(field) == criteria[field]
        if not matches:
            differences.append(field)
    if "as_of" in criteria and record["instant"] > _timestamp(criteria["as_of"])[0]:
        differences.append("after_as_of")
    return differences


def _scope_token(record: Mapping[str, Any]) -> str:
    claim = record["claim"]
    return _token(
        {
            field: claim.get(field)
            for field in ("unit", "source", "source_sha256", "revision", "permission")
        }
    )


def _dimension_values(records: list[dict[str, Any]], field: str) -> set[str]:
    if field == "observed_at":
        return {record["observed_key"] for record in records}
    return {_token(record["claim"].get(field)) for record in records}


def _question(
    active: list[dict[str, Any]],
    eligible: list[dict[str, Any]],
    alternatives: list[dict[str, Any]],
    dimensions: list[str],
) -> str:
    if not active:
        return (
            "Which active, valid primary receipt supplies the exact unit, source/revision, "
            "observation time and granted permission? Revoked, duplicate and falsely precise "
            "claims cannot fill that gap."
        )
    if not eligible:
        fields = sorted(
            {
                difference
                for alternative in alternatives
                for difference in alternative.get("differences", [])
            }
        )
        detail = ", ".join(fields) if fields else "the supplied criteria"
        return (
            "Which claim exactly matches the required scope (" + detail + ")? "
            "Supply its primary receipt; no out-of-scope or later observation was promoted."
        )
    ids = ", ".join(sorted(record["id"] for record in eligible))
    changed = ", ".join(dimensions) if dimensions else "claim identity"
    return (
        "Which primary receipt resolves " + changed + " among claims " + ids + "? "
        "Identify the exact unit, source/revision, observation time and granted permission "
        "that distinguish them; recency, repetition and majority are not implicit authority."
    )


def reconcile_claims(
    claims: list[Mapping[str, Any]], criteria: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Reconcile claims without discarding unresolved contrary evidence.

    The result is JSON-compatible for JSON-compatible inputs. Invalid or revoked
    submissions are listed under ``rejected``. Valid claims outside the requested
    scope, and all unresolved claims, remain under ``alternatives``. A primary is
    selected only when one eligible claim remains or the explicit timing rule
    selects one latest claim within an otherwise identical evidence scope.
    """
    if not isinstance(claims, (list, tuple)):
        raise ValueError("claims must be a list or tuple")
    normalized_criteria = _validate_criteria(criteria)
    places = normalized_criteria.get("max_decimal_places")

    rejected = []
    active = []
    for claim in claims:
        record = _validate_claim(claim, places)
        if record["reasons"]:
            entry = {
                "claim_id": record["id"] if _is_text(record["id"]) else None,
                "reasons": record["reasons"],
            }
            if isinstance(claim, Mapping) and _json_claim(claim):
                entry["claim"] = deepcopy(dict(claim))
            rejected.append(entry)
        else:
            record["claim"] = deepcopy(dict(record["claim"]))
            active.append(record)

    revoked_count = sum(
        "REVOKED" in entry["reasons"] for entry in rejected
    )
    precision_count = sum(
        "FALSE_PRECISION" in entry["reasons"] for entry in rejected
    )

    # Stable deduplication prevents repeated copies from becoming corroboration.
    active.sort(key=lambda record: (record["id"], _token(record["claim"])))
    unique = []
    seen_evidence: dict[str, str] = {}
    for record in active:
        claim = record["claim"]
        fingerprint = _token(
            {
                "value": claim.get("value"),
                "unit": claim.get("unit"),
                "source": claim.get("source"),
                "source_sha256": claim.get("source_sha256"),
                "revision": claim.get("revision"),
                "observed_at": record["observed_key"],
                "permission": claim.get("permission"),
            }
        )
        duplicate_of = seen_evidence.get(fingerprint)
        if duplicate_of is not None:
            rejected.append(
                {
                    "claim_id": claim["id"],
                    "reasons": ["DUPLICATE_EVIDENCE"],
                    "duplicate_of": duplicate_of,
                    "claim": deepcopy(claim),
                }
            )
            continue
        seen_evidence[fingerprint] = claim["id"]
        # Equal IDs carrying different content are not deduplicated: that is an
        # identity contradiction, and both claims must remain visible below.
        unique.append(record)

    eligible = []
    alternatives = []
    for record in unique:
        differences = _mismatches(record, normalized_criteria)
        if differences:
            alternatives.append(
                {
                    "claim": deepcopy(record["claim"]),
                    "reason": "OUTSIDE_SUPPLIED_CRITERIA",
                    "differences": differences,
                }
            )
        else:
            eligible.append(record)

    primary_record = None
    selection_basis = None
    if len(eligible) == 1:
        primary_record = eligible[0]
        selection_basis = "UNIQUE_CLAIM_AFTER_SUPPLIED_CRITERIA"
    elif eligible and normalized_criteria.get("selection") == "latest_observed":
        # Recency is meaningful only inside one exact evidence scope.
        if len({_scope_token(record) for record in eligible}) == 1:
            latest = max(record["instant"] for record in eligible)
            latest_records = [record for record in eligible if record["instant"] == latest]
            if len(latest_records) == 1:
                primary_record = latest_records[0]
                selection_basis = "EXPLICIT_LATEST_WITHIN_IDENTICAL_SCOPE"

    dimensions: list[str] = []
    if primary_record is None and len(eligible) > 1:
        dimensions = [
            field
            for field in ("value",) + _FILTER_FIELDS
            if len(_dimension_values(eligible, field)) > 1
        ]
        if len({record["id"] for record in eligible}) != len(eligible):
            dimensions.insert(0, "identity")

    for record in eligible:
        if record is primary_record:
            continue
        if primary_record is not None and selection_basis == "EXPLICIT_LATEST_WITHIN_IDENTICAL_SCOPE":
            reason = "OLDER_THAN_SELECTED_OBSERVATION"
        elif primary_record is not None:
            reason = "NOT_SELECTED_BY_SUPPLIED_CRITERIA"
        else:
            reason = "UNRESOLVED_ALTERNATIVE"
        alternatives.append(
            {
                "claim": deepcopy(record["claim"]),
                "reason": reason,
                "differences": [],
            }
        )

    alternatives.sort(key=lambda item: (item["claim"]["id"], _token(item["claim"])))
    rejected.sort(key=lambda item: ((item["claim_id"] or ""), _token(item["reasons"])))
    status = "PRIMARY_SELECTED" if primary_record is not None else (
        "AMBIGUOUS" if eligible else "NO_ADMISSIBLE_CLAIM"
    )
    question = None
    if primary_record is None:
        question = _question(unique, eligible, alternatives, dimensions)

    return {
        "schema": SCHEMA,
        "scope": SCOPE,
        "integration_status": INTEGRATION_STATUS,
        "status": status,
        "primary": deepcopy(primary_record["claim"]) if primary_record is not None else None,
        "selection_basis": selection_basis,
        "alternatives": alternatives,
        "rejected": rejected,
        "unresolved_dimensions": dimensions,
        "question": question,
        "counts": {
            "supplied": len(claims),
            "unique_active": len(unique),
            "eligible": len(eligible),
            "rejected": len(rejected),
            "revoked": revoked_count,
            "duplicate_submissions": sum(
                reason == "DUPLICATE_EVIDENCE"
                for entry in rejected
                for reason in entry["reasons"]
            ),
            "false_precision": precision_count,
            "alternatives": len(alternatives),
        },
    }


# Descriptive alias for consumers that prefer the long capability name.
reconcile_evidence_claims = reconcile_claims
