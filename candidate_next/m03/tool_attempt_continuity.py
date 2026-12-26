"""B77/M03 DEV candidate -- pure tool-attempt transition validator.

Scope (controller ``negative.json`` B77-M03-TOOL-ATTEMPT-CONTINUITY,
``DEV_CANDIDATE_ONLY``): validate the continuity of one *tool attempt* -- one
dispatch of one tool for one job -- from proposal to a recorded outcome, under
exactly one authoritative job receipt.

This is a pure in-memory decision module: no scheduler, no tool call, no I/O,
no clock, no provider, no network, no permission and no authority is created
or implied here.  The controller alone selects the admitted model and budget
and must pass them explicitly on every dispatch ("no authority implicit").

States
------
``PROPOSED`` --send--> ``LOCAL_PROCESSING`` --complete--> ``TERMINAL``
``PROPOSED`` --withdraw--> ``WITHDRAWN``
``PROPOSED`` | ``LOCAL_PROCESSING`` --mark_unknown--> ``UNKNOWN``

``TERMINAL``, ``UNKNOWN`` and ``WITHDRAWN`` are absorbing.  There is no replay
path in this validator: ``resend`` is always refused, and an attempt whose
continuity is ``UNKNOWN`` is never resent (``RESEND_UNKNOWN_REFUSED`` --
"aucun rejeu automatique", outcome ambiguous at send/reception).  The
sanctioned recovery is a *new* attempt id linked to its predecessor through
``retry_of`` once the predecessor is no longer in flight (no double effect).

Immutable binding
-----------------
``job_id``/``mission_id``/``attempt_id``/``source_sha256``/``retry_of`` are
fixed at registration: a conflicting re-registration is refused
(``IMMUTABLE_ID_CONFLICT``) and a readback claim that rewrites them is
refused (``IMMUTABLE_ID_MISMATCH``).  The authority scope and its revision are
frozen too: a transition or a claim presented with a superseded or foreign
scope is refused (``STALE_SCOPE``).

Readback
--------
``readback`` returns the continuity record of one attempt (identity, state,
send count, digests, reasons, transition history).  It is deliberately not
the B26 whole-answer readback -- no answer text -- and not the B72 mission
result -- no mission outcome.  An optional ``claim`` is checked against the
record, so a resuming consumer can prove what it believes happened instead of
quietly rewriting history.

Terminal consistency
--------------------
A terminal record must match the attempt it belongs to: its frozen source
digest and its recorded outcome/result digest.  Conflicting or unsupported
terminal claims are refused (``MISMATCHED_TERMINAL``); an identical repeat is
a no-op (``NO_CHANGE_REQUIRED``).

Every refusal carries an exact stable code (``str(exc)`` is exactly the code,
``exc.detail`` is diagnostic only) so callers and tests can match byte for
byte.  Every public operation appends exactly one entry to the audit log.
"""

from __future__ import annotations

from dataclasses import dataclass
import functools
import hashlib
import json
from typing import Any, Callable, Mapping

SCHEMA = "B77-M03-TOOL-ATTEMPT-CONTINUITY/1"

# States -------------------------------------------------------------------
PROPOSED = "PROPOSED"
LOCAL_PROCESSING = "LOCAL_PROCESSING"
TERMINAL = "TERMINAL"
UNKNOWN = "UNKNOWN"
WITHDRAWN = "WITHDRAWN"
STATES = (PROPOSED, LOCAL_PROCESSING, TERMINAL, UNKNOWN, WITHDRAWN)
ABSORBING_STATES = (TERMINAL, UNKNOWN, WITHDRAWN)

# Terminal outcomes --------------------------------------------------------
DONE = "DONE"
FAILED = "FAILED"
REFUSED = "REFUSED"
TERMINAL_OUTCOMES = (DONE, FAILED, REFUSED)

# Actions ------------------------------------------------------------------
REGISTER = "register"
SEND = "send"
RESEND = "resend"
WITHDRAW = "withdraw"
MARK_UNKNOWN = "mark_unknown"
COMPLETE = "complete"
READBACK = "readback"
SUPERSEDE = "supersede"

