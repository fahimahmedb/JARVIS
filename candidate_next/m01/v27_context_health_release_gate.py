"""V27 context-health release readiness gate (DEV candidate, M01 x M02).

A deterministic, fail-closed gate that consumes the two existing M01 evidence
producers and emits a single judgment-gate decision with evidence refs:

* :mod:`v27_context_budget_frontier` -- caller-supplied context/RAM/latency
  frontier report (the "context budget" evidence),
* :mod:`v27_host_health_telemetry`   -- caller-supplied host-health snapshot,
* :mod:`release_inventory`           -- REUSED release-inventory builder: every
  inventory record is annotated with **both** the context and the health
  evidence bound to the **same base revision**,
* :mod:`v28_w7_judgment_gate` (M02) -- matched interface only: the emitted
  ``decision`` block follows its fail-closed shape (``status``,
  ``evidence_refs``, ``authority_granted: False``, ``external_effects: "NONE"``,
  explicit ``limits``); the module is inspected, not imported, so this gate
  stays a pure stdlib consumer of payloads.

Acceptance mapping (SFD V27-AI-M01-CONTEXT-HEALTH-RELEASE-GAT):

* **"Readiness gate consumes context budget and host health telemetry and
  emits a judgment gate decision with evidence refs."** --
  :func:`evaluate_release_gate` takes ``context_report`` and
  ``health_snapshot`` and returns a ``decision`` block whose ``status`` is
  ``READY`` only when both gates pass, with an ``evidence_refs`` list binding
  the context evidence, the health evidence and the composed inventory to
  ``base_sha``.
* **"Release inventory records both context and health evidence for the same
  base revision."** -- each inventory ``files`` record carries an ``evidence``
  block with a ``context_budget`` sub-record, a ``host_health`` sub-record and
  the ``base_sha`` they were evaluated at; the composed inventory itself also
  records ``base_sha``.
* **"Missing host health telemetry blocks release readiness instead of
  defaulting to pass."** -- ``health_snapshot=None`` (or an ``UNKNOWN``
  snapshot, or a tier above ``NOMINAL``) fails the health gate closed with
  ``MISSING_HEALTH_TELEMETRY`` / ``HEALTH_UNKNOWN`` /
  ``HEALTH_THRESHOLD_BREACH``; ``ready`` is ``False``.
* **"Over-budget context evidence is rejected by the gate and cannot be
  waived."** -- a frontier status other than ``ADMISSIBLE`` (all points over
  the ceilings, ``NO_ADMISSIBLE_POINT``) fails the context gate with
  ``CONTEXT_OVER_BUDGET``. An optional ``waiver`` argument is recorded as
  ``WAIVER_REFUSED`` (``accepted: False``) and never alters any gate or the
  decision.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python: a deterministic function of its arguments. No
  network, no subprocess, no filesystem write, no production mutation, no
  secrets. ``release_inventory.emit_scratch`` is never called here.
* Fail-closed evidence handling: ``None`` evidence structurally fails its own
  gate (absence is never readiness); structurally invalid evidence raises the
  typed :class:`GateInputError` with a stable ``reason``; manifest problems
  keep raising ``release_inventory.InventoryError`` (REUSE). Evidence
  declaring a ``base_sha`` different from the gate's ``base_sha`` is refused
  with ``EVIDENCE_BASE_MISMATCH``.
* Deterministic output bound to ``gate_sha256`` over a canonical JSON
  projection, same canonical/SHA-256 semantics as ``jarvis.core``; the
  inventory hash is recomputed over the evidence-annotated files.

References: PRODUCT:F01 (release gate), PRODUCT:F25 (observability, no fake
heartbeat), PRODUCT:F26 (supply chain), INT:INT03 (minimal sufficient
deterministic method). This is a DEV candidate only: not product-qualified and
NOT iPhone / native qualification.
"""
from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri

SCHEMA = "jarvis.m01.context_health_release_gate/1"
DECISION_SCHEMA = "jarvis.m01.context_health_release_gate.decision/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F25", "PRODUCT:F26", "INT:INT03")

# Gates, in stable blocking order.
GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH)

# Decision literals (judgment-gate shaped: explicit status, no implied pass).
DECISION_READY = "READY"
DECISION_BLOCKED = "BLOCKED"

