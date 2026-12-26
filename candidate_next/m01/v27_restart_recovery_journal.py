"""V27 restart recovery journal and idempotent resume (M01) -- pure local, DEV candidate.

Records a caller-owned telemetry state plus its ordered event tail as one
checksum-bound journal record, and restores it after a restart **exactly once**:
re-running recovery on the same journal never changes the restored state and
never re-introduces an event that is already known.

Acceptance mapping (SFD V27-AI-M01-RESTART-RECOVERY-JOURNAL-496df685):

* **"Recover telemetry state after restart without duplicate events"** --
  :func:`recover` with no ``current`` state returns ``status == RESUMED``,
  ``state`` equal to the journalled telemetry payload (e.g. a
  :func:`v27_host_health_telemetry.build_snapshot` result, still accepted by
  ``is_heartbeat_ok``) and ``events`` de-duplicated by event ``id``.
* **"Ensure repeated restart recovery attempts are idempotent"** -- recovery is
  a pure function: the same journal and injected ``now`` yield a byte-identical
  result bound by ``recovery_sha256``; a further attempt whose ``current`` is a
  previous result keeps the identical ``state`` and ``events`` (``PRESERVED``,
  nothing grows).
* **"Validate recovery journal checksum before resuming work"** --
  :func:`verify_journal` / :func:`recover` recompute the SHA-256 over the
  canonical journal payload and raise :class:`RecoveryError` with
  ``CHECKSUM_MISMATCH`` on any tamper, before a state can be produced.
* **"Do not resume when journal epoch is missing"** -- a journal without a
  non-negative integer ``epoch`` raises ``MISSING_EPOCH``: no result, no
  resume. The epoch is required structure, so it is checked *before* the
  integrity binding; a journal with an epoch but a broken binding is refused as
  ``CHECKSUM_MISMATCH``. Both paths refuse before any state exists.
* **"Do not overwrite healthy state with stale recovery data"** -- an
  older-generation journal is discarded wholesale (``STALE_JOURNAL``) and a
  same-generation journal never replaces a healthy current state
  (``HEALTHY_STATE_PRESERVED``); both return ``status == PRESERVED`` with
  ``applied is False`` and leave the caller's ``current`` record untouched.
* **"Do not duplicate events when recovery is retried"** -- events merge by
  ``id``: an identical retry collapses (counted in
  ``duplicate_events_removed``), while the same ``id`` reused with different
  content raises ``CONFLICTING_EVENT``.

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, a deterministic function of the caller-supplied ``journal`` /
  ``current`` records and the explicitly injected clock ``now``. No I/O, no
  network, no subprocess, no filesystem write, no production mutation, no
  secrets: persistence and the decision to honour a refusal stay with the
  caller.
* Fail-closed validation order (documented and tested): journal structure ->
  ``epoch`` presence -> ``checksum`` -> event identity / generation decision ->
  merge. Every untrusted path raises the typed :class:`RecoveryError` with a
  stable ``reason``, or returns an explicit ``PRESERVED`` guard result, *before*
  any state is resumed.
* Deterministic output bound to ``recovery_sha256`` over a canonical JSON
  projection, with the same canonical/SHA-256 semantics as ``jarvis.core`` and
  as the integration targets :mod:`v27_host_health_telemetry` /
  :mod:`v27_m01_context_health_release_readiness` (whose read-only payloads this
  module consumes and re-emits unchanged).

References: PRODUCT:F03, PRODUCT:F04 (SFD refs of this criterion). This is a
DEV candidate only: not product-qualified and NOT iPhone / native
qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.restart_recovery_journal/1"
RESULT_SCHEMA = "jarvis.restart_recovery/1"

SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F04")

STATUS_RESUMED = "RESUMED"
STATUS_PRESERVED = "PRESERVED"
STATUSES = (STATUS_RESUMED, STATUS_PRESERVED)

HEALTH_HEALTHY = "HEALTHY"
HEALTH_DEGRADED = "DEGRADED"
HEALTH_UNKNOWN = "UNKNOWN"
HEALTHS = (HEALTH_HEALTHY, HEALTH_DEGRADED, HEALTH_UNKNOWN)

EVENT_ID = "id"

# Stable refusal reasons (raised: RecoveryError.reason).
REASON_INVALID_ARGUMENT = "INVALID_ARGUMENT"
REASON_INVALID_JOURNAL = "INVALID_JOURNAL"
REASON_MISSING_EPOCH = "MISSING_EPOCH"
REASON_INVALID_EPOCH = "INVALID_EPOCH"
REASON_MISSING_CHECKSUM = "MISSING_CHECKSUM"
REASON_CHECKSUM_MISMATCH = "CHECKSUM_MISMATCH"
REASON_INVALID_EVENT = "INVALID_EVENT"
REASON_CONFLICTING_EVENT = "CONFLICTING_EVENT"
REASON_INVALID_CURRENT = "INVALID_CURRENT"

# Stable guard reasons (returned in the result's ``reasons`` list, never raised:
# the current state is kept instead of being overwritten).
REASON_STALE_JOURNAL = "STALE_JOURNAL"
REASON_HEALTHY_STATE_PRESERVED = "HEALTHY_STATE_PRESERVED"

GUARD_REASONS = (REASON_STALE_JOURNAL, REASON_HEALTHY_STATE_PRESERVED)
REFUSAL_REASONS = (
    REASON_INVALID_ARGUMENT,
    REASON_INVALID_JOURNAL,
    REASON_MISSING_EPOCH,
    REASON_INVALID_EPOCH,
    REASON_MISSING_CHECKSUM,
    REASON_CHECKSUM_MISMATCH,
    REASON_INVALID_EVENT,
    REASON_CONFLICTING_EVENT,
    REASON_INVALID_CURRENT,
)

_REQUIRED = object()  # sentinel: "absent is refused" vs "absent gets a default"


class RecoveryError(ValueError):
    """Typed refusal with a stable ``reason`` for untrusted or stale input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Canonical projection and digests (same semantics as jarvis.core).
