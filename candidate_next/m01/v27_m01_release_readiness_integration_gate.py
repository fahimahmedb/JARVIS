"""V27-M01 release-readiness integration gate (DEV candidate, M01).

Composes the existing M01 candidates into one deterministic, fail-closed
release-readiness verdict (PRODUCT:F01, PRODUCT:F02):

* :mod:`v27_context_budget_frontier` -- caller-supplied context/RAM/latency
  frontier report,
* :mod:`v27_host_health_telemetry`    -- host-health snapshot carried by a
  **fresh, integrity-bound telemetry receipt**,
* :mod:`v27_systemd_dropin_guard`     -- drop-in guard payload carried by a
  **fresh, integrity-bound, self-consistent evidence envelope**,
* :mod:`release_inventory`            -- release inventory built (REUSED) via
  :mod:`v27_m01_context_health_release_readiness`.

This gate is a strict outer layer over
:func:`v27_m01_context_health_release_readiness.assess_release_readiness`.  In
addition to the composer's frontier/telemetry/guard gates it enforces:

* **Missing host health telemetry receipt blocks readiness** -- a bare snapshot
  (or ``None``) is not a receipt; the host-health gate fails closed with
  ``MISSING_HEALTH_RECEIPT``.  The receipt must carry a schema tag, a finite
  ``received_at``, a snapshot whose ``snapshot_sha256`` matches the telemetry
  module's hash, and its own matching ``receipt_sha256``.
* **Stale or invalid systemd drop-in guard evidence cannot be waived** -- the
  guard envelope must be fresh relative to the injected evaluation clock
  ``now``, its digest must match, its schema must be the real guard schema, its
  findings/rejections/counts must be internally consistent with its declared
  verdict, and ``systemctl_executed`` must be ``False``.  A forged ``PASS``
  over non-clean content is rejected as ``INVALID_DROPIN_GUARD_EVIDENCE``.
* **Combined fail-closed verdict** -- ``ready`` is ``True`` only when the
  frontier, host-health (including receipt validity/freshness) and drop-in
  guard (including evidence validity/freshness and no drift) gates all pass.
* **Determinism** -- pure function of its arguments with an explicitly injected
  evaluation clock; no wall clock, no network, no subprocess, no filesystem
  write, no production mutation, no secrets.  Repeated runs over identical
  inputs produce byte-identical canonical JSON and the same
  ``readiness_sha256``.

DEV_CANDIDATE_ONLY: local integration gate, not product-qualified and not
iPhone/native qualification.
"""
from __future__ import annotations

import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
    import v27_m01_context_health_release_readiness as composer
    import v27_host_health_telemetry as hh
    import v27_systemd_dropin_guard as dg
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri
    import v27_m01_context_health_release_readiness as composer
    import v27_host_health_telemetry as hh
    import v27_systemd_dropin_guard as dg

SCHEMA = "jarvis.m01.release_readiness_integration_gate/1"
HOST_HEALTH_RECEIPT_SCHEMA = "jarvis.m01.host_health_receipt/1"
DROPIN_GUARD_EVIDENCE_SCHEMA = "jarvis.m01.dropin_guard_evidence/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F25", "INT:INT03")

STATUS_READY = "READY"
STATUS_BLOCKED = "BLOCKED"

DEFAULT_MAX_HEALTH_RECEIPT_AGE_S = 900.0
DEFAULT_MAX_DROPIN_GUARD_AGE_S = 300.0
FUTURE_TOLERANCE_S = 0.0

GATE_CONTEXT_BUDGET = composer.GATE_CONTEXT_BUDGET
GATE_HOST_HEALTH = composer.GATE_HOST_HEALTH
GATE_DROPIN_GUARD = composer.GATE_DROPIN_GUARD
GATES = composer.GATES