# The whole admitted state machine (state, action) -> state.
TRANSITIONS = {
    (PROPOSED, SEND): LOCAL_PROCESSING,
    (PROPOSED, WITHDRAW): WITHDRAWN,
    (PROPOSED, MARK_UNKNOWN): UNKNOWN,
    (LOCAL_PROCESSING, COMPLETE): TERMINAL,
    (LOCAL_PROCESSING, MARK_UNKNOWN): UNKNOWN,
}

# Returned statuses --------------------------------------------------------
STATUS_NO_CHANGE = "NO_CHANGE_REQUIRED"
STATUS_READBACK = "READBACK"
STATUS_SUPERSEDED = "SUPERSEDED"

# Audit log results --------------------------------------------------------
RESULT_APPLIED = "APPLIED"
RESULT_NO_CHANGE = "NO_CHANGE_REQUIRED"
RESULT_REFUSED = "REFUSED"
RESULT_READBACK = "READBACK"

# Refusal codes (exact strings) -------------------------------------------
IDENTITY_REQUIRED = "IDENTITY_REQUIRED"
DIGEST_FORMAT = "DIGEST_FORMAT"
AUTHORITY_NOT_EXPLICIT = "AUTHORITY_NOT_EXPLICIT"
MODEL_NOT_ADMITTED = "MODEL_NOT_ADMITTED"
BUDGET_NOT_ADMITTED = "BUDGET_NOT_ADMITTED"
RECEIPT_DRIFT = "RECEIPT_DRIFT"
MISSION_NOT_ADMITTED = "MISSION_NOT_ADMITTED"
IMMUTABLE_ID_CONFLICT = "IMMUTABLE_ID_CONFLICT"
IMMUTABLE_ID_MISMATCH = "IMMUTABLE_ID_MISMATCH"
STALE_SCOPE = "STALE_SCOPE"
ATTEMPT_NOT_REGISTERED = "ATTEMPT_NOT_REGISTERED"
REASON_REQUIRED = "REASON_REQUIRED"
TRANSITION_REFUSED = "TRANSITION_REFUSED"
TERMINAL_WITHOUT_SEND_REFUSED = "TERMINAL_WITHOUT_SEND_REFUSED"
TERMINAL_OUTCOME_REFUSED = "TERMINAL_OUTCOME_REFUSED"
MISMATCHED_TERMINAL = "MISMATCHED_TERMINAL"
UNKNOWN_UNRESOLVABLE = "UNKNOWN_UNRESOLVABLE"
RESEND_NOT_SENT_REFUSED = "RESEND_NOT_SENT_REFUSED"
RESEND_IN_FLIGHT_REFUSED = "RESEND_IN_FLIGHT_REFUSED"
RESEND_TERMINAL_REFUSED = "RESEND_TERMINAL_REFUSED"
RESEND_UNKNOWN_REFUSED = "RESEND_UNKNOWN_REFUSED"
RESEND_WITHDRAWN_REFUSED = "RESEND_WITHDRAWN_REFUSED"
RETRY_CHAIN_INVALID = "RETRY_CHAIN_INVALID"
RETRY_IN_FLIGHT_REFUSED = "RETRY_IN_FLIGHT_REFUSED"
RETRY_ALREADY_LINKED = "RETRY_ALREADY_LINKED"
CLAIM_FIELD_UNKNOWN = "CLAIM_FIELD_UNKNOWN"
READBACK_MISMATCH = "READBACK_MISMATCH"

REFUSAL_CODES = tuple(sorted({
    IDENTITY_REQUIRED, DIGEST_FORMAT, AUTHORITY_NOT_EXPLICIT, MODEL_NOT_ADMITTED,
    BUDGET_NOT_ADMITTED, RECEIPT_DRIFT, MISSION_NOT_ADMITTED, IMMUTABLE_ID_CONFLICT,
    IMMUTABLE_ID_MISMATCH, STALE_SCOPE, ATTEMPT_NOT_REGISTERED, REASON_REQUIRED,
    TRANSITION_REFUSED, TERMINAL_WITHOUT_SEND_REFUSED, TERMINAL_OUTCOME_REFUSED,
    MISMATCHED_TERMINAL, UNKNOWN_UNRESOLVABLE, RESEND_NOT_SENT_REFUSED,
    RESEND_IN_FLIGHT_REFUSED, RESEND_TERMINAL_REFUSED, RESEND_UNKNOWN_REFUSED,
    RESEND_WITHDRAWN_REFUSED, RETRY_CHAIN_INVALID, RETRY_IN_FLIGHT_REFUSED,
    RETRY_ALREADY_LINKED, CLAIM_FIELD_UNKNOWN, READBACK_MISMATCH,
}))

