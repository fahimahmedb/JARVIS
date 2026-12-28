"""Adversarial health failover and bounded restart recovery (M01, DEV).

This module composes the existing honest host-health collector and its
fail-closed guard with an in-memory, journaled release state machine.  It is a
pure deterministic DEV candidate: no I/O, clock read, subprocess, network,
production mutation, secret, or real release operation.  A "release action" is
only a receipt in the returned mapping, keyed by ``release_id``.

Safety contract (PRODUCT:F05, PRODUCT:F06)
==========================================
* Current telemetry is checked by
  :func:`v27_rollback_guard_health_telemetry.assess_health_telemetry`; missing,
  stale, future-dated, inconsistent, modified, or collector-inconsistent health
  can never authorize a release.  Recomputing an unkeyed digest after forging a
  claimed healthy tier therefore does not bypass the guard.
* An outage activates failover.  If integration is partial, the open
  transaction is rolled back to its last verified health snapshot, any
  speculative action receipt is removed, and a digest-bound recovery boundary
  records the exact transaction and phase.
* Restart recovery is bounded by ``max_recovery_attempts``.  A caller supplies
  a stable ``attempt_id``: replaying it with identical evidence is idempotent,
  while changing its evidence is refused.  Distinct attempts consume the fixed
  budget, including attempts which themselves crash.  Exhaustion cannot be
  bypassed by starting a fresh integration in the same state.
* The release-action registry and the journal use stable transaction bindings.
  Recovery after a crash records at most one action for a release; replay never
  appends a duplicate or replaces the original evidence.

The caller owns persistence of the returned state.  The module deliberately
does not create another storage runtime.  Local DEV logic only: this is not
product, production, native, or end-to-end qualification.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - present during discovery
    sys.path.insert(0, _HERE)

import v27_host_health_telemetry as health  # noqa: E402
import v27_rollback_guard_health_telemetry as guard  # noqa: E402

SCHEMA = "jarvis.m01.adversarial_health_failover_recovery/1"
STATE_SCHEMA = "jarvis.m01.adversarial_health_failover_recovery_state/1"
JOURNAL_SCHEMA = "jarvis.m01.adversarial_health_failover_recovery_journal/1"
ACTION_SCHEMA = "jarvis.m01.adversarial_health_failover_recovery_action/1"
BOUNDARY_SCHEMA = "jarvis.m01.adversarial_health_failover_recovery_boundary/1"
RESULT_SCHEMA = "jarvis.m01.adversarial_health_failover_recovery_result/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")

STATUS_COMMITTED = "COMMITTED"
STATUS_CRASHED = "CRASHED"
STATUS_RECOVERED = "RECOVERED"
STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_FAILOVER = "FAILOVER"
STATUS_IDEMPOTENT = "IDEMPOTENT"
STATUS_NOOP = "NOOP"
STATUS_BLOCKED = "BLOCKED"

PHASE_PREPARED = "PREPARED"
PHASE_PARTIAL = "PARTIAL_INTEGRATION"
PHASE_ACTION_RECORDED = "RELEASE_ACTION_RECORDED"
CRASH_POINTS = (PHASE_PREPARED, PHASE_PARTIAL, PHASE_ACTION_RECORDED)
_PHASE_RANK = {phase: rank for rank, phase in enumerate(CRASH_POINTS)}

DEFAULT_MAX_RECOVERY_ATTEMPTS = 3
REASON_INVALID_STATE = "INVALID_RECOVERY_STATE"
REASON_INVALID_RELEASE = "INVALID_RELEASE"
REASON_INVALID_ATTEMPT = "INVALID_RECOVERY_ATTEMPT"
REASON_INVALID_CRASH_POINT = "INVALID_CRASH_POINT"
REASON_PENDING_TRANSACTION = "PENDING_RECOVERY_TRANSACTION"
REASON_DUPLICATE_CONFLICT = "DUPLICATE_RELEASE_CONFLICT"
REASON_ATTEMPT_CONFLICT = "RECOVERY_ATTEMPT_EVIDENCE_CONFLICT"
REASON_RETRY_LIMIT_EXHAUSTED = "RECOVERY_RETRY_LIMIT_EXHAUSTED"
REASON_RECOVERY_CRASH = "RECOVERY_CRASH"
REASON_JOURNAL_MISMATCH = "RECOVERY_JOURNAL_MISMATCH"
REASON_ACTION_MISMATCH = "RELEASE_ACTION_RECEIPT_MISMATCH"
REASON_BOUNDARY_MISMATCH = "RECOVERY_BOUNDARY_MISMATCH"

_RELEASE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_ATTEMPT_ID_RE = _RELEASE_ID_RE
_STATE_KEYS = {
    "schema", "last_verified_health", "failover", "journal",
    "release_actions", "recovery_attempts", "max_recovery_attempts",
    "processed_attempts", "recovery_boundary",
}


class RecoveryError(ValueError):
    """Typed fail-closed refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON with no NaN/Infinity extension."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash(value: Any, reason: str = REASON_INVALID_STATE) -> str:
    try:
        return digest(canonical(value).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RecoveryError(reason, f"value is not canonical JSON: {exc}") from exc


def _seal(record: dict, key: str, reason: str) -> None:
    record[key] = _hash({k: v for k, v in record.items() if k != key}, reason)


def _check_seal(record: Mapping, key: str, reason: str) -> None:
    claimed = record.get(key)
    if not isinstance(claimed, str):
        raise RecoveryError(reason, f"{key} is missing or not a string")
    computed = _hash({k: v for k, v in record.items() if k != key}, reason)
    if not hmac.compare_digest(claimed, computed):
        raise RecoveryError(reason, f"{key} does not match record content")


def _clone(value: Any) -> Any:
    return copy.deepcopy(value)


def _mapping(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise RecoveryError(reason, f"{detail}; got {type(value).__name__}")
    return value


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_RELEASE_ID_RE.fullmatch(value))


def _validate_limit(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecoveryError(
            REASON_INVALID_STATE,
            "max_recovery_attempts must be a non-negative integer",
        )
    return value


def _inactive_failover() -> dict:
    return {"active": False, "reason": None, "detail": None, "observed_at": None}


def initial_state(*, max_recovery_attempts: int = DEFAULT_MAX_RECOVERY_ATTEMPTS) -> dict:
    """Return an empty JSON-serializable state with a fixed retry budget."""
    limit = _validate_limit(max_recovery_attempts)
    return {
        "schema": STATE_SCHEMA,
        "last_verified_health": None,
        "failover": _inactive_failover(),
        "journal": None,
        "release_actions": {},
        "recovery_attempts": 0,
        "max_recovery_attempts": limit,
        "processed_attempts": {},
        "recovery_boundary": None,
    }


def state_hash(state: Mapping) -> str:
    """Hash the complete caller-persisted state, including open recovery data."""
    return _hash(state)


def _check_health_receipt(snapshot: Any, label: str) -> None:
    snapshot = _mapping(snapshot, REASON_INVALID_STATE, f"{label} must be a mapping")
    claimed = snapshot.get("snapshot_sha256")
    if not isinstance(claimed, str):
        raise RecoveryError(REASON_INVALID_STATE, f"{label} has no digest receipt")
    try:
        computed = health.snapshot_hash(snapshot)
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_STATE, f"{label} is not hashable") from exc
    if not hmac.compare_digest(claimed, computed):
        raise RecoveryError(REASON_INVALID_STATE, f"{label} digest receipt is stale")


def _check_action(action: Any, expected_release_id: str | None = None) -> None:
    action = _mapping(action, REASON_ACTION_MISMATCH, "release action must be a mapping")
    if action.get("schema") != ACTION_SCHEMA:
        raise RecoveryError(REASON_ACTION_MISMATCH, "unexpected release action schema")
    release_id = action.get("release_id")
    if not _valid_id(release_id):
        raise RecoveryError(REASON_ACTION_MISMATCH, "invalid action release_id")
    if expected_release_id is not None and release_id != expected_release_id:
        raise RecoveryError(REASON_ACTION_MISMATCH, "registry key and action release_id differ")
    _check_seal(action, "action_sha256", REASON_ACTION_MISMATCH)


def _validate_state(state: Any) -> dict:
    state = _clone(_mapping(state, REASON_INVALID_STATE, "state must be a mapping"))
    if state.get("schema") != STATE_SCHEMA or set(state) != _STATE_KEYS:
        raise RecoveryError(REASON_INVALID_STATE, "unexpected state schema or fields")
    limit = _validate_limit(state["max_recovery_attempts"])
    attempts = state["recovery_attempts"]
    if isinstance(attempts, bool) or not isinstance(attempts, int) or not 0 <= attempts <= limit:
        raise RecoveryError(REASON_INVALID_STATE, "recovery_attempts exceeds its fixed bound")

    baseline = state["last_verified_health"]
    if baseline is not None:
        _check_health_receipt(baseline, "last_verified_health")
    failover = _mapping(state["failover"], REASON_INVALID_STATE, "failover must be a mapping")
    if set(failover) != {"active", "reason", "detail", "observed_at"} \
            or not isinstance(failover["active"], bool):
        raise RecoveryError(REASON_INVALID_STATE, "malformed failover record")

    actions = _mapping(state["release_actions"], REASON_INVALID_STATE, "release_actions must be a mapping")
    for release_id, action in actions.items():
        if not _valid_id(release_id):
            raise RecoveryError(REASON_INVALID_STATE, "invalid release action registry key")
        _check_action(action, release_id)

    processed = _mapping(state["processed_attempts"], REASON_INVALID_STATE, "processed_attempts must be a mapping")
    if len(processed) != attempts:
        raise RecoveryError(REASON_INVALID_STATE, "attempt ledger and recovery_attempts disagree")
    numbers = []
    for attempt_id, record in processed.items():
        if not isinstance(attempt_id, str) or not _ATTEMPT_ID_RE.fullmatch(attempt_id):
            raise RecoveryError(REASON_INVALID_STATE, "invalid processed attempt_id")
        record = _mapping(record, REASON_INVALID_STATE, "processed attempt must be a mapping")
        number = record.get("attempt")
        if isinstance(number, bool) or not isinstance(number, int):
            raise RecoveryError(REASON_INVALID_STATE, "processed attempt number must be an integer")
        numbers.append(number)
        if not isinstance(record.get("evidence_sha256"), str) \
                or not isinstance(record.get("release_authorized"), bool):
            raise RecoveryError(REASON_INVALID_STATE, "malformed processed attempt evidence")
    if sorted(numbers) != list(range(1, attempts + 1)):
        raise RecoveryError(REASON_INVALID_STATE, "processed attempt numbers are not contiguous")

    boundary = state["recovery_boundary"]
    if boundary is not None:
        boundary = _mapping(boundary, REASON_BOUNDARY_MISMATCH, "recovery boundary must be a mapping")
        if boundary.get("schema") != BOUNDARY_SCHEMA:
            raise RecoveryError(REASON_BOUNDARY_MISMATCH, "unexpected recovery boundary schema")
        _check_seal(boundary, "boundary_sha256", REASON_BOUNDARY_MISMATCH)

    journal = state["journal"]
    if journal is not None:
        journal = _mapping(journal, REASON_JOURNAL_MISMATCH, "journal must be a mapping")
        if journal.get("schema") != JOURNAL_SCHEMA or journal.get("phase") not in CRASH_POINTS:
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "unexpected journal schema or phase")
        _check_seal(journal, "journal_sha256", REASON_JOURNAL_MISMATCH)
        if journal.get("max_recovery_attempts") != limit:
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "journal retry bound differs from state")
        _check_health_receipt(journal.get("verified_health"), "journal.verified_health")
        release = _mapping(journal.get("release"), REASON_JOURNAL_MISMATCH, "journal release must be a mapping")
        release_id = release.get("release_id")
        if not _valid_id(release_id) or journal.get("release_id") != release_id:
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "journal release identity is inconsistent")
        if journal.get("release_sha256") != _hash(release, REASON_JOURNAL_MISMATCH):
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "journal release hash is stale")
        _check_action(journal.get("release_action"), release_id)
        action = journal["release_action"]
        if action.get("transaction_id") != journal.get("transaction_id"):
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "journal transaction and action differ")
        registered = actions.get(release_id)
        if journal["phase"] == PHASE_ACTION_RECORDED:
            if registered != action:
                raise RecoveryError(REASON_JOURNAL_MISMATCH, "recorded action is absent or divergent")
        elif registered is not None:
            raise RecoveryError(REASON_JOURNAL_MISMATCH, "unrecorded phase unexpectedly has an action")

    _hash(state)  # reject non-JSON values in every caller-owned field
    return state