# Stable gate-failure reasons for receipt/evidence validation.
REASON_MISSING_HEALTH_RECEIPT = "MISSING_HEALTH_RECEIPT"
REASON_INVALID_HEALTH_RECEIPT = "INVALID_HEALTH_RECEIPT"
REASON_STALE_HEALTH_RECEIPT = "STALE_HEALTH_RECEIPT"
REASON_FUTURE_HEALTH_RECEIPT = "FUTURE_HEALTH_RECEIPT"
REASON_MISSING_DROPIN_GUARD_EVIDENCE = "MISSING_DROPIN_GUARD_EVIDENCE"
REASON_INVALID_DROPIN_GUARD_EVIDENCE = "INVALID_DROPIN_GUARD_EVIDENCE"
REASON_STALE_DROPIN_GUARD_EVIDENCE = "STALE_DROPIN_GUARD_EVIDENCE"
REASON_FUTURE_DROPIN_GUARD_EVIDENCE = "FUTURE_DROPIN_GUARD_EVIDENCE"

# Stable structural-refusal reasons for gate configuration (not evidence).
ERROR_INVALID_CLOCK = "INVALID_CLOCK"
ERROR_INVALID_MAX_AGE = "INVALID_MAX_AGE"

_GUARD_VERDICTS = (
    dg.VERDICT_PASS,
    dg.VERDICT_WARN,
    dg.VERDICT_BLOCK,
    dg.VERDICT_REJECT,
)
_GUARD_SEVERITIES = (dg.SEVERITY_BLOCK, dg.SEVERITY_WARN)
_GUARD_COUNT_KEYS = ("units", "findings", "blocks", "warnings", "rejections")

canonical = ri.canonical
digest = ri.digest
snapshot_hash = hh.snapshot_hash