# ---------------------------------------------------------------------------
def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def journal_payload(journal: Any) -> dict:
    """Canonical projection bound by ``checksum`` (the checksum itself excluded)."""
    if not isinstance(journal, Mapping):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"recovery journal must be a mapping, got {type(journal).__name__}")
    return {k: v for k, v in journal.items() if k != "checksum"}


def journal_hash(journal: Any) -> str:
    """Exact SHA-256 of the journal payload -- reproduce to re-bind a journal."""
    payload = journal_payload(journal)
    try:
        return digest(canonical(payload).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"journal payload is not canonical JSON: {exc}") from exc


def recovery_hash(result: Any) -> str:
    """Exact SHA-256 of a recovery result (``recovery_sha256`` excluded)."""
    if not isinstance(result, Mapping):
        raise RecoveryError(REASON_INVALID_ARGUMENT,
                            f"recovery result must be a mapping, got {type(result).__name__}")
    payload = {k: v for k, v in result.items() if k != "recovery_sha256"}
    try:
        return digest(canonical(payload).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_ARGUMENT,
                            f"recovery result is not canonical JSON: {exc}") from exc


# ---------------------------------------------------------------------------
# Primitive validators.
# ---------------------------------------------------------------------------
def _require_mapping(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise RecoveryError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _finite(value: Any, reason: str, detail: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RecoveryError(reason, f"{detail} must be a finite number, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number):
        raise RecoveryError(reason, f"{detail} must be a finite number, got {value!r}")
    return number


def _check_now(now: Any) -> float:
    return _finite(now, REASON_INVALID_ARGUMENT, "now")


def _check_epoch(value: Any, *, missing_reason: str, invalid_reason: str, detail: str) -> int:
    """A generation must be a non-negative integer; ``None`` means missing."""
    if value is None:
        raise RecoveryError(missing_reason, f"{detail} is required before work can resume")
    if isinstance(value, bool) or not isinstance(value, int):
        raise RecoveryError(invalid_reason,
                            f"{detail} must be a non-negative integer, got {type(value).__name__}")
    if value < 0:
        raise RecoveryError(invalid_reason, f"{detail} must be a non-negative integer, got {value}")
    return value


def _check_health(value: Any, *, reason: str, detail: str, default: Any = _REQUIRED) -> str:
    if value is None:
        if default is _REQUIRED:
            raise RecoveryError(reason, f"{detail} is required")
        return default
    if not isinstance(value, str) or value not in HEALTHS:
        raise RecoveryError(reason,
                            f"{detail} must be one of {', '.join(HEALTHS)}, got {value!r}")
    return value


# ---------------------------------------------------------------------------
# Event identity: validate, and optionally collapse exact retries.
# ---------------------------------------------------------------------------
def _scan_events(raw: Any, *, detail: str, drop_retries: bool) -> tuple[list, int]:
    """Validate event identity; optionally drop exact retries (same id + content).

    An ``id`` reused with different content is an identity violation, not a
    retry: it raises :data:`REASON_CONFLICTING_EVENT` instead of silently
    picking one side.
    """
    if not isinstance(raw, (list, tuple)):
        raise RecoveryError(REASON_INVALID_EVENT,
                            f"{detail} events must be a list, got {type(raw).__name__}")
    seen: dict[str, str] = {}
    out: list = []
    removed = 0
    for index, event in enumerate(raw):
        if not isinstance(event, Mapping):
            raise RecoveryError(REASON_INVALID_EVENT,
                                f"{detail} event #{index} must be a mapping, got {type(event).__name__}")
        event_id = event.get(EVENT_ID)
        if not isinstance(event_id, str) or not event_id:
            raise RecoveryError(REASON_INVALID_EVENT,
                                f"{detail} event #{index} must carry a non-empty string 'id'")
        try:
            content = canonical(dict(event))
        except (TypeError, ValueError) as exc:
            raise RecoveryError(REASON_INVALID_EVENT,
                                f"{detail} event #{index} is not canonical JSON: {exc}") from exc
        if event_id in seen:
            if seen[event_id] != content:
                raise RecoveryError(REASON_CONFLICTING_EVENT,
                                    f"{detail} event id {event_id!r} is reused with different content")
            if drop_retries:
                removed += 1
                continue
        else:
            seen[event_id] = content
        out.append(dict(event))
    return out, removed


def _merge_events(*groups: tuple) -> tuple[list, int]:
    """Merge ``(events, detail)`` groups by ``id``; return (merged, removed).

    An event already present on the left is never duplicated: merging journal
    events onto a current record (or re-applying the same journal) can only
    collapse, never grow, the tail.
    """
    total = 0
    normalized: list = []
    for raw, detail in groups:
        events, _ = _scan_events(raw, detail=detail, drop_retries=True)
        normalized.extend(events)
        total += len(raw)
    merged, _ = _scan_events(normalized, detail="recovery", drop_retries=True)
    return merged, total - len(merged)


# ---------------------------------------------------------------------------
# Journal and current-record validation (fail-closed, in documented order).
# ---------------------------------------------------------------------------
def _validate_journal(journal: Any) -> dict:
    """Structure -> epoch -> checksum. Every failure raises before any resume."""
    j = _require_mapping(journal, REASON_INVALID_JOURNAL, "recovery journal must be a mapping")
    schema = j.get("schema")
    if schema != SCHEMA:
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"journal schema must be {SCHEMA!r}, got {schema!r}")
    epoch = _check_epoch(j.get("epoch"), missing_reason=REASON_MISSING_EPOCH,
                         invalid_reason=REASON_INVALID_EPOCH, detail="journal epoch")
    health = _check_health(j.get("health"), reason=REASON_INVALID_JOURNAL, detail="journal health")
    if "state" not in j or not isinstance(j["state"], Mapping):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            "journal state must be a mapping, got "
                            f"{type(j.get('state')).__name__}")
    if not isinstance(j.get("events"), list):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"journal events must be a list, got {type(j.get('events')).__name__}")
    if "observed_at" not in j:
        raise RecoveryError(REASON_INVALID_JOURNAL, "journal observed_at is required")
    observed_at = _finite(j["observed_at"], REASON_INVALID_JOURNAL, "journal observed_at")
    source = j.get("source")
    if not isinstance(source, str) or not source:
        raise RecoveryError(REASON_INVALID_JOURNAL, "journal source must be a non-empty string tag")
    if "checksum" not in j:
        raise RecoveryError(REASON_MISSING_CHECKSUM,
                            "journal carries no checksum to validate before resuming")
    checksum = j["checksum"]
    if not isinstance(checksum, str):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"journal checksum must be a string, got {type(checksum).__name__}")
    computed = journal_hash(j)
    if computed != checksum:
        raise RecoveryError(REASON_CHECKSUM_MISMATCH,
                            f"journal checksum {checksum} does not match the recomputed {computed}")
    return {
        "epoch": epoch,
        "health": health,
        "state": j["state"],
        "events": j["events"],
        "observed_at": observed_at,
        "source": source,
    }


