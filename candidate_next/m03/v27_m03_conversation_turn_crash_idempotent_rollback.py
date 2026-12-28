"""Crash-safe, idempotent conversation turns at the M03 rollback boundary.

This is a local DEV candidate, not a product-qualification claim.  It connects
one caller-supplied consumer function to an in-memory conversation state.  The
state and :class:`TurnStore` have explicit snapshots so tests can simulate a
process restart without filesystem, network, subprocess, clock, or production
effects.

Protocol for a new turn
-----------------------
1. Validate the exact JSON envelope and bind its idempotency key to the
   canonical SHA-256 of the whole turn *before* invoking the consumer.
2. Persist the pre-effect state, invoke the consumer once, then apply its JSON
   object result to the conversation once.
3. Persist a rollback-boundary receipt before creating the acknowledgement.
   The receipt carries the original turn result and the before/after state
   hashes.  A replay returns that original acknowledgement byte-for-byte; it
   never invokes the consumer or mutates conversation state again.

A crash after the side effect but before the receipt is deliberately *not*
converted into a success.  Recovery restores the persisted pre-effect state,
persists a ``ROLLED_BACK`` receipt before an ``ABSTAINED`` acknowledgement,
and permanently rejects replay of that turn key.  This conservative ambiguity
rule is important: retrying an effect whose receipt was never observed could
otherwise apply it twice.

A crash after a receipt but before its acknowledgement is different: the
receipt already determines the outcome.  Recovery recreates the determined
acknowledgement without another effect (or without another rollback).

The real ``candidate_next/m01/consumer_8f73b84c99a6.py`` adapter is pure and
read-only.  The sibling tests connect it through the callable consumer port;
this module does not modify or make claims about that adapter's evidence.

References: PRODUCT:F02, PRODUCT:F03, PRODUCT:F04.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Callable, Mapping

__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "ACK_SCHEMA",
    "STATE_SCHEMA",
    "SOURCE_REFS",
    "CONSUMER_ADAPTER",
    "TURN_FIELDS",
    "STATUS_ACKNOWLEDGED",
    "STATUS_ABSTAINED",
    "STATUS_REJECTED",
    "RECEIPT_COMMITTED",
    "RECEIPT_ROLLED_BACK",
    "TurnRefusal",
    "SimulatedCrash",
    "TurnStore",
    "ConversationState",
    "ConversationTurnBoundary",
    "canonical_json",
    "sha256_hex",
    "validate_turn",
]

SCHEMA = "jarvis.m03.conversation-turn-crash-idempotent-rollback.v1"
RECEIPT_SCHEMA = "jarvis.m03.conversation-turn-rollback-receipt.v1"
ACK_SCHEMA = "jarvis.m03.conversation-turn-acknowledgement.v1"
STATE_SCHEMA = "jarvis.m03.conversation-state.v1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F03", "PRODUCT:F04")
CONSUMER_ADAPTER = "candidate_next/m01/consumer_8f73b84c99a6.py"
TURN_FIELDS = ("schema", "conversation_id", "idempotency_key", "epoch", "request")

STATUS_ACKNOWLEDGED = "ACKNOWLEDGED"
STATUS_ABSTAINED = "ABSTAINED"
STATUS_REJECTED = "REJECTED"
RECEIPT_COMMITTED = "COMMITTED"
RECEIPT_ROLLED_BACK = "ROLLED_BACK"

REASON_SCHEMA_INVALID = "SCHEMA_INVALID"
REASON_STALE_EPOCH = "STALE_EPOCH"
REASON_STALE_REPLAY = "STALE_IDEMPOTENCY_REPLAY"
REASON_KEY_CONFLICT = "IDEMPOTENCY_KEY_CONFLICT"
REASON_ROLLBACK_REPLAY = "DUPLICATE_TURN_AFTER_ROLLBACK"
REASON_STORE_INTEGRITY = "DURABLE_RECORD_INTEGRITY"
REASON_CONSUMER_INVALID = "CONSUMER_INVALID"
REASON_CONSUMER_FAILED = "CONSUMER_FAILED"
REASON_RESULT_INVALID = "CONSUMER_RESULT_INVALID"
REASON_SIDE_EFFECT_FAILED = "SIDE_EFFECT_FAILED"
REASON_CRASH_AFTER_EFFECT = "CRASH_AFTER_SIDE_EFFECT_BEFORE_RECEIPT"
REASON_CRASH_BEFORE_RECEIPT = "CRASH_BEFORE_RECEIPT"

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESULT_BYTES = 1024 * 1024
_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


class TurnRefusal(ValueError):
    """A structural refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class SimulatedCrash(BaseException):
    """A process crash fixture.

    It intentionally derives from ``BaseException``: normal ``Exception``
    cleanup cannot accidentally turn the simulated crash into a successful
    retry.  Restart is represented by rebuilding store and state snapshots.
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


def _json_copy(value: Any, field: str, limit: int) -> Any:
    """Validate exact JSON round-trip semantics and return a detached copy."""
    try:
        encoded = canonical_json(value)
        decoded = json.loads(encoded)
        # Comparing canonical forms also rejects bool/int key confusion and
        # containers such as tuples that do not preserve their JSON type.
        if canonical_json(decoded) != encoded or decoded != value:
            raise TurnRefusal(REASON_SCHEMA_INVALID, f"{field} is not exact JSON")
    except TurnRefusal:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise TurnRefusal(REASON_SCHEMA_INVALID, f"{field} is not JSON-safe") from exc
    if len(encoded.encode("utf-8")) > limit:
        raise TurnRefusal(REASON_SCHEMA_INVALID, f"{field} exceeds {limit} UTF-8 bytes")
    return decoded


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def validate_turn(turn: Any) -> dict:
    """Validate and detach one exact conversation-turn envelope.

    The 32-lowercase-hex identities mirror the existing chat/consumer contract.
    Missing and additional fields, bool epochs, non-object requests, and values
    that merely coerce to JSON are all refused before any durable mutation.
    """
    if type(turn) is not dict:
        raise TurnRefusal(REASON_SCHEMA_INVALID, "turn must be a JSON object")
    missing = [field for field in TURN_FIELDS if field not in turn]
    extra = sorted(set(turn) - set(TURN_FIELDS), key=str)
    if missing or extra:
        raise TurnRefusal(
            REASON_SCHEMA_INVALID,
            f"turn fields differ from {list(TURN_FIELDS)!r}; missing={missing!r}, extra={extra!r}",
        )
    if turn["schema"] != SCHEMA:
        raise TurnRefusal(REASON_SCHEMA_INVALID, f"schema must be {SCHEMA!r}")
    if not _valid_id(turn["conversation_id"]):
        raise TurnRefusal(REASON_SCHEMA_INVALID, "conversation_id must be 32 lowercase hex characters")
    if not _valid_id(turn["idempotency_key"]):
        raise TurnRefusal(REASON_SCHEMA_INVALID, "idempotency_key must be 32 lowercase hex characters")
    if type(turn["epoch"]) is not int or turn["epoch"] < 0:
        raise TurnRefusal(REASON_SCHEMA_INVALID, "epoch must be a non-negative int, never bool")
    if type(turn["request"]) is not dict:
        raise TurnRefusal(REASON_SCHEMA_INVALID, "request must be a JSON object")
    normalized = {
        "schema": SCHEMA,
        "conversation_id": turn["conversation_id"],
        "idempotency_key": turn["idempotency_key"],
        "epoch": turn["epoch"],
        "request": _json_copy(turn["request"], "request", MAX_REQUEST_BYTES),
    }
    # Hashing the complete validated envelope binds key, scope, epoch and input.
    normalized["request_sha256"] = sha256_hex(canonical_json(normalized))
    return normalized


def _wire_turn(normalized: Mapping[str, Any]) -> dict:
    return {field: copy.deepcopy(normalized[field]) for field in TURN_FIELDS}


def _safe_key(turn: Any) -> str | None:
    if isinstance(turn, Mapping) and _valid_id(turn.get("idempotency_key")):
        return turn["idempotency_key"]
    return None


def _rejection(reason: str, key: str | None, detail: str = "") -> dict:
    result = {
        "schema": ACK_SCHEMA,
        "status": STATUS_REJECTED,
        "reason": reason,
        "idempotency_key": key,
        "turn_result": None,
        "receipt": None,
    }
    if detail:
        result["detail"] = detail[:240]
    return result


def _receipt_digest(receipt: Mapping[str, Any]) -> str:
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return sha256_hex(canonical_json(body))


def _make_receipt(
    normalized: Mapping[str, Any],
    status: str,
    reason: str,
    turn_result: dict | None,
    before_state: Mapping[str, Any],
    after_state: Mapping[str, Any],
) -> dict:
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "kind": "ROLLBACK_BOUNDARY_RECEIPT",
        "status": status,
        "reason": reason,
        "conversation_id": normalized["conversation_id"],
        "idempotency_key": normalized["idempotency_key"],
        "epoch": normalized["epoch"],
        "request_sha256": normalized["request_sha256"],
        "turn_result": copy.deepcopy(turn_result),
        "before_state_sha256": sha256_hex(canonical_json(before_state)),
        "after_state_sha256": sha256_hex(canonical_json(after_state)),
        "rollback_safe": True,
        "source_refs": list(SOURCE_REFS),
    }
    receipt["receipt_sha256"] = _receipt_digest(receipt)
    return receipt


def _ack_from_receipt(receipt: Mapping[str, Any]) -> dict:
    committed = receipt["status"] == RECEIPT_COMMITTED
    return {
        "schema": ACK_SCHEMA,
        "status": STATUS_ACKNOWLEDGED if committed else STATUS_ABSTAINED,
        "reason": "" if committed else receipt["reason"],
        "idempotency_key": receipt["idempotency_key"],
        "turn_result": copy.deepcopy(receipt["turn_result"]),
        "receipt": copy.deepcopy(dict(receipt)),
        "acknowledged_after_receipt": True,
    }


class ConversationState:
    """Restart-transparent conversation fixture with one crash injection point."""

    def __init__(
        self,
        conversations: dict | None = None,
        mutation_count: int = 0,
        *,
        crash_after_effect: bool = False,
    ) -> None:
        self.conversations = copy.deepcopy(conversations or {})
        self.mutation_count = mutation_count
        self.crash_after_effect = crash_after_effect
        self.effect_keys: list[str] = []

    def snapshot(self) -> dict:
        return {
            "schema": STATE_SCHEMA,
            "conversations": copy.deepcopy(self.conversations),
            "mutation_count": self.mutation_count,
            "effect_keys": list(self.effect_keys),
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any], *, crash_after_effect: bool = False) -> "ConversationState":
        state = cls(crash_after_effect=crash_after_effect)
        state.restore(snapshot)
        return state

    def restore(self, snapshot: Mapping[str, Any]) -> None:
        if not isinstance(snapshot, Mapping) or snapshot.get("schema") != STATE_SCHEMA:
            raise TurnRefusal(REASON_STORE_INTEGRITY, "invalid conversation-state snapshot")
        conversations = snapshot.get("conversations")
        mutation_count = snapshot.get("mutation_count")
        effect_keys = snapshot.get("effect_keys")
        if type(conversations) is not dict or type(mutation_count) is not int or mutation_count < 0:
            raise TurnRefusal(REASON_STORE_INTEGRITY, "malformed conversation-state snapshot")
        if type(effect_keys) is not list or any(not _valid_id(key) for key in effect_keys):
            raise TurnRefusal(REASON_STORE_INTEGRITY, "malformed effect-key journal")
        _json_copy(snapshot, "state snapshot", MAX_RESULT_BYTES * 4)
        self.conversations = copy.deepcopy(conversations)
        self.mutation_count = mutation_count
        self.effect_keys = list(effect_keys)

    def apply(self, normalized: Mapping[str, Any], turn_result: dict) -> None:
        """Append one effect, optionally crashing before the caller can receipt it."""
        key = normalized["idempotency_key"]
        conversation = normalized["conversation_id"]
        turns = self.conversations.setdefault(conversation, {})
        if key in turns:
            # This is defensive only; the durable boundary should catch replay first.
            raise TurnRefusal(REASON_KEY_CONFLICT, "conversation already contains this turn key")
        turns[key] = copy.deepcopy(turn_result)
        self.effect_keys.append(key)
        self.mutation_count += 1
        if self.crash_after_effect:
            raise SimulatedCrash("crash after conversation mutation and before rollback receipt")


class TurnStore:
    """In-memory durable-record fixture; snapshots model committed storage."""

    def __init__(self) -> None:
        self.intents: dict[str, dict] = {}
        self.receipts: dict[str, dict] = {}
        self.acknowledgements: dict[str, dict] = {}
        self.events: list[dict] = []
        self.replay_count = 0

    @property
    def success_receipts(self) -> dict[str, dict]:
        return {
            key: receipt
            for key, receipt in self.receipts.items()
            if receipt.get("status") == RECEIPT_COMMITTED
        }

    @property
    def rollback_receipts(self) -> dict[str, dict]:
        return {
            key: receipt
            for key, receipt in self.receipts.items()
            if receipt.get("status") == RECEIPT_ROLLED_BACK
        }

    def snapshot(self) -> dict:
        return {
            "intents": copy.deepcopy(self.intents),
            "receipts": copy.deepcopy(self.receipts),
            "acknowledgements": copy.deepcopy(self.acknowledgements),
            "events": copy.deepcopy(self.events),
            "replay_count": self.replay_count,
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "TurnStore":
        if not isinstance(snapshot, Mapping):
            raise TurnRefusal(REASON_STORE_INTEGRITY, "store snapshot must be a mapping")
        store = cls()
        for field in ("intents", "receipts", "acknowledgements"):
            value = snapshot.get(field, {})
            if type(value) is not dict:
                raise TurnRefusal(REASON_STORE_INTEGRITY, f"store {field} must be an object")
            setattr(store, field, copy.deepcopy(value))
        events = snapshot.get("events", [])
        replay_count = snapshot.get("replay_count", 0)
        if type(events) is not list or type(replay_count) is not int or replay_count < 0:
            raise TurnRefusal(REASON_STORE_INTEGRITY, "malformed store journal")
        store.events = copy.deepcopy(events)
        store.replay_count = replay_count
        return store


class ConversationTurnBoundary:
    """Single-writer conversation-turn coordinator with fail-closed replay."""

    def __init__(
        self,
        store: TurnStore,
        state: ConversationState,
        *,
        epoch: int = 0,
        crash_after_receipt_before_ack: bool = False,
    ) -> None:
        if type(epoch) is not int or epoch < 0:
            raise ValueError("epoch must be a non-negative int")
        self.store = store
        self.state = state
        self.epoch = epoch
        self.crash_after_receipt_before_ack = crash_after_receipt_before_ack

    def _record(self, event: str, key: str, status: str, receipt_sha256: str | None = None) -> None:
        record = {"event": event, "idempotency_key": key, "status": status}
        if receipt_sha256 is not None:
            record["receipt_sha256"] = receipt_sha256
        self.store.events.append(record)

    def _validate_record_receipt(self, normalized: Mapping[str, Any], record: Mapping[str, Any]) -> dict | None:
        receipt = self.store.receipts.get(normalized["idempotency_key"])
        if receipt is None:
            return None
        if type(receipt) is not dict:
            raise TurnRefusal(REASON_STORE_INTEGRITY, "receipt is not an object")
        try:
            digest = _receipt_digest(receipt)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TurnRefusal(REASON_STORE_INTEGRITY, "receipt is not canonical JSON") from exc
        expected_identity = (
            normalized["conversation_id"],
            normalized["idempotency_key"],
            normalized["epoch"],
            normalized["request_sha256"],
        )
        identity = (
            receipt.get("conversation_id"),
            receipt.get("idempotency_key"),
            receipt.get("epoch"),
            receipt.get("request_sha256"),
        )
        if (
            receipt.get("schema") != RECEIPT_SCHEMA
            or receipt.get("status") not in (RECEIPT_COMMITTED, RECEIPT_ROLLED_BACK)
            or receipt.get("receipt_sha256") != digest
            or not _HEX64_RE.fullmatch(str(receipt.get("receipt_sha256", "")))
            or identity != expected_identity
            or record.get("request_sha256") != normalized["request_sha256"]
        ):
            raise TurnRefusal(REASON_STORE_INTEGRITY, "receipt does not match its durable turn identity")
        return receipt

    def _emit_ack(self, receipt: dict) -> dict:
        """Persist acknowledgement strictly after its determining receipt."""
        key = receipt["idempotency_key"]
        existing = self.store.acknowledgements.get(key)
        expected = _ack_from_receipt(receipt)
        if existing is not None:
            if existing != expected:
                raise TurnRefusal(REASON_STORE_INTEGRITY, "acknowledgement diverges from receipt")
            return copy.deepcopy(existing)
        if self.crash_after_receipt_before_ack:
            # The receipt is already durable; no code below runs in this process.
            self.crash_after_receipt_before_ack = False
            raise SimulatedCrash("crash after rollback-boundary receipt and before acknowledgement")
        self.store.acknowledgements[key] = copy.deepcopy(expected)
        self._record("acknowledgement", key, expected["status"], receipt["receipt_sha256"])
        return copy.deepcopy(expected)

    def _abstain(self, normalized: Mapping[str, Any], reason: str) -> dict:
        key = normalized["idempotency_key"]
        record = self.store.intents[key]
        before = record["before_state"]
        self.state.restore(before)
        receipt = _make_receipt(
            normalized,
            RECEIPT_ROLLED_BACK,
            reason,
            None,
            before,
            self.state.snapshot(),
        )
        self.store.receipts[key] = receipt
        record["status"] = RECEIPT_ROLLED_BACK
        self._record("rollback_receipt", key, RECEIPT_ROLLED_BACK, receipt["receipt_sha256"])
        return self._emit_ack(receipt)

    def recover(self) -> list[dict]:
        """Resolve all crash windows without repeating a consumer or an effect."""
        recovered: list[dict] = []
        for key in sorted(self.store.intents):
            record = self.store.intents[key]
            if not isinstance(record, dict) or type(record.get("turn")) is not dict:
                raise TurnRefusal(REASON_STORE_INTEGRITY, "malformed durable intent")
            normalized = validate_turn(record["turn"])
            if record.get("request_sha256") != normalized["request_sha256"]:
                raise TurnRefusal(REASON_STORE_INTEGRITY, "durable intent hash mismatch")
            status = record.get("status")
            receipt = self.store.receipts.get(key)
            if receipt is not None:
                checked = self._validate_record_receipt(normalized, record)
                if checked is not None:
                    acknowledgement = self.store.acknowledgements.get(key)
                    if acknowledgement is None:
                        # Receipt-before-ack crash: complete bookkeeping only.
                        recovered.append(self._emit_ack(checked))
                    elif acknowledgement != _ack_from_receipt(checked):
                        raise TurnRefusal(
                            REASON_STORE_INTEGRITY,
                            "acknowledgement diverges from its durable receipt",
                        )
                continue
            if status in (RECEIPT_COMMITTED, RECEIPT_ROLLED_BACK):
                raise TurnRefusal(REASON_STORE_INTEGRITY, "terminal intent has no receipt")
            if status not in ("PREPARED", "EFFECT_STARTED", "EFFECT_APPLIED"):
                raise TurnRefusal(REASON_STORE_INTEGRITY, "unknown durable intent status")
            before = record.get("before_state")
            if not isinstance(before, Mapping):
                raise TurnRefusal(REASON_STORE_INTEGRITY, "intent has no restorable pre-effect state")
            before_digest = sha256_hex(canonical_json(before))
            current_digest = sha256_hex(canonical_json(self.state.snapshot()))
            reason = (
                REASON_CRASH_AFTER_EFFECT
                if current_digest != before_digest
                else REASON_CRASH_BEFORE_RECEIPT
            )
            recovered.append(self._abstain(normalized, reason))
        return recovered

    def submit(self, raw_turn: Any, consumer: Callable[[dict], dict]) -> dict:
        """Submit or replay one turn through the connected consumer port.

        Caller-input rejections return ``REJECTED`` and do not mutate state or
        storage.  ``ABSTAINED`` is a durable rollback outcome, not a success.
        ``SimulatedCrash`` intentionally escapes for an explicit restart.
        """
        try:
            normalized = validate_turn(raw_turn)
        except TurnRefusal as exc:
            return _rejection(REASON_SCHEMA_INVALID, _safe_key(raw_turn), str(exc))
        key = normalized["idempotency_key"]
        if normalized["epoch"] != self.epoch:
            return _rejection(REASON_STALE_EPOCH, key)
        if not callable(consumer):
            return _rejection(REASON_CONSUMER_INVALID, key)

        # A valid submission is also a recovery opportunity after restart.
        # Durable corruption is a rejection, never an accidental exception path
        # that could be mistaken for a successful replay.
        try:
            recovered = self.recover()
        except TurnRefusal as exc:
            return _rejection(REASON_STORE_INTEGRITY, key, str(exc))
        existing = self.store.intents.get(key)
        if existing is not None:
            if not isinstance(existing, dict) or existing.get("epoch") != normalized["epoch"]:
                return _rejection(REASON_STALE_REPLAY, key)
            if existing.get("request_sha256") != normalized["request_sha256"]:
                return _rejection(REASON_KEY_CONFLICT, key)
            if existing.get("epoch") != self.epoch:
                return _rejection(REASON_STALE_REPLAY, key)
            try:
                receipt = self._validate_record_receipt(normalized, existing)
            except TurnRefusal as exc:
                return _rejection(REASON_STORE_INTEGRITY, key, str(exc))
            if receipt is not None:
                if receipt["status"] == RECEIPT_ROLLED_BACK:
                    return _rejection(REASON_ROLLBACK_REPLAY, key)
                acknowledgement = self.store.acknowledgements.get(key)
                if acknowledgement is None:
                    return _rejection(REASON_STORE_INTEGRITY, key, "committed receipt has no acknowledgement")
                self.store.replay_count += 1
                return copy.deepcopy(acknowledgement)
            # recover() resolves every receipt-less intent, so reaching here is
            # evidence of an inconsistent store rather than permission to retry.
            return _rejection(REASON_STORE_INTEGRITY, key, "receipt-less intent survived recovery")
        if key in self.store.receipts:
            return _rejection(REASON_STORE_INTEGRITY, key, "receipt exists without an intent")
        if recovered:
            # Recovery of other keys is complete; this new key remains admissible.
            pass

        before = self.state.snapshot()
        wire_turn = _wire_turn(normalized)
        self.store.intents[key] = {
            "turn": wire_turn,
            "request_sha256": normalized["request_sha256"],
            "conversation_id": normalized["conversation_id"],
            "epoch": normalized["epoch"],
            "before_state": copy.deepcopy(before),
            "status": "PREPARED",
        }
        try:
            raw_result = consumer(copy.deepcopy(normalized["request"]))
        except SimulatedCrash:
            raise
        except Exception:
            return self._abstain(normalized, REASON_CONSUMER_FAILED)
        try:
            turn_result = _json_copy(raw_result, "consumer result", MAX_RESULT_BYTES)
            if type(turn_result) is not dict:
                raise TurnRefusal(REASON_RESULT_INVALID, "consumer result must be a JSON object")
        except TurnRefusal:
            return self._abstain(normalized, REASON_RESULT_INVALID)

        self.store.intents[key]["status"] = "EFFECT_STARTED"
        self._record("effect_started", key, "EFFECT_STARTED")
        try:
            self.state.apply(normalized, turn_result)
        except SimulatedCrash:
            raise
        except Exception:
            return self._abstain(normalized, REASON_SIDE_EFFECT_FAILED)
        self.store.intents[key]["status"] = "EFFECT_APPLIED"
        self._record("effect_applied", key, "EFFECT_APPLIED")

        receipt = _make_receipt(
            normalized,
            RECEIPT_COMMITTED,
            "",
            turn_result,
            before,
            self.state.snapshot(),
        )
        self.store.receipts[key] = receipt
        self.store.intents[key]["status"] = RECEIPT_COMMITTED
        self._record("rollback_receipt", key, RECEIPT_COMMITTED, receipt["receipt_sha256"])
        return self._emit_ack(receipt)
