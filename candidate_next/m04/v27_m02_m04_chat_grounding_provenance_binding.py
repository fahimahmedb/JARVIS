"""Bind an M02 chat-grounding decision to the M04 provenance receipt.

The named integration targets ``candidate_next/m02/context_freshness.py`` and
``candidate_next/m04/provenance_receipt.py`` are absent at this base revision.
This module therefore defines their narrow handoff, without inventing either
component.  It mirrors the real chat caller's 32-lowercase-hex request and
conversation identifiers and its request/conversation/context receipt fields.
Freshness uses the explicit interval ``issued_at <= now < valid_until`` used by
the existing M02/M03 caller candidate.

``chat_caller`` is the integration boundary:

1. validate the chat turn and the current M02 decision, including grounding,
   decision digest, turn/conversation/context bindings and freshness;
2. only then invoke the M04 receipt factory with both immutable inputs;
3. reject the factory's receipt unless it explicitly carries the exact
   ``m02_decision_id`` and ``chat_turn_id`` and preserves the chat bindings.

A stale, absent or ungrounded M02 decision never reaches the factory.  Every
refusal has ``provenance_receipt=None``.  An already-created M04 receipt can be
checked directly with ``check_chat_provenance_receipt``; missing binding fields
are errors and are never populated from the M02 decision by that validator.

``current_candidate_receipt_factory`` is the local pre-fix counterexample: it
creates an otherwise valid but unbound receipt.  It is not an acceptance path.

Pure stdlib Python.  No I/O, network, wall clock, randomness, model call,
production mutation, secret, or product-qualification claim (F02/F04).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
import hashlib
import hmac
import json
import re
from typing import Any

SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F04")
M02_DECISION_SCHEMA = "JARVIS-M02-CHAT-GROUNDING-DECISION/1"
CALLER_RESULT_SCHEMA = "JARVIS-M04-CHAT-GROUNDING-CALLER-RESULT/1"
ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"

M02_DECISION_FIELDS = frozenset(
    {
        "schema",
        "decision_id",
        "chat_turn_id",
        "conversation",
        "context_sha256",
        "grounded",
        "issued_at",
        "valid_until",
    }
)
CHAT_REQUIRED_FIELDS = frozenset(
    {
        "request",
        "conversation",
        "question_sha256",
        "answer_sha256",
        "context_sha256",
        "documents",
        "citations",
    }
)

REASON_CHAT_TURN_INVALID = "CHAT_TURN_INVALID"
REASON_TIME_INVALID = "EVALUATION_TIME_INVALID"
REASON_MISSING_M02 = "MISSING_M02_GROUNDING_DECISION"
REASON_M02_INVALID = "M02_GROUNDING_DECISION_INVALID"
REASON_M02_DIGEST = "M02_DECISION_ID_MISMATCH"
REASON_NOT_GROUNDED = "M02_CONTEXT_NOT_GROUNDED"
REASON_M02_TURN_MISMATCH = "M02_CHAT_TURN_MISMATCH"
REASON_M02_CONVERSATION_MISMATCH = "M02_CONVERSATION_MISMATCH"
REASON_M02_CONTEXT_MISMATCH = "M02_CONTEXT_MISMATCH"
REASON_M02_FUTURE = "M02_GROUNDING_NOT_YET_VALID"
REASON_M02_STALE = "STALE_M02_GROUNDING_DECISION"
REASON_FACTORY_INVALID = "M04_RECEIPT_FACTORY_INVALID"
REASON_M04_INVALID = "M04_PROVENANCE_RECEIPT_INVALID"
REASON_M04_TURN_MISMATCH = "M04_CHAT_TURN_MISMATCH"
REASON_MISSING_M02_ID = "MISSING_M02_DECISION_ID"
REASON_MISSING_CHAT_TURN_ID = "MISSING_CHAT_TURN_ID"
REASON_M02_ID_MISMATCH = "M04_M02_DECISION_ID_MISMATCH"
REASON_CHAT_TURN_ID_MISMATCH = "M04_CHAT_TURN_ID_MISMATCH"

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HASH_RE = re.compile(r"[a-f0-9]{64}\Z")


class ChatGroundingRefusal(ValueError):
    """Fail-closed boundary error with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}")


