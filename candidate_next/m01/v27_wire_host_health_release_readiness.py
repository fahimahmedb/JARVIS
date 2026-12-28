"""V27 wire: host-health telemetry + systemd drop-in guard -> release readiness.

DEV candidate (M01), pure stdlib, no I/O, no network, no subprocess, no
production mutation, no secrets. This module is the narrow wiring asked by
SFD V27-AI-M01-WIRE-HOST-HEALTH-RELEASE-R (PRODUCT:F01, PRODUCT:F03):

* **"Release readiness aggregates host health telemetry and systemd drop-in
  guard status into one readiness verdict"** --
  :func:`assess_host_health_release_readiness` consumes a
  ``v27_host_health_telemetry.build_snapshot`` snapshot and a
  ``v27_systemd_dropin_guard.Report.to_payload()`` payload and returns one
  report with ``ready``, ``state``, ``blocking_gates`` and per-gate records.
* **"Readiness output includes source timestamps and guard status for audit"**
  -- the ``audit`` block carries the telemetry ``observed_at`` / ``now``
  (collector clock) / ``source`` / ``snapshot_sha256`` and the guard
  ``verdict`` / ``systemctl_executed`` / ``counts`` / ``drift_codes``, plus the
  wiring ``evaluated_at`` clock; the whole report is bound to
  ``readiness_sha256`` over the same canonical/SHA-256 projection semantics as
  ``jarvis.core`` (REUSE of ``release_inventory.canonical`` / ``digest``).
* **"Stale or missing telemetry blocks readiness and reports degraded state"**
  -- ``None`` telemetry fails closed (``MISSING_TELEMETRY``); an ``UNKNOWN``
  snapshot (missing/stale/invalid probes at collection) fails
  (``HEALTH_UNKNOWN``) and an OK snapshot that aged past ``stale_after_s``
  against the evaluation clock fails (``HEALTH_STALE``). The evaluation clock
  is **never disabled**: an omitted ``now`` falls back to the system clock
  (``time.time()``), so an aged snapshot cannot stay READY by withholding a
  clock. Any health-gate failure yields ``state == "DEGRADED"``.
* **"A failing systemd drop-in guard cannot be masked by healthy telemetry"**
  -- the guard gate fails on any non-``PASS`` verdict (``GUARD_NOT_PASS``)
  independently of the health gate, and a hand-crafted ``PASS`` verdict whose
  findings / rejections / counts / declared ``drift_codes`` contradict it
  fails closed too (``GUARD_MASKED_FAILURE``). Guard payloads are strictly
  conformed: counts values must be non-negative integers (unknown keys and
  malformed values are refused as ``INVALID_GUARD``, never silently ignored)
  and a declared ``drift_codes`` list must match the content. The symmetric
  telemetry mask (``OK`` + ``NOMINAL`` while still carrying
  ``unknown_reasons`` or breach-tier factors) fails as
  ``HEALTH_INCONSISTENT`` / ``HEALTH_THRESHOLD_BREACH``. Guard-only failures
  yield ``state == "BLOCKED"``.

Design lineage (REUSE > CONNECT > BUILD): the three-gate composer
``v27_m01_context_health_release_readiness`` gates a release *inventory* on
frontier + health + guard; this wiring module adds the narrower, independent
host-health+guard verdict with a **re-check of telemetry freshness at
assessment time** (a snapshot can age between collection and release
assessment; the composer only trusts the snapshot's own status/tier) and a
fabricated-verdict mask check on both inputs (PRODUCT:F03: fabricated proof
refuses). Structurally invalid evidence raises the typed
:class:`WireInputError` with a stable ``reason``; absent evidence is
structurally acceptable and fails its gate closed, never open.

DEV_CANDIDATE_ONLY: local fixtures, no product/native qualification claim.
"""
from __future__ import annotations

import math
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri

SCHEMA = "jarvis.m01.wire_host_health_release_readiness/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F03")

canonical = ri.canonical
digest = ri.digest

# ---------------------------------------------------------------------------
# Gates and states.
# ---------------------------------------------------------------------------
GATE_HOST_HEALTH = "host_health"
GATE_DROPIN_GUARD = "dropin_guard"
GATES = (GATE_HOST_HEALTH, GATE_DROPIN_GUARD)

STATE_READY = "READY"
STATE_DEGRADED = "DEGRADED"
STATE_BLOCKED = "BLOCKED"

# Literals mirrored from v27_host_health_telemetry / v27_systemd_dropin_guard
# (mirrored, not imported, so this wiring stays a pure consumer of payloads).
HEALTH_STATUS_OK = "OK"
TIER_NOMINAL = "NOMINAL"
TIER_ELEVATED = "ELEVATED"
TIER_CRITICAL = "CRITICAL"
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
GUARD_VERDICT_PASS = "PASS"

