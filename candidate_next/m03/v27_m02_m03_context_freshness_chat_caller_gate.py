"""M02 context-freshness gate for M03 chat-turn acceptance (PRODUCT:F02).

This is a local DEV candidate for the caller boundary in
``deploy/conversation/chat.py``.  It uses the real caller's 32-lowercase-hex
request/conversation identifiers and its SHA-256 context binding.  It does not
modify or import the production service.

The gate fails closed before M03 acceptance unless one M02 freshness receipt:

* has the expected schema and a reproducible digest;
* names the same request, conversation and context as the M03 turn; and
* is valid at the explicit caller-supplied time (``issued_at <= now <
  valid_until``).

A refusal returns an ``ABSTAINED`` decision with ``turn_receipt=None`` and
leaves the acceptance ledger unchanged.  An accepted turn receives one M03
receipt bound to both the request and the M02 receipt digest.  Replaying the
identical turn/receipt pair returns the prior accepted decision, even after a
restart or after the freshness window has since elapsed: replay is an
acknowledgement of work already admitted, never a second acceptance.  Reusing
the request id for different input is refused as a conflict.

``snapshot``/``export_state`` and ``from_snapshot``/``from_state`` model the
caller's durable state without filesystem or other external effects.  A restart
between M02 emission and M03 acceptance therefore cannot duplicate a turn or
leave an acceptance receipt outside the request-indexed ledger.  Only accepted
decisions are durable; a caller may retry an abstained request with genuinely
fresh M02 evidence.

Pure stdlib Python.  No wall clock, network, model call, subprocess, filesystem
write, production mutation, secret, or product-qualification claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import hmac
import json
import re
from typing import Any

SOURCE_REFS = ("PRODUCT:F02",)
M02_RECEIPT_SCHEMA = "JARVIS-M02-CONTEXT-FRESHNESS-RECEIPT/1"
M03_TURN_RECEIPT_SCHEMA = "JARVIS-M03-CONTEXT-FRESHNESS-TURN-RECEIPT/1"
DECISION_SCHEMA = "JARVIS-M03-CONTEXT-FRESHNESS-CALLER-DECISION/1"
STATE_SCHEMA = "JARVIS-M03-CONTEXT-FRESHNESS-CALLER-STATE/1"

ACCEPTED = "ACCEPTED"
ABSTAINED = "ABSTAINED"
MAX_QUESTION_BYTES = 6000  # deploy/conversation/chat.py submit()
MAX_STATE_BYTES = 4 * 1024 * 1024
MAX_STATE_RECORDS = 4096

M02_FIELDS = frozenset(
    {
        "schema",
        "request",
        "conversation",
        "context_sha256",
        "issued_at",
        "valid_until",
        "receipt_sha256",
    }
)
TURN_FIELDS = frozenset(
    {"request", "conversation", "question", "context_sha256"}
)
M03_RECEIPT_FIELDS = frozenset(
    {
        "schema",
        "request",
        "conversation",
        "question_sha256",
        "context_sha256",
        "m02_receipt_sha256",
        "accepted_at",
        "receipt_sha256",
    }
)
DECISION_FIELDS = frozenset(
    {
        "schema",
        "source_refs",
        "request",
        "verdict",
        "accepted",
        "abstained",
        "reason",
        "m02_receipt_sha256",
        "turn_receipt",
        "decision_sha256",
    }
)

REASON_TURN_INVALID = "M03_TURN_INVALID"
REASON_TIME_INVALID = "EVALUATION_TIME_INVALID"
REASON_MISSING = "MISSING_M02_FRESHNESS_RECEIPT"
REASON_RECEIPT_INVALID = "M02_FRESHNESS_RECEIPT_INVALID"
REASON_DIGEST = "M02_FRESHNESS_DIGEST_MISMATCH"
REASON_REQUEST = "M02_REQUEST_MISMATCH"
REASON_CONVERSATION = "M02_CONVERSATION_MISMATCH"
REASON_CONTEXT = "M02_CONTEXT_MISMATCH"
REASON_FUTURE = "M02_FRESHNESS_NOT_YET_VALID"
REASON_STALE = "STALE_M02_FRESHNESS_RECEIPT"
REASON_REPLAY_CONFLICT = "M03_REQUEST_REPLAY_CONFLICT"

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HASH_RE = re.compile(r"[a-f0-9]{64}\Z")


class GateStateError(ValueError):
    """A caller-state snapshot is malformed, inconsistent, or non-canonical."""


def canonical(value: Any) -> str:
    """Return byte-stable JSON, rejecting NaN and non-JSON values."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def _value_sha256(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def question_sha256(question: str) -> str:
    """Match ``chat.py``'s SHA-256 over the exact question text bytes."""
    return hashlib.sha256(question.encode("utf-8")).hexdigest()