def _validate_current(current: Any) -> dict | None:
    """Validate the caller's live state record; ``None`` means "no live state"."""
    if current is None:
        return None
    c = _require_mapping(current, REASON_INVALID_CURRENT,
                         "current state must be a mapping or None")
    epoch = _check_epoch(c.get("epoch"), missing_reason=REASON_INVALID_CURRENT,
                         invalid_reason=REASON_INVALID_CURRENT, detail="current epoch")
    health = _check_health(c.get("health"), reason=REASON_INVALID_CURRENT,
                           detail="current health", default=HEALTH_UNKNOWN)
    state = c.get("state", {})
    if not isinstance(state, Mapping):
        raise RecoveryError(REASON_INVALID_CURRENT,
                            f"current state payload must be a mapping, got {type(state).__name__}")
    try:
        canonical(dict(state))
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_CURRENT,
                            f"current state payload is not canonical JSON: {exc}") from exc
    events = c.get("events", [])
    if not isinstance(events, list):
        raise RecoveryError(REASON_INVALID_CURRENT,
                            f"current events must be a list, got {type(events).__name__}")
    return {"epoch": epoch, "health": health, "state": state, "events": events}


def _decide(journal_epoch: int, current: dict | None) -> tuple:
    """May the journalled generation replace the current one? (applied, reason)."""
    if current is None:
        return True, None
    if journal_epoch > current["epoch"]:
        return True, None
    if journal_epoch < current["epoch"]:
        return False, REASON_STALE_JOURNAL
    if current["health"] == HEALTH_HEALTHY:
        return False, REASON_HEALTHY_STATE_PRESERVED
    return True, None


