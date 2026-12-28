"""Conversation restart replay idempotency and transcript rollback gate (M03).

A local DEV candidate for the restart/replay boundary of the conversation
service: a user turn that was durably persisted before a crash must be
replayed after restart with **exactly one dispatch and exactly one transcript
append**, while the transcript hash and turn sequence stay stable across
recovery and replay.  Duplicate turn ids with a mismatched payload are
rejected and quarantined without ever overwriting the transcript, and a crash
between dispatch and acknowledgement must leave neither a duplicate side
effect nor an orphan pending turn.

This module is a pure stdlib, in-memory fixture: snapshots model durable
storage, so tests simulate a process restart without filesystem, network,
subprocess, clock, or production effects.  Nothing here mutates the real
repository or qualifies the product.

Interfaces matched to the real repository
------------------------------------------
Read-only inspection of ``deploy/conversation/chat.py`` informed every
protocol rule below:

* ``submit()`` validates the exact envelope first, admits a *new* turn only
  after the thread-continuity and queue checks, and treats a re-submitted
  ``tid`` with an identical payload as a lost-ack resend (acknowledge as-is,
  never queue again) while a differing payload is refused with
  ``"Identifiant déjà utilisé"`` -- here that refusal becomes the quarantine
  path of acceptance criterion 3.
* ``process()`` marks a turn ``running``, appends the native user message
  ``"u" + tid``, commits ``attempts=1``, dispatches the model, appends the
  assistant message ``"a" + tid``, and only then writes the receipt and the
  ``done`` status.  The same ordering is replayed here, with explicit crash
  points between those durable steps.
* ``recover()`` / ``reconcile_interrupted()`` decide each ``running`` turn at
  restart: resume only when nothing was attempted, complete bookkeeping when
  the output already exists in the transcript, and otherwise quarantine
  conservatively instead of dispatching again.
* Turn statuses use the exact chat.py strings ``queued``/``running``/
  ``done``/``unknown``; identity validation mirrors ``valid_id`` (32
  lowercase hex); question and document bounds mirror ``submit()``/
  ``docs_for()`` (6000-byte question, 5 documents, 120-character names,
  12 000-byte total, exactly ``name``/``text``); the one-pending-per-thread
  rule mirrors the ``one_pending`` unique index and the queue limit mirrors
  the ``count(*) < 4`` check.

Note: ``deploy/conversation/transcript_store.py`` is **not** present in this
tree; the live transcript store is
``deploy/conversation/persistence/conversation/messages.py``
(``NewMessage`` / ``TranscriptRead``), and :class:`TranscriptStore` mirrors
its append-only, ``message_uid``-keyed behaviour.  Policy admission, thread
read scopes and mission admission (``p0_missions``) are out of scope for this
local gate.

Acceptance coverage
-------------------
1. "A user turn persisted before crash is replayed after restart with exactly
   one dispatch and one transcript append." -- ``submit()`` persists the
   intent before any dispatch; ``recover()`` + ``pump()`` on a snapshot
   restart dispatch exactly once and append ``u<tid>``/``a<tid>`` once each.
2. "Transcript hash and turn sequence remain stable across replay and
   recovery." -- both are append-only: :meth:`TranscriptStore.digest` and
   :attr:`RestartReplayGate.turn_sequence`.
3. "Duplicate turn id with mismatched payload is rejected and quarantined
   without overwriting transcript." -- ``submit()``'s quarantine path.
4. "Crash between dispatch and ack leaves no duplicate side effect or orphan
   pending turn." -- the ``CRASH_AFTER_DISPATCH`` and
   ``CRASH_AFTER_TRANSCRIPT_APPEND`` recovery rules.

References: PRODUCT:F02, PRODUCT:F03.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Callable, Mapping

__all__ = [
    "SCHEMA",
    "ACK_SCHEMA",
    "RECEIPT_SCHEMA",
    "STATE_SCHEMA",
    "SOURCE_REFS",
    "INTEGRATION_TARGETS",
    "TURN_FIELDS",
    "OPTIONAL_TURN_FIELDS",
    "STATUS_ACKNOWLEDGED",
    "STATUS_PENDING",
    "STATUS_UNRESOLVED",
    "STATUS_REJECTED",
    "TURN_QUEUED",
    "TURN_RUNNING",
    "TURN_DONE",
    "TURN_UNKNOWN",
    "PENDING_TURN_STATUSES",
    "REASON_SCHEMA_INVALID",
    "REASON_STALE_EPOCH",
    "REASON_DUPLICATE_PAYLOAD",
    "REASON_ONE_PENDING",
    "REASON_QUEUE_FULL",
    "REASON_THREAD_CONTINUITY",
    "REASON_STORE_INTEGRITY",
    "REASON_DISPATCHER_INVALID",
    "REASON_DISPATCHER_RESULT",
    "REASON_TRANSCRIPT_DUPLICATE",
    "REASON_AMBIGUOUS_CRASH",
    "KIND_PAYLOAD_MISMATCH",
    "KIND_AMBIGUOUS_CRASH",
    "CRASH_AFTER_PERSIST",
    "CRASH_AFTER_RUNNING",
    "CRASH_BEFORE_DISPATCH",
    "CRASH_AFTER_DISPATCH",
    "CRASH_AFTER_TRANSCRIPT_APPEND",
    "MAX_QUESTION_BYTES",
    "MAX_DOCS",
    "MAX_DOC_NAME",
    "MAX_DOCS_TEXT_BYTES",
    "MAX_ANSWER_BYTES",
    "MAX_PENDING_TURNS",
    "GateRefusal",
    "SimulatedCrash",
    "canonical_json",
    "sha256_hex",
    "receipt_digest",
    "validate_turn",
    "validate_docs",
    "TranscriptStore",
    "TurnLedger",
    "RestartReplayGate",
]

SCHEMA = "jarvis.m03.conversation-restart-replay-idempotency-gate.v1"
ACK_SCHEMA = "jarvis.m03.conversation-restart-acknowledgement.v1"
RECEIPT_SCHEMA = "jarvis.m03.conversation-turn-receipt.v1"
STATE_SCHEMA = "jarvis.m03.conversation-restart-gate-state.v1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F03")
INTEGRATION_TARGETS = (
    "deploy/conversation/chat.py",
    "deploy/conversation/transcript_store.py",
)

TURN_FIELDS = ("schema", "cid", "tid", "epoch", "question", "docs", "after")
OPTIONAL_TURN_FIELDS = frozenset({"after"})

STATUS_ACKNOWLEDGED = "ACKNOWLEDGED"
STATUS_PENDING = "PENDING"
STATUS_UNRESOLVED = "UNRESOLVED"
STATUS_REJECTED = "REJECTED"

# Exact durable status strings used by deploy/conversation/chat.py.
TURN_QUEUED = "queued"
TURN_RUNNING = "running"
TURN_DONE = "done"
TURN_UNKNOWN = "unknown"
TURN_STATUSES = (TURN_QUEUED, TURN_RUNNING, TURN_DONE, TURN_UNKNOWN)
PENDING_TURN_STATUSES = (TURN_QUEUED, TURN_RUNNING)

REASON_SCHEMA_INVALID = "SCHEMA_INVALID"
REASON_STALE_EPOCH = "STALE_EPOCH"
REASON_DUPLICATE_PAYLOAD = "DUPLICATE_PAYLOAD_MISMATCH"
REASON_ONE_PENDING = "ONE_PENDING_TURN_PER_CONVERSATION"
REASON_QUEUE_FULL = "QUEUE_FULL"
REASON_THREAD_CONTINUITY = "THREAD_CONTINUITY"
REASON_STORE_INTEGRITY = "DURABLE_RECORD_INTEGRITY"
REASON_DISPATCHER_INVALID = "DISPATCHER_INVALID"
REASON_DISPATCHER_RESULT = "DISPATCHER_RESULT_INVALID"
REASON_TRANSCRIPT_DUPLICATE = "TRANSCRIPT_DUPLICATE_MESSAGE_UID"
REASON_AMBIGUOUS_CRASH = "AMBIGUOUS_CRASH_BETWEEN_DISPATCH_AND_ACK"

KIND_PAYLOAD_MISMATCH = "DUPLICATE_PAYLOAD_MISMATCH"
KIND_AMBIGUOUS_CRASH = "AMBIGUOUS_CRASH_BETWEEN_DISPATCH_AND_ACK"

# Declared crash points, in protocol order.  A restart is modelled by
# rebuilding the gate from snapshot() with crash_at=None (or a later point).
CRASH_AFTER_PERSIST = "after_persist_before_dispatch"
CRASH_AFTER_RUNNING = "after_running_before_attempt"
CRASH_BEFORE_DISPATCH = "after_user_append_before_dispatch"
CRASH_AFTER_DISPATCH = "after_dispatch_before_answer_append"
CRASH_AFTER_TRANSCRIPT_APPEND = "after_transcript_append_before_ack"
CRASH_POINTS = (
    CRASH_AFTER_PERSIST,
    CRASH_AFTER_RUNNING,
    CRASH_BEFORE_DISPATCH,
    CRASH_AFTER_DISPATCH,
    CRASH_AFTER_TRANSCRIPT_APPEND,
)

MAX_QUESTION_BYTES = 6000
MAX_DOCS = 5
MAX_DOC_NAME = 120
MAX_DOCS_TEXT_BYTES = 12000
MAX_ANSWER_BYTES = 64 * 1024
MAX_PENDING_TURNS = 4

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")


class GateRefusal(ValueError):
    """A structural refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class SimulatedCrash(BaseException):
    """Process-crash fixture for one declared crash point.

    It derives from ``BaseException`` so ordinary ``Exception`` cleanup cannot
    silently convert a simulated crash into a successful retry.  Restart is
    represented by rebuilding the gate from ``snapshot()``.
    """