def inspect_state(state: Mapping) -> dict:
    """Return a non-mutating summary; validation failures are never hidden."""
    checked = _validate_state(state)
    journal = checked["journal"]
    return {
        "schema": SCHEMA,
        "failover_active": checked["failover"]["active"],
        "pending_transaction": journal is not None,
        "pending_phase": journal["phase"] if journal is not None else None,
        "release_ids": sorted(checked["release_actions"]),
        "release_action_count": len(checked["release_actions"]),
        "recovery_attempts": checked["recovery_attempts"],
        "max_recovery_attempts": checked["max_recovery_attempts"],
        "retry_exhausted": checked["recovery_attempts"] >= checked["max_recovery_attempts"],
        "recovery_boundary": _clone(checked["recovery_boundary"]),
        "state_sha256": state_hash(checked),
    }


def _health_decision(snapshot: Any, now: Any, stale_after_s: Any, future_tolerance_s: Any) -> dict:
    # The reused guard returns a denial for adversarial content and bad clocks;
    # it never converts an exception or missing evidence into healthy telemetry.
    return guard.assess_health_telemetry(
        snapshot, now=now, stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )


def _observed_at(now: Any) -> float | None:
    if not isinstance(now, bool) and isinstance(now, (int, float)) and math.isfinite(now):
        return float(now)
    return None


