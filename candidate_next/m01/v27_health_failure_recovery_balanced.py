"""V27-M01 context-health failure handling and restart recovery (balanced, M01).

Hardens the context-health event stream consumed during context-health
integration (PRODUCT:F08-F11, SFD
``V27-AI-M01-HEALTH-FAILURE-RECOVERY-BA``):

* **Bounded fail-closed telemetry** -- every applied health event re-evaluates
  its caller-supplied telemetry evidence (output of
  :func:`v27_host_health_telemetry.build_snapshot`, consumed as-is, receipt
  never recomputed here). Missing, receipt-less, tampered, ``UNKNOWN`` or
  degraded evidence fails the health gate closed *immediately*; consecutive
  failures are bounded by ``max_attempts`` and then **latch**
  (``FAIL_CLOSED_LATCHED``) until the explicit
  :func:`reset_fail_latch`. Fail-closed evaluation never mutates the
  ``release`` record.
* **Idempotent restart recovery** -- state is committed through
  :func:`checkpoint_state` / :func:`resume_state` (hash-sealed canonical
  checkpoint). Resuming from the last committed checkpoint and continuing the
  event stream reproduces exactly the uninterrupted state, and replaying
  already-committed events after a restart is a pure no-op
  (:data:`OUTCOME_DUPLICATE` with the state object returned unchanged).
* **Out-of-order events rejected or reconciled** -- ordering is by explicit
  ``seq``. An event whose ``seq`` is at or below the committed watermark is
  rejected (``OUT_OF_ORDER_REJECTED``) and recorded in the ``rejected`` ledger;
  an event ahead of a sequence gap is buffered (:data:`OUTCOME_GAP_BUFFERED`,
  bounded by ``max_pending``) and **reconciled** in ``seq`` order when the gap
  fills. Neither path touches ``budget_consumed_mib``, so the budget frontier
  cannot be corrupted by reordering, and arrival order does not change the
  committed state.
* **No fake healthy, no repeat release** -- a health stream that was never
  evaluated or is fail-closed can never authorize release
  (:func:`authorize_release` denies with the exact health reason and returns the
  *original* state object). Duplicate ``event_id`` replay is ignored before any
  evaluation: budget is not double-counted and a release action already
  executed is never repeated (``execution_count`` stays ``1``).

Release authorization REUSEs :func:`v27_integrate_context_health_release.integrate_release_readiness`
for the composed readiness verdict whenever a manifest is supplied (missing or
mismatched telemetry evidence at that layer fails closed there too, with its own
stable reasons); no inventory, telemetry, frontier or guard logic is rebuilt.

Acceptance mapping (SFD ``acceptance``):

* "Degraded or missing health telemetry triggers bounded fail-closed behavior
  without release mutation." -- :func:`apply_event` health evaluation +
  :data:`REASON_FAIL_CLOSED_LATCHED`; the ``release`` record is untouched.
* "Restart during context health integration resumes idempotently from last
  committed checkpoint." -- :func:`checkpoint_state` / :func:`resume_state`.
* "Out-of-order health events are rejected or reconciled without corrupting
  budget frontier." -- ``seq`` watermark, :data:`REASON_OUT_OF_ORDER_HEALTH_EVENT`,
  :data:`OUTCOME_GAP_BUFFERED` + in-order drain.
* "Missing health telemetry cannot be treated as healthy or authorize release."
  -- :data:`REASON_HEALTH_MISSING` / :data:`REASON_HEALTH_NOT_EVALUATED` gate in
  :func:`authorize_release`.
* "Duplicate health event replay does not double-count budget or repeat release
  action." -- first :data:`REASON_DUPLICATE_HEALTH_EVENT` check; release
  idempotency (:data:`REASON_RELEASE_ALREADY_AUTHORIZED`).

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python; deterministic
function of its arguments; no I/O, no network, no subprocess, no filesystem
write, no secrets, no production mutation. Checkpoints are canonical JSON dicts
(:func:`checkpoint_state`), never written to disk here. This is a DEV candidate
only: not product-qualified and NOT iPhone / native qualification.

References: PRODUCT:F08, PRODUCT:F09, PRODUCT:F10, PRODUCT:F11, INT:INT03
(minimal sufficient deterministic method).
"""
from __future__ import annotations

import bisect
import copy
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - path present under discovery
    sys.path.insert(0, _HERE)

import v27_host_health_telemetry as hh  # noqa: E402  (REUSE: snapshot receipt)
import v27_integrate_context_health_release as integ  # noqa: E402  (REUSE: readiness)

