"""Restart-safe rollback reconciliation with idempotent replay (V27 M01).

This DEV candidate targets PRODUCT:F01 and PRODUCT:F02.  It REUSES the real
``v27_rollback_guard_health_telemetry`` admission guard and adds a sealed,
JSON-serializable transaction state around caller-owned rollback steps.

The module performs no filesystem, process, network or production operation.
A caller persists every returned ``state`` and may inject a local ``apply_step``
callable.  A completed step is recorded before the next one is attempted.
``crash_after`` deterministically models a restart immediately after a step,
or after the audit write but before the terminal state write.  On restart,
completed steps are skipped rather than reapplied.

Safety properties:

* Every execution, including an idempotent replay, requires fresh, digest-bound,
  OK/NOMINAL evidence accepted by the reused health guard.  Stale evidence can
  neither finish an interrupted rollback nor finalize its audit.
* The state and its single terminal audit record carry SHA-256 bindings over
  canonical JSON.  Missing, malformed, inconsistent or modified state is a
  typed fail-closed refusal before any caller-owned object is mutated.
* A step exception returns a ``RECOVERY_REQUIRED`` state preserving all earlier
  completed steps.  Normal replay cannot ignore that state.  An explicit,
  freshly guarded ``resolve_recovery`` action is required before retrying it.
* The terminal audit is a single list entry.  Replaying a completed request, or
  recovering after the audit write, never appends a second record.

Exactly-once effects outside this state are not claimed: an injected operation
must use the supplied stable ``step_id``/transaction binding as its own local
idempotency key when its effect is not inherently idempotent.  The guarantee
here is that steps durably marked completed in the input state are never called
again.  This is isolated DEV logic, not product or production qualification.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Callable

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - discovery normally supplies it
    sys.path.insert(0, _HERE)

import v27_rollback_guard_health_telemetry as guard  # noqa: E402

SCHEMA = "jarvis.v27_restart_safe_rollback_reconcile/1"
STATE_SCHEMA = "jarvis.v27_restart_safe_rollback_state/1"
AUDIT_SCHEMA = "jarvis.v27_restart_safe_rollback_audit/1"
RECOVERY_SCHEMA = "jarvis.v27_restart_safe_rollback_recovery/1"
RESULT_SCHEMA = "jarvis.v27_restart_safe_rollback_result/1"
INSPECTION_SCHEMA = "jarvis.v27_restart_safe_rollback_inspection/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

STATE_PENDING = "PENDING"
STATE_IN_PROGRESS = "IN_PROGRESS"
STATE_ROLLED_BACK = "ROLLED_BACK"
STATE_RECOVERY_REQUIRED = "RECOVERY_REQUIRED"

STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_RECOVERED = "RECOVERED"
STATUS_IDEMPOTENT = "IDEMPOTENT"
STATUS_CRASHED = "CRASHED"
STATUS_RECOVERY_REQUIRED = "RECOVERY_REQUIRED"

# Not a valid step id, so the audit crash point cannot collide with a plan step.
CRASH_AFTER_AUDIT = "@audit"

REASON_INVALID_PLAN = "INVALID_ROLLBACK_PLAN"
REASON_INVALID_STATE = "INVALID_ROLLBACK_STATE"
REASON_MISSING_STATE = "MISSING_ROLLBACK_STATE"
REASON_STATE_HASH_MISMATCH = "ROLLBACK_STATE_HASH_MISMATCH"
REASON_AUDIT_MISMATCH = "ROLLBACK_AUDIT_MISMATCH"
REASON_INVALID_GUARD = "INVALID_ROLLBACK_GUARD_EVIDENCE"
REASON_GUARD_DENIED = "ROLLBACK_GUARD_DENIED"
REASON_RECOVERY_REQUIRED = "ROLLBACK_RECOVERY_REQUIRED"
REASON_STEP_FAILED = "ROLLBACK_STEP_FAILED"
REASON_INVALID_RECOVERY = "INVALID_ROLLBACK_RECOVERY"
REASON_RECOVERY_FAILED = "ROLLBACK_RECOVERY_FAILED"
REASON_INVALID_CRASH_POINT = "INVALID_ROLLBACK_CRASH_POINT"
REASON_INVALID_JSON = "INVALID_ROLLBACK_STATE_JSON"

DEFAULT_STALE_AFTER_S = guard.health.DEFAULT_STALE_AFTER_S
DEFAULT_FUTURE_TOLERANCE_S = guard.health.DEFAULT_FUTURE_TOLERANCE_S

_RELEASE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_STEP_ID_RE = _RELEASE_ID_RE
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_STATE_KEYS = frozenset({
    "schema", "release_id", "transaction_id", "plan", "completed_steps",
    "next_step", "status", "recovery", "audit", "state_sha256",
})
_AUDIT_KEYS = frozenset({
    "schema", "release_id", "transaction_id", "status", "completed_steps",
    "authorized_at", "guard_evidence_sha256", "audit_sha256",
})
_RECOVERY_KEYS = frozenset({"schema", "step_id", "error"})


class RollbackReconcileError(ValueError):
    """Typed fail-closed refusal with a stable machine-readable reason."""

    def __init__(
        self,
        reason: str,
        detail: str,
        *,
        decision: Mapping[str, Any] | None = None,
    ):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail
        self.decision = dict(decision) if decision is not None else None


def _fail(
    reason: str,
    detail: str,
    *,
    decision: Mapping[str, Any] | None = None,
) -> None:
    raise RollbackReconcileError(reason, detail, decision=decision)


def _normalize_json(value: Any, reason: str, path: str = "$") -> Any:
    """Return a detached plain-JSON value, rejecting ambiguous encodings."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            _fail(reason, f"{path} contains a non-finite number")
        return value
    if isinstance(value, list):
        return [
            _normalize_json(item, reason, f"{path}[{index}]")
            for index, item in enumerate(value)
        ]
    if isinstance(value, Mapping):
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                _fail(reason, f"{path} contains a non-string mapping key")
            normalized[key] = _normalize_json(item, reason, f"{path}.{key}")
        return normalized
    _fail(reason, f"{path} contains non-JSON {type(value).__name__}")
    raise AssertionError("unreachable")