# ---------------------------------------------------------------------------
# Writer side.
# ---------------------------------------------------------------------------
def build_journal(*, epoch: Any, state: Any, health: Any, now: Any, source: Any,
                   events: Any = (), observed_at: Any = None) -> dict:
    """Build one checksum-bound recovery journal record (pure, no persistence).

    ``epoch`` is the monotonic restart generation (non-negative int), ``state``
    the opaque telemetry payload to restore, ``health`` one of :data:`HEALTHS`,
    ``events`` the ordered event tail, ``now`` the injected clock and
    ``observed_at`` the write stamp (defaults to ``now``).

    Identical retries in ``events`` are **preserved** here on purpose -- they are
    the real artifact of a re-run writer, and :func:`recover` reports collapsing
    them as ``duplicate_events_removed``. An ``id`` reused with different
    content is refused at write time too (``CONFLICTING_EVENT``).

    Raises :class:`RecoveryError` for an invalid epoch/health/state/events/
    source/clock. No I/O, no network, no production mutation.
    """
    clock = _check_now(now)
    epoch = _check_epoch(epoch, missing_reason=REASON_MISSING_EPOCH,
                         invalid_reason=REASON_INVALID_EPOCH, detail="journal epoch")
    health = _check_health(health, reason=REASON_INVALID_JOURNAL, detail="journal health")
    if not isinstance(state, Mapping):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"journal state must be a mapping, got {type(state).__name__}")
    if not isinstance(source, str) or not source:
        raise RecoveryError(REASON_INVALID_ARGUMENT, "source must be a non-empty string tag")
    if isinstance(events, (str, bytes)) or not isinstance(events, (list, tuple)):
        raise RecoveryError(REASON_INVALID_JOURNAL,
                            f"events must be a list or tuple, got {type(events).__name__}")
    ordered, _ = _scan_events(events, detail="journal", drop_retries=False)
    stamp = clock if observed_at is None else _finite(
        observed_at, REASON_INVALID_ARGUMENT, "observed_at")
    journal = {
        "schema": SCHEMA,
        "epoch": epoch,
        "health": health,
        "state": dict(state),
        "events": ordered,
        "observed_at": stamp,
        "source": source,
    }
    journal["checksum"] = journal_hash(journal)
    return journal


def verify_journal(journal: Any) -> bool:
    """Validate structure, epoch and checksum; True only for an intact journal.

    Called implicitly by :func:`recover` before any state can be resumed; the
    public entry exists so a caller can validate a journal without resuming.
    """
    _validate_journal(journal)
    return True