def m02_receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Digest all M02 receipt content except the digest field itself."""
    payload = dict(receipt)
    payload.pop("receipt_sha256", None)
    return _value_sha256(payload)


def m03_turn_receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Digest all M03 acceptance-receipt content except its own digest."""
    payload = dict(receipt)
    payload.pop("receipt_sha256", None)
    return _value_sha256(payload)


def decision_digest(decision: Mapping[str, Any]) -> str:
    """Digest a complete caller decision except ``decision_sha256``."""
    payload = dict(decision)
    payload.pop("decision_sha256", None)
    return _value_sha256(payload)


def _plain_mapping(value: Any) -> dict | None:
    if not isinstance(value, Mapping):
        return None
    try:
        result = dict(value)
    except (TypeError, ValueError, RuntimeError):
        return None
    if any(type(key) is not str for key in result):
        return None
    return result


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and _HASH_RE.fullmatch(value) is not None


def _valid_time(value: Any) -> bool:
    return type(value) is int and value >= 0


def _safe_request(turn: Any) -> str | None:
    value = _plain_mapping(turn)
    if value is not None and _valid_id(value.get("request")):
        return value["request"]
    return None


def _validate_turn(turn: Any) -> tuple[dict | None, str | None]:
    value = _plain_mapping(turn)
    if value is None or set(value) != TURN_FIELDS:
        return None, REASON_TURN_INVALID
    if not _valid_id(value["request"]) or not _valid_id(value["conversation"]):
        return None, REASON_TURN_INVALID
    if not _valid_hash(value["context_sha256"]):
        return None, REASON_TURN_INVALID
    question = value["question"]
    if not isinstance(question, str) or not question.strip():
        return None, REASON_TURN_INVALID
    try:
        question_size = len(question.encode("utf-8"))
    except UnicodeEncodeError:
        return None, REASON_TURN_INVALID
    if question_size > MAX_QUESTION_BYTES:
        return None, REASON_TURN_INVALID
    return {
        "request": value["request"],
        "conversation": value["conversation"],
        "question": question,
        "context_sha256": value["context_sha256"],
    }, None


def _validate_m02(receipt: Any) -> tuple[dict | None, str | None]:
    value = _plain_mapping(receipt)
    if value is None or set(value) != M02_FIELDS:
        return None, REASON_RECEIPT_INVALID
    if value["schema"] != M02_RECEIPT_SCHEMA:
        return None, REASON_RECEIPT_INVALID
    if not _valid_id(value["request"]) or not _valid_id(value["conversation"]):
        return None, REASON_RECEIPT_INVALID
    if not _valid_hash(value["context_sha256"]):
        return None, REASON_RECEIPT_INVALID
    if not _valid_time(value["issued_at"]) or not _valid_time(value["valid_until"]):
        return None, REASON_RECEIPT_INVALID
    if value["valid_until"] <= value["issued_at"]:
        return None, REASON_RECEIPT_INVALID
    claimed = value["receipt_sha256"]
    if not _valid_hash(claimed):
        return None, REASON_RECEIPT_INVALID
    try:
        computed = m02_receipt_digest(value)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError):
        return None, REASON_RECEIPT_INVALID
    if not hmac.compare_digest(computed, claimed):
        return None, REASON_DIGEST
    return deepcopy(value), None