def canonical_json(value: Any) -> str:
    """Return deterministic strict JSON, rejecting NaN and infinity."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return sha256_hex(canonical_json(body))


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def _utf8_size(value: str, field: str) -> int:
    try:
        return len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise GateRefusal(REASON_SCHEMA_INVALID, f"{field} is not valid UTF-8") from exc


def validate_docs(raw: Any) -> list[dict]:
    """Validate and normalise documents exactly like chat.py's ``docs_for``."""
    if type(raw) is not list or len(raw) > MAX_DOCS:
        raise GateRefusal(
            REASON_SCHEMA_INVALID, f"docs must be a list of at most {MAX_DOCS} documents"
        )
    out: dict[str, dict] = {}
    total = 0
    for item in raw:
        if type(item) is not dict or set(item) != {"name", "text"}:
            raise GateRefusal(
                REASON_SCHEMA_INVALID, "each document needs exactly a name and a text"
            )
        name, body = item["name"], item["text"]
        if not isinstance(name, str) or not 1 <= len(name) <= MAX_DOC_NAME:
            raise GateRefusal(
                REASON_SCHEMA_INVALID,
                f"document name must be a string of 1..{MAX_DOC_NAME} characters",
            )
        if name in out:
            raise GateRefusal(REASON_SCHEMA_INVALID, "duplicate document name")
        if not isinstance(body, str) or not body.strip():
            raise GateRefusal(REASON_SCHEMA_INVALID, "document text must be a non-empty string")
        size = _utf8_size(body, "document text")
        total += size
        out[name] = {"name": name, "text": body, "sha256": sha256_hex(body)}
    if total > MAX_DOCS_TEXT_BYTES:
        raise GateRefusal(
            REASON_SCHEMA_INVALID,
            f"documents must not exceed {MAX_DOCS_TEXT_BYTES} UTF-8 bytes in total",
        )
    return [out[name] for name in sorted(out)]


