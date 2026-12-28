"""Compose M01 host health readiness with M02 source freshness (DEV candidate).

This readiness gate binds three caller-supplied pieces of evidence into one
deterministic, fail-closed verdict (PRODUCT:F01, PRODUCT:F02):

* host-health telemetry snapshot (``v27_host_health_telemetry`` shape),
* source freshness judgment (REUSED from ``candidate_next/m02/source_freshness``),
* external correction verification (REUSED from
  ``candidate_next/m02/v27_external_correction_verifier``), invoked **only**
  after the freshness gate has passed.

Acceptance mapping
------------------

* "Readiness gate combines host health telemetry with source freshness
  verdicts" -- :func:`assess_health_freshness_gate` evaluates the health gate
  and the freshness gate together and returns ``ready=True`` only when the
  health gate, the freshness gate and the correction-verification gate all
  pass. ``blocking_gates`` names every failed gate.
* "External correction verifier is invoked only after freshness check passes"
  -- stale, rejected, empty or undetermined freshness short-circuits before the
  verifier call: ``correction_verification.invoked`` is ``False`` and the
  verifier callable is never called.
* "Stale source freshness blocks readiness even when host health is green" --
  any freshness rejection (``stale``, ``conflicting``, ``inaccessible``)
  fails the freshness gate even with an ``OK``/``NOMINAL`` snapshot.
* "Telemetry outage cannot be waived by freshness success" -- a snapshot that
  is absent, ``UNKNOWN`` or at an ``ELEVATED``/``CRITICAL`` tier fails the
  health gate regardless of a fresh, verified correction record.

Hard boundaries: pure stdlib-first Python, deterministic function of its
arguments, no network, no subprocess, no filesystem write, no production
mutation, no secrets. Local DEV candidate only -- not product qualification.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_M02_DIR = _HERE.parent / "m02"
for _candidate in (str(_HERE), str(_M02_DIR)):
    if _candidate not in sys.path:
        sys.path.insert(0, _candidate)

import source_freshness as sf  # noqa: E402
import v27_external_correction_verifier as ecv  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402

SCHEMA = "jarvis.m01.m02.health_freshness_gate/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

GATE_HOST_HEALTH = "host_health"
GATE_SOURCE_FRESHNESS = "source_freshness"
GATE_CORRECTION_VERIFICATION = "correction_verification"
GATES = (GATE_HOST_HEALTH, GATE_SOURCE_FRESHNESS, GATE_CORRECTION_VERIFICATION)

HEALTH_STATUS_OK = hh.STATUS_OK
TIER_NOMINAL = hh.TIER_NOMINAL
BREACH_TIERS = (hh.TIER_ELEVATED, hh.TIER_CRITICAL)
VERIFIER_VERIFIED = ecv.VERIFIED
VERIFIER_REJECTED = ecv.REJECTED
VERIFIER_INVALID = "RECORD_INVALID"

# Stable gate-failure reasons.
REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_FRESHNESS_UNKNOWN = "FRESHNESS_UNKNOWN"
REASON_FRESHNESS_EMPTY = "FRESHNESS_EMPTY"
REASON_FRESHNESS_REJECTED = "FRESHNESS_REJECTED"
REASON_VERIFIER_NOT_RUN = "VERIFIER_NOT_RUN_FRESHNESS_FAILED"
REASON_VERIFICATION_REJECTED = "VERIFICATION_REJECTED"
REASON_VERIFIER_REFUSED = "VERIFIER_REFUSED"

# Stable structural-refusal reasons.
ERROR_INVALID_SNAPSHOT = "INVALID_SNAPSHOT"
ERROR_INVALID_JUDGMENT = "INVALID_FRESHNESS_JUDGMENT"
ERROR_INVALID_VERIFIER = "INVALID_VERIFIER"


class GateInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise GateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


# ---------------------------------------------------------------------------
# Gate 1 -- host health telemetry.
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if factors is None:
        return breaches
    if not isinstance(factors, list):
        raise GateInputError(ERROR_INVALID_SNAPSHOT, "health factors must be a list")
    for factor in factors:
        if not isinstance(factor, Mapping):
            raise GateInputError(ERROR_INVALID_SNAPSHOT, "each health factor must be a mapping")
        if factor.get("tier") not in BREACH_TIERS:
            continue
        breaches.append({
            "dimension": factor.get("dimension"),
            "value": factor.get("value"),
            "tier": factor.get("tier"),
            "elevated_at": factor.get("elevated_at"),
            "critical_at": factor.get("critical_at"),
        })
    breaches.sort(key=lambda item: str(item.get("dimension")))
    return breaches


def _gate_host_health(snapshot: Any) -> tuple[dict, dict]:
    """Evaluate the host-health gate; outage or threshold breach never passes."""
    evidence = _require_mapping(snapshot, ERROR_INVALID_SNAPSHOT, "health snapshot must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no host health telemetry snapshot supplied"),
            {"status": None, "tier": None, "snapshot_sha256": None, "observed_at": None, "breaches": []},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_SNAPSHOT, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise GateInputError(ERROR_INVALID_SNAPSHOT, "health tier must be a string or None")
    sha = evidence.get("snapshot_sha256")
    if sha is not None and not isinstance(sha, str):
        raise GateInputError(ERROR_INVALID_SNAPSHOT, "snapshot_sha256 must be a string")
    observed_at = evidence.get("observed_at")
    if observed_at is not None and (isinstance(observed_at, bool) or not isinstance(observed_at, (int, float))):
        raise GateInputError(ERROR_INVALID_SNAPSHOT, "observed_at must be a number or None")
    breaches = _health_breaches(evidence)
    specific = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": sha,
        "observed_at": observed_at,
        "breaches": breaches,
    }
    if status != HEALTH_STATUS_OK:
        return (_failed(
            REASON_HEALTH_UNKNOWN,
            f"host health telemetry status {status!r}: no honest heartbeat, readiness cannot pass",
        ), specific)
    if tier in BREACH_TIERS:
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or str(tier)
        return (_failed(
            REASON_HEALTH_THRESHOLD_BREACH,
            f"host health tier {tier} breaches the frozen threshold(s): {dimensions}",
        ), specific)
    if tier != TIER_NOMINAL:
        return (_failed(
            REASON_HEALTH_UNKNOWN,
            f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat",
        ), specific)
    return (_passed("host health is OK at NOMINAL pressure"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- M02 source freshness (REUSE of judge_source_freshness).
# ---------------------------------------------------------------------------
def _normalize_judgment(judgment: Any) -> dict:
    """Validate and project a ``FreshnessJudgment`` into serializable form."""
    if not isinstance(judgment, sf.FreshnessJudgment):
        raise GateInputError(
            ERROR_INVALID_JUDGMENT,
            f"freshness judgment must be a FreshnessJudgment, got {type(judgment).__name__}",
        )
    references = [
        {
            "identity": ref.identity,
            "version": ref.version,
            "valid_at": ref.valid_at,
            "observed_at": ref.observed_at,
            "status": ref.status,
        }
        for ref in judgment.references
    ]
    rejections = [
        {"status": item.status, "reason": item.reason, "count": item.count}
        for item in judgment.rejections
    ]
    return {
        "reference_time": judgment.reference_time,
        "references": references,
        "rejections": rejections,
        "accepted_count": len(references),
        "rejected_count": judgment.rejected_count,
    }


def _evaluate_freshness(judgment: Any) -> tuple[dict, dict]:
    """Evaluate the freshness gate from a FreshnessJudgment, fail-closed."""
    if judgment is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no source freshness evidence or judgment supplied"),
            {"reference_time": None, "references": [], "rejections": [],
             "accepted_count": 0, "rejected_count": 0},
        )
    payload = _normalize_judgment(judgment)
    specific = payload
    if payload["reference_time"] is None:
        return (_failed(
            REASON_FRESHNESS_UNKNOWN,
            "freshness reference time is missing or invalid: freshness cannot be determined",
        ), specific)
    if payload["rejected_count"] > 0:
        summary = ", ".join(
            f"{item['status']}:{item['reason']}={item['count']}"
            for item in payload["rejections"]
        )
        return (_failed(
            REASON_FRESHNESS_REJECTED,
            f"{payload['rejected_count']} source reference(s) rejected ({summary})",
        ), specific)
    if payload["accepted_count"] == 0:
        return (_failed(
            REASON_FRESHNESS_EMPTY,
            "freshness judgment carries zero accepted references: no fresh evidence",
        ), specific)
    return (_passed(
        f"{payload['accepted_count']} current source reference(s) at "
        f"{payload['reference_time']} with zero rejections"
    ), specific)


# ---------------------------------------------------------------------------
# Gate 3 -- M02 external correction verifier (invoked only post-freshness).
# ---------------------------------------------------------------------------
def _default_verifier(record: Any, registry: Any) -> dict:
    return ecv.verify(record, registry)


def _gate_correction_verification(
    *,
    freshness_passed: bool,
    record: Any,
    registry: Any,
    verifier: Any,
) -> tuple[dict, dict]:
    specific = {
        "invoked": False,
        "status": None,
        "verified_citations": [],
        "defects": [],
        "defect_codes": [],
        "authority_granted": False,
        "refusal": None,
    }
    if not freshness_passed:
        return (
            _failed(
                REASON_VERIFIER_NOT_RUN,
                "freshness check did not pass: external correction verifier is not invoked",
            ),
            specific,
        )
    if verifier is None:
        callable_verifier = _default_verifier
    elif callable(verifier):
        callable_verifier = verifier
    else:
        raise GateInputError(
            ERROR_INVALID_VERIFIER,
            f"verifier must be callable or None, got {type(verifier).__name__}",
        )
    if record is None or registry is None:
        return (
            _failed(
                REASON_MISSING_EVIDENCE,
                "correction record and attestation registry are required after freshness passes",
            ),
            specific,
        )
    specific["invoked"] = True
    try:
        result = callable_verifier(record, registry)
    except ecv.InvalidRecord as exc:
        specific["status"] = VERIFIER_INVALID
        specific["refusal"] = exc.reason
        return (_failed(
            REASON_VERIFIER_REFUSED,
            f"external correction verifier refused the record: {exc.reason}",
        ), specific)
    if not isinstance(result, Mapping) or not isinstance(result.get("status"), str):
        raise GateInputError(
            ERROR_INVALID_VERIFIER,
            "verifier result must be a mapping with a string status",
        )
    defects = result.get("defects")
    if not isinstance(defects, list):
        defects = []
    defect_codes = sorted({
        str(item.get("code"))
        for item in defects
        if isinstance(item, Mapping) and isinstance(item.get("code"), str)
    })
    verified = result.get("verified_citations")
    if not isinstance(verified, list):
        verified = []
    specific["status"] = result["status"]
    specific["defects"] = [
        {key: item.get(key) for key in ecv._DEFECT_KEYS}
        for item in defects
        if isinstance(item, Mapping)
    ]
    specific["defect_codes"] = defect_codes
    specific["verified_citations"] = sorted(str(item) for item in verified)
    # This gate never grants authority; the field is informational only.
    specific["authority_granted"] = result.get("authority_granted") is True
    if result["status"] != VERIFIER_VERIFIED:
        return (_failed(
            REASON_VERIFICATION_REJECTED,
            f"external correction verifier status {result['status']} with "
            f"{len(specific['defects'])} defect(s): {', '.join(defect_codes) or 'no code'}",
        ), specific)
    if specific["defects"]:
        return (_failed(
            REASON_VERIFICATION_REJECTED,
            "verifier reported RECORD_VERIFIED but still carries defects (fail closed)",
        ), specific)
    if specific["authority_granted"]:
        return (_failed(
            REASON_VERIFICATION_REJECTED,
            "verifier result unexpectedly claims authority_granted (fail closed)",
        ), specific)
    return (_passed("external correction verifier returned RECORD_VERIFIED with zero defects"), specific)


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_health_freshness_gate(
    health_snapshot: Any,
    *,
    sources: Any = None,
    current_versions: Any = None,
    current_acl: Any = None,
    reference_time: Any = None,
    freshness_judgment: Any = None,
    correction_record: Any = None,
    attestation_registry: Any = None,
    verifier: Any = None,
) -> dict:
    """Compose host health + source freshness + external correction verification.

    Freshness is either supplied as a precomputed
    :class:`source_freshness.FreshnessJudgment` (``freshness_judgment``) or
    computed here by REUSING ``source_freshness.judge_source_freshness`` from
    ``sources``/``current_versions``/``current_acl``/``reference_time``.
    ``correction_record`` and ``attestation_registry`` are fed to the REUSED
    ``v27_external_correction_verifier.verify`` (or to the injected
    ``verifier`` callable) **only** when the freshness gate passed.

    Returns a deterministic report with ``ready``, ``blocking_gates``, per-gate
    records, the freshness projection and ``readiness_sha256``. Missing or
    degraded evidence fails closed; no authority is granted.
    """
    health_gate, health_specific = _gate_host_health(health_snapshot)

    if freshness_judgment is not None:
        judgment = freshness_judgment
    elif sources is not None or current_versions is not None or current_acl is not None:
        judgment = sf.judge_source_freshness(
            sources if sources is not None else (),
            current_versions=current_versions if current_versions is not None else {},
            current_acl=current_acl if current_acl is not None else {},
            reference_time=reference_time,
        )
    else:
        judgment = None

    freshness_gate, freshness_specific = _evaluate_freshness(judgment)

    verification_gate, verification_specific = _gate_correction_verification(
        freshness_passed=freshness_gate["passed"],
        record=correction_record,
        registry=attestation_registry,
        verifier=verifier,
    )

    gates = {
        GATE_HOST_HEALTH: {**health_gate, **health_specific},
        GATE_SOURCE_FRESHNESS: {**freshness_gate, **freshness_specific},
        GATE_CORRECTION_VERIFICATION: {**verification_gate, **verification_specific},
    }
    blocking = [name for name in GATES if not gates[name]["passed"]]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "blocking_gates": blocking,
        "verifier_invoked": verification_specific["invoked"],
        "gates": gates,
    }
    report["readiness_sha256"] = readiness_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def readiness_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``readiness_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "readiness_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_ready(report: Mapping) -> bool:
    """True only when every gate passed; ``False`` for any degraded report."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_HOST_HEALTH",
    "GATE_SOURCE_FRESHNESS",
    "GATE_CORRECTION_VERIFICATION",
    "GATES",
    "REASON_MISSING_EVIDENCE",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_FRESHNESS_UNKNOWN",
    "REASON_FRESHNESS_EMPTY",
    "REASON_FRESHNESS_REJECTED",
    "REASON_VERIFIER_NOT_RUN",
    "REASON_VERIFICATION_REJECTED",
    "REASON_VERIFIER_REFUSED",
    "ERROR_INVALID_SNAPSHOT",
    "ERROR_INVALID_JUDGMENT",
    "ERROR_INVALID_VERIFIER",
    "GateInputError",
    "assess_health_freshness_gate",
    "readiness_hash",
    "is_ready",
    "export_json",
    "canonical",
    "digest",
]