def _activate_failover(state: dict, decision: Mapping, now: Any) -> None:
    state["failover"] = {
        "active": True,
        "reason": decision.get("reason") or "TELEMETRY_OUTAGE",
        "detail": decision.get("detail") or "health telemetry unavailable",
        "observed_at": _observed_at(now),
    }


def _rollback_open(
    state: dict, decision: Mapping, now: Any, *, attempt_id: str | None = None,
) -> str:
    journal = state["journal"]
    if journal is None:
        raise RecoveryError(REASON_INVALID_STATE, "rollback requires an open transaction")
    release_id = journal["release_id"]
    transaction_id = journal["transaction_id"]
    removed = False
    registered = state["release_actions"].get(release_id)
    if registered is not None:
        if registered.get("transaction_id") != transaction_id:
            raise RecoveryError(REASON_ACTION_MISMATCH, "cannot remove a foreign release action")
        del state["release_actions"][release_id]
        removed = True
    boundary = {
        "schema": BOUNDARY_SCHEMA,
        "transaction_id": transaction_id,
        "release_id": release_id,
        "from_phase": journal["phase"],
        "restored_health_sha256": journal["verified_health"]["snapshot_sha256"],
        "removed_release_action": removed,
        "attempt_id": attempt_id,
        "reason": decision.get("reason"),
        "detail": decision.get("detail"),
        "observed_at": _observed_at(now),
    }
    _seal(boundary, "boundary_sha256", REASON_BOUNDARY_MISMATCH)
    state["last_verified_health"] = _clone(journal["verified_health"])
    state["recovery_boundary"] = boundary
    state["journal"] = None
    _activate_failover(state, decision, now)
    return release_id