def validate_turn(raw: Any) -> dict:
    """Validate and detach one exact conversation-turn envelope.

    Identity mirrors ``chat.py:valid_id`` (32 lowercase hex characters).
    Missing and additional fields, bool epochs, blank or oversized questions,
    documents outside the chat.py bounds, and values that are not exact JSON
    strings are all refused before any durable mutation.
    """
    if type(raw) is not dict:
        raise GateRefusal(REASON_SCHEMA_INVALID, "turn must be a JSON object")
    missing = [
        field for field in TURN_FIELDS if field not in raw and field not in OPTIONAL_TURN_FIELDS
    ]
    extra = sorted(set(raw) - set(TURN_FIELDS), key=str)
    if missing or extra:
        raise GateRefusal(
            REASON_SCHEMA_INVALID,
            f"turn fields differ from {list(TURN_FIELDS)!r}; missing={missing!r}, extra={extra!r}",
        )
    if raw["schema"] != SCHEMA:
        raise GateRefusal(REASON_SCHEMA_INVALID, f"schema must be {SCHEMA!r}")
    if not _valid_id(raw["cid"]):
        raise GateRefusal(REASON_SCHEMA_INVALID, "cid must be 32 lowercase hex characters")
    if not _valid_id(raw["tid"]):
        raise GateRefusal(REASON_SCHEMA_INVALID, "tid must be 32 lowercase hex characters")
    if type(raw["epoch"]) is not int or raw["epoch"] < 0:
        raise GateRefusal(REASON_SCHEMA_INVALID, "epoch must be a non-negative int, never bool")
    question = raw["question"]
    if type(question) is not str or not question.strip():
        raise GateRefusal(REASON_SCHEMA_INVALID, "question must be a non-blank string")
    size = _utf8_size(question, "question")
    if size > MAX_QUESTION_BYTES:
        raise GateRefusal(
            REASON_SCHEMA_INVALID, f"question must not exceed {MAX_QUESTION_BYTES} UTF-8 bytes"
        )
    after = raw.get("after")
    if after is not None and not _valid_id(after):
        raise GateRefusal(REASON_SCHEMA_INVALID, "after must be null or 32 lowercase hex characters")
    docs = validate_docs(raw["docs"])
    normalized = {
        "schema": SCHEMA,
        "cid": raw["cid"],
        "tid": raw["tid"],
        "epoch": raw["epoch"],
        "question": question,
        "docs": docs,
        "after": after,
    }
    # Hashing the complete validated identity binds thread, turn, epoch and input.
    normalized["payload_sha256"] = sha256_hex(
        canonical_json(
            {
                "cid": normalized["cid"],
                "question": normalized["question"],
                "docs": normalized["docs"],
                "epoch": normalized["epoch"],
            }
        )
    )
    return normalized