# What a resend would get right now in each state: there is no valid replay.
RESEND_REFUSAL = {
    PROPOSED: RESEND_NOT_SENT_REFUSED,
    LOCAL_PROCESSING: RESEND_IN_FLIGHT_REFUSED,
    TERMINAL: RESEND_TERMINAL_REFUSED,
    UNKNOWN: RESEND_UNKNOWN_REFUSED,
    WITHDRAWN: RESEND_WITHDRAWN_REFUSED,
}

RECEIPT_FIELDS = (
    "job_id", "mission_id", "scope", "scope_revision",
    "admitted_model", "admitted_budget", "source_sha256",
)

# Readback shape: continuity metadata only (not an answer, not a mission result).
SNAPSHOT_KEYS = (
    "attempt_id", "job_id", "mission_id", "retry_of", "schema", "scope",
    "scope_revision", "send_count", "source_sha256", "state", "terminal",
    "transitions", "unknown_reason", "withdrawn_reason", "resend_refusal_code",
)
CLAIM_FIELDS = frozenset(SNAPSHOT_KEYS) - {"schema", "transitions"}
BINDING_FIELDS = ("job_id", "mission_id", "attempt_id", "retry_of", "source_sha256")


def canonical(value: Any) -> str:
    """Canonical JSON, byte-compatible with ``jarvis.core.canonical``."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest, byte-compatible with ``jarvis.core.digest``."""
    return hashlib.sha256(data).hexdigest()


def hex64(value: Any) -> bool:
    """True only for a canonical lowercase SHA-256 hex digest."""
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