def _result(
    status: str,
    before: Mapping,
    state: dict,
    *,
    release_id: str | None,
    telemetry: Mapping,
    release_authorized: bool = False,
    reason: str | None = None,
) -> dict:
    attempts = state["recovery_attempts"]
    limit = state["max_recovery_attempts"]
    result = {
        "schema": RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "changed": state_hash(before) != state_hash(state),
        "release_id": release_id,
        "release_authorized": release_authorized,
        "release_action_count": len(state["release_actions"]),
        "reason": reason if reason is not None else telemetry.get("reason"),
        "telemetry": dict(telemetry),
        "recovery_attempts": attempts,
        "remaining_recovery_attempts": limit - attempts,
        "retry_exhausted": attempts >= limit,
        "recovery_boundary": _clone(state["recovery_boundary"]),
        "state": state,
        "state_sha256": state_hash(state),
    }
    _seal(result, "result_sha256", REASON_INVALID_STATE)
    return result


def _validate_release(release: Any) -> tuple[Mapping, str, str]:
    release = _mapping(release, REASON_INVALID_RELEASE, "release must be a mapping")
    release_id = release.get("release_id")
    if not _valid_id(release_id):
        raise RecoveryError(
            REASON_INVALID_RELEASE,
            "release_id must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}",
        )
    _mapping(release.get("payload"), REASON_INVALID_RELEASE, "release payload must be a mapping")
    return release, release_id, _hash(release, REASON_INVALID_RELEASE)


