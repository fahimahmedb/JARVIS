"""Conversation duplicate-turn idempotency and restart replay gate (M03).

Local DEV candidate only -- not a product-qualification claim.  Pure stdlib,
no filesystem, network, subprocess, clock, secret, or production effect: all
persistence is an explicit in-memory :class:`ReceiptJournal` whose
:meth:`ReceiptJournal.snapshot` / :meth:`ReceiptJournal.restore` pair models
a process restart.

The problem this gate connects
------------------------------
Before this gate exists, a conversation caller that replays the same turn
(e.g. after a restart, a timeout, or a duplicate webhook) dispatches it a
second time: two dispatches, two user-visible turns.  The gate inserts a
write-ahead dispatch receipt keyed by the turn's idempotency key so that a
replay of the identical turn observes the single receipt already on record
and never reaches the dispatcher again.

Order of operations for a new turn
----------------------------------
1. Validate the whole turn envelope *before* any receipt is written and
   before the dispatcher is touched.  A turn without a usable idempotency
   key fails closed (:class:`MissingIdempotencyKey`); unknown, mistyped, or
   non-serialisable fields fail closed (:class:`TurnSchemaError`).
2. Persist an ``INTENT`` receipt for the key (the write-ahead receipt).
3. Call the dispatcher exactly once, then promote the receipt to
   ``DISPATCHED`` and store the result for byte-for-byte replay.

Crash windows
-------------
* Crash *between receipt write and dispatch effect*: the receipt stays
  ``INTENT``.  A replay after restart sees a receipt that provably predates
  any dispatch, resumes the dispatch exactly once, and the caller observes
  one user-visible turn -- never a duplicate.
* Dispatcher failure that raised before performing its effect: the receipt
  stays ``INTENT`` with ``attempts`` and ``last_error`` recorded; replay
  retries the dispatch.  The dispatcher port contract is therefore
  "effect-atomic": it either completes the dispatch effect or raises without
  having applied it.  A dispatch that may have applied its effect but did not
  return must not be modelled through this port.
* Crash after the dispatch effect but before the ``DISPATCHED`` promotion
  cannot be replayed blindly and is *not* claimed by this gate; a caller that
  needs that window needs an effect-deduplicating dispatcher, not a stronger
  claim here.

Conflict rule
-------------
Reusing an idempotency key with a different conversation, payload, or schema
raises :class:`IdempotencyConflict` before any dispatch: the existing receipt
is never overwritten and the dispatcher is never called.

References: PRODUCT:F02.  Integration target inspected read-only:
``candidate_next/m01/test_v27_context_health_abstention_integration.py``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable

__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "INTEGRATION_TARGET",
    "REQUIRED_FIELDS",
    "MIN_IDEMPOTENCY_KEY_LEN",
    "MAX_IDEMPOTENCY_KEY_LEN",
    "STATE_INTENT",
    "STATE_DISPATCHED",
    "STATUS_DISPATCHED",
    "STATUS_REPLAYED",
    "STATUS_RESUMED",
    "TurnGateError",
    "TurnSchemaError",
    "MissingIdempotencyKey",
    "IdempotencyConflict",
    "ReceiptCorruption",
    "TurnOutcome",
    "ReceiptJournal",
    "DuplicateTurnGate",
    "validate_turn",
    "turn_digest",
]

SCHEMA = "jarvis.m03.conversation-duplicate-turn-idempotency-gate.v1"
RECEIPT_SCHEMA = "jarvis.m03.conversation-duplicate-turn-dispatch-receipt.v1"
SOURCE_REFS = ("PRODUCT:F02",)
INTEGRATION_TARGET = "candidate_next/m01/test_v27_context_health_abstention_integration.py"

REQUIRED_FIELDS = ("schema", "conversation_id", "idempotency_key", "payload")
_KEY_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._:-]{7,127}\Z")
MIN_IDEMPOTENCY_KEY_LEN = 8
MAX_IDEMPOTENCY_KEY_LEN = 128
_MAX_CONVERSATION_ID_LEN = 128

STATE_INTENT = "INTENT"
STATE_DISPATCHED = "DISPATCHED"
_RECEIPT_STATES = (STATE_INTENT, STATE_DISPATCHED)

STATUS_DISPATCHED = "DISPATCHED"
STATUS_REPLAYED = "REPLAYED"
STATUS_RESUMED = "RESUMED"

_RECEIPT_FIELDS = (
    "schema",
    "state",
    "conversation_id",
    "idempotency_key",
    "turn_digest",
    "attempts",
    "last_error",
)


class TurnGateError(Exception):
    """Base class for every refusal raised by this gate."""


class TurnSchemaError(TurnGateError):
    """Turn envelope is malformed; the gate fails closed before dispatch."""


class MissingIdempotencyKey(TurnSchemaError):
    """The turn carries no usable idempotency key, so it cannot be gated."""


class IdempotencyConflict(TurnGateError):
    """An idempotency key was reused with a different turn body."""


class ReceiptCorruption(TurnSchemaError):
    """A stored dispatch receipt is structurally invalid; refuse to dispatch."""


@dataclass(frozen=True)
class TurnOutcome:
    """Result of one :meth:`DuplicateTurnGate.submit` call."""

    status: str
    duplicate: bool
    resumed: bool
    attempts: int
    receipt: Mapping[str, Any]
    result: Any


def _canonical_json(value: Any, what: str) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:  # non-serialisable turn body
        raise TurnSchemaError(f"{what} is not JSON-serialisable: {exc}") from exc


def validate_turn(envelope: Any) -> dict[str, Any]:
    """Validate a turn envelope and return a normalised deep copy.

    Raises before any receipt or dispatch when the schema is malformed.
    """
    if not isinstance(envelope, Mapping):
        raise TurnSchemaError("turn envelope must be a JSON object")
    try:
        present = set(envelope.keys())
    except AttributeError:  # pragma: no cover - Mapping guarantees keys()
        raise TurnSchemaError("turn envelope must expose string keys") from None
    if any(not isinstance(field, str) for field in present):
        raise TurnSchemaError("turn envelope contains a non-string field name")

    missing = [field for field in REQUIRED_FIELDS if field not in present]
    if missing:
        if "idempotency_key" in missing:
            raise MissingIdempotencyKey(
                "turn is missing the required idempotency key; refusing before dispatch"
            )
        raise TurnSchemaError(f"turn is missing required field(s): {sorted(missing)}")

    extra = sorted(present - set(REQUIRED_FIELDS))
    if extra:
        raise TurnSchemaError(f"turn contains unknown field(s): {extra}")

    if envelope["schema"] != SCHEMA:
        raise TurnSchemaError(
            f"unexpected schema {envelope['schema']!r}; expected {SCHEMA!r}"
        )

    conversation_id = envelope["conversation_id"]
    if not isinstance(conversation_id, str) or not conversation_id:
        raise TurnSchemaError("conversation_id must be a non-empty string")
    if len(conversation_id) > _MAX_CONVERSATION_ID_LEN:
        raise TurnSchemaError(
            f"conversation_id exceeds {_MAX_CONVERSATION_ID_LEN} characters"
        )

    key = envelope["idempotency_key"]
    if not isinstance(key, str) or not key:
        raise MissingIdempotencyKey(
            "idempotency_key must be a non-empty string; refusing before dispatch"
        )
    if not _KEY_PATTERN.match(key):
        raise TurnSchemaError(
            "idempotency_key must match "
            f"[A-Za-z0-9][A-Za-z0-9._:-]{{{MIN_IDEMPOTENCY_KEY_LEN - 1},"
            f"{MAX_IDEMPOTENCY_KEY_LEN - 1}}}"
        )

    payload = envelope["payload"]
    if not isinstance(payload, dict):
        raise TurnSchemaError("payload must be a JSON object")
    _canonical_json(payload, "payload")
    _canonical_json(dict(envelope), "turn envelope")

    return copy.deepcopy({field: envelope[field] for field in REQUIRED_FIELDS})


def _digest_of(body: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(dict(body), "turn envelope").encode("utf-8")).hexdigest()


def turn_digest(envelope: Mapping[str, Any]) -> str:
    """Canonical SHA-256 of the whole validated turn."""
    return _digest_of(validate_turn(envelope))


class ReceiptJournal:
    """In-memory receipt store with an explicit restart boundary."""

    def __init__(self, records: Mapping[str, Any] | None = None):
        self._records: dict[str, dict[str, Any]] = {}
        if records is not None:
            self._ingest(records)

    def _ingest(self, records: Mapping[str, Any]) -> None:
        if not isinstance(records, Mapping):
            raise ReceiptCorruption("receipt journal snapshot must be an object")
        for key, record in records.items():
            if not isinstance(key, str) or not _KEY_PATTERN.match(key):
                raise ReceiptCorruption(f"receipt journal holds an invalid key {key!r}")
            self._records[key] = self._validated_record(key, record)

    @staticmethod
    def _validated_record(key: str, record: Any) -> dict[str, Any]:
        if not isinstance(record, Mapping):
            raise ReceiptCorruption(f"receipt for {key!r} must be an object")
        missing = [field for field in _RECEIPT_FIELDS if field not in record]
        if missing:
            raise ReceiptCorruption(f"receipt for {key!r} is missing {sorted(missing)}")
        extra = sorted(set(record) - set(_RECEIPT_FIELDS) - {"result"})
        if extra:
            raise ReceiptCorruption(f"receipt for {key!r} has unknown fields {extra}")
        if record["schema"] != RECEIPT_SCHEMA:
            raise ReceiptCorruption(f"receipt for {key!r} has an unexpected schema")
        if record["idempotency_key"] != key:
            raise ReceiptCorruption(f"receipt for {key!r} carries a different key")
        if record["state"] not in _RECEIPT_STATES:
            raise ReceiptCorruption(
                f"receipt for {key!r} has unknown state {record['state']!r}"
            )
        if record["state"] == STATE_DISPATCHED and "result" not in record:
            raise ReceiptCorruption(f"dispatched receipt for {key!r} lost its result")
        if not isinstance(record["attempts"], int) or record["attempts"] < 0:
            raise ReceiptCorruption(f"receipt for {key!r} has a non-counting attempts field")
        if not isinstance(record["turn_digest"], str) or not record["turn_digest"]:
            raise ReceiptCorruption(f"receipt for {key!r} has no turn digest")
        return copy.deepcopy(dict(record))

    def get(self, key: str) -> dict[str, Any] | None:
        record = self._records.get(key)
        return None if record is None else copy.deepcopy(record)

    def put(self, key: str, record: Mapping[str, Any]) -> None:
        self._records[key] = copy.deepcopy(dict(record))

    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._records))

    def snapshot(self) -> dict[str, Any]:
        """Deep copy: mutating the snapshot cannot touch the live journal."""
        return copy.deepcopy(self._records)

    @classmethod
    def restore(cls, snapshot: Mapping[str, Any]) -> "ReceiptJournal":
        """Rebuild a journal after a restart; corrupt data fails closed."""
        return cls(snapshot)

    def dispatched_count(self) -> int:
        return sum(1 for r in self._records.values() if r["state"] == STATE_DISPATCHED)


class DuplicateTurnGate:
    """Write-ahead dispatch receipt gate for conversation turns.

    The dispatcher port is a single callable ``dispatcher(normalized_turn)``
    that performs the caller-visible dispatch and must be effect-atomic (see
    the module docstring).  Exactly one dispatcher call can be in flight per
    gate instance; every refusal path leaves ``dispatcher`` untouched.
    """

    def __init__(self, journal: ReceiptJournal | None = None):
        self._journal = journal if journal is not None else ReceiptJournal()
        self._dispatch_calls = 0

    @property
    def journal(self) -> ReceiptJournal:
        return self._journal

    @property
    def dispatch_calls(self) -> int:
        """Number of dispatcher invocations attempted through this instance."""
        return self._dispatch_calls

    def receipt(self, idempotency_key: str) -> dict[str, Any] | None:
        return self._journal.get(idempotency_key)

    def receipt_count(self) -> int:
        return len(self._journal.keys())

    def visible_turn_count(self) -> int:
        """User-visible turns durably recorded by this gate's receipts."""
        return self._journal.dispatched_count()

    def submit(
        self,
        envelope: Mapping[str, Any],
        dispatcher: Callable[[dict[str, Any]], Any],
    ) -> TurnOutcome:
        """Validate, gate, and dispatch (or suppress a duplicate of) a turn."""
        turn = validate_turn(envelope)  # fails closed before receipt/dispatch
        key = turn["idempotency_key"]
        digest = _digest_of(turn)

        record = self._journal.get(key)
        if record is None:
            record = {
                "schema": RECEIPT_SCHEMA,
                "state": STATE_INTENT,
                "conversation_id": turn["conversation_id"],
                "idempotency_key": key,
                "turn_digest": digest,
                "attempts": 0,
                "last_error": None,
            }
            self._journal.put(key, record)
            return self._dispatch(turn, dispatcher, resumed=False)

        if record["turn_digest"] != digest:
            raise IdempotencyConflict(
                f"idempotency key {key!r} was replayed with a different turn body; "
                "the stored receipt is preserved and nothing is dispatched"
            )

        if record["state"] == STATE_DISPATCHED:
            return TurnOutcome(
                status=STATUS_REPLAYED,
                duplicate=True,
                resumed=False,
                attempts=record["attempts"],
                receipt=copy.deepcopy(record),
                result=copy.deepcopy(record.get("result")),
            )

        # STATE_INTENT: the receipt provably predates any dispatch effect.
        return self._dispatch(turn, dispatcher, resumed=True)

    def _dispatch(
        self,
        turn: dict[str, Any],
        dispatcher: Callable[[dict[str, Any]], Any],
        *,
        resumed: bool,
    ) -> TurnOutcome:
        key = turn["idempotency_key"]
        record = self._journal.get(key)
        if record is None or record["state"] == STATE_DISPATCHED:  # pragma: no cover
            raise ReceiptCorruption(f"receipt for {key!r} vanished mid-submit")

        record["attempts"] += 1
        record["last_error"] = None
        self._journal.put(key, record)
        self._dispatch_calls += 1

        try:
            result = copy.deepcopy(dispatcher(copy.deepcopy(turn)))
        except Exception as exc:
            record["last_error"] = f"{type(exc).__name__}: {exc}"
            self._journal.put(key, record)
            raise

        record["state"] = STATE_DISPATCHED
        record["result"] = copy.deepcopy(result)
        record["last_error"] = None
        self._journal.put(key, record)

        return TurnOutcome(
            status=STATUS_RESUMED if resumed else STATUS_DISPATCHED,
            duplicate=False,
            resumed=resumed,
            attempts=record["attempts"],
            receipt=copy.deepcopy(record),
            result=copy.deepcopy(result),
        )