# Mirrored literals from the integration targets (mirrored, not imported).
FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"   # v27_context_budget_frontier.STATUS_ADMISSIBLE
HEALTH_STATUS_OK = "OK"                     # v27_host_health_telemetry.STATUS_OK
TIER_NOMINAL = "NOMINAL"                    # v27_host_health_telemetry.TIER_NOMINAL
TIER_ELEVATED = "ELEVATED"
TIER_CRITICAL = "CRITICAL"
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)

# Stable gate-failure reasons.
REASON_MISSING_CONTEXT = "MISSING_CONTEXT_EVIDENCE"
REASON_CONTEXT_OVER_BUDGET = "CONTEXT_OVER_BUDGET"
REASON_CONTEXT_FRONTIER_EMPTY = "CONTEXT_FRONTIER_EMPTY"
REASON_MISSING_HEALTH = "MISSING_HEALTH_TELEMETRY"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"

# Stable waiver refusal (waivers are recorded, never honoured).
REASON_WAIVER_REFUSED = "WAIVER_REFUSED"

# Stable structural-refusal reasons.
ERROR_INVALID_MANIFEST = "INVALID_MANIFEST"
ERROR_INVALID_CONTEXT = "INVALID_CONTEXT"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_BASE_SHA = "INVALID_BASE_SHA"
ERROR_EVIDENCE_BASE_MISMATCH = "EVIDENCE_BASE_MISMATCH"

_BASE_SHA_RE = re.compile(r"[0-9a-f]{40}\Z")

LIMITS = (
    "READY binds caller-supplied context-budget and host-health evidence to base_sha; it is not a product qualification.",
    "Missing host health telemetry blocks readiness; absence is never a pass.",
    "Over-budget context evidence is rejected by the gate and cannot be waived.",
)


class GateInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping | None:
    """Return ``value`` when it is a mapping, ``None`` when absent, else raise.

    ``None`` means "no evidence supplied": structurally acceptable, and it
    fails the corresponding gate closed with the MISSING_* reason.
    """
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise GateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _check_base_sha(base_sha: Any) -> str:
    if not isinstance(base_sha, str) or _BASE_SHA_RE.fullmatch(base_sha) is None:
        raise GateInputError(
            ERROR_INVALID_BASE_SHA,
            f"base_sha must be 40 lowercase hex characters, got {base_sha!r}",
        )
    return base_sha


def _check_evidence_base(evidence: Mapping, base_sha: str, name: str) -> None:
    """Refuse evidence pinned to a different base revision (fail closed)."""
    declared = evidence.get("base_sha")
    if declared is None:
        return
    if not isinstance(declared, str):
        raise GateInputError(ERROR_EVIDENCE_BASE_MISMATCH, f"{name} base_sha must be a string")
    if declared != base_sha:
        raise GateInputError(
            ERROR_EVIDENCE_BASE_MISMATCH,
            f"{name} evidence declares base_sha {declared}, gate base is {base_sha}",
        )


