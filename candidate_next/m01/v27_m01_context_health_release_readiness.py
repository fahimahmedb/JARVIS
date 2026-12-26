"""V27-M01 context-health-release readiness composer (DEV candidate, M01).

Composes the four existing M01 candidates into one deterministic, fail-closed
release-readiness verdict (PRODUCT:F01):

* :mod:`v27_context_budget_frontier` -- caller-supplied frontier report over
  context/RAM/latency configurations,
* :mod:`v27_host_health_telemetry`    -- caller-supplied host-health snapshot,
* :mod:`v27_systemd_dropin_guard`     -- caller-supplied drop-in guard payload
  (``Report.to_payload()``),
* :mod:`release_inventory`            -- the release-inventory builder itself
  (REUSED, not rebuilt: the manifest is validated and inventoried by
  ``release_inventory.build_inventory``).

Acceptance mapping (SFD V27-AI-M01-M01-CONTEXT-HEALTH-RELEASE):

* **"Context budget frontier gates release inventory when host health or dropin
  guard degrades"** -- :func:`assess_release_readiness` returns ``ready=True``
  only when all three gates pass together: the frontier gate (admissible
  frontier point), the host-health gate (OK + NOMINAL) and the drop-in guard
  gate (PASS verdict). When host health degrades or the guard reports drift,
  ``ready`` is ``False`` and ``blocking_gates`` names every failed gate.
* **"Release inventory records telemetry and guard evidence for each candidate
  artifact"** -- every inventory ``files`` record carries an ``evidence`` block
  with the host-health telemetry binding (``status``, ``tier``,
  ``snapshot_sha256``, ``breaches``) and the guard binding (``verdict``,
  ``systemctl_executed``, ``counts``, ``drift_codes``).
* **"Must not mark release ready when systemd dropin guard reports drift"** --
  drift is *any* non-``PASS`` guard verdict (``WARN``, ``BLOCK``, ``REJECT``);
  the drop-in gate then fails with ``GUARD_DRIFT`` and readiness is ``False``.
* **"Must not ignore host health telemetry threshold breach"** -- a snapshot is
  ready-relevant only when ``status == OK`` **and** ``tier == NOMINAL``: any
  ``ELEVATED``/``CRITICAL`` tier is recorded as a breach
  (``HEALTH_THRESHOLD_BREACH``) and fails the gate, and an ``UNKNOWN`` status
  (missing/stale/non-finite probe) fails too (``HEALTH_UNKNOWN``) -- telemetry
  is never silently dropped in favour of the inventory.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python: a deterministic function of its arguments, no
  network, no subprocess, no filesystem write, no production mutation, no
  secrets. The only I/O-shaped capability in the composition chain
  (``release_inventory.emit_scratch``) is never called here.
* Fail-closed evidence handling: ``None`` evidence is accepted structurally but
  fails its gate with ``MISSING_EVIDENCE`` (absence is never readiness);
  structurally invalid evidence raises the typed
  :class:`ReadinessInputError` with a stable ``reason``. Manifest entry
  problems keep raising ``release_inventory.InventoryError`` (REUSE).
* Deterministic output bound to ``readiness_sha256`` over a canonical JSON
  projection, with the same canonical/SHA-256 semantics as ``jarvis.core``.
  Artifact input ordering does not change the result (the inventory is sorted
  by normalized path). The pre-evidence inventory hash is preserved as
  ``base_inventory_sha256``; ``inventory_sha256`` then binds the evidence-
  annotated files.

References: PRODUCT:F01 (release gate composition), PRODUCT:F25
(observability/recovery, no fake heartbeat), PRODUCT:F26 (supply chain:
checksums, pinned versions), INT:INT03 (minimal sufficient deterministic
method). This is a DEV candidate only: not product-qualified and NOT iPhone /
native qualification.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri

SCHEMA = "jarvis.m01.context_health_release_readiness/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F25", "PRODUCT:F26", "INT:INT03")

canonical = ri.canonical
digest = ri.digest

# ---------------------------------------------------------------------------
# Gates and the stable status/verdict literals mirrored from the four
# integration targets (mirrored, not imported, so this composer stays a pure
# consumer of their payloads).
# ---------------------------------------------------------------------------
GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATE_DROPIN_GUARD = "dropin_guard"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH, GATE_DROPIN_GUARD)

FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"      # v27_context_budget_frontier.STATUS_ADMISSIBLE
HEALTH_STATUS_OK = "OK"                        # v27_host_health_telemetry.STATUS_OK
TIER_NOMINAL = "NOMINAL"                       # v27_host_health_telemetry.TIER_NOMINAL
TIER_ELEVATED = "ELEVATED"                     # v27_host_health_telemetry.TIER_ELEVATED
TIER_CRITICAL = "CRITICAL"                     # v27_host_health_telemetry.TIER_CRITICAL
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
GUARD_VERDICT_PASS = "PASS"                    # v27_systemd_dropin_guard.VERDICT_PASS

# Stable gate-failure reasons.
REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_GUARD_DRIFT = "GUARD_DRIFT"

# Stable structural-refusal reasons.
ERROR_INVALID_MANIFEST = "INVALID_MANIFEST"
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_GUARD = "INVALID_GUARD"


class ReadinessInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping | None:
    """Return ``value`` when it is a mapping, ``None`` when absent, else raise.

    ``None`` means "no evidence supplied": it is structurally acceptable and
    fails the corresponding gate closed with :data:`REASON_MISSING_EVIDENCE`.
    """
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ReadinessInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise ReadinessInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str_list(value: Any, reason: str, detail: str) -> list:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ReadinessInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


# ---------------------------------------------------------------------------
# Gate 1 -- context budget frontier.
# ---------------------------------------------------------------------------
def _gate_context_budget(report: Any) -> tuple[dict, dict]:
    """Evaluate the frontier gate; returns ``(gate_record, gate_specific)``."""
    evidence = _require_mapping(report, ERROR_INVALID_FRONTIER, "frontier report must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no context budget frontier report supplied"),
            {"status": None, "frontier_size": None, "frontier_sha256": None},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = evidence.get("frontier")
    if not isinstance(frontier, list):
        raise ReadinessInputError(ERROR_INVALID_FRONTIER, "frontier report must carry a list frontier")
    sha = evidence.get("frontier_sha256")
    if sha is not None and not isinstance(sha, str):
        raise ReadinessInputError(ERROR_INVALID_FRONTIER, "frontier_sha256 must be a string")
    specific = {"status": status, "frontier_size": len(frontier), "frontier_sha256": sha}
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (_failed(
            REASON_FRONTIER_NOT_ADMISSIBLE,
            f"frontier status {status!r} has no admissible point under the configured ceilings",
        ), specific)
    if not frontier:
        return (_failed(
            REASON_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier",
        ), specific)
    return (_passed(f"frontier carries {len(frontier)} admissible point(s)"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- host health telemetry.
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if not isinstance(factors, list):
        return breaches
    for factor in factors:
        if not isinstance(factor, Mapping):
            continue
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
    """Evaluate the host-health gate; a threshold breach never passes."""
    evidence = _require_mapping(snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no host health telemetry snapshot supplied"),
            {"status": None, "tier": None, "snapshot_sha256": None, "breaches": []},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise ReadinessInputError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    sha = evidence.get("snapshot_sha256")
    if sha is not None and not isinstance(sha, str):
        raise ReadinessInputError(ERROR_INVALID_HEALTH, "snapshot_sha256 must be a string")
    breaches = _health_breaches(evidence)
    specific = {"status": status, "tier": tier, "snapshot_sha256": sha, "breaches": breaches}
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
# Gate 3 -- systemd drop-in guard.
# ---------------------------------------------------------------------------
def _guard_drift(payload: Mapping) -> tuple[list[str], dict]:
    """Unique drift codes from findings + rejections (any non-clean content)."""
    codes: set[str] = set()
    counts = {"units": 0, "findings": 0, "blocks": 0, "warnings": 0, "rejections": 0}
    findings = payload.get("findings")
    rejections = payload.get("rejections")
    units = payload.get("units")
    if findings is not None and not isinstance(findings, list):
        raise ReadinessInputError(ERROR_INVALID_GUARD, "guard findings must be a list")
    if rejections is not None and not isinstance(rejections, list):
        raise ReadinessInputError(ERROR_INVALID_GUARD, "guard rejections must be a list")
    if units is not None and not isinstance(units, list):
        raise ReadinessInputError(ERROR_INVALID_GUARD, "guard units must be a list")
    findings = findings or []
    rejections = rejections or []
    for finding in findings:
        if not isinstance(finding, Mapping):
            raise ReadinessInputError(ERROR_INVALID_GUARD, "each guard finding must be a mapping")
        code = finding.get("code")
        if not isinstance(code, str):
            raise ReadinessInputError(ERROR_INVALID_GUARD, "guard finding code must be a string")
        codes.add(code)
    for rejection in rejections:
        if not isinstance(rejection, Mapping):
            raise ReadinessInputError(ERROR_INVALID_GUARD, "each guard rejection must be a mapping")
        code = rejection.get("code")
        if not isinstance(code, str):
            raise ReadinessInputError(ERROR_INVALID_GUARD, "guard rejection code must be a string")
        codes.add(f"REJECTION:{code}")
    raw_counts = payload.get("counts")
    if isinstance(raw_counts, Mapping):
        for key in counts:
            value = raw_counts.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                counts[key] = value
    else:
        counts.update({
            "units": len(units or []),
            "findings": len(findings),
            "blocks": sum(1 for f in findings if f.get("severity") == "block"),
            "warnings": sum(1 for f in findings if f.get("severity") == "warn"),
            "rejections": len(rejections),
        })
    return sorted(codes), counts


def _gate_dropin_guard(payload: Any) -> tuple[dict, dict]:
    """Evaluate the drop-in guard gate: any non-PASS verdict is drift."""
    evidence = _require_mapping(payload, ERROR_INVALID_GUARD, "guard report must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no systemd drop-in guard report supplied"),
            {"verdict": None, "systemctl_executed": None, "counts": {}, "drift_codes": []},
        )
    verdict = _require_str(evidence.get("verdict"), ERROR_INVALID_GUARD, "guard verdict must be a string")
    systemctl_executed = evidence.get("systemctl_executed")
    if systemctl_executed is not None and not isinstance(systemctl_executed, bool):
        raise ReadinessInputError(ERROR_INVALID_GUARD, "systemctl_executed must be a boolean")
    drift_codes, counts = _guard_drift(evidence)
    specific = {
        "verdict": verdict,
        "systemctl_executed": systemctl_executed,
        "counts": counts,
        "drift_codes": drift_codes,
    }
    if verdict != GUARD_VERDICT_PASS:
        return (_failed(
            REASON_GUARD_DRIFT,
            f"systemd drop-in guard reports drift (verdict {verdict}): {', '.join(drift_codes) or 'no code'}",
        ), specific)
    return (_passed("drop-in guard verdict PASS (no drift)"), specific)


# ---------------------------------------------------------------------------
# Gate record helpers.
# ---------------------------------------------------------------------------
def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_release_readiness(
    manifest: Any,
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    guard_report: Any = None,
) -> dict:
    """Compose frontier + telemetry + guard evidence into one readiness verdict.

    ``manifest`` is the release-inventory manifest consumed (REUSE) by
    ``release_inventory.build_inventory``; its typed ``InventoryError``
    refusals propagate unchanged. ``frontier_report`` is a
    ``v27_context_budget_frontier`` report, ``health_snapshot`` a
    ``v27_host_health_telemetry`` snapshot and ``guard_report`` a
    ``v27_systemd_dropin_guard`` ``Report.to_payload()``. Any of the three may
    be ``None``: missing evidence fails its gate closed, never open.

    Returns a report with ``ready``, ``blocking_gates``, per-gate records, the
    evidence-annotated ``inventory`` (each file bound to telemetry + guard
    evidence) and an exact ``readiness_sha256``.
    """
    if not isinstance(manifest, Mapping):
        raise ReadinessInputError(ERROR_INVALID_MANIFEST, f"manifest must be a mapping, got {type(manifest).__name__}")

    # REUSE: inventory building, path/digest validation and the base hash all
    # come from the existing release_inventory candidate.
    inventory = ri.build_inventory(manifest)
    base_inventory_sha256 = inventory["inventory_sha256"]

    context_budget, context_specific = _gate_context_budget(frontier_report)
    host_health, health_specific = _gate_host_health(health_snapshot)
    dropin_guard, guard_specific = _gate_dropin_guard(guard_report)

    gates = {
        GATE_CONTEXT_BUDGET: {**context_budget, **context_specific},
        GATE_HOST_HEALTH: {**host_health, **health_specific},
        GATE_DROPIN_GUARD: {**dropin_guard, **guard_specific},
    }

    # Per-artifact evidence: telemetry binding + guard binding, fresh dicts per
    # file so records never alias each other.
    def _artifact_evidence() -> dict:
        return {
            GATE_HOST_HEALTH: {
                "status": health_specific["status"],
                "tier": health_specific["tier"],
                "snapshot_sha256": health_specific["snapshot_sha256"],
                "observed_at": health_snapshot.get("observed_at") if isinstance(health_snapshot, Mapping) else None,
                "breaches": [dict(b) for b in health_specific["breaches"]],
            },
            GATE_DROPIN_GUARD: {
                "verdict": guard_specific["verdict"],
                "systemctl_executed": guard_specific["systemctl_executed"],
                "counts": dict(guard_specific["counts"]),
                "drift_codes": list(guard_specific["drift_codes"]),
            },
        }

    annotated = [
        {**record, "evidence": _artifact_evidence()}
        for record in inventory["files"]
    ]
    composed_inventory = {
        **inventory,
        "files": annotated,
        "package_contained": [f for f in annotated if f["containment"] == ri.CONTAINMENT_PACKAGE],
        "external_refs": [f for f in annotated if f["containment"] == ri.CONTAINMENT_EXTERNAL],
        "base_inventory_sha256": base_inventory_sha256,
    }
    # The output hash now binds the evidence-annotated files; recomputing
    # release_inventory.inventory_hash(composed_inventory) reproduces it.
    composed_inventory["inventory_sha256"] = ri.inventory_hash(composed_inventory)

    blocking = [name for name in GATES if not gates[name]["passed"]]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "blocking_gates": blocking,
        "gates": gates,
        "inventory": composed_inventory,
    }
    report["readiness_sha256"] = readiness_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def readiness_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``readiness_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "readiness_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when every gate passed; ``False`` for any degraded report."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_DROPIN_GUARD",
    "GATES",
    "REASON_MISSING_EVIDENCE",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_GUARD_DRIFT",
    "ERROR_INVALID_MANIFEST",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_GUARD",
    "ReadinessInputError",
    "assess_release_readiness",
    "readiness_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
]