# ---------------------------------------------------------------------------
# Recovery (restart resume) entry point.
# ---------------------------------------------------------------------------
def recover(journal: Any, *, current: Any = None, now: Any) -> dict:
    """Resume from ``journal`` after a restart -- pure, idempotent, fail-closed.

    ``current`` is the caller's live state record (``epoch``/``health``/
    ``state``/``events``) or ``None`` right after a cold start; ``now`` is the
    injected evaluation clock.

    Returns a result bound by ``recovery_sha256``:

    * ``status == RESUMED`` / ``applied is True`` -- the journalled state
      replaced the current one (or there was none); ``events`` is the merged,
      id-ordered tail with exact retries collapsed.
    * ``status == PRESERVED`` / ``applied is False`` -- the current state is
      authoritative and untouched. ``reasons`` carries ``STALE_JOURNAL`` (the
      whole journal, events included, is discarded) or
      ``HEALTHY_STATE_PRESERVED`` (same generation over a healthy state: state
      kept, the journal's still-new events merged once). ``resumed`` is then
      ``True`` only for a healthy retained state.

    Raises :class:`RecoveryError` (never a result) for a missing ``epoch``,
    an unverifiable ``checksum``, an identity-conflicting or malformed event, or
    a malformed record -- i.e. no state is ever produced from input that cannot
    be trusted.
    """
    clock = _check_now(now)
    j = _validate_journal(journal)
    c = _validate_current(current)
    applied, guard = _decide(j["epoch"], c)

    current_events = [] if c is None else c["events"]
    if applied:
        events, removed = _merge_events((current_events, "current"),
                                        (j["events"], "journal"))
        state, health, epoch = dict(j["state"]), j["health"], j["epoch"]
        status, reasons = STATUS_RESUMED, []
    elif guard == REASON_HEALTHY_STATE_PRESERVED:
        # Same generation over a healthy state: never overwrite the state, but
        # the journal's events are still fresh facts -- merge them exactly once.
        events, removed = _merge_events((current_events, "current"),
                                        (j["events"], "journal"))
        state = dict(c["state"])
        health, epoch = c["health"], c["epoch"]
        status, reasons = STATUS_PRESERVED, [guard]
    else:
        # STALE_JOURNAL: an older generation is superseded wholesale -- neither
        # its state nor its events may touch the current record.
        events, removed = _merge_events((current_events, "current"))
        state = dict(c["state"])
        health, epoch = c["health"], c["epoch"]
        status, reasons = STATUS_PRESERVED, [guard]

    result = {
        "schema": RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "applied": applied,
        "resumed": applied or health == HEALTH_HEALTHY,
        "epoch": epoch,
        "health": health,
        "state": state,
        "events": events,
        "duplicate_events_removed": removed,
        "reasons": reasons,
        "journal_epoch": j["epoch"],
        "journal_observed_at": j["observed_at"],
        "journal_source": j["source"],
        "recovered_at": clock,
    }
    try:
        canonical(result)  # fail closed on any unrepresentable value
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_ARGUMENT,
                            f"recovery result is not canonical JSON: {exc}") from exc
    result["recovery_sha256"] = recovery_hash(result)
    return result


def is_resumable(result: Any) -> bool:
    """True only for a result that established a state work may resume from."""
    return isinstance(result, Mapping) and result.get("resumed") is True


def export_json(result: Any) -> str:
    """Canonical, reproducible JSON export of a recovery result."""
    return canonical(result)


__all__ = [
    "SCHEMA",
    "RESULT_SCHEMA",
    "SOURCE_REFS",
    "STATUS_RESUMED",
    "STATUS_PRESERVED",
    "STATUSES",
    "HEALTH_HEALTHY",
    "HEALTH_DEGRADED",
    "HEALTH_UNKNOWN",
    "HEALTHS",
    "EVENT_ID",
    "REASON_INVALID_ARGUMENT",
    "REASON_INVALID_JOURNAL",
    "REASON_MISSING_EPOCH",
    "REASON_INVALID_EPOCH",
    "REASON_MISSING_CHECKSUM",
    "REASON_CHECKSUM_MISMATCH",
    "REASON_INVALID_EVENT",
    "REASON_CONFLICTING_EVENT",
    "REASON_INVALID_CURRENT",
    "REASON_STALE_JOURNAL",
    "REASON_HEALTHY_STATE_PRESERVED",
    "GUARD_REASONS",
    "REFUSAL_REASONS",
    "RecoveryError",
    "canonical",
    "digest",
    "journal_payload",
    "journal_hash",
    "recovery_hash",
    "build_journal",
    "verify_journal",
    "recover",
    "is_resumable",
    "export_json",
]