def canonical(value: Any) -> str:
    """Return byte-stable JSON, rejecting NaN and non-JSON values."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mapping(value: Any, name: str, reason: str) -> dict:
    if not isinstance(value, Mapping):
        raise ChatGroundingRefusal(reason, f"{name} must be a mapping")
    try:
        result = dict(value)
    except (TypeError, ValueError, RuntimeError) as exc:
        raise ChatGroundingRefusal(reason, f"{name} must be a plain mapping") from exc
    if any(type(key) is not str for key in result):
        raise ChatGroundingRefusal(reason, f"{name} keys must be strings")
    return result


def _valid_id(value: Any) -> bool:
    return type(value) is str and _ID_RE.fullmatch(value) is not None


def _valid_hash(value: Any) -> bool:
    return type(value) is str and _HASH_RE.fullmatch(value) is not None


def _valid_time(value: Any) -> bool:
    return type(value) is int and value >= 0


def _require_hash(value: Any, field: str, reason: str) -> str:
    if not _valid_hash(value):
        raise ChatGroundingRefusal(
            reason, f"{field} must be exactly 64 lowercase hexadecimal characters"
        )
    return value


def m02_grounding_decision_id(decision: Mapping[str, Any]) -> str:
    """Digest every M02 decision field except its self-referential id."""

    value = _mapping(decision, "m02_decision", REASON_M02_INVALID)
    payload = {key: item for key, item in value.items() if key != "decision_id"}
    try:
        return sha256_text(canonical(payload))
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise ChatGroundingRefusal(
            REASON_M02_INVALID, "M02 decision must be canonical JSON"
        ) from exc


def _validate_chat_turn(chat_turn: Any) -> dict:
    turn = _mapping(chat_turn, "chat_turn", REASON_CHAT_TURN_INVALID)
    if not CHAT_REQUIRED_FIELDS.issubset(turn):
        missing = sorted(CHAT_REQUIRED_FIELDS - set(turn))
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_INVALID, f"chat turn is missing fields: {missing}"
        )
    if not _valid_id(turn["request"]) or not _valid_id(turn["conversation"]):
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_INVALID,
            "request and conversation must be 32 lowercase hexadecimal characters",
        )
    for field in ("question_sha256", "answer_sha256", "context_sha256"):
        _require_hash(turn[field], field, REASON_CHAT_TURN_INVALID)

    documents = turn["documents"]
    citations = turn["citations"]
    if type(documents) is not list or type(citations) is not list:
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_INVALID, "documents and citations must be lists"
        )
    for document in documents:
        item = _mapping(document, "document", REASON_CHAT_TURN_INVALID)
        if set(item) != {"name", "sha256"}:
            raise ChatGroundingRefusal(
                REASON_CHAT_TURN_INVALID, "each document must contain name and sha256"
            )
        if type(item["name"]) is not str or not item["name"]:
            raise ChatGroundingRefusal(
                REASON_CHAT_TURN_INVALID, "document names must be non-empty strings"
            )
        _require_hash(item["sha256"], "document sha256", REASON_CHAT_TURN_INVALID)

    citation_numbers = []
    for citation in citations:
        item = _mapping(citation, "citation", REASON_CHAT_TURN_INVALID)
        if set(item) != {"number", "name", "sha256"}:
            raise ChatGroundingRefusal(
                REASON_CHAT_TURN_INVALID,
                "each citation must contain number, name and sha256",
            )
        number = item["number"]
        if type(number) is not int or not 1 <= number <= len(documents):
            raise ChatGroundingRefusal(
                REASON_CHAT_TURN_INVALID, "citation number is out of range"
            )
        expected = documents[number - 1]
        if {"name": item["name"], "sha256": item["sha256"]} != expected:
            raise ChatGroundingRefusal(
                REASON_CHAT_TURN_INVALID, "citation does not match its document"
            )
        citation_numbers.append(number)
    if len(set(citation_numbers)) != len(citation_numbers):
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_INVALID, "citation numbers must be unique"
        )
    try:
        canonical(turn)
        return deepcopy(turn)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_INVALID, "chat turn must be canonical JSON"
        ) from exc


def _validate_m02_identity(chat_turn: dict, m02_decision: Any) -> dict:
    decision = _mapping(m02_decision, "m02_decision", REASON_M02_INVALID)
    if set(decision) != M02_DECISION_FIELDS:
        raise ChatGroundingRefusal(
            REASON_M02_INVALID, "M02 decision has missing or unexpected fields"
        )
    if decision["schema"] != M02_DECISION_SCHEMA:
        raise ChatGroundingRefusal(REASON_M02_INVALID, "unexpected M02 schema")
    if not _valid_id(decision["chat_turn_id"]) or not _valid_id(
        decision["conversation"]
    ):
        raise ChatGroundingRefusal(
            REASON_M02_INVALID, "M02 chat turn or conversation id is malformed"
        )
    _require_hash(decision["context_sha256"], "context_sha256", REASON_M02_INVALID)
    _require_hash(decision["decision_id"], "decision_id", REASON_M02_INVALID)
    if type(decision["grounded"]) is not bool:
        raise ChatGroundingRefusal(REASON_M02_INVALID, "grounded must be boolean")
    if not _valid_time(decision["issued_at"]) or not _valid_time(
        decision["valid_until"]
    ):
        raise ChatGroundingRefusal(
            REASON_M02_INVALID, "freshness times must be non-negative integers"
        )
    if decision["valid_until"] <= decision["issued_at"]:
        raise ChatGroundingRefusal(
            REASON_M02_INVALID, "valid_until must be later than issued_at"
        )
    if not hmac.compare_digest(
        m02_grounding_decision_id(decision), decision["decision_id"]
    ):
        raise ChatGroundingRefusal(
            REASON_M02_DIGEST, "M02 decision id does not match its content"
        )
    if decision["grounded"] is not True:
        raise ChatGroundingRefusal(
            REASON_NOT_GROUNDED, "M02 did not accept the context as grounded"
        )
    if decision["chat_turn_id"] != chat_turn["request"]:
        raise ChatGroundingRefusal(
            REASON_M02_TURN_MISMATCH, "M02 decision belongs to another chat turn"
        )
    if decision["conversation"] != chat_turn["conversation"]:
        raise ChatGroundingRefusal(
            REASON_M02_CONVERSATION_MISMATCH,
            "M02 decision belongs to another conversation",
        )
    if not hmac.compare_digest(
        decision["context_sha256"], chat_turn["context_sha256"]
    ):
        raise ChatGroundingRefusal(
            REASON_M02_CONTEXT_MISMATCH, "M02 decision covers another context"
        )
    return deepcopy(decision)


def _validate_m02_freshness(decision: Mapping[str, Any], now: Any) -> None:
    if not _valid_time(now):
        raise ChatGroundingRefusal(
            REASON_TIME_INVALID, "evaluation time must be a non-negative integer"
        )
    if now < decision["issued_at"]:
        raise ChatGroundingRefusal(
            REASON_M02_FUTURE, "M02 decision is not valid yet"
        )
    if now >= decision["valid_until"]:
        raise ChatGroundingRefusal(
            REASON_M02_STALE, "M02 grounding decision is stale"
        )


def validate_m02_grounding_decision(
    chat_turn: Any, m02_decision: Any, *, now: Any
) -> dict:
    """Return a detached valid M02 decision, or raise a typed refusal."""

    turn = _validate_chat_turn(chat_turn)
    if m02_decision is None:
        raise ChatGroundingRefusal(
            REASON_MISSING_M02, "an M02 grounding decision is required"
        )
    decision = _validate_m02_identity(turn, m02_decision)
    _validate_m02_freshness(decision, now)
    return decision


def make_m02_grounding_decision(
    *,
    chat_turn_id: str,
    conversation: str,
    context_sha256: str,
    grounded: bool,
    issued_at: int,
    valid_until: int,
) -> dict:
    """Build the deterministic M02 handoff consumed by this candidate.

    This helper does not claim that a real M02 service emitted the decision.
    ``grounded=False`` is supported so negative fixtures remain well-formed and
    digest-valid; the chat boundary still refuses such a decision.
    """

    decision = {
        "schema": M02_DECISION_SCHEMA,
        "chat_turn_id": chat_turn_id,
        "conversation": conversation,
        "context_sha256": context_sha256,
        "grounded": grounded,
        "issued_at": issued_at,
        "valid_until": valid_until,
    }
    if not _valid_id(chat_turn_id) or not _valid_id(conversation):
        raise ValueError("chat ids must be 32 lowercase hexadecimal characters")
    if not _valid_hash(context_sha256):
        raise ValueError("context_sha256 must be 64 lowercase hexadecimal characters")
    if type(grounded) is not bool:
        raise ValueError("grounded must be boolean")
    if not _valid_time(issued_at) or not _valid_time(valid_until):
        raise ValueError("freshness times must be non-negative integers")
    if valid_until <= issued_at:
        raise ValueError("valid_until must be later than issued_at")
    decision["decision_id"] = m02_grounding_decision_id(decision)
    return decision


def make_m04_provenance_receipt(chat_turn: Any, m02_decision: Any) -> dict:
    """M04 factory: explicitly bind a validated decision to a chat receipt.

    Freshness is deliberately enforced by ``chat_caller`` before this factory is
    invoked.  The identity and digest checks here also prevent accidental orphan
    receipts when the helper is exercised directly.
    """

    turn = _validate_chat_turn(chat_turn)
    if m02_decision is None:
        raise ChatGroundingRefusal(
            REASON_MISSING_M02, "an M02 grounding decision is required"
        )
    decision = _validate_m02_identity(turn, m02_decision)
    receipt = deepcopy(turn)
    receipt["m02_decision_id"] = decision["decision_id"]
    receipt["chat_turn_id"] = turn["request"]
    return receipt


def current_candidate_receipt_factory(chat_turn: Any, m02_decision: Any) -> dict:
    """Pre-fix counterexample: emit an otherwise valid receipt with no binding."""

    del m02_decision  # Deliberately ignored by the regression counterexample.
    return deepcopy(_validate_chat_turn(chat_turn))


def _validate_m04_receipt(chat_turn: dict, decision: dict, receipt: Any) -> dict:
    value = _mapping(receipt, "m04_receipt", REASON_M04_INVALID)
    required = CHAT_REQUIRED_FIELDS | {"m02_decision_id", "chat_turn_id"}
    if "m02_decision_id" not in value or value["m02_decision_id"] is None:
        raise ChatGroundingRefusal(
            REASON_MISSING_M02_ID, "M04 receipt must carry m02_decision_id"
        )
    if "chat_turn_id" not in value or value["chat_turn_id"] is None:
        raise ChatGroundingRefusal(
            REASON_MISSING_CHAT_TURN_ID, "M04 receipt must carry chat_turn_id"
        )
    if not required.issubset(value):
        missing = sorted(required - set(value))
        raise ChatGroundingRefusal(
            REASON_M04_INVALID, f"M04 receipt is missing fields: {missing}"
        )
    for field in CHAT_REQUIRED_FIELDS:
        if value[field] != chat_turn[field]:
            raise ChatGroundingRefusal(
                REASON_M04_TURN_MISMATCH,
                f"M04 receipt changed the chat-turn field {field}",
            )
    _require_hash(value["m02_decision_id"], "m02_decision_id", REASON_M04_INVALID)
    if not _valid_id(value["chat_turn_id"]):
        raise ChatGroundingRefusal(
            REASON_M04_INVALID, "chat_turn_id must be 32 lowercase hex characters"
        )
    if not hmac.compare_digest(
        value["m02_decision_id"], decision["decision_id"]
    ):
        raise ChatGroundingRefusal(
            REASON_M02_ID_MISMATCH, "M04 receipt names another M02 decision"
        )
    if value["chat_turn_id"] != chat_turn["request"]:
        raise ChatGroundingRefusal(
            REASON_CHAT_TURN_ID_MISMATCH, "M04 receipt names another chat turn"
        )
    try:
        canonical(value)
        return deepcopy(value)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise ChatGroundingRefusal(
            REASON_M04_INVALID, "M04 receipt must be canonical JSON"
        ) from exc


def check_chat_provenance_receipt(
    chat_turn: Any, m02_decision: Any, m04_receipt: Any, *, now: Any
) -> dict:
    """Validate an existing M04 receipt at the chat boundary, without defaults."""

    turn = _validate_chat_turn(chat_turn)
    decision = validate_m02_grounding_decision(turn, m02_decision, now=now)
    return _validate_m04_receipt(turn, decision, m04_receipt)


def _safe_chat_turn_id(chat_turn: Any) -> str | None:
    if not isinstance(chat_turn, Mapping):
        return None
    try:
        value = chat_turn.get("request")
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None
    return value if _valid_id(value) else None


def _caller_result(
    status: str, chat_turn_id: str | None, reason: str | None, receipt: dict | None
) -> dict:
    accepted = status == ACCEPTED
    return {
        "schema": CALLER_RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "accepted": accepted,
        "refused": not accepted,
        "reason": reason,
        "chat_turn_id": chat_turn_id,
        "provenance_receipt": receipt,
    }


def chat_caller(
    chat_turn: Any,
    m02_decision: Any,
    *,
    now: Any,
    m04_receipt_factory: Callable[
        [Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]
    ] = make_m04_provenance_receipt,
) -> dict:
    """Pass fresh M02 grounding into M04, then admit only a bound receipt.

    The factory is never called for absent, malformed, mismatched, ungrounded or
    stale M02 evidence.  A factory that ignores the decision and returns an
    unbound receipt is also refused.  No caller decision contains a provenance
    receipt on any failure path.
    """

    turn_id = _safe_chat_turn_id(chat_turn)
    try:
        turn = _validate_chat_turn(chat_turn)
        decision = validate_m02_grounding_decision(turn, m02_decision, now=now)
        if not callable(m04_receipt_factory):
            raise ChatGroundingRefusal(
                REASON_FACTORY_INVALID, "M04 receipt factory must be callable"
            )
        candidate = m04_receipt_factory(deepcopy(turn), deepcopy(decision))
        receipt = _validate_m04_receipt(turn, decision, candidate)
    except ChatGroundingRefusal as exc:
        return _caller_result(REFUSED, turn_id, exc.reason, None)
    except Exception:
        # A malformed third-party factory must fail closed, never leak an
        # exception or partial receipt through the chat boundary.
        return _caller_result(REFUSED, turn_id, REASON_M04_INVALID, None)
    return _caller_result(ACCEPTED, turn_id, None, receipt)


# Explicit integration aliases; all names execute the same fail-closed path.
emit_chat_provenance_receipt = chat_caller
validate_chat_grounding_binding = check_chat_provenance_receipt
make_grounding_decision = make_m02_grounding_decision


__all__ = [
    "SOURCE_REFS",
    "M02_DECISION_SCHEMA",
    "CALLER_RESULT_SCHEMA",
    "ACCEPTED",
    "REFUSED",
    "REASON_CHAT_TURN_INVALID",
    "REASON_TIME_INVALID",
    "REASON_MISSING_M02",
    "REASON_M02_INVALID",
    "REASON_M02_DIGEST",
    "REASON_NOT_GROUNDED",
    "REASON_M02_TURN_MISMATCH",
    "REASON_M02_CONVERSATION_MISMATCH",
    "REASON_M02_CONTEXT_MISMATCH",
    "REASON_M02_FUTURE",
    "REASON_M02_STALE",
    "REASON_FACTORY_INVALID",
    "REASON_M04_INVALID",
    "REASON_M04_TURN_MISMATCH",
    "REASON_MISSING_M02_ID",
    "REASON_MISSING_CHAT_TURN_ID",
    "REASON_M02_ID_MISMATCH",
    "REASON_CHAT_TURN_ID_MISMATCH",
    "ChatGroundingRefusal",
    "canonical",
    "sha256_text",
    "m02_grounding_decision_id",
    "make_m02_grounding_decision",
    "make_grounding_decision",
    "validate_m02_grounding_decision",
    "make_m04_provenance_receipt",
    "current_candidate_receipt_factory",
    "check_chat_provenance_receipt",
    "validate_chat_grounding_binding",
    "chat_caller",
    "emit_chat_provenance_receipt",
]