def issue_m02_freshness_receipt(
    *,
    request: str,
    conversation: str,
    context_sha256: str,
    issued_at: int,
    valid_until: int,
) -> dict:
    """Build the deterministic M02 receipt consumed by the caller gate.

    The helper defines the candidate handoff; it does not claim that a real M02
    service emitted or qualified anything.  Invalid construction arguments are
    programmer errors and raise ``ValueError`` rather than creating a receipt.
    """
    receipt = {
        "schema": M02_RECEIPT_SCHEMA,
        "request": request,
        "conversation": conversation,
        "context_sha256": context_sha256,
        "issued_at": issued_at,
        "valid_until": valid_until,
    }
    if not _valid_id(request) or not _valid_id(conversation):
        raise ValueError("request and conversation must be 32 lowercase hex characters")
    if not _valid_hash(context_sha256):
        raise ValueError("context_sha256 must be 64 lowercase hex characters")
    if not _valid_time(issued_at) or not _valid_time(valid_until):
        raise ValueError("freshness times must be non-negative integers")
    if valid_until <= issued_at:
        raise ValueError("valid_until must be later than issued_at")
    receipt["receipt_sha256"] = m02_receipt_digest(receipt)
    return receipt


# A concise alias for callers that treat the M02 handoff as a pure builder.
make_freshness_receipt = issue_m02_freshness_receipt


def _abstained(
    request: str | None, reason: str, m02_digest: str | None = None
) -> dict:
    decision = {
        "schema": DECISION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "request": request,
        "verdict": ABSTAINED,
        "accepted": False,
        "abstained": True,
        "reason": reason,
        "m02_receipt_sha256": m02_digest,
        "turn_receipt": None,
    }
    decision["decision_sha256"] = decision_digest(decision)
    return decision


def _accepted(request: str, m02_digest: str, turn_receipt: dict) -> dict:
    decision = {
        "schema": DECISION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "request": request,
        "verdict": ACCEPTED,
        "accepted": True,
        "abstained": False,
        "reason": "FRESH_M02_CONTEXT_BINDINGS_VALID",
        "m02_receipt_sha256": m02_digest,
        "turn_receipt": turn_receipt,
    }
    decision["decision_sha256"] = decision_digest(decision)
    return decision