def _validate_crash_point(crash_after: Any) -> None:
    if crash_after is not None and crash_after not in CRASH_POINTS:
        raise RecoveryError(REASON_INVALID_CRASH_POINT, f"crash_after must be one of {CRASH_POINTS}")


def _retry_closed(state: Mapping) -> bool:
    # With a zero budget the initial integration is still legal; only recovery
    # and post-outage progression are closed until the caller starts a new state.
    return state["recovery_attempts"] >= state["max_recovery_attempts"] and (
        state["recovery_attempts"] > 0
        or state["failover"]["active"]
        or state["recovery_boundary"] is not None
    )


def observe_health(
    state: Mapping,
    health_snapshot: Any,
    *,
    now: float,
    stale_after_s: float = health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict:
    """Observe telemetry, activating failover and rolling back partial work.

    Healthy observation alone never completes an open transaction: restart
    recovery requires :func:`recover_after_restart` and its bounded attempt id.
    """
    before = _validate_state(state)
    working = _clone(before)
    decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)
    journal = working["journal"]
    release_id = journal["release_id"] if journal is not None else None

    if not decision["allowed"]:
        if journal is not None:
            release_id = _rollback_open(working, decision, now)
            status = STATUS_ROLLED_BACK
        else:
            _activate_failover(working, decision, now)
            status = STATUS_FAILOVER
        return _result(
            status, before, working, release_id=release_id, telemetry=decision,
        )

    if journal is not None:
        return _result(
            STATUS_NOOP, before, working, release_id=release_id, telemetry=decision,
            reason=REASON_PENDING_TRANSACTION,
        )
    working["last_verified_health"] = _clone(health_snapshot)
    was_failover = working["failover"]["active"]
    if not _retry_closed(working):
        working["failover"] = _inactive_failover()
    return _result(
        STATUS_RECOVERED if was_failover and not working["failover"]["active"] else STATUS_NOOP,
        before, working, release_id=None, telemetry=decision,
        release_authorized=False,
    )


def integrate_release(
    state: Mapping,
    release: Mapping,
    health_snapshot: Any,
    *,
    now: float,
    crash_after: str | None = None,
    stale_after_s: float = health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict:
    """Integrate one in-memory release receipt, optionally stopping at a phase.

    ``crash_after`` may be ``PREPARED``, ``PARTIAL_INTEGRATION`` or
    ``RELEASE_ACTION_RECORDED``.  The returned ``CRASHED`` state is the exact
    restart input.  All refusals occur before a release action is authorized.
    """
    before = _validate_state(state)
    _validate_crash_point(crash_after)
    release, release_id, release_sha = _validate_release(release)
    if before["journal"] is not None:
        raise RecoveryError(REASON_PENDING_TRANSACTION, "recover or roll back the open transaction first")
    decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)

    existing = before["release_actions"].get(release_id)
    if existing is not None:
        if existing.get("release_sha256") != release_sha:
            raise RecoveryError(REASON_DUPLICATE_CONFLICT, f"release {release_id!r} has a different payload")
        if not decision["allowed"]:
            working = _clone(before)
            _activate_failover(working, decision, now)
            return _result(STATUS_FAILOVER, before, working, release_id=release_id, telemetry=decision)
        return _result(
            STATUS_IDEMPOTENT, before, before, release_id=release_id,
            telemetry=decision, release_authorized=True,
        )

    if not decision["allowed"]:
        working = _clone(before)
        _activate_failover(working, decision, now)
        return _result(STATUS_FAILOVER, before, working, release_id=release_id, telemetry=decision)
    if _retry_closed(before):
        return _result(
            STATUS_BLOCKED, before, before, release_id=release_id, telemetry=decision,
            reason=REASON_RETRY_LIMIT_EXHAUSTED,
        )

    working = _clone(before)
    working["last_verified_health"] = _clone(health_snapshot)
    working["failover"] = _inactive_failover()
    health_sha = health_snapshot["snapshot_sha256"]
    transaction_id = _hash({
        "release_id": release_id, "release_sha256": release_sha,
        "health_sha256": health_sha,
    })
    action = {
        "schema": ACTION_SCHEMA,
        "action": "RELEASE",
        "transaction_id": transaction_id,
        "release_id": release_id,
        "release_sha256": release_sha,
        "health_sha256": health_sha,
        "recorded_at": _observed_at(now),
    }
    _seal(action, "action_sha256", REASON_ACTION_MISMATCH)
    journal = {
        "schema": JOURNAL_SCHEMA,
        "transaction_id": transaction_id,
        "release_id": release_id,
        "release": _clone(release),
        "release_sha256": release_sha,
        "verified_health": _clone(health_snapshot),
        "release_action": action,
        "phase": PHASE_PREPARED,
        "max_recovery_attempts": working["max_recovery_attempts"],
    }
    _seal(journal, "journal_sha256", REASON_JOURNAL_MISMATCH)
    working["journal"] = journal

    if crash_after == PHASE_PREPARED:
        return _result(STATUS_CRASHED, before, working, release_id=release_id, telemetry=decision)
    journal["phase"] = PHASE_PARTIAL
    _seal(journal, "journal_sha256", REASON_JOURNAL_MISMATCH)
    if crash_after == PHASE_PARTIAL:
        return _result(STATUS_CRASHED, before, working, release_id=release_id, telemetry=decision)

    working["release_actions"][release_id] = _clone(action)
    journal["phase"] = PHASE_ACTION_RECORDED
    _seal(journal, "journal_sha256", REASON_JOURNAL_MISMATCH)
    if crash_after == PHASE_ACTION_RECORDED:
        return _result(STATUS_CRASHED, before, working, release_id=release_id, telemetry=decision)

    working["journal"] = None
    return _result(
        STATUS_COMMITTED, before, working, release_id=release_id,
        telemetry=decision, release_authorized=True,
    )