def _evidence_hash(evidence: Mapping) -> str:
    """Deterministic binding hash over the full evidence mapping."""
    return ri.digest(ri.canonical(dict(evidence)).encode("utf-8"))


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Gate 1 -- context budget (over-budget evidence is rejected, never waived).
# ---------------------------------------------------------------------------
def _gate_context_budget(report: Any, base_sha: str) -> tuple[dict, dict]:
    evidence = _require_mapping(report, ERROR_INVALID_CONTEXT, "context budget report must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_CONTEXT, "no context budget frontier report supplied"),
            {
                "status": None,
                "frontier_size": None,
                "frontier_sha256": None,
                "evidence_sha256": None,
                "base_sha": base_sha,
            },
        )
    _check_evidence_base(evidence, base_sha, "context budget")
    status = _require_str(evidence.get("status"), ERROR_INVALID_CONTEXT, "context status must be a string")
    frontier = evidence.get("frontier")
    if not isinstance(frontier, list):
        raise GateInputError(ERROR_INVALID_CONTEXT, "context budget report must carry a list frontier")
    frontier_sha = evidence.get("frontier_sha256")
    if frontier_sha is not None and not isinstance(frontier_sha, str):
        raise GateInputError(ERROR_INVALID_CONTEXT, "frontier_sha256 must be a string")
    specific = {
        "status": status,
        "frontier_size": len(frontier),
        "frontier_sha256": frontier_sha,
        "evidence_sha256": _evidence_hash(evidence),
        "base_sha": base_sha,
    }
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (_failed(
            REASON_CONTEXT_OVER_BUDGET,
            f"context budget status {status!r}: every evaluated point is over the configured ceilings "
            "and over-budget context evidence cannot be waived",
        ), specific)
    if not frontier:
        return (_failed(
            REASON_CONTEXT_FRONTIER_EMPTY,
            "context budget report is admissible-status but carries an empty frontier",
        ), specific)
    return (_passed(f"context budget carries {len(frontier)} admissible frontier point(s)"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- host health telemetry (missing telemetry blocks, never passes).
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


def _gate_host_health(snapshot: Any, base_sha: str) -> tuple[dict, dict]:
    evidence = _require_mapping(snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_HEALTH, "no host health telemetry snapshot supplied: readiness cannot pass"),
            {
                "status": None,
                "tier": None,
                "snapshot_sha256": None,
                "observed_at": None,
                "breaches": [],
                "evidence_sha256": None,
                "base_sha": base_sha,
            },
        )
    _check_evidence_base(evidence, base_sha, "host health")
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise GateInputError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    snapshot_sha = evidence.get("snapshot_sha256")
    if snapshot_sha is not None and not isinstance(snapshot_sha, str):
        raise GateInputError(ERROR_INVALID_HEALTH, "snapshot_sha256 must be a string")
    breaches = _health_breaches(evidence)
    specific = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": snapshot_sha,
        "observed_at": evidence.get("observed_at"),
        "breaches": breaches,
        "evidence_sha256": _evidence_hash(evidence),
        "base_sha": base_sha,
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
# Inventory composition (REUSE of release_inventory, both evidences recorded).
# ---------------------------------------------------------------------------
def _compose_inventory(manifest: Any, base_sha: str, context_specific: Mapping, health_specific: Mapping) -> dict:
    if not isinstance(manifest, Mapping):
        raise GateInputError(
            ERROR_INVALID_MANIFEST,
            f"manifest must be a mapping, got {type(manifest).__name__}",
        )
    inventory = ri.build_inventory(manifest)
    base_inventory_sha256 = inventory["inventory_sha256"]

    def _artifact_evidence() -> dict:
        return {
            "base_sha": base_sha,
            "context_budget": {
                "status": context_specific["status"],
                "frontier_size": context_specific["frontier_size"],
                "frontier_sha256": context_specific["frontier_sha256"],
                "evidence_sha256": context_specific["evidence_sha256"],
            },
            "host_health": {
                "status": health_specific["status"],
                "tier": health_specific["tier"],
                "snapshot_sha256": health_specific["snapshot_sha256"],
                "observed_at": health_specific["observed_at"],
                "breaches": [dict(b) for b in health_specific["breaches"]],
                "evidence_sha256": health_specific["evidence_sha256"],
            },
        }

    annotated = [{**record, "evidence": _artifact_evidence()} for record in inventory["files"]]
    composed = {
        **inventory,
        "files": annotated,
        "package_contained": [f for f in annotated if f["containment"] == ri.CONTAINMENT_PACKAGE],
        "external_refs": [f for f in annotated if f["containment"] == ri.CONTAINMENT_EXTERNAL],
        "base_sha": base_sha,
        "base_inventory_sha256": base_inventory_sha256,
    }
    composed["inventory_sha256"] = ri.inventory_hash(composed)
    return composed


def _evidence_refs(context_sha: str | None, health_sha: str | None,
                   inventory_sha: str, base_sha: str) -> list[dict]:
    return [
        {
            "gate": GATE_CONTEXT_BUDGET,
            "kind": "context_budget",
            "sha256": context_sha,
            "base_sha": base_sha,
        },
        {
            "gate": GATE_HOST_HEALTH,
            "kind": "host_health",
            "sha256": health_sha,
            "base_sha": base_sha,
        },
        {
            "gate": None,
            "kind": "release_inventory",
            "sha256": inventory_sha,
            "base_sha": base_sha,
        },
    ]


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def evaluate_release_gate(
    manifest: Any,
    *,
    base_sha: str,
    context_report: Any = None,
    health_snapshot: Any = None,
    waiver: Any = None,
) -> dict:
    """Evaluate the context-health release gate over one base revision.

    ``manifest`` is the release-inventory manifest consumed (REUSE) by
    ``release_inventory.build_inventory``; its typed ``InventoryError``
    refusals propagate unchanged. ``context_report`` is a
    ``v27_context_budget_frontier`` report, ``health_snapshot`` a
    ``v27_host_health_telemetry`` snapshot. Either may be ``None``: missing
    evidence fails its gate closed, never open. ``base_sha`` is the 40-hex
    base revision every evidence and inventory record is bound to; evidence
    declaring a different ``base_sha`` is refused with
    ``EVIDENCE_BASE_MISMATCH``.

    ``waiver`` (any value, ``None`` means "not requested") is recorded as a
    refused waiver and never changes a gate or the decision: over-budget
    context evidence cannot be waived.

    Returns a report with ``ready``, ``blocking_gates``, per-gate records, a
    judgment-shaped ``decision`` (``status`` + ``evidence_refs``), the
    composed ``inventory`` carrying both context and health evidence for
    ``base_sha``, and an exact ``gate_sha256``.
    """
    base_sha = _check_base_sha(base_sha)
    waiver_record = None
    if waiver is not None:
        waiver_record = {
            "requested": True,
            "accepted": False,
            "reason": REASON_WAIVER_REFUSED,
            "detail": "the context-health release gate never accepts a waiver",
            "requested_value": waiver if isinstance(waiver, (bool, int, float, str)) or waiver is None else None,
        }

    context_gate, context_specific = _gate_context_budget(context_report, base_sha)
    health_gate, health_specific = _gate_host_health(health_snapshot, base_sha)
    gates = {
        GATE_CONTEXT_BUDGET: {**context_gate, **context_specific},
        GATE_HOST_HEALTH: {**health_gate, **health_specific},
    }
    composed_inventory = _compose_inventory(manifest, base_sha, context_specific, health_specific)

    blocking = [name for name in GATES if not gates[name]["passed"]]
    refs = _evidence_refs(
        context_specific["evidence_sha256"],
        health_specific["evidence_sha256"],
        composed_inventory["inventory_sha256"],
        base_sha,
    )
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "base_sha": base_sha,
        "ready": not blocking,
        "blocking_gates": blocking,
        "gates": gates,
        "decision": {
            "schema": DECISION_SCHEMA,
            "status": DECISION_READY if not blocking else DECISION_BLOCKED,
            "blocking_gates": blocking,
            "evidence_refs": refs,
            "base_sha": base_sha,
            "authority_granted": False,
            "external_effects": "NONE",
            "limits": list(LIMITS),
        },
        "waiver": waiver_record,
        "inventory": composed_inventory,
    }
    report["gate_sha256"] = gate_hash(report)
    ri.canonical(report)  # fail closed on any unrepresentable value
    return report


def gate_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``gate_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "gate_sha256"}
    return ri.digest(ri.canonical(payload).encode("utf-8"))


def is_ready(report: Mapping) -> bool:
    """True only when every gate passed; ``False`` for any degraded report."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a gate report."""
    return ri.canonical(report)


__all__ = [
    "SCHEMA",
    "DECISION_SCHEMA",
    "SOURCE_REFS",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATES",
    "DECISION_READY",
    "DECISION_BLOCKED",
    "REASON_MISSING_CONTEXT",
    "REASON_CONTEXT_OVER_BUDGET",
    "REASON_CONTEXT_FRONTIER_EMPTY",
    "REASON_MISSING_HEALTH",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_WAIVER_REFUSED",
    "ERROR_INVALID_MANIFEST",
    "ERROR_INVALID_CONTEXT",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_BASE_SHA",
    "ERROR_EVIDENCE_BASE_MISMATCH",
    "LIMITS",
    "GateInputError",
    "evaluate_release_gate",
    "gate_hash",
    "is_ready",
    "export_json",
]