class IntegrationGateError(ValueError):
    """Typed refusal with a stable ``reason`` for invalid gate configuration."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_nonneg_number(value: Any) -> bool:
    return _is_number(value) and value >= 0


# ---------------------------------------------------------------------------
# Receipt / evidence builders (pure helpers for real module outputs).
# ---------------------------------------------------------------------------
def _receipt_payload(schema: str, stamp_key: str, stamp: float, body: Mapping) -> dict:
    return {
        "schema": schema,
        stamp_key: float(stamp),
        "snapshot" if schema == HOST_HEALTH_RECEIPT_SCHEMA else "report": body,
    }


def build_host_health_receipt(snapshot: Mapping, *, received_at: float) -> dict:
    """Wrap a real host-health snapshot into an integrity-bound receipt."""
    if not isinstance(snapshot, Mapping):
        raise IntegrationGateError(REASON_INVALID_HEALTH_RECEIPT, "snapshot must be a mapping")
    if not _is_number(received_at):
        raise IntegrationGateError(REASON_INVALID_HEALTH_RECEIPT, "received_at must be a finite number")
    payload = {
        "schema": HOST_HEALTH_RECEIPT_SCHEMA,
        "received_at": float(received_at),
        "snapshot": snapshot,
    }
    receipt = dict(payload)
    receipt["receipt_sha256"] = digest(canonical(payload).encode("utf-8"))
    return receipt


def build_dropin_guard_evidence(report: Any, *, observed_at: float) -> dict:
    """Wrap a guard ``Report`` or ``to_payload()`` mapping into evidence."""
    if hasattr(report, "to_payload"):
        report = report.to_payload()
    if not isinstance(report, Mapping):
        raise IntegrationGateError(REASON_INVALID_DROPIN_GUARD_EVIDENCE, "guard report must be a mapping")
    if not _is_number(observed_at):
        raise IntegrationGateError(REASON_INVALID_DROPIN_GUARD_EVIDENCE, "observed_at must be a finite number")
    payload = {
        "schema": DROPIN_GUARD_EVIDENCE_SCHEMA,
        "observed_at": float(observed_at),
        "report": report,
    }
    evidence = dict(payload)
    evidence["evidence_sha256"] = digest(canonical(payload).encode("utf-8"))
    return evidence


# ---------------------------------------------------------------------------
# Host-health telemetry receipt validation.
# ---------------------------------------------------------------------------
def _validate_health_receipt(receipt: Any, now: float, max_age_s: float) -> tuple[Any, dict, str | None, str]:
    """Validate the receipt envelope; returns ``(snapshot, meta, reason, detail)``.

    ``snapshot`` is returned only when structurally valid and integrity-bound,
    so a forged or corrupt receipt can never feed the composer's health gate.
    """
    empty_meta = {
        "schema": None,
        "received_at": None,
        "received_age_s": None,
        "observed_at": None,
        "snapshot_sha256": None,
        "receipt_sha256": None,
    }
    if receipt is None:
        return None, empty_meta, REASON_MISSING_HEALTH_RECEIPT, "no host health telemetry receipt supplied"
    if not isinstance(receipt, Mapping):
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, (
            f"host health receipt must be a mapping, got {type(receipt).__name__}"
        )
    schema = receipt.get("schema")
    if schema != HOST_HEALTH_RECEIPT_SCHEMA:
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, (
            f"host health receipt schema must be {HOST_HEALTH_RECEIPT_SCHEMA!r}, got {schema!r}"
        )
    received_at = receipt.get("received_at")
    if not _is_number(received_at):
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "received_at must be a finite number"
    received_at = float(received_at)
    snapshot = receipt.get("snapshot")
    if not isinstance(snapshot, Mapping):
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "receipt snapshot must be a mapping"
    claimed_receipt_sha = receipt.get("receipt_sha256")
    expected_payload = {
        "schema": schema,
        "received_at": receipt.get("received_at"),
        "snapshot": snapshot,
    }
    expected_receipt_sha = digest(canonical(expected_payload).encode("utf-8"))
    if not isinstance(claimed_receipt_sha, str) or claimed_receipt_sha != expected_receipt_sha:
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "receipt_sha256 does not match the receipt content"
    claimed_snapshot_sha = snapshot.get("snapshot_sha256")
    if not isinstance(claimed_snapshot_sha, str):
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "snapshot carries no snapshot_sha256"
    try:
        expected_snapshot_sha = snapshot_hash(snapshot)
    except (TypeError, ValueError) as exc:
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, f"snapshot is not canonical JSON: {exc}"
    if claimed_snapshot_sha != expected_snapshot_sha:
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "snapshot_sha256 does not match the snapshot content"
    observed_at = snapshot.get("observed_at")
    if not _is_number(observed_at):
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "snapshot observed_at must be a finite number"
    observed_at = float(observed_at)
    if received_at > observed_at + FUTURE_TOLERANCE_S:
        pass  # normal: receipt arrived after observation
    elif observed_at > received_at + FUTURE_TOLERANCE_S:
        return None, empty_meta, REASON_INVALID_HEALTH_RECEIPT, "snapshot observed_at is after receipt received_at"

    meta = {
        "schema": schema,
        "received_at": received_at,
        "received_age_s": now - received_at,
        "observed_at": observed_at,
        "snapshot_sha256": claimed_snapshot_sha,
        "receipt_sha256": claimed_receipt_sha,
    }
    if received_at > now + FUTURE_TOLERANCE_S or observed_at > now + FUTURE_TOLERANCE_S:
        return snapshot, meta, REASON_FUTURE_HEALTH_RECEIPT, "host health receipt is dated after the evaluation clock"
    if now - received_at > max_age_s or now - observed_at > max_age_s:
        return snapshot, meta, REASON_STALE_HEALTH_RECEIPT, (
            f"host health receipt is stale (max age {max_age_s}s)"
        )
    return snapshot, meta, None, "host health receipt is fresh and integrity-bound"


# ---------------------------------------------------------------------------
# Systemd drop-in guard evidence validation.
# ---------------------------------------------------------------------------
def _validate_guard_report(payload: Any) -> str | None:
    """Validate guard payload structure + self-consistency.

    Returns ``None`` when valid, else a stable detail string.  A declared
    ``PASS`` over any finding/rejection (or inconsistent counts) is refused so
    a forged verdict cannot waive real drift.
    """
    if not isinstance(payload, Mapping):
        return f"guard report must be a mapping, got {type(payload).__name__}"
    if payload.get("schema") != dg.SCHEMA:
        return f"guard report schema must be {dg.SCHEMA!r}"
    verdict = payload.get("verdict")
    if not isinstance(verdict, str) or verdict not in _GUARD_VERDICTS:
        return f"guard verdict must be one of {_GUARD_VERDICTS}, got {verdict!r}"
    if payload.get("systemctl_executed") is not False:
        return "guard report must record systemctl_executed == False"
    findings = payload.get("findings")
    rejections = payload.get("rejections")
    units = payload.get("units")
    if not isinstance(findings, list):
        return "guard findings must be a list"
    if not isinstance(rejections, list):
        return "guard rejections must be a list"
    if not isinstance(units, list):
        return "guard units must be a list"
    block_count = 0
    warn_count = 0
    for index, finding in enumerate(findings):
        if not isinstance(finding, Mapping):
            return f"guard finding[{index}] must be a mapping"
        if not isinstance(finding.get("code"), str) or not finding.get("code"):
            return f"guard finding[{index}] code must be a non-empty string"
        severity = finding.get("severity")
        if severity not in _GUARD_SEVERITIES:
            return f"guard finding[{index}] severity must be one of {_GUARD_SEVERITIES}"
        if severity == dg.SEVERITY_BLOCK:
            block_count += 1
        else:
            warn_count += 1
    for index, rejection in enumerate(rejections):
        if not isinstance(rejection, Mapping):
            return f"guard rejection[{index}] must be a mapping"
        if not isinstance(rejection.get("code"), str) or not rejection.get("code"):
            return f"guard rejection[{index}] code must be a non-empty string"
    counts = payload.get("counts")
    if not isinstance(counts, Mapping):
        return "guard counts must be a mapping"
    expected_counts = {
        "units": len(units),
        "findings": len(findings),
        "blocks": block_count,
        "warnings": warn_count,
        "rejections": len(rejections),
    }
    for key in _GUARD_COUNT_KEYS:
        value = counts.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return f"guard counts[{key!r}] must be a non-negative int"
        if value != expected_counts[key]:
            return (
                f"guard counts[{key!r}]={value} contradicts content "
                f"count {expected_counts[key]}"
            )
    if rejections:
        expected_verdict = dg.VERDICT_REJECT
    elif block_count:
        expected_verdict = dg.VERDICT_BLOCK
    elif findings:
        expected_verdict = dg.VERDICT_WARN
    else:
        expected_verdict = dg.VERDICT_PASS
    if verdict != expected_verdict:
        return f"declared guard verdict {verdict} contradicts content (expected {expected_verdict})"
    return None


def _validate_guard_evidence(evidence: Any, now: float, max_age_s: float) -> tuple[Any, dict, str | None, str]:
    """Validate guard evidence envelope + payload; never waives stale/invalid."""
    empty_meta = {
        "schema": None,
        "observed_at": None,
        "age_s": None,
        "verdict": None,
        "evidence_sha256": None,
    }
    if evidence is None:
        return None, empty_meta, REASON_MISSING_DROPIN_GUARD_EVIDENCE, "no systemd drop-in guard evidence supplied"
    if not isinstance(evidence, Mapping):
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, (
            f"guard evidence must be a mapping, got {type(evidence).__name__}"
        )
    schema = evidence.get("schema")
    if schema != DROPIN_GUARD_EVIDENCE_SCHEMA:
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, (
            f"guard evidence schema must be {DROPIN_GUARD_EVIDENCE_SCHEMA!r}, got {schema!r}"
        )
    observed_at = evidence.get("observed_at")
    if not _is_number(observed_at):
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, "observed_at must be a finite number"
    observed_at = float(observed_at)
    payload = evidence.get("report")
    if not isinstance(payload, Mapping):
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, "guard evidence report must be a mapping"
    claimed_sha = evidence.get("evidence_sha256")
    expected_payload = {
        "schema": schema,
        "observed_at": evidence.get("observed_at"),
        "report": payload,
    }
    try:
        expected_sha = digest(canonical(expected_payload).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, f"guard evidence is not canonical JSON: {exc}"
    if not isinstance(claimed_sha, str) or claimed_sha != expected_sha:
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, "evidence_sha256 does not match the guard evidence content"
    problem = _validate_guard_report(payload)
    if problem is not None:
        return None, empty_meta, REASON_INVALID_DROPIN_GUARD_EVIDENCE, problem

    meta = {
        "schema": schema,
        "observed_at": observed_at,
        "age_s": now - observed_at,
        "verdict": payload.get("verdict"),
        "evidence_sha256": claimed_sha,
    }
    if observed_at > now + FUTURE_TOLERANCE_S:
        return payload, meta, REASON_FUTURE_DROPIN_GUARD_EVIDENCE, "guard evidence is dated after the evaluation clock"
    if now - observed_at > max_age_s:
        return payload, meta, REASON_STALE_DROPIN_GUARD_EVIDENCE, (
            f"guard evidence is stale (max age {max_age_s}s)"
        )
    return payload, meta, None, "guard evidence is fresh, valid and self-consistent"


# ---------------------------------------------------------------------------
# Gate record helpers.
# ---------------------------------------------------------------------------
def _override_gate(gate: Mapping, reason: str, detail: str, extra: Mapping | None = None) -> dict:
    """Fail-closed override preserving the composer's underlying evidence."""
    record = dict(gate)
    if record.get("passed") is False and record.get("reason") is not None:
        record.setdefault("evidence_reason", record.get("reason"))
    record["passed"] = False
    record["reason"] = reason
    record["detail"] = detail
    if extra is not None:
        record.update(extra)
    return record


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_release_readiness(
    manifest: Any,
    *,
    now: float,
    frontier_report: Any = None,
    host_health_receipt: Any = None,
    dropin_guard_evidence: Any = None,
    max_health_receipt_age_s: float = DEFAULT_MAX_HEALTH_RECEIPT_AGE_S,
    max_dropin_guard_age_s: float = DEFAULT_MAX_DROPIN_GUARD_AGE_S,
) -> dict:
    """Integrate frontier + telemetry receipt + guard evidence fail-closed.

    ``now`` is the injected evaluation clock (required for deterministic
    staleness decisions).  Missing or degraded evidence never raises: the
    corresponding gate fails closed and appears in ``blocking_gates``.
    Structural manifest errors still propagate from the reused
    ``release_inventory`` builder / composer.
    """
    if not _is_number(now):
        raise IntegrationGateError(ERROR_INVALID_CLOCK, f"now must be a finite number, got {now!r}")
    now = float(now)
    if not _is_nonneg_number(max_health_receipt_age_s):
        raise IntegrationGateError(ERROR_INVALID_MAX_AGE, "max_health_receipt_age_s must be a finite non-negative number")
    if not _is_nonneg_number(max_dropin_guard_age_s):
        raise IntegrationGateError(ERROR_INVALID_MAX_AGE, "max_dropin_guard_age_s must be a finite non-negative number")

    health_snapshot, health_meta, health_problem, health_detail = _validate_health_receipt(
        host_health_receipt, now, float(max_health_receipt_age_s)
    )
    guard_payload, guard_meta, guard_problem, guard_detail = _validate_guard_evidence(
        dropin_guard_evidence, now, float(max_dropin_guard_age_s)
    )

    # REUSE: the existing composer builds the inventory, evaluates the three
    # gates and annotates every artifact with telemetry + guard evidence.
    # Invalid receipts/evidence are withheld (passed as None) so forged data
    # never enters the composer as accepted evidence.
    base = composer.assess_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=health_snapshot,
        guard_report=guard_payload,
    )

    gates = {name: dict(record) for name, record in base["gates"].items()}
    gates[GATE_HOST_HEALTH]["receipt"] = dict(health_meta)
    gates[GATE_DROPIN_GUARD]["evidence"] = dict(guard_meta)

    if health_problem is not None:
        gates[GATE_HOST_HEALTH] = _override_gate(
            gates[GATE_HOST_HEALTH], health_problem, health_detail
        )
    else:
        gates[GATE_HOST_HEALTH]["detail"] = f"{gates[GATE_HOST_HEALTH].get('detail')}; {health_detail}"

    if guard_problem is not None:
        gates[GATE_DROPIN_GUARD] = _override_gate(
            gates[GATE_DROPIN_GUARD], guard_problem, guard_detail
        )
    else:
        gates[GATE_DROPIN_GUARD]["detail"] = f"{gates[GATE_DROPIN_GUARD].get('detail')}; {guard_detail}"

    blocking = [name for name in GATES if not gates[name]["passed"]]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "status": STATUS_READY if not blocking else STATUS_BLOCKED,
        "blocking_gates": blocking,
        "gates": gates,
        "integration": {
            "evaluated_at": now,
            "max_health_receipt_age_s": float(max_health_receipt_age_s),
            "max_dropin_guard_age_s": float(max_dropin_guard_age_s),
            "host_health_receipt_present": host_health_receipt is not None,
            "dropin_guard_evidence_present": dropin_guard_evidence is not None,
            "composer_readiness_sha256": base["readiness_sha256"],
        },
        "inventory": base["inventory"],
    }
    report["readiness_sha256"] = readiness_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def readiness_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``readiness_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "readiness_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when the gate reports ready with no blocking gate."""
    return (
        report.get("ready") is True
        and report.get("status") == STATUS_READY
        and not report.get("blocking_gates")
    )


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of an integration readiness report."""
    return canonical(report)


def unmet_requirements(report: Mapping) -> list[str]:
    """Sorted stable reason list for every blocking gate (empty when ready)."""
    gates = report.get("gates")
    if not isinstance(gates, Mapping):
        return ["NO_GATES"]
    reasons: list[str] = []
    for name in GATES:
        gate = gates.get(name)
        if isinstance(gate, Mapping) and gate.get("passed") is not True:
            reasons.append(f"{name}:{gate.get('reason') or 'FAILED'}")
    return reasons


__all__ = [
    "SCHEMA",
    "HOST_HEALTH_RECEIPT_SCHEMA",
    "DROPIN_GUARD_EVIDENCE_SCHEMA",
    "SOURCE_REFS",
    "STATUS_READY",
    "STATUS_BLOCKED",
    "DEFAULT_MAX_HEALTH_RECEIPT_AGE_S",
    "DEFAULT_MAX_DROPIN_GUARD_AGE_S",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_DROPIN_GUARD",
    "GATES",
    "REASON_MISSING_HEALTH_RECEIPT",
    "REASON_INVALID_HEALTH_RECEIPT",
    "REASON_STALE_HEALTH_RECEIPT",
    "REASON_FUTURE_HEALTH_RECEIPT",
    "REASON_MISSING_DROPIN_GUARD_EVIDENCE",
    "REASON_INVALID_DROPIN_GUARD_EVIDENCE",
    "REASON_STALE_DROPIN_GUARD_EVIDENCE",
    "REASON_FUTURE_DROPIN_GUARD_EVIDENCE",
    "ERROR_INVALID_CLOCK",
    "ERROR_INVALID_MAX_AGE",
    "IntegrationGateError",
    "build_host_health_receipt",
    "build_dropin_guard_evidence",
    "assess_release_readiness",
    "readiness_hash",
    "is_release_ready",
    "export_json",
    "unmet_requirements",
    "canonical",
    "digest",
]