class TranscriptStore:
    """Append-only transcript fixture mirroring ``messages.py`` records."""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def append(self, message_uid: str, role: str, content: str) -> int:
        if type(message_uid) is not str or not message_uid:
            raise GateRefusal(REASON_STORE_INTEGRITY, "message_uid must be a non-empty string")
        if self.get(message_uid) is not None:
            raise GateRefusal(
                REASON_TRANSCRIPT_DUPLICATE, f"transcript already contains {message_uid}"
            )
        if role not in ("user", "assistant"):
            raise GateRefusal(REASON_STORE_INTEGRITY, "role must be user or assistant")
        if type(content) is not str or not content:
            raise GateRefusal(REASON_STORE_INTEGRITY, "message content must be a non-empty string")
        _utf8_size(content, "message content")
        record = {
            "seq": len(self.messages),
            "message_uid": message_uid,
            "role": role,
            "content": content,
        }
        self.messages.append(record)
        return record["seq"]

    def get(self, message_uid: str) -> dict | None:
        for record in self.messages:
            if record["message_uid"] == message_uid:
                return record
        return None

    def count(self, message_uid: str) -> int:
        return sum(1 for record in self.messages if record["message_uid"] == message_uid)

    def digest(self) -> str:
        """Stable hash of the whole transcript, in sequence order."""
        return sha256_hex(canonical_json(self.messages))

    def snapshot(self) -> dict:
        return {"messages": copy.deepcopy(self.messages)}

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "TranscriptStore":
        if not isinstance(snapshot, Mapping):
            raise GateRefusal(REASON_STORE_INTEGRITY, "transcript snapshot must be an object")
        messages = snapshot.get("messages")
        if type(messages) is not list:
            raise GateRefusal(REASON_STORE_INTEGRITY, "transcript messages must be a list")
        store = cls()
        seen: set[str] = set()
        for index, record in enumerate(messages):
            if type(record) is not dict or set(record) != {"seq", "message_uid", "role", "content"}:
                raise GateRefusal(REASON_STORE_INTEGRITY, "malformed transcript record")
            if record["seq"] != index:
                raise GateRefusal(REASON_STORE_INTEGRITY, "transcript sequence is not contiguous")
            if record["role"] not in ("user", "assistant"):
                raise GateRefusal(REASON_STORE_INTEGRITY, "transcript role is unknown")
            uid = record["message_uid"]
            if type(uid) is not str or not uid or uid in seen:
                raise GateRefusal(REASON_STORE_INTEGRITY, "duplicate or invalid message_uid")
            if type(record["content"]) is not str or not record["content"]:
                raise GateRefusal(REASON_STORE_INTEGRITY, "transcript content must be a string")
            seen.add(uid)
            store.messages.append(copy.deepcopy(record))
        return store