def canonical(value: Any) -> str:
    """Return deterministic compact JSON with no NaN or coerced mapping keys."""
    normalized = _normalize_json(value, REASON_INVALID_STATE)
    return json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash(value: Any, reason: str = REASON_INVALID_STATE) -> str:
    normalized = _normalize_json(value, reason)
    return digest(canonical(normalized).encode("utf-8"))


def _hash_except(record: Mapping[str, Any], key: str, reason: str) -> str:
    return _hash({name: value for name, value in record.items() if name != key}, reason)


def _require_sha(value: Any, reason: str, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        _fail(reason, f"{field} must be a lowercase 64-digit SHA-256 value")
    return value


def _valid_release_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_RELEASE_ID_RE.fullmatch(value))


def _validate_plan(plan: Any, reason: str = REASON_INVALID_PLAN) -> list[dict[str, Any]]:
    normalized = _normalize_json(plan, reason, "plan")
    if not isinstance(normalized, list):
        _fail(reason, f"plan must be a list, got {type(plan).__name__}")
    seen: set[str] = set()
    for index, step in enumerate(normalized):
        if not isinstance(step, dict):
            _fail(reason, f"plan[{index}] must be a mapping")
        step_id = step.get("step_id")
        if not isinstance(step_id, str) or not _STEP_ID_RE.fullmatch(step_id):
            _fail(reason, f"plan[{index}].step_id is missing or malformed")
        if step_id in seen:
            _fail(reason, f"duplicate rollback step_id: {step_id!r}")
        seen.add(step_id)
    return normalized


def _transaction_id(release_id: str, plan: list[dict[str, Any]]) -> str:
    return _hash({"release_id": release_id, "plan": plan}, REASON_INVALID_PLAN)