class ContextFreshnessChatCallerGate:
    """Request-indexed, restart-safe M02 -> M03 chat caller gate."""

    def __init__(self) -> None:
        self._records: dict[str, dict] = {}

    @property
    def acceptance_count(self) -> int:
        return len(self._records)

    @property
    def decisions(self) -> tuple[dict, ...]:
        """Accepted decisions in request-id order, returned as deep copies."""
        return tuple(
            deepcopy(self._records[request]["decision"])
            for request in sorted(self._records)
        )

    @property
    def turn_receipts(self) -> tuple[dict, ...]:
        return tuple(
            deepcopy(decision["turn_receipt"]) for decision in self.decisions
        )

    def decide(self, turn: Any, m02_receipt: Any, *, now: Any) -> dict:
        """Return one decision; mutate the ledger only on first acceptance.

        Validation and receipt construction finish before the single ledger
        assignment.  Every refusal therefore leaves ``snapshot()`` unchanged.
        """
        turn_core, turn_error = _validate_turn(turn)
        if turn_core is None:
            return _abstained(_safe_request(turn), turn_error or REASON_TURN_INVALID)
        request = turn_core["request"]

        if not _valid_time(now):
            return _abstained(request, REASON_TIME_INVALID)
        if m02_receipt is None:
            return _abstained(request, REASON_MISSING)
        m02_core, m02_error = _validate_m02(m02_receipt)
        if m02_core is None:
            return _abstained(request, m02_error or REASON_RECEIPT_INVALID)

        m02_digest = m02_core["receipt_sha256"]
        if m02_core["request"] != request:
            return _abstained(request, REASON_REQUEST, m02_digest)
        if m02_core["conversation"] != turn_core["conversation"]:
            return _abstained(request, REASON_CONVERSATION, m02_digest)
        if m02_core["context_sha256"] != turn_core["context_sha256"]:
            return _abstained(request, REASON_CONTEXT, m02_digest)

        # The replay key includes the complete immutable inputs, but not time:
        # acknowledging an old admission is not a new freshness evaluation.
        try:
            attempt_sha256 = _value_sha256(
                {"m02_receipt": m02_core, "turn": turn_core}
            )
        except (TypeError, ValueError, OverflowError, UnicodeEncodeError):
            return _abstained(request, REASON_TURN_INVALID, m02_digest)
        previous = self._records.get(request)
        if previous is not None:
            if hmac.compare_digest(previous["attempt_sha256"], attempt_sha256):
                return deepcopy(previous["decision"])
            return _abstained(request, REASON_REPLAY_CONFLICT, m02_digest)

        if now < m02_core["issued_at"]:
            return _abstained(request, REASON_FUTURE, m02_digest)
        if now >= m02_core["valid_until"]:
            return _abstained(request, REASON_STALE, m02_digest)

        receipt = {
            "schema": M03_TURN_RECEIPT_SCHEMA,
            "request": request,
            "conversation": turn_core["conversation"],
            "question_sha256": question_sha256(turn_core["question"]),
            "context_sha256": turn_core["context_sha256"],
            "m02_receipt_sha256": m02_digest,
            "accepted_at": now,
        }
        receipt["receipt_sha256"] = m03_turn_receipt_digest(receipt)
        decision = _accepted(request, m02_digest, receipt)
        # Fail before the ledger write if any value is not canonical JSON.
        canonical(decision)
        self._records[request] = {
            "attempt_sha256": attempt_sha256,
            "decision": deepcopy(decision),
        }
        return deepcopy(decision)

    accept_turn = decide

    def snapshot(self) -> dict:
        """Return a deterministic, JSON-safe durable-state snapshot."""
        body = {
            "schema": STATE_SCHEMA,
            "records": [
                deepcopy(self._records[request]) for request in sorted(self._records)
            ],
        }
        return {**body, "state_sha256": _value_sha256(body)}

    def export_state(self) -> str:
        return canonical(self.snapshot())

    @classmethod
    def from_snapshot(cls, snapshot: Any) -> "ContextFreshnessChatCallerGate":
        """Restore only a structurally and cryptographically self-consistent state."""
        body = _plain_mapping(snapshot)
        if body is None or set(body) != {"schema", "records", "state_sha256"}:
            raise GateStateError("invalid state shape")
        if body["schema"] != STATE_SCHEMA or not _valid_hash(body["state_sha256"]):
            raise GateStateError("invalid state schema or digest shape")
        records = body["records"]
        if type(records) is not list or len(records) > MAX_STATE_RECORDS:
            raise GateStateError("invalid state records")
        try:
            expected_state = _value_sha256(
                {"schema": body["schema"], "records": records}
            )
        except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
            raise GateStateError("state is not canonical JSON") from exc
        if not hmac.compare_digest(expected_state, body["state_sha256"]):
            raise GateStateError("state digest mismatch")

        gate = cls()
        for record in records:
            item = _plain_mapping(record)
            if item is None or set(item) != {"attempt_sha256", "decision"}:
                raise GateStateError("invalid state record")
            if not _valid_hash(item["attempt_sha256"]):
                raise GateStateError("invalid attempt digest")
            decision = _validate_accepted_decision(item["decision"])
            request = decision["request"]
            if request in gate._records:
                raise GateStateError("duplicate request in state")
            gate._records[request] = {
                "attempt_sha256": item["attempt_sha256"],
                "decision": deepcopy(decision),
            }
        return gate

    @classmethod
    def restore(cls, snapshot: Any) -> "ContextFreshnessChatCallerGate":
        return cls.from_snapshot(snapshot)

    @classmethod
    def from_state(cls, encoded: Any) -> "ContextFreshnessChatCallerGate":
        if not isinstance(encoded, str) or len(encoded.encode("utf-8")) > MAX_STATE_BYTES:
            raise GateStateError("invalid encoded state")
        try:
            snapshot = json.loads(encoded)
        except (ValueError, TypeError) as exc:
            raise GateStateError("invalid encoded state JSON") from exc
        return cls.from_snapshot(snapshot)


