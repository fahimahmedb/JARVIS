"""V27-M01 context-health + rollback-guard release readiness gate (DEV candidate).

One deterministic, fail-closed entry point (:func:`evaluate_release_gate`)
aggregates the existing M01 candidates into a single release readiness report
(PRODUCT:F01, PRODUCT:F02):

* :mod:`v27_context_budget_frontier` -- caller-supplied frontier report (REUSED
  through the base gate); an inadmissible/empty frontier blocks readiness,
* :mod:`v27_host_health_telemetry` -- caller-supplied host-health snapshot
  (REUSED through the base gate); missing telemetry or a non-OK/non-NOMINAL
  status blocks readiness and is never treated as healthy,
* :mod:`v27_rollback_guard_health_telemetry` -- caller-supplied rollback guard
  payload, either a health decision (``assess_health_telemetry`` output) or a
  guarded application result (``apply_guarded_dropin`` output). This gate
  validates the rollback guard status independently and fails closed on any
  degraded status (``BLOCKED``, ``ERROR``, ``ROLLED_BACK``,
  ``ROLLBACK_FAILED``) or denied health decision,
* :mod:`v27_integrate_context_health_release_guard_inventory` -- REUSED for
  the base release gate (context budget, host health, drop-in guard, guard
  integrity and release-inventory verification against a declared expected
  file set). Any inventory mismatch blocks readiness even when the rollback
  guard and telemetry are healthy.

Acceptance mapping (SFD V27-AI-M01-M01-CONTEXT-HEALTH-ROLLBAC):

* "Combined readiness report includes context budget, host health, and
  rollback guard status" -- the returned report carries top-level
  ``context_budget``, ``host_health`` and ``rollback_guard`` status blocks
  and per-gate records in ``gates``.
* "Release gate fails closed when any integrated module reports degraded
  state" -- ``ready`` is ``True`` only when every gate passes; a degraded
  frontier, degraded host health, degraded rollback guard, guard drift or
  inventory mismatch sets ``ready`` to ``False`` and names the gate in
  ``blocking_gates``.
* "Missing host health telemetry cannot be treated as healthy" -- a ``None``
  snapshot fails ``host_health`` with ``MISSING_EVIDENCE`` (never waived).
* "Rollback guard inventory mismatch blocks release readiness" -- a release
  inventory that diverges from the declared expected file set fails
  ``inventory_verification`` with ``INVENTORY_MISMATCH``, and a rollback result
  whose embedded drop-in guard report is inconsistent fails
  ``guard_integrity``; neither can be waived by healthy rollback evidence.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, deterministic
function of its arguments, no network, no subprocess, no filesystem access, no
production mutation, no secrets. ``release_inventory.emit_scratch`` is never
called. This is a local DEV candidate, not product qualification.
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
import v27_integrate_context_health_release_guard_inventory as base_gate  # noqa: E402
import v27_rollback_guard_health_telemetry as rb  # noqa: E402

SCHEMA = "jarvis.m01.context_health_rollback_gate/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

canonical = ri.canonical
digest = ri.digest

# Reused base gates (context budget, host health, dropin guard, guard
# integrity, inventory verification) plus the rollback guard gate added here.
GATE_ROLLBACK_GUARD = "rollback_guard"
GATES = tuple(base_gate.INTEGRATED_GATES) + (GATE_ROLLBACK_GUARD,)

# Mirrored rollback guard literals (payload consumer, never an importer of the
# mutation path; the rollback module's apply path is never called here).
ROLLBACK_SCHEMA = rb.SCHEMA
DECISION_ALLOW = rb.DECISION_ALLOW
DECISION_BLOCK = rb.DECISION_BLOCK
STATUS_APPLIED = rb.STATUS_APPLIED
STATUS_UNCHANGED = rb.STATUS_UNCHANGED
STATUS_BLOCKED = rb.STATUS_BLOCKED
STATUS_ERROR = rb.STATUS_ERROR
STATUS_ROLLED_BACK = rb.STATUS_ROLLED_BACK
STATUS_ROLLBACK_FAILED = rb.STATUS_ROLLBACK_FAILED
SUCCESS_STATUSES = (STATUS_APPLIED, STATUS_UNCHANGED)
DEGRADED_STATUSES = (STATUS_BLOCKED, STATUS_ERROR, STATUS_ROLLED_BACK, STATUS_ROLLBACK_FAILED)
ACTIVATION_UNCERTAIN = rb.ACTIVATION_UNCERTAIN

# Reused stable failure reasons.
REASON_MISSING_EVIDENCE = base_gate.REASON_MISSING_EVIDENCE
REASON_INVENTORY_MISMATCH = base_gate.REASON_INVENTORY_MISMATCH
REASON_GUARD_INTEGRITY = base_gate.REASON_GUARD_INTEGRITY

# Rollback guard gate reasons (this module's part of the shared namespace).
REASON_MISSING_ROLLBACK_GUARD = "MISSING_ROLLBACK_GUARD"
REASON_ROLLBACK_GUARD_BLOCKED = "ROLLBACK_GUARD_BLOCKED"
REASON_ROLLBACK_GUARD_DEGRADED = "ROLLBACK_GUARD_DEGRADED"
REASON_ROLLBACK_HEALTH_DENIED = "ROLLBACK_HEALTH_DENIED"
REASON_ROLLBACK_FAILED = "ROLLBACK_FAILED"
REASON_ACTIVATION_UNCERTAIN = "ACTIVATION_UNCERTAIN"
REASON_ROLLBACK_GUARD_INCONSISTENT = "ROLLBACK_GUARD_INCONSISTENT"
REASON_ROLLBACK_GUARD_INVALID = "ROLLBACK_GUARD_INVALID"

# Structural refusal reason.
ERROR_INVALID_ROLLBACK = "INVALID_ROLLBACK_GUARD"


class RollbackGateInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Rollback guard gate.
# ---------------------------------------------------------------------------

def _empty_rollback_summary() -> dict:
    return {
        "present": False,
        "kind": None,
        "status": None,
        "decision": None,
        "allowed": None,
        "ok": None,
        "exit_code": None,
        "activation": None,
        "reason": None,
        "rollback": None,
    }


def _run_rollback_gate(payload: Any) -> tuple[dict, dict]:
    """Validate rollback guard evidence; returns ``(gate_record, summary)``.

    ``payload`` may be a health decision (``decision``/``allowed``) or a
    guarded application result (``status``/``ok``/``exit_code``). Missing
    evidence fails closed; malformed structure raises the typed refusal; any
    degraded or inconsistent status fails the gate.
    """
    if payload is None:
        return (
            _failed(REASON_MISSING_ROLLBACK_GUARD, "no rollback guard evidence supplied"),
            _empty_rollback_summary(),
        )
    if not isinstance(payload, Mapping):
        raise RollbackGateInputError(
            ERROR_INVALID_ROLLBACK,
            f"rollback guard evidence must be a mapping, got {type(payload).__name__}",
        )

    schema = payload.get("schema")
    summary = _empty_rollback_summary()
    summary["present"] = True

    if schema is not None and schema != ROLLBACK_SCHEMA:
        summary["kind"] = "unknown"
        summary["status"] = schema
        return (
            _failed(
                REASON_ROLLBACK_GUARD_INVALID,
                f"unexpected rollback guard schema {schema!r}; expected {ROLLBACK_SCHEMA!r}",
            ),
            summary,
        )

    if "decision" in payload:
        summary["kind"] = "decision"
        decision = payload.get("decision")
        allowed = payload.get("allowed")
        if not isinstance(decision, str):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback decision must be a string, got {type(decision).__name__}",
            )
        if not isinstance(allowed, bool):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback allowed must be a boolean, got {type(allowed).__name__}",
            )
        summary["status"] = decision
        summary["decision"] = decision
        summary["allowed"] = allowed
        summary["reason"] = payload.get("reason")
        if decision != DECISION_ALLOW or allowed is not True:
            return (
                _failed(
                    REASON_ROLLBACK_HEALTH_DENIED,
                    f"rollback guard denied: decision {decision!r}, allowed {allowed!r}",
                ),
                summary,
            )
        if payload.get("reason") is not None:
            return (
                _failed(
                    REASON_ROLLBACK_GUARD_INCONSISTENT,
                    "rollback guard ALLOW decision carries a non-null failure reason",
                ),
                summary,
            )
        return (_passed("rollback guard health decision is ALLOW"), summary)

    if "status" in payload:
        summary["kind"] = "result"
        status = payload.get("status")
        if not isinstance(status, str):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback status must be a string, got {type(status).__name__}",
            )
        ok = payload.get("ok")
        exit_code = payload.get("exit_code")
        if not isinstance(ok, bool):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback ok must be a boolean, got {type(ok).__name__}",
            )
        if isinstance(exit_code, bool) or not isinstance(exit_code, int):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback exit_code must be an integer, got {type(exit_code).__name__}",
            )
        summary["status"] = status
        summary["ok"] = ok
        summary["exit_code"] = exit_code
        summary["activation"] = payload.get("activation")
        summary["reason"] = payload.get("reason")

        rollback = payload.get("rollback")
        if rollback is not None and not isinstance(rollback, Mapping):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"rollback detail must be a mapping, got {type(rollback).__name__}",
            )
        if isinstance(rollback, Mapping):
            summary["rollback"] = {
                "attempted": rollback.get("attempted"),
                "restored": rollback.get("restored"),
                "backup_preserved": rollback.get("backup_preserved"),
            }

        health_decision = payload.get("health_decision")
        if health_decision is not None and not isinstance(health_decision, Mapping):
            raise RollbackGateInputError(
                ERROR_INVALID_ROLLBACK,
                f"health_decision must be a mapping, got {type(health_decision).__name__}",
            )

        if status == STATUS_ROLLBACK_FAILED:
            return (
                _failed(
                    REASON_ROLLBACK_FAILED,
                    "rollback guard reports ROLLBACK_FAILED; backup must be retained and release blocked",
                ),
                summary,
            )
        if status == STATUS_BLOCKED:
            return (
                _failed(
                    REASON_ROLLBACK_GUARD_BLOCKED,
                    f"rollback guard blocked application: {payload.get('reason')!r}",
                ),
                summary,
            )
        if status in (STATUS_ERROR, STATUS_ROLLED_BACK):
            return (
                _failed(
                    REASON_ROLLBACK_GUARD_DEGRADED,
                    f"rollback guard reports degraded status {status}",
                ),
                summary,
            )
        if status not in SUCCESS_STATUSES:
            return (
                _failed(
                    REASON_ROLLBACK_GUARD_DEGRADED,
                    f"rollback guard reports unknown status {status!r}",
                ),
                summary,
            )

        # Successful statuses must be internally consistent and prove a clean
        # rollback transaction with an allowing health decision.
        if ok is not True or exit_code != 0:
            return (
                _failed(
                    REASON_ROLLBACK_GUARD_INCONSISTENT,
                    f"status {status} contradicts ok={ok!r} exit_code={exit_code!r}",
                ),
                summary,
            )
        if payload.get("activation") == ACTIVATION_UNCERTAIN:
            return (
                _failed(
                    REASON_ACTIVATION_UNCERTAIN,
                    "rollback guard activation is UNCERTAIN; readiness cannot pass",
                ),
                summary,
            )
        if isinstance(rollback, Mapping):
            attempted = rollback.get("attempted")
            restored = rollback.get("restored")
            if attempted is not None and not isinstance(attempted, bool):
                raise RollbackGateInputError(
                    ERROR_INVALID_ROLLBACK,
                    "rollback.attempted must be a boolean",
                )
            if restored is not None and not isinstance(restored, bool):
                raise RollbackGateInputError(
                    ERROR_INVALID_ROLLBACK,
                    "rollback.restored must be a boolean",
                )
            if attempted is True and restored is not True:
                return (
                    _failed(
                        REASON_ROLLBACK_FAILED,
                        "rollback was attempted but not restored",
                    ),
                    summary,
                )
        if isinstance(health_decision, Mapping):
            decision = health_decision.get("decision")
            allowed = health_decision.get("allowed")
            if decision != DECISION_ALLOW or allowed is not True:
                return (
                    _failed(
                        REASON_ROLLBACK_HEALTH_DENIED,
                        f"embedded health decision denied: decision {decision!r}, allowed {allowed!r}",
                    ),
                    summary,
                )
        return (_passed(f"rollback guard status {status} is clean"), summary)

    summary["kind"] = "unknown"
    return (
        _failed(
            REASON_ROLLBACK_GUARD_INVALID,
            "rollback guard payload carries neither decision nor status",
        ),
        summary,
    )


# ---------------------------------------------------------------------------
# Entry point.
# ---------------------------------------------------------------------------

def evaluate_release_gate(
    manifest: Any,
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    rollback_guard: Any = None,
    guard_report: Any = None,
    expected_files: Any = None,
) -> dict:
    """Aggregate context health and rollback guard into one readiness gate.

    ``manifest``, ``frontier_report``, ``health_snapshot``, ``guard_report``
    and ``expected_files`` are consumed by the REUSED
    :func:`v27_integrate_context_health_release_guard_inventory.evaluate_release_gate`
    (typed refusals propagate unchanged: ``release_inventory.InventoryError``
    for a bad manifest, ``IntegrationInputError`` for a malformed expected
    set). When ``guard_report`` is omitted, an embedded ``guard_report`` on a
    rollback application result is used as the drop-in guard evidence.

    The report is ``ready`` only when every base gate and the rollback guard
    gate pass. Missing host health telemetry fails ``host_health`` closed, an
    inventory mismatch fails ``inventory_verification``, and any degraded
    rollback guard status fails ``rollback_guard``.
    """
    effective_guard_report = guard_report
    if effective_guard_report is None and isinstance(rollback_guard, Mapping):
        embedded = rollback_guard.get("guard_report")
        if embedded is not None:
            effective_guard_report = embedded

    base = base_gate.evaluate_release_gate(
        manifest,
        health_snapshot=health_snapshot,
        guard_report=effective_guard_report,
        frontier_report=frontier_report,
        expected_files=expected_files,
    )

    rollback_record, rollback_summary = _run_rollback_gate(rollback_guard)
    gates: dict[str, dict] = {name: dict(record) for name, record in base["gates"].items()}
    gates[GATE_ROLLBACK_GUARD] = {
        **rollback_record,
        "status": rollback_summary["status"],
        "decision": rollback_summary["decision"],
        "exit_code": rollback_summary["exit_code"],
        "activation": rollback_summary["activation"],
    }

    blocking_gates = list(base["blocking_gates"])
    if not rollback_record["passed"]:
        blocking_gates.append(GATE_ROLLBACK_GUARD)

    blocking_reasons: set[str] = set()
    for name in blocking_gates:
        reason = gates[name].get("reason")
        if isinstance(reason, str):
            blocking_reasons.add(reason)

    rollback_guard_block = {
        **rollback_summary,
        "passed": rollback_record["passed"],
        "details": rollback_record["reason"],
    }

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking_gates,
        "blocking_gates": blocking_gates,
        "blocking_reasons": sorted(blocking_reasons),
        "gates": gates,
        "context_budget": dict(gates[base_gate.chrr.GATE_CONTEXT_BUDGET]),
        "host_health": dict(gates[base_gate.chrr.GATE_HOST_HEALTH]),
        "rollback_guard": rollback_guard_block,
        "inventory_verification": dict(gates[base_gate.GATE_INVENTORY_VERIFICATION]),
        "readiness": base,
        "inventory_trace": base["inventory_trace"],
        "inventory_sha256": base["inventory_sha256"],
        "base_inventory_sha256": base["base_inventory_sha256"],
        "inventory_counts": dict(base["inventory_counts"]),
        "base_gate_sha256": base["gate_sha256"],
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


# Convenience alias matching the criterion name.
evaluate_context_health_rollback_gate = evaluate_release_gate


def gate_hash(report: Mapping) -> str:
    """Exact deterministic hash over the report (``gate_sha256`` excluded)."""
    payload = {key: value for key, value in report.items() if key != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when every integrated gate passed; never for degraded reports."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of the gate report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_ROLLBACK_GUARD",
    "GATES",
    "ROLLBACK_SCHEMA",
    "DECISION_ALLOW",
    "DECISION_BLOCK",
    "STATUS_APPLIED",
    "STATUS_UNCHANGED",
    "STATUS_BLOCKED",
    "STATUS_ERROR",
    "STATUS_ROLLED_BACK",
    "STATUS_ROLLBACK_FAILED",
    "SUCCESS_STATUSES",
    "DEGRADED_STATUSES",
    "REASON_MISSING_EVIDENCE",
    "REASON_INVENTORY_MISMATCH",
    "REASON_GUARD_INTEGRITY",
    "REASON_MISSING_ROLLBACK_GUARD",
    "REASON_ROLLBACK_GUARD_BLOCKED",
    "REASON_ROLLBACK_GUARD_DEGRADED",
    "REASON_ROLLBACK_HEALTH_DENIED",
    "REASON_ROLLBACK_FAILED",
    "REASON_ACTIVATION_UNCERTAIN",
    "REASON_ROLLBACK_GUARD_INCONSISTENT",
    "REASON_ROLLBACK_GUARD_INVALID",
    "ERROR_INVALID_ROLLBACK",
    "RollbackGateInputError",
    "evaluate_release_gate",
    "evaluate_context_health_rollback_gate",
    "gate_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
]