DEFAULT_STALE_AFTER_S = 60.0
DEFAULT_FUTURE_TOLERANCE_S = 0.0

# Stable gate-failure reasons.
REASON_MISSING_TELEMETRY = "MISSING_TELEMETRY"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_STALE = "HEALTH_STALE"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_HEALTH_INCONSISTENT = "HEALTH_INCONSISTENT"
REASON_MISSING_GUARD = "MISSING_GUARD"
REASON_GUARD_NOT_PASS = "GUARD_NOT_PASS"
REASON_GUARD_MASKED_FAILURE = "GUARD_MASKED_FAILURE"

# Stable structural-refusal reasons (WireInputError).
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_HEALTH_FUTURE = "HEALTH_FUTURE_TIMESTAMP"
ERROR_INVALID_GUARD = "INVALID_GUARD"
ERROR_INVALID_OPTIONS = "INVALID_OPTIONS"

_COUNT_KEYS = ("units", "findings", "blocks", "warnings", "rejections")
_DIRTY_COUNT_KEYS = ("findings", "blocks", "warnings", "rejections")


class WireInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping | None:
    """Return ``value`` when it is a mapping, ``None`` when absent, else raise."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise WireInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise WireInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _opt_str(value: Any, reason: str, detail: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise WireInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _finite_number_or_none(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Gate 1 -- host health telemetry.
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Pressure factors at/above the frozen ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if not isinstance(factors, list):
        return breaches
    for factor in factors:
        if not isinstance(factor, Mapping) or factor.get("tier") not in BREACH_TIERS:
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


def _check_options(now: Any, stale_after_s: Any, future_tolerance_s: Any) -> tuple:
    """Validate the evaluation clock options; returns (now, stale, tolerance).

    ``now=None`` is NOT a way to disable freshness: it falls back to the
    system wall clock, so the only supported clocks are an injected finite
    epoch value or the real time -- an aged snapshot cannot stay READY by
    omitting the clock.
    """
    if now is not None:
        number = _finite_number_or_none(now)
        if number is None:
            raise WireInputError(ERROR_INVALID_OPTIONS, "now must be None or a finite number")
        clock = float(number)
    else:
        clock = time.time()
    for name, value in (("stale_after_s", stale_after_s), ("future_tolerance_s", future_tolerance_s)):
        number = _finite_number_or_none(value)
        if number is None or number < 0:
            raise WireInputError(ERROR_INVALID_OPTIONS, f"{name} must be a finite non-negative number")
    return (clock, float(stale_after_s), float(future_tolerance_s))


def _gate_host_health(snapshot: Any, now: float | None, stale_after_s: float,
                      future_tolerance_s: float) -> tuple[dict, dict]:
    """Evaluate the health gate: honest, fresh, NOMINAL or it does not pass."""
    evidence = _require_mapping(snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_TELEMETRY, "no host health telemetry snapshot supplied"),
            {"provided": False, "status": None, "tier": None, "source": None,
             "observed_at": None, "now": None, "age_s": None, "snapshot_sha256": None,
             "unknown_reasons": [], "breaches": []},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = _opt_str(evidence.get("tier"), ERROR_INVALID_HEALTH, "health tier must be a string or None")
    source = _opt_str(evidence.get("source"), ERROR_INVALID_HEALTH, "health source must be a string or None")
    sha = _opt_str(evidence.get("snapshot_sha256"), ERROR_INVALID_HEALTH, "snapshot_sha256 must be a string or None")
    # A finite observed_at normalizes to float; garbage (None, bool, str, NaN)
    # is un-auditable: None for an UNKNOWN snapshot (status fails the gate
    # anyway), a hard refusal for a claimed OK heartbeat.
    observed_at = _finite_number_or_none(evidence.get("observed_at"))
    if status == HEALTH_STATUS_OK and observed_at is None:
        raise WireInputError(ERROR_INVALID_HEALTH, "OK snapshot without a numeric observed_at is unauditable")
    # The collector's own clock (build_snapshot "now"): audited for provenance,
    # normalized like observed_at (garbage becomes None, never a raw value).
    collector_now = _finite_number_or_none(evidence.get("now"))
    unknown_reasons = evidence.get("unknown_reasons")
    if unknown_reasons is None:
        unknown_reasons = []
    if not isinstance(unknown_reasons, list):
        raise WireInputError(ERROR_INVALID_HEALTH, "unknown_reasons must be a list")
    breaches = _health_breaches(evidence)

    age_s: float | None = None
    if observed_at is not None and now is not None:
        if observed_at > now + future_tolerance_s:
            # Impossible evidence (mirrors the collector's hard rejection).
            raise WireInputError(ERROR_HEALTH_FUTURE, f"observed_at {observed_at} is after now {now}")
        age_s = now - observed_at

    specific = {
        "provided": True, "status": status, "tier": tier, "source": source,
        "observed_at": observed_at, "now": collector_now, "age_s": age_s,
        "snapshot_sha256": sha,
        "unknown_reasons": list(unknown_reasons), "breaches": breaches,
    }
    if status != HEALTH_STATUS_OK:
        return (_failed(
            REASON_HEALTH_UNKNOWN,
            f"host health telemetry status {status!r}: no honest heartbeat, readiness cannot pass",
        ), specific)
    if unknown_reasons:
        return (_failed(
            REASON_HEALTH_INCONSISTENT,
            f"OK snapshot still carries {len(unknown_reasons)} unknown probe reason(s): evidence contradicts itself",
        ), specific)
    if tier in BREACH_TIERS or breaches:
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
    if age_s is not None and age_s > stale_after_s:
        return (_failed(
            REASON_HEALTH_STALE,
            f"health snapshot is {age_s:g}s old, past the {stale_after_s:g}s release freshness window",
        ), specific)
    return (_passed("host health is OK at NOMINAL pressure"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- systemd drop-in guard status.
# ---------------------------------------------------------------------------
def _guard_status(payload: Mapping) -> tuple[dict, bool]:
    """Derive drift codes and counts from guard content; returns (status, masked).

    ``masked`` is True when a claimed-clean payload contradicts itself: dirty
    findings/rejections (or dirty declared counts) under a ``PASS`` verdict, or
    declared counts that do not match the content they claim to summarize.
    """
    findings = payload.get("findings")
    rejections = payload.get("rejections")
    if findings is not None and not isinstance(findings, list):
        raise WireInputError(ERROR_INVALID_GUARD, "guard findings must be a list")
    if rejections is not None and not isinstance(rejections, list):
        raise WireInputError(ERROR_INVALID_GUARD, "guard rejections must be a list")
    findings = findings or []
    rejections = rejections or []

    codes: set[str] = set()
    for finding in findings:
        if not isinstance(finding, Mapping):
            raise WireInputError(ERROR_INVALID_GUARD, "each guard finding must be a mapping")
        code = finding.get("code")
        if not isinstance(code, str):
            raise WireInputError(ERROR_INVALID_GUARD, "guard finding code must be a string")
        codes.add(code)
    for rejection in rejections:
        if not isinstance(rejection, Mapping):
            raise WireInputError(ERROR_INVALID_GUARD, "each guard rejection must be a mapping")
        code = rejection.get("code")
        if not isinstance(code, str):
            raise WireInputError(ERROR_INVALID_GUARD, "guard rejection code must be a string")
        codes.add(f"REJECTION:{code}")

    derived = {
        "findings": len(findings),
        "rejections": len(rejections),
        "blocks": sum(1 for f in findings if f.get("severity") == "block"),
        "warnings": sum(1 for f in findings if f.get("severity") == "warn"),
    }
    raw_counts = payload.get("counts")
    declared: dict[str, int] = {}
    if raw_counts is not None:
        if not isinstance(raw_counts, Mapping):
            raise WireInputError(ERROR_INVALID_GUARD, "guard counts must be a mapping or None")
        unknown_keys = sorted(str(k) for k in raw_counts if k not in _COUNT_KEYS)
        if unknown_keys:
            raise WireInputError(ERROR_INVALID_GUARD,
                                 f"guard counts carries unknown keys: {unknown_keys}")
        for key in _COUNT_KEYS:
            value = raw_counts.get(key)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                # A malformed count is never ignored: it is refused, so a
                # fabricated summary cannot slip past the consistency check.
                raise WireInputError(ERROR_INVALID_GUARD,
                                     f"guard count {key} must be a non-negative integer")
            declared[key] = value

    # A payload may declare its drift codes; they must be well-formed and
    # agree with the content. Real Report.to_payload() carries no such field,
    # so a PASS verdict adding non-empty codes is a contradiction, not noise.
    declared_codes = payload.get("drift_codes")
    if declared_codes is not None:
        if not isinstance(declared_codes, list) or not all(isinstance(c, str) for c in declared_codes):
            raise WireInputError(ERROR_INVALID_GUARD,
                                 "guard drift_codes must be a list of strings")
        declared_codes = sorted(set(declared_codes))

    masked = bool(findings) or bool(rejections)
    masked = masked or any(declared.get(key, 0) > 0 for key in _DIRTY_COUNT_KEYS)
    masked = masked or any(
        key in declared and declared[key] != derived[key] for key in _DIRTY_COUNT_KEYS
    )
    if declared_codes is not None and declared_codes != sorted(codes):
        masked = True
    return ({"counts": derived, "declared_counts": declared,
            "declared_drift_codes": declared_codes, "drift_codes": sorted(codes)},
            masked)


def _gate_dropin_guard(payload: Any) -> tuple[dict, dict]:
    """Evaluate the guard gate: any non-PASS (or self-contradicting) verdict fails."""
    evidence = _require_mapping(payload, ERROR_INVALID_GUARD, "guard report must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_GUARD, "no systemd drop-in guard report supplied"),
            {"provided": False, "verdict": None, "systemctl_executed": None,
             "counts": {}, "declared_counts": {}, "drift_codes": [],
             "declared_drift_codes": None},
        )
    verdict = _require_str(evidence.get("verdict"), ERROR_INVALID_GUARD, "guard verdict must be a string")
    systemctl_executed = evidence.get("systemctl_executed")
    if systemctl_executed is not None and not isinstance(systemctl_executed, bool):
        raise WireInputError(ERROR_INVALID_GUARD, "systemctl_executed must be a boolean or None")
    status, masked = _guard_status(evidence)
    specific = {
        "provided": True, "verdict": verdict,
        "systemctl_executed": systemctl_executed, **status,
    }
    if verdict != GUARD_VERDICT_PASS:
        return (_failed(
            REASON_GUARD_NOT_PASS,
            f"systemd drop-in guard reports drift (verdict {verdict}): "
            f"{', '.join(status['drift_codes']) or 'no code'}",
        ), specific)
    if masked:
        return (_failed(
            REASON_GUARD_MASKED_FAILURE,
            "guard verdict claims PASS but findings/rejections/counts contradict it",
        ), specific)
    return (_passed("drop-in guard verdict PASS (no drift, content consistent)"), specific)


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_host_health_release_readiness(
    health_snapshot: Any,
    guard_report: Any,
    *,
    now: Any = None,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = DEFAULT_FUTURE_TOLERANCE_S,
) -> dict:
    """Aggregate host-health telemetry + drop-in guard status into one verdict.

    ``health_snapshot`` is a ``v27_host_health_telemetry.build_snapshot``
    snapshot and ``guard_report`` a ``v27_systemd_dropin_guard.Report
    .to_payload()``. Either may be ``None``: missing evidence fails its gate
    closed, never open. ``now`` is the evaluation clock (epoch seconds); when
    omitted it falls back to the system clock, so telemetry older than
    ``stale_after_s`` always fails the health gate and a future-dated
    snapshot is always refused -- freshness cannot be disabled.

    Returns a report with ``ready``, ``state`` (READY / DEGRADED / BLOCKED),
    ``blocking_gates``, per-gate records, the ``audit`` block (telemetry
    timestamps + guard status) and an exact ``readiness_sha256``. Structurally
    invalid evidence raises :class:`WireInputError` with a stable ``reason``.
    """
    clock, stale, tolerance = _check_options(now, stale_after_s, future_tolerance_s)

    health, health_specific = _gate_host_health(health_snapshot, clock, stale, tolerance)
    guard, guard_specific = _gate_dropin_guard(guard_report)
    gates = {GATE_HOST_HEALTH: {**health, **health_specific},
             GATE_DROPIN_GUARD: {**guard, **guard_specific}}

    blocking = [name for name in GATES if not gates[name]["passed"]]
    if not blocking:
        state = STATE_READY
    elif not gates[GATE_HOST_HEALTH]["passed"]:
        state = STATE_DEGRADED  # stale/missing/degraded telemetry
    else:
        state = STATE_BLOCKED   # healthy telemetry cannot mask a failing guard

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "state": state,
        "blocking_gates": blocking,
        "gates": gates,
        "audit": {
            "evaluated_at": clock,
            "stale_after_s": stale,
            "telemetry": dict(health_specific),
            "guard": dict(guard_specific),
        },
    }
    report["readiness_sha256"] = readiness_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def readiness_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``readiness_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "readiness_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only for a READY verdict; any degraded/blocked report is False."""
    return report.get("ready") is True and report.get("state") == STATE_READY


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_HOST_HEALTH",
    "GATE_DROPIN_GUARD",
    "GATES",
    "STATE_READY",
    "STATE_DEGRADED",
    "STATE_BLOCKED",
    "HEALTH_STATUS_OK",
    "TIER_NOMINAL",
    "TIER_ELEVATED",
    "TIER_CRITICAL",
    "GUARD_VERDICT_PASS",
    "DEFAULT_STALE_AFTER_S",
    "DEFAULT_FUTURE_TOLERANCE_S",
    "REASON_MISSING_TELEMETRY",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_STALE",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_HEALTH_INCONSISTENT",
    "REASON_MISSING_GUARD",
    "REASON_GUARD_NOT_PASS",
    "REASON_GUARD_MASKED_FAILURE",
    "ERROR_INVALID_HEALTH",
    "ERROR_HEALTH_FUTURE",
    "ERROR_INVALID_GUARD",
    "ERROR_INVALID_OPTIONS",
    "WireInputError",
    "assess_host_health_release_readiness",
    "readiness_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
]