SCHEMA = "jarvis.m01.health_failure_recovery/1"
CHECKPOINT_SCHEMA = "jarvis.m01.health_failure_recovery.checkpoint/1"
SOURCE_REFS = ("PRODUCT:F08", "PRODUCT:F09", "PRODUCT:F10", "PRODUCT:F11")

# Telemetry literals mirrored from v27_host_health_telemetry (consumed, never
# recomputed: hh.STATUS_OK / hh.TIER_*).
HEALTH_STATUS_OK = "OK"
TIER_NOMINAL = "NOMINAL"
TIER_ELEVATED = "ELEVATED"
TIER_CRITICAL = "CRITICAL"
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)

# Health verdicts of this module (fail-closed by construction).
HEALTH_FAIL_CLOSED = "FAIL_CLOSED"
HEALTH_HEALTHY = "HEALTHY"

# Bounded fail-closed defaults.
DEFAULT_MAX_ATTEMPTS = 3      # consecutive failed evaluations before latch
DEFAULT_MAX_PENDING = 64      # bounded out-of-order reconciliation buffer

# Stable event-stream outcomes.
OUTCOME_APPLIED = "APPLIED"
OUTCOME_GAP_BUFFERED = "GAP_BUFFERED"
OUTCOME_DUPLICATE = "DUPLICATE_REPLAY"
OUTCOME_OUT_OF_ORDER = "OUT_OF_ORDER_REJECTED"
OUTCOME_REJECTED = "REJECTED"
OUTCOME_RELEASE_AUTHORIZED = "RELEASE_AUTHORIZED"
OUTCOME_RELEASE_IDEMPOTENT = "RELEASE_IDEMPOTENT"
OUTCOME_RELEASE_DENIED = "RELEASE_DENIED"

OUTCOMES = (
    OUTCOME_APPLIED,
    OUTCOME_GAP_BUFFERED,
    OUTCOME_DUPLICATE,
    OUTCOME_OUT_OF_ORDER,
    OUTCOME_REJECTED,
    OUTCOME_RELEASE_AUTHORIZED,
    OUTCOME_RELEASE_IDEMPOTENT,
    OUTCOME_RELEASE_DENIED,
)

# Stable fail-closed / rejection reasons.
REASON_HEALTH_MISSING = "HEALTH_TELEMETRY_MISSING"
REASON_HEALTH_UNKNOWN = "HEALTH_TELEMETRY_UNKNOWN"
REASON_HEALTH_TIER_BREACH = "HEALTH_TIER_BREACH"
REASON_HEALTH_TIER_UNKNOWN = "HEALTH_TIER_UNKNOWN"
REASON_HEALTH_NOT_EVALUATED = "HEALTH_NOT_EVALUATED"
REASON_FAIL_CLOSED_LATCHED = "FAIL_CLOSED_LATCHED"
REASON_DUPLICATE_HEALTH_EVENT = "DUPLICATE_HEALTH_EVENT"
REASON_OUT_OF_ORDER_HEALTH_EVENT = "OUT_OF_ORDER_HEALTH_EVENT"
REASON_PENDING_LIMIT_EXCEEDED = "PENDING_LIMIT_EXCEEDED"
REASON_BUDGET_CEILING_EXCEEDED = "BUDGET_CEILING_EXCEEDED"
REASON_RELEASE_ALREADY_AUTHORIZED = "RELEASE_ALREADY_AUTHORIZED"
REASON_RELEASE_INTEGRATION_DENIED = "RELEASE_INTEGRATION_NOT_READY"
# REUSED from the integration layer for receipt evidence:
REASON_MISSING_TELEMETRY_RECEIPT = integ.REASON_MISSING_TELEMETRY_RECEIPT
REASON_TELEMETRY_RECEIPT_MISMATCH = integ.REASON_TELEMETRY_RECEIPT_MISMATCH

# Stable structural-refusal reasons.
ERROR_INVALID_EVENT = "INVALID_EVENT"
ERROR_INVALID_STATE = "INVALID_STATE"
ERROR_INVALID_CONFIG = "INVALID_CONFIG"
ERROR_INVALID_CHECKPOINT = "INVALID_CHECKPOINT"
REASON_CHECKPOINT_HASH_MISMATCH = "CHECKPOINT_HASH_MISMATCH"


class RecoveryInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


canonical = integ.canonical
digest = integ.digest

_STATE_KEYS = (
    "schema",
    "run_id",
    "last_seq",
    "last_applied_observed_at",
    "seen_event_ids",
    "applied_event_ids",
    "rejected",
    "pending",
    "budget_consumed_mib",
    "budget_ceiling_mib",
    "max_pending",
    "health",
    "release",
)