def _validate_accepted_decision(value: Any) -> dict:
    decision = _plain_mapping(value)
    if decision is None or set(decision) != DECISION_FIELDS:
        raise GateStateError("invalid accepted-decision shape")
    if decision["schema"] != DECISION_SCHEMA:
        raise GateStateError("invalid accepted-decision schema")
    if decision["source_refs"] != list(SOURCE_REFS):
        raise GateStateError("invalid accepted-decision source refs")
    if not _valid_id(decision["request"]):
        raise GateStateError("invalid accepted-decision request")
    if not (
        decision["verdict"] == ACCEPTED
        and decision["accepted"] is True
        and decision["abstained"] is False
        and decision["reason"] == "FRESH_M02_CONTEXT_BINDINGS_VALID"
    ):
        raise GateStateError("state contains a non-acceptance decision")
    if not _valid_hash(decision["m02_receipt_sha256"]):
        raise GateStateError("invalid M02 binding in state")
    if not _valid_hash(decision["decision_sha256"]):
        raise GateStateError("invalid decision digest shape")

    receipt = _plain_mapping(decision["turn_receipt"])
    if receipt is None or set(receipt) != M03_RECEIPT_FIELDS:
        raise GateStateError("invalid M03 receipt shape")
    if receipt["schema"] != M03_TURN_RECEIPT_SCHEMA:
        raise GateStateError("invalid M03 receipt schema")
    if receipt["request"] != decision["request"] or not _valid_id(
        receipt["conversation"]
    ):
        raise GateStateError("orphaned or misbound M03 receipt")
    if not _valid_hash(receipt["question_sha256"]) or not _valid_hash(
        receipt["context_sha256"]
    ):
        raise GateStateError("invalid M03 content binding")
    if receipt["m02_receipt_sha256"] != decision["m02_receipt_sha256"]:
        raise GateStateError("M02/M03 digest binding mismatch")
    if not _valid_time(receipt["accepted_at"]):
        raise GateStateError("invalid M03 acceptance time")
    if not _valid_hash(receipt["receipt_sha256"]):
        raise GateStateError("invalid M03 receipt digest shape")
    try:
        if not hmac.compare_digest(
            m03_turn_receipt_digest(receipt), receipt["receipt_sha256"]
        ):
            raise GateStateError("M03 receipt digest mismatch")
        if not hmac.compare_digest(
            decision_digest(decision), decision["decision_sha256"]
        ):
            raise GateStateError("decision digest mismatch")
        canonical(decision)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise GateStateError("decision is not canonical JSON") from exc
    return deepcopy(decision)


# Explicit alias naming both milestones, useful at the integration boundary.
M02M03ContextFreshnessGate = ContextFreshnessChatCallerGate


__all__ = [
    "SOURCE_REFS",
    "M02_RECEIPT_SCHEMA",
    "M03_TURN_RECEIPT_SCHEMA",
    "DECISION_SCHEMA",
    "STATE_SCHEMA",
    "ACCEPTED",
    "ABSTAINED",
    "MAX_QUESTION_BYTES",
    "REASON_TURN_INVALID",
    "REASON_TIME_INVALID",
    "REASON_MISSING",
    "REASON_RECEIPT_INVALID",
    "REASON_DIGEST",
    "REASON_REQUEST",
    "REASON_CONVERSATION",
    "REASON_CONTEXT",
    "REASON_FUTURE",
    "REASON_STALE",
    "REASON_REPLAY_CONFLICT",
    "GateStateError",
    "ContextFreshnessChatCallerGate",
    "M02M03ContextFreshnessGate",
    "canonical",
    "question_sha256",
    "m02_receipt_digest",
    "m03_turn_receipt_digest",
    "decision_digest",
    "issue_m02_freshness_receipt",
    "make_freshness_receipt",
]