class TurnLedger:
    """Durable turn records, quarantine evidence, and append-only journals."""

    def __init__(self) -> None:
        self.turns: dict[str, dict] = {}
        self.quarantine: list[dict] = []
        self.dispatches: list[str] = []
        self.turn_sequence: list[str] = []
        self.replay_count = 0

    def snapshot(self) -> dict:
        return {
            "turns": copy.deepcopy(self.turns),
            "quarantine": copy.deepcopy(self.quarantine),
            "dispatches": list(self.dispatches),
            "turn_sequence": list(self.turn_sequence),
            "replay_count": self.replay_count,
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "TurnLedger":
        if not isinstance(snapshot, Mapping):
            raise GateRefusal(REASON_STORE_INTEGRITY, "ledger snapshot must be an object")
        turns = snapshot.get("turns")
        if type(turns) is not dict:
            raise GateRefusal(REASON_STORE_INTEGRITY, "turns must be an object")
        ledger = cls()
        required = {
            "tid",
            "cid",
            "epoch",
            "question",
            "docs",
            "after",
            "payload_sha256",
            "status",
            "attempts",
            "receipt",
            "quarantine_reason",
        }
        for tid, record in turns.items():
            if not _valid_id(tid) or type(record) is not dict:
                raise GateRefusal(REASON_STORE_INTEGRITY, "malformed durable turn")
            if not required <= set(record) or record.get("tid") != tid:
                raise GateRefusal(REASON_STORE_INTEGRITY, "durable turn is incomplete")
            if record.get("status") not in TURN_STATUSES:
                raise GateRefusal(REASON_STORE_INTEGRITY, "unknown durable turn status")
            ledger.turns[tid] = copy.deepcopy(record)
        quarantine = snapshot.get("quarantine", [])
        dispatches = snapshot.get("dispatches", [])
        turn_sequence = snapshot.get("turn_sequence", [])
        replay_count = snapshot.get("replay_count", 0)
        if type(quarantine) is not list or any(type(item) is not dict for item in quarantine):
            raise GateRefusal(REASON_STORE_INTEGRITY, "malformed quarantine journal")
        if type(dispatches) is not list or any(not _valid_id(tid) for tid in dispatches):
            raise GateRefusal(REASON_STORE_INTEGRITY, "malformed dispatch journal")
        if type(turn_sequence) is not list or any(not _valid_id(tid) for tid in turn_sequence):
            raise GateRefusal(REASON_STORE_INTEGRITY, "malformed turn sequence")
        if type(replay_count) is not int or replay_count < 0:
            raise GateRefusal(REASON_STORE_INTEGRITY, "malformed replay counter")
        ledger.quarantine = copy.deepcopy(quarantine)
        ledger.dispatches = list(dispatches)
        ledger.turn_sequence = list(turn_sequence)
        ledger.replay_count = replay_count
        return ledger


class RestartReplayGate:
    """Single-writer restart gate: idempotent admission, exactly-once dispatch."""

    def __init__(
        self,
        dispatcher: Callable[[dict], str],
        *,
        epoch: int = 0,
        crash_at: str | None = None,
        transcript: TranscriptStore | None = None,
        ledger: TurnLedger | None = None,
    ) -> None:
        if type(epoch) is not int or epoch < 0:
            raise ValueError("epoch must be a non-negative int")
        if crash_at is not None and crash_at not in CRASH_POINTS:
            raise ValueError(f"crash_at must be one of {CRASH_POINTS!r}")
        if not callable(dispatcher):
            raise GateRefusal(REASON_DISPATCHER_INVALID, "dispatcher must be callable")
        self.dispatcher = dispatcher
        self.epoch = epoch
        self.crash_at = crash_at
        self._crash_fired = False
        self.transcript = transcript if transcript is not None else TranscriptStore()
        self.ledger = ledger if ledger is not None else TurnLedger()

    # ------------------------------------------------------------------ fixtures

    def snapshot(self) -> dict:
        return {
            "schema": STATE_SCHEMA,
            "epoch": self.epoch,
            "ledger": self.ledger.snapshot(),
            "transcript": self.transcript.snapshot(),
        }

    @classmethod
    def from_snapshot(
        cls,
        snapshot: Mapping[str, Any],
        dispatcher: Callable[[dict], str],
        *,
        epoch: int | None = None,
        crash_at: str | None = None,
    ) -> "RestartReplayGate":
        """Rebuild a gate exactly as a restarted process would.

        ``epoch=None`` keeps the persisted epoch; passing another value
        models a policy epoch bump, after which stale turns are refused or
        skipped exactly like chat.py's epoch-filtered worker query.
        """
        if not isinstance(snapshot, Mapping) or snapshot.get("schema") != STATE_SCHEMA:
            raise GateRefusal(REASON_STORE_INTEGRITY, "invalid gate-state snapshot")
        persisted = snapshot.get("epoch")
        if type(persisted) is not int or persisted < 0:
            raise GateRefusal(REASON_STORE_INTEGRITY, "malformed persisted epoch")
        ledger = TurnLedger.from_snapshot(snapshot.get("ledger"))
        transcript = TranscriptStore.from_snapshot(snapshot.get("transcript"))
        return cls(
            dispatcher,
            epoch=persisted if epoch is None else epoch,
            crash_at=crash_at,
            transcript=transcript,
            ledger=ledger,
        )

    # ------------------------------------------------------------------ views

    @property
    def turn_sequence(self) -> list[str]:
        """Append-only order of completed turns (acceptance 2)."""
        return list(self.ledger.turn_sequence)

    def dispatch_count(self, tid: str) -> int:
        return self.ledger.dispatches.count(tid)

    def pending_tids(self) -> list[str]:
        return [
            tid
            for tid, turn in self.ledger.turns.items()
            if turn["status"] in PENDING_TURN_STATUSES
        ]

    def quarantine_for(self, tid: str) -> list[dict]:
        return [record for record in self.ledger.quarantine if record.get("tid") == tid]

    # ------------------------------------------------------------- acknowledgements

    def ack_for(self, turn: Mapping[str, Any]) -> dict:
        status = turn["status"]
        if status == TURN_DONE:
            ack_status, reason = STATUS_ACKNOWLEDGED, ""
        elif status == TURN_UNKNOWN:
            ack_status, reason = STATUS_UNRESOLVED, turn.get("quarantine_reason") or ""
        else:
            ack_status, reason = STATUS_PENDING, ""
        return {
            "schema": ACK_SCHEMA,
            "status": ack_status,
            "reason": reason,
            "cid": turn["cid"],
            "tid": turn["tid"],
            "receipt": copy.deepcopy(turn["receipt"]),
            "turn_status": status,
        }

    def _reject(self, reason: str, cid: Any = None, tid: Any = None, detail: str = "") -> dict:
        ack = {
            "schema": ACK_SCHEMA,
            "status": STATUS_REJECTED,
            "reason": reason,
            "cid": cid if _valid_id(cid) else None,
            "tid": tid if _valid_id(tid) else None,
            "receipt": None,
            "turn_status": None,
        }
        if detail:
            ack["detail"] = detail[:240]
        return ack

    # ------------------------------------------------------------------ receipts

    def _make_receipt(self, turn: Mapping[str, Any]) -> dict:
        tid = turn["tid"]
        user = self.transcript.get("u" + tid)
        answer = self.transcript.get("a" + tid)
        if user is None or answer is None:
            raise GateRefusal(REASON_STORE_INTEGRITY, "transcript is missing the turn messages")
        dispatches = self.dispatch_count(tid)
        if dispatches != 1:
            # A receipt is only ever written for a turn dispatched exactly once.
            raise GateRefusal(
                REASON_STORE_INTEGRITY,
                f"receipt requires exactly one dispatch, observed {dispatches}",
            )
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "conversation": turn["cid"],
            "request": tid,
            "question_sha256": sha256_hex(turn["question"]),
            "answer_sha256": sha256_hex(answer["content"]),
            "user_message_uid": "u" + tid,
            "answer_message_uid": "a" + tid,
            "documents": [
                {"name": doc["name"], "sha256": doc["sha256"]} for doc in turn["docs"]
            ],
            "attempts": turn["attempts"],
            "dispatches": dispatches,
            "source_refs": list(SOURCE_REFS),
        }
        receipt["receipt_sha256"] = receipt_digest(receipt)
        return receipt

    def _finalize(self, turn: dict) -> None:
        if turn["status"] == TURN_DONE and turn["receipt"] is not None:
            return
        turn["receipt"] = self._make_receipt(turn)
        turn["quarantine_reason"] = None
        turn["status"] = TURN_DONE
        if turn["tid"] not in self.ledger.turn_sequence:
            self.ledger.turn_sequence.append(turn["tid"])

    # ---------------------------------------------------------------- recovery

    def _quarantine(self, kind: str, tid: str, reason: str, **extra: Any) -> None:
        record = {"kind": kind, "tid": tid, "reason": reason}
        record.update(extra)
        self.ledger.quarantine.append(record)

    def recover(self) -> list[dict]:
        """Resolve every ``running`` turn without repeating a dispatch or append.

        Three windows, mirroring ``chat.py:reconcile_interrupted``:

        * nothing attempted and no transcript append -> requeue, so the turn
          is dispatched exactly once after restart;
        * both native messages already present -> complete bookkeeping only
          (receipt rebuilt from durable data, no dispatch, no append);
        * anything else is ambiguous: quarantine as ``unknown`` rather than
          dispatching a side effect whose receipt was never observed.
        """
        actions: list[dict] = []
        for tid in list(self.ledger.turns):
            turn = self.ledger.turns[tid]
            if turn["status"] != TURN_RUNNING:
                continue
            user = self.transcript.count("u" + tid)
            answer = self.transcript.count("a" + tid)
            if turn["attempts"] == 0 and user == 0 and answer == 0:
                turn["status"] = TURN_QUEUED
                actions.append({"tid": tid, "action": "requeued"})
            elif user == 1 and answer == 1:
                self._finalize(turn)
                actions.append({"tid": tid, "action": "finalized"})
            else:
                turn["status"] = TURN_UNKNOWN
                turn["quarantine_reason"] = REASON_AMBIGUOUS_CRASH
                self._quarantine(
                    KIND_AMBIGUOUS_CRASH,
                    tid,
                    REASON_AMBIGUOUS_CRASH,
                    attempts=turn["attempts"],
                )
                actions.append({"tid": tid, "action": "quarantined", "reason": REASON_AMBIGUOUS_CRASH})
        return actions

    # ---------------------------------------------------------------- admission

    def submit(self, raw_turn: Any) -> dict:
        """Admit, replay, or refuse exactly one user turn.

        Caller-input refusals return ``REJECTED`` and mutate nothing.  A
        valid re-submission is also a recovery opportunity after restart.
        ``SimulatedCrash`` intentionally escapes for an explicit restart.
        """
        try:
            normalized = validate_turn(raw_turn)
        except GateRefusal as exc:
            cid = raw_turn.get("cid") if isinstance(raw_turn, dict) else None
            tid = raw_turn.get("tid") if isinstance(raw_turn, dict) else None
            return self._reject(REASON_SCHEMA_INVALID, cid, tid, str(exc))
        if normalized["epoch"] != self.epoch:
            return self._reject(REASON_STALE_EPOCH, normalized["cid"], normalized["tid"])
        try:
            self.recover()
        except GateRefusal as exc:
            return self._reject(REASON_STORE_INTEGRITY, None, None, str(exc))

        cid, tid = normalized["cid"], normalized["tid"]
        existing = self.ledger.turns.get(tid)
        if existing is not None:
            if existing["payload_sha256"] != normalized["payload_sha256"]:
                # Mismatched duplicate: record evidence, never touch the stored
                # turn or the transcript.
                self._quarantine(
                    KIND_PAYLOAD_MISMATCH,
                    tid,
                    REASON_DUPLICATE_PAYLOAD,
                    stored_cid=existing["cid"],
                    offered_cid=cid,
                    stored_payload_sha256=existing["payload_sha256"],
                    offered_payload_sha256=normalized["payload_sha256"],
                )
                return self._reject(
                    REASON_DUPLICATE_PAYLOAD, cid, tid, "tid already used with another payload"
                )
            if existing["status"] == TURN_DONE:
                # Lost-ack resend of an identical request: acknowledge as-is.
                self.ledger.replay_count += 1
            return self.ack_for(existing)

        pending = [
            turn
            for turn in self.ledger.turns.values()
            if turn["cid"] == cid and turn["status"] in PENDING_TURN_STATUSES
        ]
        if pending:
            return self._reject(REASON_ONE_PENDING, cid, tid)
        thread = [turn for turn in self.ledger.turns.values() if turn["cid"] == cid]
        if thread:
            last = thread[-1]
            if (
                last["epoch"] != self.epoch
                or last["status"] != TURN_DONE
                or last["tid"] != normalized["after"]
            ):
                return self._reject(REASON_THREAD_CONTINUITY, cid, tid)
        elif normalized["after"] is not None:
            return self._reject(REASON_THREAD_CONTINUITY, cid, tid)
        if len(self.pending_tids()) >= MAX_PENDING_TURNS:
            return self._reject(REASON_QUEUE_FULL, cid, tid)

        self.ledger.turns[tid] = {
            "tid": tid,
            "cid": cid,
            "epoch": normalized["epoch"],
            "question": normalized["question"],
            "docs": normalized["docs"],
            "after": normalized["after"],
            "payload_sha256": normalized["payload_sha256"],
            "status": TURN_QUEUED,
            "attempts": 0,
            "receipt": None,
            "quarantine_reason": None,
        }
        self._maybe_crash(CRASH_AFTER_PERSIST)
        return self.ack_for(self.ledger.turns[tid])

    # ---------------------------------------------------------------- dispatch

    def _maybe_crash(self, point: str) -> None:
        if self.crash_at == point and not self._crash_fired:
            self._crash_fired = True
            raise SimulatedCrash(point)

    def _next_queued(self) -> dict | None:
        # Mirrors chat.py: the worker only selects queued turns of the current epoch.
        return next(
            (
                turn
                for turn in self.ledger.turns.values()
                if turn["status"] == TURN_QUEUED and turn["epoch"] == self.epoch
            ),
            None,
        )

    def _execute(self, turn: dict) -> None:
        tid = turn["tid"]
        turn["status"] = TURN_RUNNING
        self._maybe_crash(CRASH_AFTER_RUNNING)
        turn["attempts"] = 1
        self.transcript.append("u" + tid, "user", turn["question"])
        self._maybe_crash(CRASH_BEFORE_DISPATCH)
        self.ledger.dispatches.append(tid)
        payload = {
            "cid": turn["cid"],
            "tid": tid,
            "epoch": turn["epoch"],
            "question": turn["question"],
            "docs": copy.deepcopy(turn["docs"]),
        }
        answer = self.dispatcher(payload)
        if type(answer) is not str or not answer.strip():
            raise GateRefusal(
                REASON_DISPATCHER_RESULT, "dispatcher must return a non-empty string answer"
            )
        size = _utf8_size(answer, "dispatcher answer")
        if size > MAX_ANSWER_BYTES:
            raise GateRefusal(
                REASON_DISPATCHER_RESULT,
                f"dispatcher answer must not exceed {MAX_ANSWER_BYTES} UTF-8 bytes",
            )
        self._maybe_crash(CRASH_AFTER_DISPATCH)
        self.transcript.append("a" + tid, "assistant", answer)
        self._maybe_crash(CRASH_AFTER_TRANSCRIPT_APPEND)
        self._finalize(turn)

    def pump(self) -> bool:
        """Dispatch every admissible queued turn exactly once (the worker loop).

        A declared crash point raises :class:`SimulatedCrash` at its durable
        boundary; the next process resumes through ``recover()``.
        """
        self.recover()
        ran = False
        while True:
            turn = self._next_queued()
            if turn is None:
                break
            self._execute(turn)
            ran = True
        return ran