_HEALTH_KEYS = (
    "status",
    "reason",
    "telemetry_status",
    "tier",
    "snapshot_sha256",
    "attempts",
    "max_attempts",
    "latched",
    "evaluations",
    "evaluated_event_id",
)

_RELEASE_KEYS = (
    "authorized",
    "action_id",
    "authorized_at",
    "execution_count",
    "integration_sha256",
)


# ---------------------------------------------------------------------------
# Input validation helpers.
# ---------------------------------------------------------------------------
def _finite_number(value: Any, field: str, reason: str, *, allow_none: bool = False) -> float | None:
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RecoveryInputError(reason, f"{field} must be a number, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number):
        raise RecoveryInputError(reason, f"{field} must be finite")
    return number


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise RecoveryInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_int(value: Any, field: str, reason: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RecoveryInputError(reason, f"{field} must be an int, got {type(value).__name__}")
    if value < minimum:
        raise RecoveryInputError(reason, f"{field} must be >= {minimum}, got {value}")
    return value


def _require_str(value: Any, field: str, reason: str) -> str:
    if not isinstance(value, str) or value == "":
        raise RecoveryInputError(reason, f"{field} must be a non-empty string")
    return value


# ---------------------------------------------------------------------------
# Event normalization (structural problems are typed refusals, never outcomes).
# ---------------------------------------------------------------------------
def _normalize_event(event: Any) -> dict:
    """Return the canonical event projection, or raise :class:`RecoveryInputError`."""
    _require_mapping(event, ERROR_INVALID_EVENT, "health event must be a mapping")
    event_id = _require_str(event.get("event_id"), "event_id", ERROR_INVALID_EVENT)
    seq = _require_int(event.get("seq"), "seq", ERROR_INVALID_EVENT, minimum=1)
    observed_at = _finite_number(event.get("observed_at"), "observed_at", ERROR_INVALID_EVENT)
    if observed_at is not None and observed_at < 0:
        raise RecoveryInputError(ERROR_INVALID_EVENT, "observed_at must be >= 0")
    budget = _finite_number(event.get("budget_delta_mib", 0.0), "budget_delta_mib", ERROR_INVALID_EVENT)
    if budget is not None and budget < 0:
        raise RecoveryInputError(ERROR_INVALID_EVENT, "budget_delta_mib must be >= 0")
    telemetry = event.get("telemetry")
    if telemetry is not None:
        _require_mapping(telemetry, ERROR_INVALID_EVENT, "telemetry must be a mapping or None")
    return {
        "event_id": event_id,
        "seq": seq,
        "observed_at": observed_at,
        "budget_delta_mib": budget,
        "telemetry": telemetry,
    }


# ---------------------------------------------------------------------------
# State construction and validation.
# ---------------------------------------------------------------------------
def initial_state(
    *,
    run_id: str,
    budget_ceiling_mib: float | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    max_pending: int = DEFAULT_MAX_PENDING,
) -> dict:
    """Return a fresh fail-closed recovery state.

    ``run_id`` identifies the integration run a checkpoint belongs to;
    ``budget_ceiling_mib`` (``None`` = unbounded) caps
    ``budget_consumed_mib`` so an over-ceiling event is refused instead of
    counted; ``max_attempts`` bounds consecutive fail-closed evaluations
    before the latch; ``max_pending`` bounds the out-of-order reconciliation
    buffer. Every parameter is validated structurally (:class:`RecoveryInputError`,
    :data:`ERROR_INVALID_CONFIG`).
    """
    _require_str(run_id, "run_id", ERROR_INVALID_CONFIG)
    ceiling = _finite_number(budget_ceiling_mib, "budget_ceiling_mib", ERROR_INVALID_CONFIG, allow_none=True)
    if ceiling is not None and ceiling < 0:
        raise RecoveryInputError(ERROR_INVALID_CONFIG, "budget_ceiling_mib must be >= 0")
    attempts = _require_int(max_attempts, "max_attempts", ERROR_INVALID_CONFIG, minimum=1)
    pending = _require_int(max_pending, "max_pending", ERROR_INVALID_CONFIG, minimum=0)
    return {
        "schema": SCHEMA,
        "run_id": run_id,
        "last_seq": 0,
        "last_applied_observed_at": None,
        "seen_event_ids": [],
        "applied_event_ids": [],
        "rejected": [],
        "pending": [],
        "budget_consumed_mib": 0.0,
        "budget_ceiling_mib": ceiling,
        "max_pending": pending,
        "health": {
            "status": HEALTH_FAIL_CLOSED,
            "reason": REASON_HEALTH_NOT_EVALUATED,
            "telemetry_status": None,
            "tier": None,
            "snapshot_sha256": None,
            "attempts": 0,
            "max_attempts": attempts,
            "latched": False,
            "evaluations": 0,
            "evaluated_event_id": None,
        },
        "release": {
            "authorized": False,
            "action_id": None,
            "authorized_at": None,
            "execution_count": 0,
            "integration_sha256": None,
        },
    }


def _require_state(state: Any) -> dict:
    """Structurally validate a recovery state (typed refusal on mismatch)."""
    _require_mapping(state, ERROR_INVALID_STATE, "state must be a mapping")
    missing = [key for key in _STATE_KEYS if key not in state]
    if missing:
        raise RecoveryInputError(ERROR_INVALID_STATE, f"state is missing keys: {missing}")
    if state.get("schema") != SCHEMA:
        raise RecoveryInputError(ERROR_INVALID_STATE, f"unexpected state schema: {state.get('schema')!r}")
    _require_str(state.get("run_id"), "run_id", ERROR_INVALID_STATE)
    _require_int(state.get("last_seq"), "last_seq", ERROR_INVALID_STATE)
    observed = _finite_number(
        state.get("last_applied_observed_at"), "last_applied_observed_at",
        ERROR_INVALID_STATE, allow_none=True,
    )
    if observed is not None and observed < 0:
        raise RecoveryInputError(ERROR_INVALID_STATE, "last_applied_observed_at must be >= 0")
    for key in ("seen_event_ids", "applied_event_ids", "rejected", "pending"):
        if not isinstance(state.get(key), list):
            raise RecoveryInputError(ERROR_INVALID_STATE, f"{key} must be a list")
    budget = _finite_number(state.get("budget_consumed_mib"), "budget_consumed_mib", ERROR_INVALID_STATE)
    if budget is not None and budget < 0:
        raise RecoveryInputError(ERROR_INVALID_STATE, "budget_consumed_mib must be >= 0")
    _finite_number(
        state.get("budget_ceiling_mib"), "budget_ceiling_mib",
        ERROR_INVALID_STATE, allow_none=True,
    )
    _require_int(state.get("max_pending"), "max_pending", ERROR_INVALID_STATE)
    health = _require_mapping(state.get("health"), ERROR_INVALID_STATE, "health must be a mapping")
    health_missing = [key for key in _HEALTH_KEYS if key not in health]
    if health_missing:
        raise RecoveryInputError(ERROR_INVALID_STATE, f"health is missing keys: {health_missing}")
    if health.get("status") not in (HEALTH_FAIL_CLOSED, HEALTH_HEALTHY):
        raise RecoveryInputError(ERROR_INVALID_STATE, f"unknown health status: {health.get('status')!r}")
    _require_int(health.get("attempts"), "health.attempts", ERROR_INVALID_STATE)
    _require_int(health.get("max_attempts"), "health.max_attempts", ERROR_INVALID_STATE, minimum=1)
    _require_int(health.get("evaluations"), "health.evaluations", ERROR_INVALID_STATE)
    if not isinstance(health.get("latched"), bool):
        raise RecoveryInputError(ERROR_INVALID_STATE, "health.latched must be a bool")
    release = _require_mapping(state.get("release"), ERROR_INVALID_STATE, "release must be a mapping")
    release_missing = [key for key in _RELEASE_KEYS if key not in release]
    if release_missing:
        raise RecoveryInputError(ERROR_INVALID_STATE, f"release is missing keys: {release_missing}")
    if not isinstance(release.get("authorized"), bool):
        raise RecoveryInputError(ERROR_INVALID_STATE, "release.authorized must be a bool")
    _require_int(release.get("execution_count"), "release.execution_count", ERROR_INVALID_STATE)
    return dict(state)


# ---------------------------------------------------------------------------
# Health gate (bounded fail-closed evaluation of one applied event).
# ---------------------------------------------------------------------------
def _telemetry_receipt_state(telemetry: Mapping) -> tuple[str | None, str | None]:
    """Return ``(reason, observed_status)``: ``None`` reason means receipt OK."""
    receipt = telemetry.get("snapshot_sha256")
    if not isinstance(receipt, str) or not receipt:
        return REASON_MISSING_TELEMETRY_RECEIPT, None
    try:
        recomputed = hh.snapshot_hash(telemetry)
    except (TypeError, ValueError):
        return REASON_TELEMETRY_RECEIPT_MISMATCH, None
    if receipt != recomputed:
        return REASON_TELEMETRY_RECEIPT_MISMATCH, None
    status = telemetry.get("status")
    return None, status if isinstance(status, str) else None


def _evaluate_health(health: Mapping, telemetry: Any, event_id: str) -> dict:
    """Evaluate one applied event's telemetry; fail closed, bounded by attempts.

    A failure increments ``attempts`` (capped at ``max_attempts``) and latches
    the gate at the bound; a success resets ``attempts``. While latched the gate
    stays closed even for healthy evidence until :func:`reset_fail_latch`.
    """
    block = dict(health)
    block["evaluations"] = int(block["evaluations"]) + 1
    block["evaluated_event_id"] = event_id

    reason: str | None = None
    if telemetry is None:
        telemetry_status, tier, sha = None, None, None
        reason = REASON_HEALTH_MISSING
    else:
        telemetry_status = telemetry.get("status") if isinstance(telemetry.get("status"), str) else None
        tier = telemetry.get("tier") if isinstance(telemetry.get("tier"), str) else None
        sha = telemetry.get("snapshot_sha256") if isinstance(telemetry.get("snapshot_sha256"), str) else None
        receipt_reason, _ = _telemetry_receipt_state(telemetry)
        if receipt_reason is not None:
            reason = receipt_reason
        elif telemetry_status != HEALTH_STATUS_OK:
            reason = REASON_HEALTH_UNKNOWN
        elif tier in BREACH_TIERS:
            reason = REASON_HEALTH_TIER_BREACH
        elif tier != TIER_NOMINAL:
            reason = REASON_HEALTH_TIER_UNKNOWN

    block["telemetry_status"] = telemetry_status
    block["tier"] = tier
    block["snapshot_sha256"] = sha

    if bool(block["latched"]):
        block["status"] = HEALTH_FAIL_CLOSED
        block["reason"] = REASON_FAIL_CLOSED_LATCHED
        return block

    if reason is None:
        block["status"] = HEALTH_HEALTHY
        block["reason"] = None
        block["attempts"] = 0
        block["latched"] = False
        return block

    attempts = min(int(block["attempts"]) + 1, int(block["max_attempts"]))
    block["status"] = HEALTH_FAIL_CLOSED
    block["reason"] = reason
    block["attempts"] = attempts
    block["latched"] = attempts >= int(block["max_attempts"])
    return block


def reset_fail_latch(state: Any) -> dict:
    """Explicit bounded recovery: clear the latch and require re-evaluation.

    The health verdict returns to fail-closed ``HEALTH_NOT_EVALUATED`` until a
    new in-order event is applied; budget, release and ledgers are untouched.
    """
    base = _require_state(state)
    nxt = copy.deepcopy(base)
    nxt["health"].update({
        "status": HEALTH_FAIL_CLOSED,
        "reason": REASON_HEALTH_NOT_EVALUATED,
        "telemetry_status": None,
        "tier": None,
        "snapshot_sha256": None,
        "attempts": 0,
        "latched": False,
        "evaluated_event_id": None,
    })
    return nxt


# ---------------------------------------------------------------------------
# Outcome helpers.
# ---------------------------------------------------------------------------
def _outcome(
    kind: str,
    reason: str | None,
    detail: str,
    *,
    state: Mapping,
    event: Mapping | None = None,
    reconciled: list[str] | None = None,
    blocking_reasons: list[str] | None = None,
) -> dict:
    return {
        "outcome": kind,
        "reason": reason,
        "detail": detail,
        "event_id": event["event_id"] if event is not None else None,
        "seq": event["seq"] if event is not None else None,
        "budget_consumed_mib": state["budget_consumed_mib"],
        "health_status": state["health"]["status"],
        "release_authorized": bool(state["release"]["authorized"]),
        "reconciled": list(reconciled or []),
        "blocking_reasons": list(blocking_reasons or []),
    }


def _record_seen(state: dict, event_id: str) -> None:
    """Insert ``event_id`` into the sorted dedup set exactly once."""
    if event_id not in state["seen_event_ids"]:
        bisect.insort(state["seen_event_ids"], event_id)


def _ledger_append(state: dict, event: Mapping, reason: str) -> None:
    """Record a refused event once (idempotent via the seen set)."""
    _record_seen(state, event["event_id"])
    state["rejected"].append({
        "event_id": event["event_id"],
        "seq": event["seq"],
        "reason": reason,
    })


def _commit_event(state: dict, event: Mapping) -> str | None:
    """Commit one in-order event; return a rejection reason or ``None``.

    Commit order is always ``seq`` order: the id enters the dedup set, the
    budget counter moves only for an accepted event, ``last_seq`` advances
    (accepted *or* budget-refused, so the stream cannot be wedged on a refused
    event), and only then is the health gate re-evaluated.
    """
    ceiling = state["budget_ceiling_mib"]
    delta = float(event["budget_delta_mib"])
    over_ceiling = ceiling is not None and state["budget_consumed_mib"] + delta > ceiling
    if over_ceiling:
        # Refused: budget and health frontier stay untouched, seq still consumed.
        _ledger_append(state, event, REASON_BUDGET_CEILING_EXCEEDED)
        state["last_seq"] = event["seq"]
        return REASON_BUDGET_CEILING_EXCEEDED

    _record_seen(state, event["event_id"])
    state["budget_consumed_mib"] = state["budget_consumed_mib"] + delta
    state["applied_event_ids"].append(event["event_id"])
    state["last_seq"] = event["seq"]
    state["last_applied_observed_at"] = event["observed_at"]
    state["health"] = _evaluate_health(state["health"], event["telemetry"], event["event_id"])
    return None


# ---------------------------------------------------------------------------
# Event-stream entry points.
# ---------------------------------------------------------------------------
def apply_event(state: Any, event: Any) -> tuple:
    """Apply one health event to ``state``; returns ``(outcome, next_state)``.

    Decision order (deterministic, fail-closed):

    1. structural validation -> typed :class:`RecoveryInputError`;
    2. ``event_id`` already seen -> :data:`OUTCOME_DUPLICATE` and the **original**
       state object (pure no-op: budget not double-counted, release not repeated);
    3. ``seq <= last_seq`` -> :data:`OUTCOME_OUT_OF_ORDER` rejected + ledger
       (budget frontier untouched);
    4. ``seq > last_seq + 1`` -> buffer, or reject when ``max_pending`` is
       reached (:data:`OUTCOME_GAP_BUFFERED` / :data:`OUTCOME_REJECTED`);
    5. ``seq == last_seq + 1`` -> commit, then reconcile every consecutive
       buffered event in ``seq`` order.
    """
    base = _require_state(state)
    ev = _normalize_event(event)

    if ev["event_id"] in base["seen_event_ids"]:
        return (
            _outcome(
                OUTCOME_DUPLICATE, REASON_DUPLICATE_HEALTH_EVENT,
                "event_id already committed; replay ignored without side effects",
                state=base, event=ev,
            ),
            state,
        )

    nxt = copy.deepcopy(base)
    seq = ev["seq"]

    if seq <= nxt["last_seq"]:
        _ledger_append(nxt, ev, REASON_OUT_OF_ORDER_HEALTH_EVENT)
        return (
            _outcome(
                OUTCOME_OUT_OF_ORDER, REASON_OUT_OF_ORDER_HEALTH_EVENT,
                f"seq {seq} is at or below committed watermark {nxt['last_seq']}; "
                "budget frontier left untouched",
                state=nxt, event=ev,
            ),
            nxt,
        )

    if seq > nxt["last_seq"] + 1:
        if len(nxt["pending"]) >= nxt["max_pending"]:
            _ledger_append(nxt, ev, REASON_PENDING_LIMIT_EXCEEDED)
            return (
                _outcome(
                    OUTCOME_REJECTED, REASON_PENDING_LIMIT_EXCEEDED,
                    f"reconciliation buffer is full ({nxt['max_pending']} pending); "
                    "out-of-order event refused, budget frontier left untouched",
                    state=nxt, event=ev,
                ),
                nxt,
            )
        _record_seen(nxt, ev["event_id"])
        bisect.insort(nxt["pending"], ev, key=lambda item: (item["seq"], item["event_id"]))
        return (
            _outcome(
                OUTCOME_GAP_BUFFERED, None,
                f"seq {ev['seq']} waits for gap {nxt['last_seq'] + 1}; "
                "budget deferred until reconciliation",
                state=nxt, event=ev,
            ),
            nxt,
        )

    # In-order: commit the head event, then reconcile the buffered chain.
    reconciled: list[str] = []
    head_reason = _commit_event(nxt, ev)
    while nxt["pending"] and nxt["pending"][0]["seq"] == nxt["last_seq"] + 1:
        buffered = nxt["pending"].pop(0)
        drained_reason = _commit_event(nxt, buffered)
        if drained_reason is None:
            reconciled.append(buffered["event_id"])

    if head_reason is not None:
        return (
            _outcome(
                OUTCOME_REJECTED, head_reason,
                "in-order event refused at the budget ceiling; "
                "budget frontier left untouched",
                state=nxt, event=ev, reconciled=reconciled,
            ),
            nxt,
        )
    return (
        _outcome(
            OUTCOME_APPLIED, None,
            "health event committed in seq order"
            + (f"; reconciled {len(reconciled)} buffered event(s)" if reconciled else ""),
            state=nxt, event=ev, reconciled=reconciled,
        ),
        nxt,
    )


def apply_events(state: Any, events: Any) -> tuple:
    """Apply an iterable of events in order; returns ``(outcomes, next_state)``.

    Typed input refusals propagate from :func:`apply_event`; the partial state
    built up to the refusing event is discarded (nothing is committed
    half-way by this convenience wrapper).
    """
    base = _require_state(state)
    if isinstance(events, (str, bytes)) or not isinstance(events, (list, tuple)):
        raise RecoveryInputError(ERROR_INVALID_EVENT, "events must be a list or tuple of health events")
    outcomes = []
    current = base
    for event in events:
        outcome, current = apply_event(current, event)
        outcomes.append(outcome)
    return outcomes, current


# ---------------------------------------------------------------------------
# Release authorization (fail-closed, idempotent, REUSE of the integration layer).
# ---------------------------------------------------------------------------
def authorize_release(
    state: Any,
    *,
    action_id: str = "release-action",
    at: float | None = None,
    manifest: Any = None,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    guard_report: Any = None,
) -> tuple:
    """Authorize the release action exactly once; returns ``(outcome, next_state)``.

    Fail-closed order (every denial returns the **original** state object, so
    the ``release`` record cannot be mutated by a denied attempt):

    1. already authorized -> :data:`OUTCOME_RELEASE_IDEMPOTENT` (the executed
       action is never repeated);
    2. health gate not ``HEALTHY`` (never evaluated, missing/degraded/tampered
       telemetry, or latched) -> :data:`OUTCOME_RELEASE_DENIED` with the exact
       health reason -- missing telemetry can never authorize release;
    3. optional REUSE: ``v27_integrate_context_health_release`` composed
       readiness must be ready, else deny with its ``blocking_reasons``;
    4. authorize: ``release.execution_count`` becomes 1 and, when integrated,
       the report's ``integration_sha256`` is bound into the record.
    """
    base = _require_state(state)
    _require_str(action_id, "action_id", ERROR_INVALID_EVENT)
    _finite_number(at, "at", ERROR_INVALID_EVENT, allow_none=True)

    release = base["release"]
    if release["authorized"]:
        return (
            _outcome(
                OUTCOME_RELEASE_IDEMPOTENT, REASON_RELEASE_ALREADY_AUTHORIZED,
                "release action already executed; repeat authorization refused",
                state=base,
            ),
            state,
        )

    health = base["health"]
    if health["status"] != HEALTH_HEALTHY:
        reason = health["reason"] or REASON_HEALTH_NOT_EVALUATED
        if health["latched"]:
            reason = REASON_FAIL_CLOSED_LATCHED
        return (
            _outcome(
                OUTCOME_RELEASE_DENIED, reason,
                "health gate is not HEALTHY: missing or degraded telemetry cannot "
                "authorize release",
                state=base,
            ),
            state,
        )

    integration_sha: str | None = None
    blocking: list[str] = []
    if manifest is not None:
        report = integ.integrate_release_readiness(
            manifest,
            frontier_report=frontier_report,
            health_snapshot=health_snapshot,
            guard_report=guard_report,
        )
        if not integ.is_release_ready(report):
            return (
                _outcome(
                    OUTCOME_RELEASE_DENIED, REASON_RELEASE_INTEGRATION_DENIED,
                    "context-health release integration is not ready",
                    state=base, blocking_reasons=list(report.get("blocking_reasons", [])),
                ),
                state,
            )
        integration_sha = report["integration_sha256"]

    nxt = copy.deepcopy(base)
    nxt["release"] = {
        "authorized": True,
        "action_id": action_id,
        "authorized_at": at,
        "execution_count": 1,
        "integration_sha256": integration_sha,
    }
    return (
        _outcome(
            OUTCOME_RELEASE_AUTHORIZED, None,
            "health gate healthy"
            + (" and release integration ready" if integration_sha else "")
            + "; release action executed exactly once",
            state=nxt,
        ),
        nxt,
    )


# ---------------------------------------------------------------------------
# Checkpoint / restart recovery (hash-sealed, idempotent).
# ---------------------------------------------------------------------------
def checkpoint_state(state: Any) -> dict:
    """Seal ``state`` into a canonical checkpoint dict (hash over its payload).

    The checkpoint is a pure in-memory dict: nothing is written anywhere by
    this module. Any later mutation of the sealed payload is detected by
    :func:`resume_state`.
    """
    base = _require_state(state)
    checkpoint = {
        "schema": CHECKPOINT_SCHEMA,
        "run_id": base["run_id"],
        "state": copy.deepcopy(base),
    }
    checkpoint["checkpoint_sha256"] = checkpoint_hash(checkpoint)
    return checkpoint


def checkpoint_hash(checkpoint: Mapping) -> str:
    """SHA-256 over the canonical checkpoint payload (hash field excluded)."""
    payload = {k: v for k, v in checkpoint.items() if k != "checkpoint_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def resume_state(checkpoint: Any) -> dict:
    """Resume from a committed checkpoint; verified, typed, deterministic.

    A missing/mismatched schema, a missing ``checkpoint_sha256`` or a payload
    mutated after commit raises :class:`RecoveryInputError` (restart recovery
    never trusts a torn or edited checkpoint).
    """
    ckpt = _require_mapping(checkpoint, ERROR_INVALID_CHECKPOINT, "checkpoint must be a mapping")
    if ckpt.get("schema") != CHECKPOINT_SCHEMA:
        raise RecoveryInputError(
            ERROR_INVALID_CHECKPOINT, f"unexpected checkpoint schema: {ckpt.get('schema')!r}"
        )
    receipt = ckpt.get("checkpoint_sha256")
    if not isinstance(receipt, str) or not receipt:
        raise RecoveryInputError(ERROR_INVALID_CHECKPOINT, "checkpoint carries no checkpoint_sha256")
    try:
        recomputed = checkpoint_hash(ckpt)
    except (TypeError, ValueError) as err:
        raise RecoveryInputError(
            ERROR_INVALID_CHECKPOINT, f"checkpoint is not canonically representable: {err}"
        ) from err
    if receipt != recomputed:
        raise RecoveryInputError(
            REASON_CHECKPOINT_HASH_MISMATCH,
            "checkpoint payload does not match its committed receipt",
        )
    state = _require_state(ckpt.get("state"))
    return copy.deepcopy(dict(state))


# ---------------------------------------------------------------------------
# Reporting helpers.
# ---------------------------------------------------------------------------
def state_hash(state: Any) -> str:
    """Deterministic SHA-256 binding of a validated recovery state."""
    base = _require_state(state)
    return digest(canonical(base).encode("utf-8"))


def is_fail_closed(state: Any) -> bool:
    """True when the health gate cannot currently pass."""
    return _require_state(state)["health"]["status"] == HEALTH_FAIL_CLOSED


def is_authorized(state: Any) -> bool:
    """True only once the release action has executed exactly once."""
    return bool(_require_state(state)["release"]["authorized"])


def export_json(state: Any) -> str:
    """Canonical, NaN-free, reproducible JSON export of a recovery state."""
    return canonical(_require_state(state))


__all__ = [
    "SCHEMA",
    "CHECKPOINT_SCHEMA",
    "SOURCE_REFS",
    "HEALTH_FAIL_CLOSED",
    "HEALTH_HEALTHY",
    "DEFAULT_MAX_ATTEMPTS",
    "DEFAULT_MAX_PENDING",
    "OUTCOMES",
    "OUTCOME_APPLIED",
    "OUTCOME_GAP_BUFFERED",
    "OUTCOME_DUPLICATE",
    "OUTCOME_OUT_OF_ORDER",
    "OUTCOME_REJECTED",
    "OUTCOME_RELEASE_AUTHORIZED",
    "OUTCOME_RELEASE_IDEMPOTENT",
    "OUTCOME_RELEASE_DENIED",
    "REASON_HEALTH_MISSING",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_TIER_BREACH",
    "REASON_HEALTH_TIER_UNKNOWN",
    "REASON_HEALTH_NOT_EVALUATED",
    "REASON_FAIL_CLOSED_LATCHED",
    "REASON_DUPLICATE_HEALTH_EVENT",
    "REASON_OUT_OF_ORDER_HEALTH_EVENT",
    "REASON_PENDING_LIMIT_EXCEEDED",
    "REASON_BUDGET_CEILING_EXCEEDED",
    "REASON_RELEASE_ALREADY_AUTHORIZED",
    "REASON_RELEASE_INTEGRATION_DENIED",
    "REASON_MISSING_TELEMETRY_RECEIPT",
    "REASON_TELEMETRY_RECEIPT_MISMATCH",
    "REASON_CHECKPOINT_HASH_MISMATCH",
    "ERROR_INVALID_EVENT",
    "ERROR_INVALID_STATE",
    "ERROR_INVALID_CONFIG",
    "ERROR_INVALID_CHECKPOINT",
    "RecoveryInputError",
    "initial_state",
    "apply_event",
    "apply_events",
    "authorize_release",
    "reset_fail_latch",
    "checkpoint_state",
    "checkpoint_hash",
    "resume_state",
    "state_hash",
    "is_fail_closed",
    "is_authorized",
    "export_json",
    "canonical",
    "digest",
]