def _evidence_hash(snapshot: Any) -> str:
    try:
        payload = {"snapshot": snapshot}
        return digest(canonical(payload).encode("utf-8"))
    except (TypeError, ValueError):
        # Arbitrary hostile objects still fail the health guard.  This fallback
        # only supports idempotent denial; it cannot turn them into evidence.
        return digest(canonical({"unsupported_type": type(snapshot).__name__}).encode("utf-8"))


def _record_attempt(
    state: dict,
    attempt_id: str,
    evidence_sha: str,
    status: str,
    release_id: str | None,
    authorized: bool,
) -> None:
    number = state["recovery_attempts"] + 1
    state["recovery_attempts"] = number
    state["processed_attempts"][attempt_id] = {
        "attempt": number,
        "evidence_sha256": evidence_sha,
        "status": status,
        "release_id": release_id,
        "release_authorized": authorized,
    }


def recover_after_restart(
    state: Mapping,
    health_snapshot: Any,
    *,
    now: float,
    attempt_id: str,
    crash_after: str | None = None,
    stale_after_s: float = health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict:
    """Recover an open transaction or failover under a bounded attempt budget.

    Reusing an ``attempt_id`` with identical telemetry returns the unchanged
    state.  A new id consumes one attempt.  ``crash_after`` models another
    process stop during that attempt; it never duplicates an action.  Invalid
    telemetry rolls back partial integration and leaves failover active.
    """
    before = _validate_state(state)
    _validate_crash_point(crash_after)
    if not isinstance(attempt_id, str) or not _ATTEMPT_ID_RE.fullmatch(attempt_id):
        raise RecoveryError(REASON_INVALID_ATTEMPT, "attempt_id must be a stable release-id-shaped string")
    evidence_sha = _evidence_hash(health_snapshot)
    processed = before["processed_attempts"].get(attempt_id)
    if processed is not None:
        if processed["evidence_sha256"] != evidence_sha:
            raise RecoveryError(REASON_ATTEMPT_CONFLICT, "attempt_id was already used with different telemetry")
        journal = before["journal"]
        release_id = processed.get("release_id")
        if release_id is None and journal is not None:
            release_id = journal["release_id"]
        decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)
        return _result(
            STATUS_IDEMPOTENT, before, before, release_id=release_id,
            telemetry=decision, release_authorized=processed["release_authorized"],
            reason=processed.get("status"),
        )

    journal = before["journal"]
    if journal is None and not before["failover"]["active"]:
        decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)
        return _result(STATUS_NOOP, before, before, release_id=None, telemetry=decision)
    if before["recovery_attempts"] >= before["max_recovery_attempts"]:
        decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)
        release_id = journal["release_id"] if journal is not None else None
        return _result(
            STATUS_BLOCKED, before, before, release_id=release_id, telemetry=decision,
            reason=REASON_RETRY_LIMIT_EXHAUSTED,
        )

    working = _clone(before)
    decision = _health_decision(health_snapshot, now, stale_after_s, future_tolerance_s)
    journal = working["journal"]
    release_id = journal["release_id"] if journal is not None else None
    authorized = False

    if not decision["allowed"]:
        if journal is not None:
            release_id = _rollback_open(working, decision, now, attempt_id=attempt_id)
            status = STATUS_ROLLED_BACK
        else:
            _activate_failover(working, decision, now)
            status = STATUS_FAILOVER
    elif journal is not None:
        release_id = journal["release_id"]
        working["last_verified_health"] = _clone(health_snapshot)
        if crash_after is not None:
            if _PHASE_RANK[crash_after] > _PHASE_RANK[journal["phase"]]:
                journal["phase"] = crash_after
            if journal["phase"] == PHASE_ACTION_RECORDED:
                action = _clone(journal["release_action"])
                existing = working["release_actions"].get(release_id)
                if existing is not None and existing != action:
                    raise RecoveryError(REASON_ACTION_MISMATCH, "recovery cannot replace a release action")
                working["release_actions"][release_id] = action
            _seal(journal, "journal_sha256", REASON_JOURNAL_MISMATCH)
            crash_decision = dict(decision)
            crash_decision.update({
                "allowed": False, "decision": guard.DECISION_BLOCK,
                "reason": REASON_RECOVERY_CRASH,
                "detail": f"simulated restart crash at {journal['phase']}",
            })
            _activate_failover(working, crash_decision, now)
            decision = crash_decision
            status = STATUS_CRASHED
        else:
            action = _clone(journal["release_action"])
            existing = working["release_actions"].get(release_id)
            if existing is not None and existing != action:
                raise RecoveryError(REASON_ACTION_MISMATCH, "recovery cannot replace a release action")
            working["release_actions"][release_id] = action
            working["journal"] = None
            working["failover"] = _inactive_failover()
            authorized = True
            status = STATUS_RECOVERED
    else:
        # The transaction was already rolled back.  Healthy restart evidence
        # clears failover but cannot resurrect or duplicate its release action.
        working["last_verified_health"] = _clone(health_snapshot)
        working["failover"] = _inactive_failover()
        status = STATUS_RECOVERED

    _record_attempt(working, attempt_id, evidence_sha, status, release_id, authorized)
    return _result(
        status, before, working, release_id=release_id, telemetry=decision,
        release_authorized=authorized,
        reason=REASON_RECOVERY_CRASH if status == STATUS_CRASHED else None,
    )


