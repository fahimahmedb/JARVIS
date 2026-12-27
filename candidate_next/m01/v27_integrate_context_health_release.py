"""V27-M01 context-health-release integration layer (DEV candidate, M01).

Composes the existing release-readiness candidate with the concrete host-health
telemetry and context-budget-frontier outputs (PRODUCT:F01):

* :mod:`v27_m01_context_health_release_readiness` -- the existing deterministic
  readiness composer (:func:`assess_release_readiness`) is REUSED, never
  rebuilt;
* :mod:`v27_host_health_telemetry` -- the caller-supplied telemetry snapshot
  (output of ``build_snapshot``) is consumed as-is; its ``status``, ``tier``,
  ``factors`` and ``snapshot_sha256`` receipt are never recomputed here;
* :mod:`v27_context_budget_frontier` -- the caller-supplied frontier report
  (output of ``evaluate_frontier``) is consumed as-is; its ``status``,
  ``counts``, ``frontier_sha256`` and emitted ``evaluated[].reason`` codes are
  never recomputed here.

What this layer adds on top of the readiness composer (the integration gaps):

* **Telemetry receipt fail-closed** -- a snapshot is only accepted as evidence
  when it carries its collector-issued ``snapshot_sha256`` receipt and that
  receipt still matches ``snapshot_hash(snapshot)``. A missing receipt, or a
  snapshot tampered with after collection, fails the ``telemetry_receipt`` gate
  closed (``MISSING_TELEMETRY_RECEIPT`` / ``TELEMETRY_RECEIPT_MISMATCH``) and
  ``ready`` can never be true.
* **Frontier overflow never masked** -- the readiness composer only checks the
  frontier status and non-empty frontier; a mixed report (one admissible point
  plus another point that overflowed a RAM/latency ceiling) still has status
  ``ADMISSIBLE``. This layer scans the emitted ``evaluated[].reason`` codes
  (``RAM_CEILING_EXCEEDED``, ``INSUFFICIENT_HEADROOM``,
  ``LATENCY_CEILING_EXCEEDED``) and fails the ``frontier_overflow`` gate with
  the deterministic ``BUDGET_FRONTIER_OVERFLOW`` reason.

The output is deterministic, bound to ``integration_sha256`` over a canonical
JSON projection, and pure stdlib-first Python: no I/O, no network, no
subprocess, no filesystem write, no secrets, no production mutation. The only
I/O-shaped capability in the chain (``release_inventory.emit_scratch``) is
never called.

This is a DEV candidate only: not product-qualified and NOT iPhone / native
qualification.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - path present under discovery
    sys.path.insert(0, _HERE)

import release_inventory as ri  # noqa: E402
import v27_context_budget_frontier as fb  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_m01_context_health_release_readiness as ready  # noqa: E402

SCHEMA = "jarvis.m01.integrate_context_health_release/1"
SOURCE_REFS = ("PRODUCT:F01",)

canonical = ri.canonical
digest = ri.digest

# Integration gates (in addition to the reused readiness gates).
GATE_TELEMETRY_RECEIPT = "telemetry_receipt"
GATE_FRONTIER_OVERFLOW = "frontier_overflow"
INTEGRATION_GATES = (GATE_TELEMETRY_RECEIPT, GATE_FRONTIER_OVERFLOW)

# Stable integration refusal/failure reasons.
REASON_MISSING_TELEMETRY_RECEIPT = "MISSING_TELEMETRY_RECEIPT"
REASON_TELEMETRY_RECEIPT_MISMATCH = "TELEMETRY_RECEIPT_MISMATCH"
REASON_BUDGET_FRONTIER_OVERFLOW = "BUDGET_FRONTIER_OVERFLOW"
REASON_MISSING_FRONTIER_EVIDENCE = ready.REASON_MISSING_EVIDENCE

# Emitted frontier disqualification reasons that represent a budget overflow
# (referenced, never recomputed from ceilings/thresholds).
OVERFLOW_REASONS = (
    fb.REASON_RAM_CEILING_EXCEEDED,
    fb.REASON_INSUFFICIENT_HEADROOM,
    fb.REASON_LATENCY_CEILING_EXCEEDED,
)


def _gate(passed: bool, reason: str | None, detail: str, **extra: Any) -> dict:
    record = {"passed": passed, "reason": reason, "detail": detail}
    record.update(extra)
    return record


# ---------------------------------------------------------------------------
# Telemetry receipt gate.
# ---------------------------------------------------------------------------
def _check_telemetry_receipt(snapshot: Any) -> dict:
    """Fail closed unless ``snapshot`` carries a matching collector receipt."""
    if snapshot is None:
        return _gate(
            False,
            REASON_MISSING_TELEMETRY_RECEIPT,
            "no host health telemetry receipt supplied",
            snapshot_sha256=None,
            receipt_valid=False,
        )
    if not isinstance(snapshot, Mapping):
        # Structural refusal is delegated to the reused readiness composer.
        return _gate(
            False,
            REASON_MISSING_TELEMETRY_RECEIPT,
            f"host health telemetry is not a mapping ({type(snapshot).__name__})",
            snapshot_sha256=None,
            receipt_valid=False,
        )
    receipt = snapshot.get("snapshot_sha256")
    if not isinstance(receipt, str) or not receipt:
        return _gate(
            False,
            REASON_MISSING_TELEMETRY_RECEIPT,
            "host health telemetry snapshot carries no snapshot_sha256 receipt",
            snapshot_sha256=None,
            receipt_valid=False,
        )
    try:
        recomputed = hh.snapshot_hash(snapshot)
    except (TypeError, ValueError):
        return _gate(
            False,
            REASON_TELEMETRY_RECEIPT_MISMATCH,
            "host health telemetry snapshot is not canonically representable",
            snapshot_sha256=receipt,
            receipt_valid=False,
        )
    if receipt != recomputed:
        return _gate(
            False,
            REASON_TELEMETRY_RECEIPT_MISMATCH,
            "snapshot_sha256 receipt does not match the supplied telemetry snapshot",
            snapshot_sha256=receipt,
            receipt_valid=False,
            expected_sha256=recomputed,
        )
    return _gate(
        True,
        None,
        "host health telemetry receipt matches the supplied snapshot",
        snapshot_sha256=receipt,
        receipt_valid=True,
    )


# ---------------------------------------------------------------------------
# Frontier overflow gate.
# ---------------------------------------------------------------------------
def _check_frontier_overflow(report: Any) -> dict:
    """Fail closed when any emitted frontier point overflowed its ceilings."""
    if report is None:
        return _gate(
            False,
            REASON_MISSING_FRONTIER_EVIDENCE,
            "no context budget frontier report supplied",
            overflow_points=[],
            overflow_reasons=[],
        )
    if not isinstance(report, Mapping):
        return _gate(
            False,
            REASON_MISSING_FRONTIER_EVIDENCE,
            f"context budget frontier report is not a mapping ({type(report).__name__})",
            overflow_points=[],
            overflow_reasons=[],
        )
    overflow_points: list[dict] = []
    evaluated = report.get("evaluated")
    if isinstance(evaluated, list):
        for row in evaluated:
            if not isinstance(row, Mapping):
                continue
            reason = row.get("reason")
            if reason in OVERFLOW_REASONS:
                overflow_points.append({
                    "config_id": row.get("config_id"),
                    "reason": reason,
                    "memory_headroom_mib": row.get("memory_headroom_mib"),
                })
    overflow_points.sort(key=lambda item: (str(item.get("config_id")), str(item.get("reason"))))
    overflow_reasons = sorted({p["reason"] for p in overflow_points})
    if overflow_points:
        return _gate(
            False,
            REASON_BUDGET_FRONTIER_OVERFLOW,
            "context budget frontier carries overflowed point(s): "
            + ", ".join(f"{p['config_id']}={p['reason']}" for p in overflow_points),
            overflow_points=overflow_points,
            overflow_reasons=overflow_reasons,
        )
    return _gate(
        True,
        None,
        "context budget frontier carries no overflowed point",
        overflow_points=[],
        overflow_reasons=[],
    )


# ---------------------------------------------------------------------------
# Output summaries (consumed verbatim from the target outputs).
# ---------------------------------------------------------------------------
def _telemetry_summary(snapshot: Any) -> dict:
    if not isinstance(snapshot, Mapping):
        return {
            "present": False,
            "status": None,
            "tier": None,
            "snapshot_sha256": None,
            "observed_at": None,
            "unknown_reasons": [],
        }
    unknown = snapshot.get("unknown_reasons")
    return {
        "present": True,
        "status": snapshot.get("status"),
        "tier": snapshot.get("tier"),
        "snapshot_sha256": snapshot.get("snapshot_sha256"),
        "observed_at": snapshot.get("observed_at"),
        "source": snapshot.get("source"),
        "unknown_reasons": sorted(
            (
                {"probe": item.get("probe"), "reason": item.get("reason")}
                for item in unknown
                if isinstance(item, Mapping)
            ),
            key=lambda item: (str(item.get("probe")), str(item.get("reason"))),
        ) if isinstance(unknown, list) else [],
    }


def _frontier_summary(report: Any) -> dict:
    if not isinstance(report, Mapping):
        return {
            "present": False,
            "status": None,
            "counts": None,
            "frontier_sha256": None,
            "frontier_size": None,
            "frontier_ids": [],
        }
    frontier = report.get("frontier")
    frontier_ids = []
    if isinstance(frontier, list):
        for row in frontier:
            if isinstance(row, Mapping) and isinstance(row.get("config_id"), str):
                frontier_ids.append(row["config_id"])
    counts = report.get("counts")
    return {
        "present": True,
        "status": report.get("status"),
        "counts": dict(counts) if isinstance(counts, Mapping) else None,
        "frontier_sha256": report.get("frontier_sha256"),
        "frontier_size": len(frontier) if isinstance(frontier, list) else None,
        "frontier_ids": sorted(frontier_ids),
    }


# ---------------------------------------------------------------------------
# Entry point.
# ---------------------------------------------------------------------------
def integrate_release_readiness(
    manifest: Any,
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    guard_report: Any = None,
) -> dict:
    """Integrate telemetry receipt + frontier overflow into release readiness.

    Delegates gate evaluation, evidence annotation and manifest validation to
    :func:`v27_m01_context_health_release_readiness.assess_release_readiness`
    (typed ``ReadinessInputError`` / ``release_inventory.InventoryError``
    refusals propagate unchanged), then adds the two integration gates:

    * ``telemetry_receipt`` -- missing or mismatched ``snapshot_sha256``
      receipt fails closed;
    * ``frontier_overflow`` -- any emitted ``RAM_CEILING_EXCEEDED``,
      ``INSUFFICIENT_HEADROOM`` or ``LATENCY_CEILING_EXCEEDED`` evaluated point
      blocks readiness even when the aggregated frontier status is admissible.
    """
    readiness_report = ready.assess_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=health_snapshot,
        guard_report=guard_report,
    )

    receipt_gate = _check_telemetry_receipt(health_snapshot)
    overflow_gate = _check_frontier_overflow(frontier_report)

    integration_gates = {
        GATE_TELEMETRY_RECEIPT: receipt_gate,
        GATE_FRONTIER_OVERFLOW: overflow_gate,
    }

    blocking_gates = list(readiness_report["blocking_gates"])
    blocking_reasons: set[str] = set()
    for gate_name in readiness_report["blocking_gates"]:
        gate_reason = readiness_report["gates"][gate_name]["reason"]
        if isinstance(gate_reason, str):
            blocking_reasons.add(gate_reason)
    for gate_name in INTEGRATION_GATES:
        gate = integration_gates[gate_name]
        if not gate["passed"]:
            blocking_gates.append(gate_name)
            if isinstance(gate["reason"], str):
                blocking_reasons.add(gate["reason"])

    ready_flag = bool(readiness_report["ready"]) and not blocking_gates
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": ready_flag,
        "blocking_gates": blocking_gates,
        "blocking_reasons": sorted(blocking_reasons),
        "integration_gates": integration_gates,
        "readiness": readiness_report,
        "telemetry": _telemetry_summary(health_snapshot),
        "frontier": _frontier_summary(frontier_report),
    }
    report["integration_sha256"] = integration_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def integrate_from_inputs(
    manifest: Any,
    *,
    readings: Mapping[str, Any],
    now: float,
    source: str,
    samples: Any,
    ceilings: Any = None,
    guard_report: Any = None,
) -> dict:
    """Convenience chain: real telemetry snapshot + real frontier -> integrate.

    Calls the existing collectors (:func:`v27_host_health_telemetry.build_snapshot`
    and :func:`v27_context_budget_frontier.evaluate_frontier`) then integrates
    their outputs. Their typed rejections (``TelemetryError``,
    ``FrontierInputError``) propagate unchanged.
    """
    snapshot = hh.build_snapshot(readings, now=now, source=source)
    frontier_report = fb.evaluate_frontier(samples, ceilings)
    return integrate_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=snapshot,
        guard_report=guard_report,
    )


def integration_hash(report: Mapping) -> str:
    """Exact deterministic hash over the integrated report (own hash excluded)."""
    payload = {k: v for k, v in report.items() if k != "integration_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when every readiness and integration gate passed."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of an integrated report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_TELEMETRY_RECEIPT",
    "GATE_FRONTIER_OVERFLOW",
    "INTEGRATION_GATES",
    "REASON_MISSING_TELEMETRY_RECEIPT",
    "REASON_TELEMETRY_RECEIPT_MISMATCH",
    "REASON_BUDGET_FRONTIER_OVERFLOW",
    "REASON_MISSING_FRONTIER_EVIDENCE",
    "OVERFLOW_REASONS",
    "integrate_release_readiness",
    "integrate_from_inputs",
    "integration_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
]