def _seal_state(state: dict[str, Any]) -> None:
    state["state_sha256"] = _hash_except(state, "state_sha256", REASON_INVALID_STATE)


def _seal_audit(audit: dict[str, Any]) -> None:
    audit["audit_sha256"] = _hash_except(audit, "audit_sha256", REASON_AUDIT_MISMATCH)


def initial_state(release_id: str, steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build a sealed rollback plan without executing or mutating anything.

    Each step is arbitrary caller-owned JSON with a unique stable ``step_id``.
    The ordered plan and release id determine the transaction id.  A changed
    plan therefore cannot be replayed under the identity of an older request.
    """
    if not _valid_release_id(release_id):
        _fail(
            REASON_INVALID_PLAN,
            "release_id must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}",
        )
    if isinstance(steps, (str, bytes, bytearray)) or not isinstance(steps, Sequence):
        _fail(REASON_INVALID_PLAN, "steps must be a sequence of mappings")
    plan = _validate_plan(list(steps))
    state: dict[str, Any] = {
        "schema": STATE_SCHEMA,
        "release_id": release_id,
        "transaction_id": _transaction_id(release_id, plan),
        "plan": plan,
        "completed_steps": [],
        "next_step": 0,
        "status": STATE_PENDING,
        "recovery": None,
        "audit": [],
        "state_sha256": "",
    }
    _seal_state(state)
    return state


def _validate_audit(audit: Any, state: Mapping[str, Any]) -> None:
    if not isinstance(audit, dict):
        _fail(REASON_AUDIT_MISMATCH, "audit entry must be a mapping")
    if set(audit) != _AUDIT_KEYS:
        _fail(REASON_AUDIT_MISMATCH, "audit entry has missing or unexpected fields")
    if audit.get("schema") != AUDIT_SCHEMA:
        _fail(REASON_AUDIT_MISMATCH, "unexpected audit schema")
    claimed = _require_sha(
        audit.get("audit_sha256"), REASON_AUDIT_MISMATCH, "audit_sha256"
    )
    computed = _hash_except(audit, "audit_sha256", REASON_AUDIT_MISMATCH)
    if not hmac.compare_digest(claimed, computed):
        _fail(REASON_AUDIT_MISMATCH, "audit_sha256 does not match audit content")
    expected_steps = [step["step_id"] for step in state["plan"]]
    checks = (
        audit.get("release_id") == state["release_id"],
        audit.get("transaction_id") == state["transaction_id"],
        audit.get("status") == STATE_ROLLED_BACK,
        audit.get("completed_steps") == expected_steps,
    )
    if not all(checks):
        _fail(REASON_AUDIT_MISMATCH, "audit identity or completed-step binding diverges")
    authorized_at = audit.get("authorized_at")
    if (
        isinstance(authorized_at, bool)
        or not isinstance(authorized_at, (int, float))
        or not math.isfinite(authorized_at)
    ):
        _fail(REASON_AUDIT_MISMATCH, "authorized_at must be a finite number")
    _require_sha(
        audit.get("guard_evidence_sha256"),
        REASON_AUDIT_MISMATCH,
        "guard_evidence_sha256",
    )


def _validate_recovery(recovery: Any, state: Mapping[str, Any]) -> None:
    if not isinstance(recovery, dict) or set(recovery) != _RECOVERY_KEYS:
        _fail(REASON_INVALID_STATE, "recovery must contain exactly schema/step_id/error")
    if recovery.get("schema") != RECOVERY_SCHEMA:
        _fail(REASON_INVALID_STATE, "unexpected recovery schema")
    next_step = state["next_step"]
    if next_step >= len(state["plan"]):
        _fail(REASON_INVALID_STATE, "terminal or exhausted plan cannot require step recovery")
    if recovery.get("step_id") != state["plan"][next_step]["step_id"]:
        _fail(REASON_INVALID_STATE, "recovery does not name the next uncompleted step")
    if not isinstance(recovery.get("error"), str) or not recovery["error"]:
        _fail(REASON_INVALID_STATE, "recovery error must be a non-empty string")


def _validate_state(state: Any) -> dict[str, Any]:
    if state is None:
        _fail(REASON_MISSING_STATE, "persisted rollback state is mandatory")
    checked = _normalize_json(state, REASON_INVALID_STATE, "state")
    if not isinstance(checked, dict):
        _fail(REASON_INVALID_STATE, "state must be a mapping")
    if set(checked) != _STATE_KEYS:
        _fail(REASON_INVALID_STATE, "state has missing or unexpected fields")
    if checked.get("schema") != STATE_SCHEMA:
        _fail(REASON_INVALID_STATE, f"unexpected state schema: {checked.get('schema')!r}")
    claimed = _require_sha(
        checked.get("state_sha256"), REASON_INVALID_STATE, "state_sha256"
    )
    computed = _hash_except(checked, "state_sha256", REASON_INVALID_STATE)
    if not hmac.compare_digest(claimed, computed):
        _fail(
            REASON_STATE_HASH_MISMATCH,
            "state_sha256 does not match persisted state content",
        )
    if not _valid_release_id(checked.get("release_id")):
        _fail(REASON_INVALID_STATE, "stored release_id is malformed")
    checked["plan"] = _validate_plan(checked["plan"], REASON_INVALID_STATE)
    expected_transaction = _transaction_id(checked["release_id"], checked["plan"])
    if checked.get("transaction_id") != expected_transaction:
        _fail(REASON_INVALID_STATE, "transaction_id does not bind the release and ordered plan")

    next_step = checked.get("next_step")
    if (
        isinstance(next_step, bool)
        or not isinstance(next_step, int)
        or not 0 <= next_step <= len(checked["plan"])
    ):
        _fail(REASON_INVALID_STATE, "next_step is outside the ordered plan")
    expected_completed = [
        step["step_id"] for step in checked["plan"][:next_step]
    ]
    if checked.get("completed_steps") != expected_completed:
        _fail(
            REASON_INVALID_STATE,
            "completed_steps must be exactly the ordered plan prefix ending at next_step",
        )
    audit = checked.get("audit")
    if not isinstance(audit, list) or len(audit) > 1:
        _fail(REASON_INVALID_STATE, "audit must be a list containing at most one record")
    recovery = checked.get("recovery")
    status = checked.get("status")

    if recovery is not None:
        _validate_recovery(recovery, checked)
        if status != STATE_RECOVERY_REQUIRED or audit:
            _fail(REASON_INVALID_STATE, "recovery state cannot be terminal or carry an audit")
        return checked
    if status == STATE_RECOVERY_REQUIRED:
        _fail(REASON_INVALID_STATE, "RECOVERY_REQUIRED lacks its recovery descriptor")
    if next_step < len(checked["plan"]):
        expected_status = STATE_PENDING if next_step == 0 else STATE_IN_PROGRESS
        if status != expected_status or audit:
            _fail(REASON_INVALID_STATE, "incomplete state has inconsistent status or audit")
        return checked
    if next_step == 0 and status == STATE_PENDING and not audit:
        return checked  # a valid, not-yet-executed empty plan
    if status not in (STATE_IN_PROGRESS, STATE_ROLLED_BACK):
        _fail(REASON_INVALID_STATE, "exhausted plan has an invalid terminal-phase status")
    if status == STATE_ROLLED_BACK and len(audit) != 1:
        _fail(REASON_INVALID_STATE, "terminal rollback requires exactly one audit record")
    if audit:
        _validate_audit(audit[0], checked)
    return checked


def state_hash(state: Mapping[str, Any]) -> str:
    """Return the content binding stored in a sealed state (without trusting it)."""
    if not isinstance(state, Mapping):
        _fail(REASON_INVALID_STATE, "state must be a mapping")
    return _hash_except(state, "state_sha256", REASON_INVALID_STATE)


def export_json(state: Mapping[str, Any]) -> str:
    """Validate and serialize a state for caller-owned durable persistence."""
    return canonical(_validate_state(state))


def load_state(payload: str | bytes | bytearray) -> dict[str, Any]:
    """Decode and validate persisted JSON; empty/corrupt/missing input fails closed."""
    if payload is None or not isinstance(payload, (str, bytes, bytearray)):
        _fail(REASON_INVALID_JSON, "persisted state must be JSON text or bytes")
    try:
        decoded = json.loads(payload)
    except (TypeError, ValueError, UnicodeDecodeError) as exc:
        _fail(REASON_INVALID_JSON, f"cannot decode persisted state: {exc}")
    return _validate_state(decoded)


def inspect_state(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return a non-mutating structural inspection of a validated state."""
    checked = _validate_state(state)
    pending = [step["step_id"] for step in checked["plan"][checked["next_step"]:]]
    return {
        "schema": INSPECTION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "release_id": checked["release_id"],
        "transaction_id": checked["transaction_id"],
        "status": checked["status"],
        "completed": checked["status"] == STATE_ROLLED_BACK,
        "completed_steps": list(checked["completed_steps"]),
        "pending_steps": pending,
        "recovery_required": checked["recovery"] is not None,
        "audit_records": len(checked["audit"]),
        "state_sha256": checked["state_sha256"],
    }


def _authorize(
    evidence: Any,
    *,
    now: float,
    stale_after_s: float,
    future_tolerance_s: float,
) -> dict[str, Any]:
    try:
        decision = guard.assess_health_telemetry(
            evidence,
            now=now,
            stale_after_s=stale_after_s,
            future_tolerance_s=future_tolerance_s,
        )
    except Exception as exc:
        _fail(
            REASON_INVALID_GUARD,
            f"health guard rejected evaluation: {type(exc).__name__}: {exc}",
        )
    if not decision.get("allowed"):
        _fail(
            decision.get("reason") or REASON_GUARD_DENIED,
            decision.get("detail") or "rollback guard denied execution",
            decision=decision,
        )
    return dict(decision)


def _result(
    status: str,
    state: dict[str, Any],
    *,
    changed: bool,
    applied_steps: list[str],
    skipped_steps: list[str],
    new_audit: bool,
    detail: str,
    reason: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema": RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "ok": status in (
            STATUS_ROLLED_BACK,
            STATUS_RECOVERED,
            STATUS_IDEMPOTENT,
        ),
        "completed": state["status"] == STATE_ROLLED_BACK,
        "changed": changed,
        "release_id": state["release_id"],
        "transaction_id": state["transaction_id"],
        "applied_steps": applied_steps,
        "skipped_steps": skipped_steps,
        "new_audit": new_audit,
        "audit_record": copy.deepcopy(state["audit"][0]) if state["audit"] else None,
        "audit_records": copy.deepcopy(state["audit"]),
        "recovery_required": state["recovery"] is not None,
        "reason": reason,
        "detail": detail,
        "state": state,
        "state_sha256": state["state_sha256"],
        "result_sha256": "",
    }
    result["result_sha256"] = _hash_except(result, "result_sha256", REASON_INVALID_STATE)
    return result