class Refusal(RuntimeError):
    """A refusal whose ``str()`` is exactly its stable code."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(code)


def _text(value: Any, maximum: int = 256) -> bool:
    return type(value) is str and 1 <= len(value) <= maximum


def _identifier(value: Any) -> bool:
    """Opaque, bounded, path-free identity (no traversal, no separator)."""
    if type(value) is not str or not 1 <= len(value) <= 128:
        return False
    return all(c.isascii() and (c.isalnum() or c in "._-") for c in value)


@dataclass(frozen=True)
class JobReceipt:
    """Authoritative job admission: the only source of authority in this module.

    ``admitted_model`` and ``admitted_budget`` are explicit fields on purpose:
    nothing selects them implicitly, and ``supersede`` never inherits them.
    ``receipt_sha256`` self-digests the admission payload so a tampered
    receipt is refused instead of silently widening authority.
    """

    job_id: str
    mission_id: str
    scope: str
    scope_revision: int
    admitted_model: str
    admitted_budget: str
    source_sha256: str
    receipt_sha256: str

    @classmethod
    def admit(cls, *, job_id: Any, mission_id: Any, scope: Any, scope_revision: Any,
              admitted_model: Any = None, admitted_budget: Any = None,
              source_sha256: Any = None) -> "JobReceipt":
        if not (_identifier(job_id) and _identifier(mission_id)):
            raise Refusal(IDENTITY_REQUIRED, "job_id/mission_id must be opaque identifiers")
        if not _text(scope):
            raise Refusal(IDENTITY_REQUIRED, "scope must be 1..256 characters")
        if type(scope_revision) is not int or scope_revision < 1:
            raise Refusal(STALE_SCOPE, "scope_revision must be a positive int")
        if not (_text(admitted_model) and _text(admitted_budget)):
            raise Refusal(AUTHORITY_NOT_EXPLICIT, "model and budget are selected explicitly or not at all")
        if not hex64(source_sha256):
            raise Refusal(DIGEST_FORMAT, "source_sha256 must be a lowercase sha256 hex digest")
        fields = dict(zip(RECEIPT_FIELDS, (job_id, mission_id, scope, scope_revision,
                                           admitted_model, admitted_budget, source_sha256)))
        return cls(receipt_sha256=digest(canonical(fields).encode()), **fields)

    def payload(self) -> dict:
        return {name: getattr(self, name) for name in RECEIPT_FIELDS}

    def verify(self) -> None:
        """Refuse any receipt whose self-digest no longer matches its fields."""
        if not hex64(self.receipt_sha256) or self.receipt_sha256 != digest(canonical(self.payload()).encode()):
            raise Refusal(RECEIPT_DRIFT, "receipt self-digest does not match its fields")


class _Record:
    """Mutable bookkeeping for one attempt; its binding fields never change."""

    __slots__ = ("mission_id", "attempt_id", "source_sha256", "retry_of", "scope",
                 "scope_revision", "state", "send_count", "terminal", "unknown_reason",
                 "withdrawn_reason", "used_model", "used_budget")

    def __init__(self, *, mission_id: str, attempt_id: str, source_sha256: str,
                 retry_of: str | None, scope: str, scope_revision: int) -> None:
        self.mission_id = mission_id
        self.attempt_id = attempt_id
        self.source_sha256 = source_sha256
        self.retry_of = retry_of
        self.scope = scope
        self.scope_revision = scope_revision
        self.state = PROPOSED
        self.send_count = 0
        self.terminal = None
        self.unknown_reason = None
        self.withdrawn_reason = None
        self.used_model = None
        self.used_budget = None

    def binding(self) -> tuple:
        return (self.mission_id, self.source_sha256, self.retry_of, self.scope, self.scope_revision)


def _audited(action: str) -> Callable:
    """Append exactly one audit entry per public call, success or refusal."""

    def decorate(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(self: "ToolAttemptContinuity", *args: Any, **kwargs: Any) -> Any:
            attempt_id = kwargs.get("attempt_id")
            if attempt_id is None and args and type(args[0]) is str:
                attempt_id = args[0]
            before = self._state_of(attempt_id)
            try:
                result = fn(self, *args, **kwargs)
            except Refusal as exc:
                self._append(action, attempt_id, before, before, RESULT_REFUSED, exc.code)
                raise
            after = self._state_of(attempt_id)
            if action == READBACK:
                outcome = RESULT_READBACK
            elif result.get("status") == STATUS_NO_CHANGE:
                outcome = RESULT_NO_CHANGE
            else:
                outcome = RESULT_APPLIED
            self._append(action, attempt_id, before, after, outcome, None)
            return result

        return wrapper

    return decorate


class ToolAttemptContinuity:
    """Ledger of tool attempts under one authoritative job receipt.

    Pure validator: it records decisions and refusals, it never dispatches a
    tool, never schedules and never calls out of process.
    """

    def __init__(self, receipt: JobReceipt) -> None:
        receipt.verify()
        self._receipt = receipt
        self._records: dict = {}
        self._successors: dict = {}
        self._log: list = []
        self._seq = 0

    # -- authority ---------------------------------------------------------
    @property
    def receipt(self) -> JobReceipt:
        return self._receipt

    @_audited(SUPERSEDE)
    def supersede(self, receipt: JobReceipt) -> dict:
        """Adopt the next authority revision.  Nothing is inherited implicitly."""
        receipt.verify()
        if receipt.job_id != self._receipt.job_id or receipt.mission_id != self._receipt.mission_id:
            raise Refusal(IMMUTABLE_ID_CONFLICT, "job_id/mission_id binding cannot move")
        if type(receipt.scope_revision) is not int or receipt.scope_revision != self._receipt.scope_revision + 1:
            raise Refusal(STALE_SCOPE, "supersession must advance by exactly one revision")
        self._receipt = receipt
        return {"status": STATUS_SUPERSEDED, "job_id": receipt.job_id,
                "scope": receipt.scope, "scope_revision": receipt.scope_revision}

    def _check_scope(self, scope: Any, scope_revision: Any) -> None:
        if (scope != self._receipt.scope or scope_revision != self._receipt.scope_revision
                or type(scope_revision) is not int):
            raise Refusal(STALE_SCOPE, "presented scope is not the current authoritative scope")

    def _check_bound(self, record: _Record) -> None:
        if record.scope != self._receipt.scope or record.scope_revision != self._receipt.scope_revision:
            raise Refusal(STALE_SCOPE, "attempt is bound to a superseded scope")

    def _check_authority(self, model: Any, budget: Any) -> None:
        if not (_text(model) and _text(budget)):
            raise Refusal(AUTHORITY_NOT_EXPLICIT, "dispatch must carry the selected model and budget")
        if model != self._receipt.admitted_model:
            raise Refusal(MODEL_NOT_ADMITTED, "model is not the admitted one")
        if budget != self._receipt.admitted_budget:
            raise Refusal(BUDGET_NOT_ADMITTED, "budget is not the admitted one")

    def _state_of(self, attempt_id: Any) -> str | None:
        if type(attempt_id) is not str:
            return None
        record = self._records.get(attempt_id)
        return None if record is None else record.state

    def _record_or_refuse(self, attempt_id: Any) -> _Record:
        record = self._records.get(attempt_id) if type(attempt_id) is str else None
        if record is None:
            raise Refusal(ATTEMPT_NOT_REGISTERED, "no such attempt under this receipt")
        return record

    def _append(self, action: str, attempt_id: Any, from_state: Any, to_state: Any,
                result: str, code: str | None) -> None:
        self._seq += 1
        self._log.append({"seq": self._seq, "action": action, "attempt_id": attempt_id,
                          "from_state": from_state, "to_state": to_state,
                          "result": result, "code": code})

    # -- lifecycle ---------------------------------------------------------
    @_audited(REGISTER)
    def register(self, *, mission_id: Any, attempt_id: Any, source_sha256: Any,
                 scope: Any, scope_revision: Any, retry_of: Any = None) -> dict:
        """Open one attempt in ``PROPOSED``.  Its binding is immutable."""
        if not (_identifier(mission_id) and _identifier(attempt_id)):
            raise Refusal(IDENTITY_REQUIRED, "mission_id/attempt_id must be opaque identifiers")
        if retry_of is not None and not _identifier(retry_of):
            raise Refusal(IDENTITY_REQUIRED, "retry_of must be an opaque identifier")
        if not hex64(source_sha256):
            raise Refusal(DIGEST_FORMAT, "source_sha256 must be a lowercase sha256 hex digest")
        self._check_scope(scope, scope_revision)
        if mission_id != self._receipt.mission_id:
            raise Refusal(MISSION_NOT_ADMITTED, "mission is not the admitted one")
        binding = (mission_id, source_sha256, retry_of, scope, scope_revision)
        existing = self._records.get(attempt_id)
        if existing is not None:
            if existing.binding() == binding:
                return {"status": STATUS_NO_CHANGE, "mission_id": mission_id,
                        "attempt_id": attempt_id, "state": existing.state}
            raise Refusal(IMMUTABLE_ID_CONFLICT, "mission/attempt binding cannot be rewritten")
        if retry_of is not None:
            predecessor = self._records.get(retry_of)
            if predecessor is None or retry_of == attempt_id:
                raise Refusal(RETRY_CHAIN_INVALID, "retry_of must name another registered attempt")
            if predecessor.state in (PROPOSED, LOCAL_PROCESSING):
                raise Refusal(RETRY_IN_FLIGHT_REFUSED, "predecessor is still in flight")
            if retry_of in self._successors:
                raise Refusal(RETRY_ALREADY_LINKED, "predecessor already has its successor")
        self._records[attempt_id] = _Record(mission_id=mission_id, attempt_id=attempt_id,
                                           source_sha256=source_sha256, retry_of=retry_of,
                                           scope=scope, scope_revision=scope_revision)
        if retry_of is not None:
            self._successors[retry_of] = attempt_id
        return {"status": PROPOSED, "mission_id": mission_id, "attempt_id": attempt_id,
                "retry_of": retry_of}

    @_audited(SEND)
    def send(self, *, attempt_id: Any, scope: Any, scope_revision: Any,
             model: Any = None, budget: Any = None) -> dict:
        """The single dispatch.  Any repeat is a resend and is refused."""
        record = self._record_or_refuse(attempt_id)
        self._check_scope(scope, scope_revision)
        self._check_bound(record)
        if record.state != PROPOSED or record.send_count:
            raise Refusal(RESEND_REFUSAL[record.state], "attempt cannot be dispatched again")
        self._check_authority(model, budget)
        if TRANSITIONS.get((record.state, SEND)) != LOCAL_PROCESSING:
            raise Refusal(TRANSITION_REFUSED, "send is not admitted from this state")
        record.state = LOCAL_PROCESSING
        record.send_count += 1
        record.used_model = model
        record.used_budget = budget
        return {"status": LOCAL_PROCESSING, "mission_id": record.mission_id,
                "attempt_id": record.attempt_id, "send_count": record.send_count}

    @_audited(RESEND)
    def resend(self, *, attempt_id: Any, scope: Any, scope_revision: Any,
               model: Any = None, budget: Any = None) -> dict:
        """Explicit replay request: always refused, by state (no rejeu automatique)."""
        record = self._record_or_refuse(attempt_id)
        self._check_scope(scope, scope_revision)
        self._check_bound(record)
        raise Refusal(RESEND_REFUSAL[record.state], "attempt cannot be dispatched again")

    @_audited(WITHDRAW)
    def withdraw(self, *, attempt_id: Any, scope: Any, scope_revision: Any, reason: Any) -> dict:
        """Withdraw an attempt before dispatch (the controller's signed retrait
        is out of scope here: this validator only records the state change)."""
        record = self._record_or_refuse(attempt_id)
        self._check_scope(scope, scope_revision)
        self._check_bound(record)
        if not _text(reason):
            raise Refusal(REASON_REQUIRED, "withdrawal carries its reason")
        if TRANSITIONS.get((record.state, WITHDRAW)) != WITHDRAWN:
            raise Refusal(TRANSITION_REFUSED, "withdraw is not admitted from this state")
        record.state = WITHDRAWN
        record.withdrawn_reason = reason
        return {"status": WITHDRAWN, "mission_id": record.mission_id,
                "attempt_id": record.attempt_id}

    @_audited(MARK_UNKNOWN)
    def mark_unknown(self, *, attempt_id: Any, scope: Any, scope_revision: Any, reason: Any) -> dict:
        """Record an ambiguous send/reception outcome.  Absorbing from here."""
        record = self._record_or_refuse(attempt_id)
        self._check_scope(scope, scope_revision)
        self._check_bound(record)
        if not _text(reason):
            raise Refusal(REASON_REQUIRED, "unknown outcome carries its reason")
        if TRANSITIONS.get((record.state, MARK_UNKNOWN)) != UNKNOWN:
            raise Refusal(TRANSITION_REFUSED, "mark_unknown is not admitted from this state")
        record.state = UNKNOWN
        record.unknown_reason = reason
        return {"status": UNKNOWN, "mission_id": record.mission_id,
                "attempt_id": record.attempt_id}

    @_audited(COMPLETE)
    def complete(self, *, attempt_id: Any, scope: Any, scope_revision: Any, outcome: Any,
                 result_sha256: Any, source_sha256: Any) -> dict:
        """Record the terminal outcome of a dispatched attempt.

        The completion must report the frozen source digest it processed and
        its result digest; a terminal that does not match the attempt is a
        ``MISMATCHED_TERMINAL``, never a second history.
        """
        record = self._record_or_refuse(attempt_id)
        self._check_scope(scope, scope_revision)
        self._check_bound(record)
        if outcome not in TERMINAL_OUTCOMES:
            raise Refusal(TERMINAL_OUTCOME_REFUSED, "outcome must be DONE/FAILED/REFUSED")
        if not hex64(result_sha256) or not hex64(source_sha256):
            raise Refusal(DIGEST_FORMAT, "source and result digests are exact lowercase sha256 hex")
        if source_sha256 != record.source_sha256:
            raise Refusal(MISMATCHED_TERMINAL, "terminal does not match the frozen source of the attempt")
        terminal = {"outcome": outcome, "result_sha256": result_sha256}
        target = TRANSITIONS.get((record.state, COMPLETE))
        if record.state == TERMINAL:
            if record.terminal == terminal:
                return {"status": STATUS_NO_CHANGE, "mission_id": record.mission_id,
                        "attempt_id": record.attempt_id, "terminal": dict(record.terminal)}
            raise Refusal(MISMATCHED_TERMINAL, "terminal record is already set and immutable")
        if record.state == UNKNOWN:
            raise Refusal(UNKNOWN_UNRESOLVABLE, "an unknown outcome is never backfilled")
        if target != TERMINAL:
            if record.state == PROPOSED:
                raise Refusal(TERMINAL_WITHOUT_SEND_REFUSED, "no dispatch, no terminal outcome")
            raise Refusal(TRANSITION_REFUSED, "complete is not admitted from this state")
        record.state = TERMINAL
        record.terminal = terminal
        return {"status": TERMINAL, "mission_id": record.mission_id,
                "attempt_id": record.attempt_id, "terminal": dict(terminal)}

    # -- readback ----------------------------------------------------------
    @_audited(READBACK)
    def readback(self, attempt_id: Any, claim: Mapping[str, Any] | None = None) -> dict:
        """Return the continuity record of one attempt.

        Not the B26 whole-answer readback (no answer text) and not the B72
        mission result (no mission outcome).  ``claim`` is checked field by
        field against the record and refusals are exact.
        """
        record = self._record_or_refuse(attempt_id)
        snapshot = {
            "schema": SCHEMA,
            "job_id": self._receipt.job_id,
            "mission_id": record.mission_id,
            "attempt_id": record.attempt_id,
            "retry_of": record.retry_of,
            "source_sha256": record.source_sha256,
            "scope": record.scope,
            "scope_revision": record.scope_revision,
            "state": record.state,
            "send_count": record.send_count,
            "terminal": None if record.terminal is None else dict(record.terminal),
            "unknown_reason": record.unknown_reason,
            "withdrawn_reason": record.withdrawn_reason,
            "resend_refusal_code": RESEND_REFUSAL[record.state],
            "transitions": self._transitions(record.attempt_id),
        }
        if claim is not None:
            self._check_claim(snapshot, claim)
        return snapshot

    def _transitions(self, attempt_id: str) -> tuple:
        return tuple({"seq": entry["seq"], "action": entry["action"],
                      "from_state": entry["from_state"], "to_state": entry["to_state"]}
                     for entry in self._log
                     if entry["attempt_id"] == attempt_id and entry["result"] == RESULT_APPLIED)

    def _check_claim(self, snapshot: dict, claim: Any) -> None:
        if type(claim) is not dict:
            raise Refusal(CLAIM_FIELD_UNKNOWN, "claim must be a dict of snapshot fields")
        unknown = sorted(set(claim) - CLAIM_FIELDS)
        if unknown:
            raise Refusal(CLAIM_FIELD_UNKNOWN, ",".join(unknown))
        for key in BINDING_FIELDS:
            if key in claim and claim[key] != snapshot[key]:
                raise Refusal(IMMUTABLE_ID_MISMATCH, key)
        for key in ("scope", "scope_revision"):
            if key in claim and claim[key] != snapshot[key]:
                raise Refusal(STALE_SCOPE, key)
        if "terminal" in claim and claim["terminal"] != snapshot["terminal"]:
            raise Refusal(MISMATCHED_TERMINAL, "claimed terminal does not match the record")
        if claim.get("state") == TERMINAL and snapshot["state"] != TERMINAL:
            raise Refusal(MISMATCHED_TERMINAL, "claimed terminal state does not match the record")
        for key in ("state", "send_count", "unknown_reason", "withdrawn_reason", "resend_refusal_code"):
            if key in claim and claim[key] != snapshot[key]:
                raise Refusal(READBACK_MISMATCH, key)

    # -- introspection -----------------------------------------------------
    def log(self) -> tuple:
        """Immutable copy of the audit log (one entry per public call)."""
        return tuple(dict(entry) for entry in self._log)

    def attempts(self) -> tuple:
        return tuple(self._records)

    def __len__(self) -> int:
        return len(self._records)