def export_json(value: Mapping) -> str:
    """Return canonical JSON without performing any filesystem write."""
    _mapping(value, REASON_INVALID_STATE, "export value must be a mapping")
    return canonical(value)


__all__ = [
    "SCHEMA", "STATE_SCHEMA", "JOURNAL_SCHEMA", "ACTION_SCHEMA",
    "BOUNDARY_SCHEMA", "RESULT_SCHEMA", "SOURCE_REFS",
    "STATUS_COMMITTED", "STATUS_CRASHED", "STATUS_RECOVERED",
    "STATUS_ROLLED_BACK", "STATUS_FAILOVER", "STATUS_IDEMPOTENT",
    "STATUS_NOOP", "STATUS_BLOCKED", "PHASE_PREPARED", "PHASE_PARTIAL",
    "PHASE_ACTION_RECORDED", "CRASH_POINTS", "DEFAULT_MAX_RECOVERY_ATTEMPTS",
    "REASON_INVALID_STATE", "REASON_INVALID_RELEASE", "REASON_INVALID_ATTEMPT",
    "REASON_INVALID_CRASH_POINT", "REASON_PENDING_TRANSACTION",
    "REASON_DUPLICATE_CONFLICT", "REASON_ATTEMPT_CONFLICT",
    "REASON_RETRY_LIMIT_EXHAUSTED", "REASON_RECOVERY_CRASH",
    "REASON_JOURNAL_MISMATCH", "REASON_ACTION_MISMATCH",
    "REASON_BOUNDARY_MISMATCH", "RecoveryError", "initial_state", "state_hash",
    "inspect_state", "observe_health", "integrate_release",
    "recover_after_restart", "export_json", "canonical", "digest",
]