def reconcile_rollback(
    state: Mapping[str, Any],
    guard_evidence: Any,
    *,
    now: float,
    apply_step: Callable[[Mapping[str, Any]], None] | None = None,
    crash_after: str | None = None,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Start or resume one rollback, returning its complete restart state.

    ``crash_after`` may name a plan step (return immediately after recording
    that step) or be :data:`CRASH_AFTER_AUDIT` (return after recording the audit
    but before setting the terminal state).  It is deterministic test/restart
    simulation, not a claim that a process crash can be intercepted in real time.

    The injected callable receives a detached step mapping.  It must raise on
    failure; a normal return records completion.  No callable is needed when
    the caller only wants deterministic state reconciliation.
    """
    original = _validate_state(state)
    if apply_step is not None and not callable(apply_step):
        _fail(REASON_INVALID_PLAN, "apply_step must be callable or None")
    valid_crash_points = {step["step_id"] for step in original["plan"]}
    valid_crash_points.add(CRASH_AFTER_AUDIT)
    if crash_after is not None and crash_after not in valid_crash_points:
        _fail(
            REASON_INVALID_CRASH_POINT,
            f"crash_after must be a planned step_id or {CRASH_AFTER_AUDIT!r}",
        )
    if original["recovery"] is not None:
        _fail(
            REASON_RECOVERY_REQUIRED,
            f"explicit recovery is required before retrying {original['recovery']['step_id']!r}",
        )

    _authorize(
        guard_evidence,
        now=now,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )
    if original["status"] == STATE_ROLLED_BACK:
        return _result(
            STATUS_IDEMPOTENT,
            original,
            changed=False,
            applied_steps=[],
            skipped_steps=list(original["completed_steps"]),
            new_audit=False,
            detail="identical terminal replay; preserved the sole audit record",
        )

    working = copy.deepcopy(original)
    skipped = list(original["completed_steps"])
    applied: list[str] = []
    was_interrupted = bool(
        original["next_step"] or original["audit"] or original["status"] == STATE_IN_PROGRESS
    )

    while working["next_step"] < len(working["plan"]):
        index = working["next_step"]
        step = working["plan"][index]
        working["status"] = STATE_IN_PROGRESS
        if apply_step is not None:
            try:
                apply_step(copy.deepcopy(step))
            except Exception as exc:
                working["recovery"] = {
                    "schema": RECOVERY_SCHEMA,
                    "step_id": step["step_id"],
                    "error": f"{type(exc).__name__}: {exc}",
                }
                working["status"] = STATE_RECOVERY_REQUIRED
                _seal_state(working)
                return _result(
                    STATUS_RECOVERY_REQUIRED,
                    working,
                    changed=working != original,
                    applied_steps=applied,
                    skipped_steps=skipped,
                    new_audit=False,
                    reason=REASON_STEP_FAILED,
                    detail=(
                        f"step {step['step_id']!r} failed; earlier completions are preserved "
                        "and explicit recovery is mandatory"
                    ),
                )
        working["completed_steps"].append(step["step_id"])
        working["next_step"] += 1
        working["status"] = STATE_IN_PROGRESS
        _seal_state(working)
        applied.append(step["step_id"])
        if crash_after == step["step_id"]:
            return _result(
                STATUS_CRASHED,
                working,
                changed=True,
                applied_steps=applied,
                skipped_steps=skipped,
                new_audit=False,
                detail=f"simulated restart after durable completion of {step['step_id']!r}",
            )

    new_audit = False
    if not working["audit"]:
        audit: dict[str, Any] = {
            "schema": AUDIT_SCHEMA,
            "release_id": working["release_id"],
            "transaction_id": working["transaction_id"],
            "status": STATE_ROLLED_BACK,
            "completed_steps": list(working["completed_steps"]),
            "authorized_at": float(now),
            "guard_evidence_sha256": _hash(guard_evidence, REASON_INVALID_GUARD),
            "audit_sha256": "",
        }
        _seal_audit(audit)
        working["audit"].append(audit)
        new_audit = True
        _seal_state(working)
        if crash_after == CRASH_AFTER_AUDIT:
            return _result(
                STATUS_CRASHED,
                working,
                changed=True,
                applied_steps=applied,
                skipped_steps=skipped,
                new_audit=True,
                detail="simulated restart after audit write and before terminal state write",
            )

    working["status"] = STATE_ROLLED_BACK
    _seal_state(working)
    final = _validate_state(working)
    return _result(
        STATUS_RECOVERED if was_interrupted else STATUS_ROLLED_BACK,
        final,
        changed=final != original,
        applied_steps=applied,
        skipped_steps=skipped,
        new_audit=new_audit,
        detail=(
            "interrupted rollback reconciled without reapplying durable completions"
            if was_interrupted
            else "rollback steps and sole terminal audit committed"
        ),
    )


def start_rollback(
    release_id: str,
    steps: Sequence[Mapping[str, Any]],
    guard_evidence: Any,
    *,
    now: float,
    apply_step: Callable[[Mapping[str, Any]], None] | None = None,
    crash_after: str | None = None,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Convenience composition of :func:`initial_state` and reconciliation."""
    return reconcile_rollback(
        initial_state(release_id, steps),
        guard_evidence,
        now=now,
        apply_step=apply_step,
        crash_after=crash_after,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )


def resolve_recovery(
    state: Mapping[str, Any],
    guard_evidence: Any,
    *,
    now: float,
    recover_step: Callable[[Mapping[str, Any]], None],
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Perform an explicit caller-owned recovery, then permit a normal retry.

    The failed step is *not* marked completed here.  A successful recovery only
    clears the blocking descriptor; the subsequent reconciliation retries that
    step while continuing to skip all durable earlier completions.
    """
    original = _validate_state(state)
    if original["recovery"] is None:
        _fail(REASON_INVALID_RECOVERY, "state does not require recovery")
    if not callable(recover_step):
        _fail(REASON_INVALID_RECOVERY, "recover_step must be callable")
    _authorize(
        guard_evidence,
        now=now,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )
    step = original["plan"][original["next_step"]]
    try:
        recover_step(copy.deepcopy(step))
    except Exception as exc:
        _fail(
            REASON_RECOVERY_FAILED,
            f"recovery for {step['step_id']!r} failed: {type(exc).__name__}: {exc}",
        )
    working = copy.deepcopy(original)
    working["recovery"] = None
    working["status"] = STATE_IN_PROGRESS
    _seal_state(working)
    checked = _validate_state(working)
    return _result(
        STATUS_RECOVERED,
        checked,
        changed=True,
        applied_steps=[],
        skipped_steps=list(checked["completed_steps"]),
        new_audit=False,
        detail="explicit recovery completed; failed step remains pending for retry",
    )


# Integration aliases: all preserve the same state and admission contracts.
plan_rollback = initial_state
execute_rollback = reconcile_rollback
resume_rollback = reconcile_rollback
rollback_release = reconcile_rollback
encode_state = export_json
decode_state = load_state


__all__ = [
    "SCHEMA", "STATE_SCHEMA", "AUDIT_SCHEMA", "RECOVERY_SCHEMA", "RESULT_SCHEMA",
    "INSPECTION_SCHEMA", "SOURCE_REFS", "STATE_PENDING", "STATE_IN_PROGRESS",
    "STATE_ROLLED_BACK", "STATE_RECOVERY_REQUIRED", "STATUS_ROLLED_BACK",
    "STATUS_RECOVERED", "STATUS_IDEMPOTENT", "STATUS_CRASHED",
    "STATUS_RECOVERY_REQUIRED", "CRASH_AFTER_AUDIT", "DEFAULT_STALE_AFTER_S",
    "DEFAULT_FUTURE_TOLERANCE_S", "REASON_INVALID_PLAN", "REASON_INVALID_STATE",
    "REASON_MISSING_STATE", "REASON_STATE_HASH_MISMATCH", "REASON_AUDIT_MISMATCH",
    "REASON_INVALID_GUARD", "REASON_GUARD_DENIED", "REASON_RECOVERY_REQUIRED",
    "REASON_STEP_FAILED", "REASON_INVALID_RECOVERY", "REASON_RECOVERY_FAILED",
    "REASON_INVALID_CRASH_POINT", "REASON_INVALID_JSON", "RollbackReconcileError",
    "canonical", "digest", "initial_state", "plan_rollback", "state_hash",
    "export_json", "encode_state", "load_state", "decode_state", "inspect_state",
    "reconcile_rollback", "execute_rollback", "resume_rollback", "rollback_release",
    "start_rollback", "resolve_recovery",
]
