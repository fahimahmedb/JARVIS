"""M03 -> M05 cockpit turn-order receipt guard for retried conversation turns.

Local, DEV-candidate-only guard for the turn-order contract between the M03
conversation caller inspected read-only at ``deploy/conversation/chat.py`` and
the M05 cockpit projection expected at ``deploy/cockpit/projection.py`` (absent
at base SHA ``9bb5061f6139``; this module states the contract that projection
must satisfy, exactly like the sibling
``v27_m03_m05_paraphrase_transfer_cockpit_regression`` module does).

What the current callers do **not** provide
--------------------------------------------
``deploy/conversation/chat.py`` stores one row per turn (``turns(n INTEGER
PRIMARY KEY, tid TEXT UNIQUE, ...)``) and displays a thread with
``ORDER BY n``: ``n`` *is* the conversation turn sequence.  Its retry path
re-emits an admitted turn without renumbering it -- a lost-ack resend is
"acknowledged as-is" (``Identifiant déjà utilisé``) and a restart recovery
(``reconcile_interrupted``) only completes the bookkeeping of the durably
staged receipt (``receipt_stage``).  The receipt itself carries ``created``,
``completed`` and ``attempts`` but **no turn sequence and no order binding**,
and no ``deploy/cockpit/projection.py`` exists.  A retry or a replay can
therefore reach the cockpit as an unordered receipt stream, where a naive
projection would silently order by receipt timestamp and could duplicate or
reorder a re-emitted turn.

Contracts
---------
* :func:`caller_turn_receipt` -- what the chat.py-style caller emits for a
  turn: identity (``conversation``, ``request``), the **turn sequence**
  (``turn_seq``, chat.py ``turns.n``) and a deterministic ``turn_order``
  binding over ``(schema, conversation, request, turn_seq, question_sha256,
  answer_sha256)``.  ``created``/``completed``/``attempts`` are carried
  verbatim and are **never** an ordering key.
* :func:`caller_retry_receipt` -- what the retry path emits when an admitted
  turn is re-emitted (lost-ack resend, restart recovery).  It re-emits the
  *same* turn sequence and the *same* binding: a retry that renumbers its
  turn, swaps the turn id or re-answers an admitted turn is refused
  (``RETRY_TURN_SEQ_DIVERGED`` / ``RETRY_TURN_ID_DIVERGED`` /
  ``RETRY_BINDING_DIVERGED``).
* :func:`project_receipts` / :class:`CockpitTurnOrderGuard` -- what the M05
  cockpit projection must do with that stream, in this fixed fail-closed
  order per receipt: structural validity -> conversation scope -> duplicate
  turn id -> turn-sequence agreement -> projection.  A duplicate turn id with
  the same binding is absorbed idempotently (**never** reordered, never
  duplicated); a duplicate turn id with a different sequence or binding is
  rejected (``DUPLICATE_TURN_ID_CONFLICT``); a receipt whose sequence
  disagrees with the conversation turn sequence is rejected
  (``TURN_ORDER_DISAGREEMENT``).  Every rejection and refusal is recorded in
  a *measurable regression fixture* (:func:`regression_fixture`: stable
  counters plus a SHA-256 over the event records).
* Missing ``turn_seq`` fails closed (``TURN_SEQ_MISSING``) -- the guard never
  falls back to ``created``/``completed`` receipt timestamps for ordering.

Verdicts: projection ``PROJECTED`` (every receipt projected or absorbed),
``REJECTED`` (at least one receipt rejected for order/duplicate disagreement),
``FAIL_CLOSED`` (at least one structurally refused receipt).  A rejected or
fail-closed receipt never becomes a cockpit row.

Acceptance mapping
------------------
* N1 nominal -- the chat.py retry path emits a turn sequence and the cockpit
  projection preserves it across replay (PRODUCT:F19, PRODUCT:F20).
* R1 regression -- the projection rejects a receipt ordering that disagrees
  with the conversation turn sequence and records a measurable regression
  fixture.
* N2 nominal -- a deterministic end-to-end test covers the journey from chat
  retry to cockpit display.
* X1 negative -- a duplicate turn id neither reorders nor duplicates cockpit
  receipts.
* X2 negative -- a missing turn sequence fails closed instead of falling back
  to the receipt timestamp.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call (``model_invoked`` is never produced), no subprocess, no
filesystem access, no wall clock (every input is caller-supplied), no
production mutation, no secrets.  Local regression evidence only -- not
product qualification.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import hashlib
import json
import re
from typing import Any

# --- Contract identifiers -------------------------------------------------

SCHEMA = "jarvis.m03-m05-cockpit-turn-order.v1"
REGRESSION_FIXTURE_ID = "jarvis.m03-m05-cockpit-turn-order.regression.v1"
SOURCE_REFS = ("PRODUCT:F19", "PRODUCT:F20")

TURN_SEQ_FIELD = "turn_seq"
TURN_ORDER_FIELD = "turn_order"

#: Caller-side turn keys (chat.py ``turns`` row + receipt).  ``created`` and
#: ``completed`` mirror the real receipt timestamps and ``attempts`` mirrors
#: the real retry counter: all three are carried for traceability only.
CALLER_TURN_FIELDS = (
    "conversation",
    "request",
    "turn_seq",
    "question",
    "answer",
    "created",
    "completed",
    "attempts",
)
#: Fields bound by the ``turn_order`` marker and copied verbatim into the
#: cockpit row (plus the derived ``position``/``replays`` counters).
ORDER_BINDING_FIELDS = (
    "conversation",
    "request",
    "turn_seq",
    "question_sha256",
    "answer_sha256",
)
RECEIPT_FIELDS = (
    "conversation",
    "request",
    "turn_seq",
    "turn_order",
    "question_sha256",
    "answer_sha256",
)
#: Optional traceability fields: validated when present, never trusted for
#: ordering (a row is ordered by ``turn_seq`` alone).
OPTIONAL_TRACE_FIELDS = ("created", "completed", "attempts")
ROW_FIELDS = ORDER_BINDING_FIELDS + (TURN_ORDER_FIELD, "position", "replays")

#: Mirror of ``deploy/conversation/chat.py`` receipt keys (read-only at
#: ``receipt = dict(...)`` plus ``receipt["hermes_message"]``); used to keep
#: this contract interface-compatible with the real caller.  ``turn_seq`` and
#: ``turn_order`` are exactly what that receipt still lacks.
CHAT_PY_RECEIPT_FIELDS = (
    "conversation",
    "request",
    "question_sha256",
    "answer_sha256",
    "context_sha256",
    "documents",
    "citations",
    "usage",
    "seconds",
    "created",
    "completed",
    "attempts",
    "hermes_message",
)

# --- Verdicts -------------------------------------------------------------

EVENT_ACCEPTED = "ACCEPTED"
EVENT_DUPLICATE = "DUPLICATE"
EVENT_REJECTED = "REJECTED"
EVENT_FAIL_CLOSED = "FAIL_CLOSED"

PROJECTION_PROJECTED = "PROJECTED"
PROJECTION_REJECTED = "REJECTED"
PROJECTION_FAIL_CLOSED = "FAIL_CLOSED"

# --- Frozen bounds (chat.py ``submit`` limits where applicable) -----------

MAX_QUESTION_BYTES = 6000
MAX_ANSWER_BYTES = 64 * 1024
#: Bounded stream: one guard ingests at most this many receipts (overflow is
#: a hard refusal, never a silent truncation).
MAX_RECEIPTS = 64
MAX_DETAIL = 120

ID_RE = re.compile(r"[a-f0-9]{32}\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


class TurnOrderRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised on caller-supplied input that never reaches a verdict (builder and
    retry-path errors) and on stream-shape errors.  The projection path
    converts the same structural conditions into ``FAIL_CLOSED`` events, so a
    refused receipt never becomes a cockpit row.
    """

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# --- Canonical helpers (jarvis.core conventions) ---------------------------


def canonical(value: Any) -> str:
    """Canonical JSON: sorted keys, no NaN, byte-stable for hashing."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def sha(text: str) -> str:
    """SHA-256 hex digest of a str, exactly like chat.py's ``sha``."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _brief(value: Any) -> str:
    return repr(value)[:MAX_DETAIL]


def _require_turn_seq(turn_seq: Any) -> int:
    """A conversation turn sequence: ``type is int`` (never a bool), >= 1.

    chat.py's ``turns.n`` is a rowid, so the first sequence of a thread is not
    necessarily 1 and gaps are legal -- only monotony is a contract.
    """
    if type(turn_seq) is not int or turn_seq < 1:
        raise TurnOrderRefusal("TURN_SEQ_INVALID", _brief(turn_seq))
    return turn_seq


def _require_id(value: Any, reason: str) -> str:
    if not (isinstance(value, str) and ID_RE.fullmatch(value or "")):
        raise TurnOrderRefusal(reason, _brief(value))
    return value


def _require_hash(value: Any, reason: str) -> str:
    if not (isinstance(value, str) and HEX64_RE.fullmatch(value or "")):
        raise TurnOrderRefusal(reason, _brief(value))
    return value


def _require_timestamp(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise TurnOrderRefusal("TIMESTAMP_INVALID", f"{field}={_brief(value)}")
    return value


def _require_attempts(value: Any) -> int:
    if type(value) is not int or value < 1:
        raise TurnOrderRefusal("ATTEMPTS_INVALID", _brief(value))
    return value


def _require_text(value: Any, reason: str, limit: int, limit_reason: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TurnOrderRefusal(reason, _brief(value))
    size = len(value.encode("utf-8"))
    if size > limit:
        raise TurnOrderRefusal(limit_reason, str(size))
    return value


# --- Turn-order binding ---------------------------------------------------


def turn_order_binding(
    conversation: str,
    request: str,
    turn_seq: int,
    question_sha256: str,
    answer_sha256: str,
) -> str:
    """Deterministic ``turn_order`` marker for one turn.

    Binds the turn identity, its conversation turn sequence and the exact
    question/answer bytes to this schema, so renumbering a retried turn or
    swapping its payload is detectable without trusting any timestamp.
    Inputs must already be validated by :func:`caller_turn_receipt` or
    :func:`require_turn_receipt`.
    """
    digest = sha(
        canonical(
            {
                "answer_sha256": answer_sha256,
                "conversation": conversation,
                "question_sha256": question_sha256,
                "request": request,
                "schema": SCHEMA,
                "turn_seq": turn_seq,
            }
        )
    )
    return f"{SCHEMA}:{digest}"


def is_valid_turn_order(value: Any) -> bool:
    """True only for ``<schema>:<sha256 hex>`` markers of this contract."""
    if not isinstance(value, str) or not value.startswith(SCHEMA + ":"):
        return False
    return HEX64_RE.fullmatch(value[len(SCHEMA) + 1 :]) is not None


# --- Caller side (chat.py retry path) --------------------------------------


def caller_turn_receipt(turn: Mapping[str, Any]) -> dict:
    """Build the caller-side turn receipt for one M03 turn.

    ``turn`` keys: ``conversation``, ``request`` (32 lowercase hex, chat.py
    ``valid_id``), ``turn_seq`` (the conversation turn sequence, chat.py
    ``turns.n``), ``question``, ``answer``, and the traceability fields
    ``created``/``completed``/``attempts`` (chat.py ``now()`` timestamps and
    the retry counter).  Every value is caller-supplied: no wall clock, no
    implicit default.  A missing or invalid turn sequence is refused *before*
    any timestamp can be consulted.
    """
    if not isinstance(turn, Mapping):
        raise TurnOrderRefusal("TURN_NOT_MAPPING", type(turn).__name__)
    if TURN_SEQ_FIELD not in turn:
        raise TurnOrderRefusal("TURN_SEQ_MISSING", ",".join(sorted(turn)))
    missing = [k for k in CALLER_TURN_FIELDS if k not in turn]
    if missing:
        raise TurnOrderRefusal("TURN_FIELD_MISSING", ",".join(missing))
    turn_seq = _require_turn_seq(turn["turn_seq"])
    conversation = _require_id(turn["conversation"], "CONVERSATION_INVALID")
    request = _require_id(turn["request"], "REQUEST_INVALID")
    question = _require_text(
        turn["question"], "QUESTION_INVALID", MAX_QUESTION_BYTES, "QUESTION_TOO_LONG"
    )
    answer = _require_text(
        turn["answer"], "ANSWER_INVALID", MAX_ANSWER_BYTES, "ANSWER_TOO_LONG"
    )
    for field in ("created", "completed"):
        _require_timestamp(turn[field], field)
    _require_attempts(turn["attempts"])
    question_sha256 = sha(question)
    answer_sha256 = sha(answer)
    return {
        "conversation": conversation,
        "request": request,
        "turn_seq": turn_seq,
        TURN_ORDER_FIELD: turn_order_binding(
            conversation, request, turn_seq, question_sha256, answer_sha256
        ),
        "question_sha256": question_sha256,
        "answer_sha256": answer_sha256,
        "created": turn["created"],
        "completed": turn["completed"],
        "attempts": turn["attempts"],
    }


def caller_retry_receipt(turn: Mapping[str, Any], previous: Mapping[str, Any]) -> dict:
    """Re-emit an already admitted turn on the chat.py retry path.

    Mirrors the two real retry paths of ``deploy/conversation/chat.py``: the
    lost-ack resend (``submit`` acknowledges the identical admitted request
    as-is) and the restart recovery (``reconcile_interrupted`` completes the
    bookkeeping of the durably staged receipt).  Both preserve the turn
    sequence of the original admission, so this builder returns a receipt
    whose ``turn_seq`` and ``turn_order`` are byte-identical to ``previous``.

    A retry that changes the turn id, renumbers its turn sequence, or claims
    different question/answer bytes for the admitted turn is refused: it is a
    divergent re-emission, not a retry.
    """
    previous_core = require_turn_receipt(previous, prefix="PREVIOUS_")
    candidate = caller_turn_receipt(turn)
    if candidate["conversation"] != previous_core["conversation"]:
        raise TurnOrderRefusal("RETRY_CONVERSATION_DIVERGED", candidate["conversation"])
    if candidate["request"] != previous_core["request"]:
        raise TurnOrderRefusal("RETRY_TURN_ID_DIVERGED", candidate["request"])
    if candidate["turn_seq"] != previous_core["turn_seq"]:
        raise TurnOrderRefusal(
            "RETRY_TURN_SEQ_DIVERGED",
            f"{previous_core['turn_seq']}->{candidate['turn_seq']}"[:MAX_DETAIL],
        )
    if (
        candidate["question_sha256"],
        candidate["answer_sha256"],
    ) != (previous_core["question_sha256"], previous_core["answer_sha256"]):
        raise TurnOrderRefusal("RETRY_BINDING_DIVERGED", candidate["request"])
    return candidate


# --- Receipt validation (projection input) ---------------------------------


def require_turn_receipt(obj: Any, *, prefix: str = "RECEIPT_") -> dict:
    """Validate and return the order-binding core of a receipt.

    Fail-closed order is fixed: mapping shape -> **turn sequence presence** ->
    remaining field presence -> turn sequence validity -> identity/hash shape
    -> ``turn_order`` marker shape -> ``turn_order`` binding agreement ->
    traceability fields.  The turn sequence is required *before* anything
    timestamp-like is even read, so a receipt can never be ordered by its
    ``created``/``completed`` timestamps.  Caller-neutral reasons
    (``TURN_SEQ_MISSING``, ``FIELD_MISSING``, ...) are re-raised with
    ``prefix`` attached so a verdict names the invalid side.
    """
    try:
        return _require_turn_receipt_core(obj)
    except TurnOrderRefusal as exc:
        raise TurnOrderRefusal(prefix + exc.reason, exc.detail) from exc


def _require_turn_receipt_core(obj: Any) -> dict:
    if not isinstance(obj, Mapping):
        raise TurnOrderRefusal("TURN_NOT_MAPPING", type(obj).__name__)
    if TURN_SEQ_FIELD not in obj:
        raise TurnOrderRefusal("TURN_SEQ_MISSING", ",".join(sorted(obj)))
    if TURN_ORDER_FIELD not in obj:
        raise TurnOrderRefusal("TURN_ORDER_MISSING", ",".join(sorted(obj)))
    missing = [f for f in RECEIPT_FIELDS if f not in obj]
    if missing:
        raise TurnOrderRefusal("FIELD_MISSING", ",".join(missing))
    turn_seq = _require_turn_seq(obj[TURN_SEQ_FIELD])
    conversation = _require_id(obj["conversation"], "CONVERSATION_INVALID")
    request = _require_id(obj["request"], "REQUEST_INVALID")
    question_sha256 = _require_hash(obj["question_sha256"], "QUESTION_HASH_INVALID")
    answer_sha256 = _require_hash(obj["answer_sha256"], "ANSWER_HASH_INVALID")
    marker = obj[TURN_ORDER_FIELD]
    if not is_valid_turn_order(marker):
        raise TurnOrderRefusal("TURN_ORDER_INVALID", _brief(marker))
    expected = turn_order_binding(
        conversation, request, turn_seq, question_sha256, answer_sha256
    )
    if marker != expected:
        raise TurnOrderRefusal("TURN_ORDER_MISMATCH", _brief(marker))
    for field in OPTIONAL_TRACE_FIELDS:
        if field in obj:
            if field == "attempts":
                _require_attempts(obj[field])
            else:
                _require_timestamp(obj[field], field)
    return {
        "conversation": conversation,
        "request": request,
        "turn_seq": turn_seq,
        TURN_ORDER_FIELD: marker,
        "question_sha256": question_sha256,
        "answer_sha256": answer_sha256,
    }


# --- Measurable regression fixture -----------------------------------------


EVENT_FIELDS = (
    "index",
    "verdict",
    "reason",
    "request",
    "turn_seq",
    "min_turn_seq",
    "position",
)


def regression_fixture(events: Sequence[Mapping[str, Any]]) -> dict:
    """Measurable record of what the projection accepted, absorbed or refused.

    Stable counters plus a SHA-256 over the ordered event records: any new
    rejection, any reordered turn and any counter drift is observable from the
    digest alone.  This is the "measurable regression fixture" the cockpit
    projection must record when receipt ordering disagrees with the
    conversation turn sequence.
    """
    records = [{k: event[k] for k in EVENT_FIELDS} for event in events]
    counts = {
        "events": len(records),
        "projected": 0,
        "duplicate_replays": 0,
        "duplicate_conflicts": 0,
        "order_violations": 0,
        "fail_closed": 0,
    }
    for record in records:
        verdict = record["verdict"]
        if verdict == EVENT_ACCEPTED:
            counts["projected"] += 1
        elif verdict == EVENT_DUPLICATE:
            counts["duplicate_replays"] += 1
        elif verdict == EVENT_FAIL_CLOSED:
            counts["fail_closed"] += 1
        elif record["reason"] == "DUPLICATE_TURN_ID_CONFLICT":
            counts["duplicate_conflicts"] += 1
        else:
            counts["order_violations"] += 1
    body = {"id": REGRESSION_FIXTURE_ID, "counts": counts, "events": records}
    return {**body, "sha256": sha(canonical(body))}


# --- M05 cockpit projection -----------------------------------------------


class CockpitTurnOrderGuard:
    """Streaming cockpit projection of one conversation's receipt stream.

    One guard models one cockpit thread (chat.py ``display`` is per ``cid``).
    Each receipt yields exactly one verdict record; only ``ACCEPTED`` records
    add a cockpit row, and the rows are always ordered by -- and carry -- the
    caller's turn sequence.  A duplicate turn id is absorbed idempotently and
    never reorders or duplicates a row.
    """

    def __init__(self, conversation: str | None = None) -> None:
        if conversation is not None:
            _require_id(conversation, "CONVERSATION_INVALID")
        self._conversation = conversation
        self._rows: list[dict] = []
        self._seen: dict[str, tuple] = {}
        self._events: list[dict] = []
        self._last_seq = 0

    # -- observation ------------------------------------------------------

    @property
    def conversation(self) -> str | None:
        return self._conversation

    def rows(self) -> list[dict]:
        """Cockpit display rows in conversation turn-sequence order."""
        return [dict(row) for row in self._rows]

    def events(self) -> list[dict]:
        return [dict(event) for event in self._events]

    def regression(self) -> dict:
        """The measurable regression fixture recorded so far."""
        return regression_fixture(self._events)

    def result(self) -> dict:
        """Full projection result: verdict, rows and regression fixture."""
        verdict = PROJECTION_PROJECTED
        reason = ""
        for event in self._events:
            if event["verdict"] == EVENT_FAIL_CLOSED:
                verdict = PROJECTION_FAIL_CLOSED
                reason = event["reason"]
                break
            if event["verdict"] == EVENT_REJECTED and verdict == PROJECTION_PROJECTED:
                verdict = PROJECTION_REJECTED
                reason = event["reason"]
        return {
            "verdict": verdict,
            "reason": reason,
            "conversation": self._conversation or "",
            "rows": self.rows(),
            "regression": self.regression(),
        }

    # -- ingestion --------------------------------------------------------

    def ingest(self, receipt: Any) -> dict:
        """Ingest one receipt and return its verdict record (with ``row``)."""
        if len(self._events) >= MAX_RECEIPTS:
            raise TurnOrderRefusal("STREAM_OVERFLOW", str(MAX_RECEIPTS))
        index = len(self._events)
        try:
            # Projection-side reasons stay caller-neutral in the fixture.
            core = require_turn_receipt(receipt, prefix="")
        except TurnOrderRefusal as exc:
            event = self._record(
                index,
                EVENT_FAIL_CLOSED,
                exc.reason,
                request=_safe_request(receipt),
                turn_seq=_safe_turn_seq(receipt),
            )
            return {**event, "row": None}
        if self._conversation is None:
            self._conversation = core["conversation"]
        elif core["conversation"] != self._conversation:
            event = self._record(
                index,
                EVENT_FAIL_CLOSED,
                "CONVERSATION_DISAGREEMENT",
                request=core["request"],
                turn_seq=core["turn_seq"],
            )
            return {**event, "row": None}
        identity = (
            core["turn_seq"],
            core[TURN_ORDER_FIELD],
            core["question_sha256"],
            core["answer_sha256"],
        )
        if core["request"] in self._seen:
            if self._seen[core["request"]] == identity:
                # Idempotent replay (retry path): same turn, same sequence.
                for row in self._rows:
                    if row["request"] == core["request"]:
                        row["replays"] += 1
                        break
                event = self._record(
                    index,
                    EVENT_DUPLICATE,
                    "TURN_REPLAY_ABSORBED",
                    request=core["request"],
                    turn_seq=core["turn_seq"],
                )
                return {**event, "row": None}
            # A duplicate turn id must never reorder or duplicate a receipt.
            event = self._record(
                index,
                EVENT_REJECTED,
                "DUPLICATE_TURN_ID_CONFLICT",
                request=core["request"],
                turn_seq=core["turn_seq"],
            )
            return {**event, "row": None}
        if core["turn_seq"] <= self._last_seq:
            event = self._record(
                index,
                EVENT_REJECTED,
                "TURN_ORDER_DISAGREEMENT",
                request=core["request"],
                turn_seq=core["turn_seq"],
                min_turn_seq=self._last_seq + 1,
            )
            return {**event, "row": None}
        row = {
            "conversation": core["conversation"],
            "request": core["request"],
            "turn_seq": core["turn_seq"],
            TURN_ORDER_FIELD: core[TURN_ORDER_FIELD],
            "question_sha256": core["question_sha256"],
            "answer_sha256": core["answer_sha256"],
            "position": len(self._rows),
            "replays": 0,
        }
        self._rows.append(row)
        self._seen[core["request"]] = identity
        self._last_seq = core["turn_seq"]
        event = self._record(
            index,
            EVENT_ACCEPTED,
            "",
            request=core["request"],
            turn_seq=core["turn_seq"],
            position=row["position"],
        )
        return {**event, "row": dict(row)}

    def _record(
        self,
        index: int,
        verdict: str,
        reason: str,
        *,
        request: str,
        turn_seq: int | None,
        min_turn_seq: int | None = None,
        position: int | None = None,
    ) -> dict:
        event = {
            "index": index,
            "verdict": verdict,
            "reason": reason,
            "request": request,
            "turn_seq": turn_seq,
            "min_turn_seq": min_turn_seq,
            "position": position,
        }
        self._events.append(event)
        return dict(event)


def project_receipts(
    receipts: Iterable[Any], *, conversation: str | None = None
) -> dict:
    """Project a receipt stream into the M05 cockpit display.

    ``receipts`` are ingested in arrival order: the projection preserves the
    caller's turn sequence across replay and rejects any ordering that
    disagrees with it.  The result is JSON-safe and byte-deterministic -- the
    same stream always yields the same rows and the same regression fixture.
    """
    if isinstance(receipts, (str, bytes, Mapping)) or not isinstance(
        receipts, Iterable
    ):
        raise TurnOrderRefusal("STREAM_NOT_ITERABLE", type(receipts).__name__)
    if isinstance(receipts, Sequence) and len(receipts) > MAX_RECEIPTS:
        raise TurnOrderRefusal("STREAM_OVERFLOW", str(len(receipts)))
    guard = CockpitTurnOrderGuard(conversation)
    for receipt in receipts:
        guard.ingest(receipt)
    return guard.result()


# --- End-to-end journey (chat retry -> cockpit display) --------------------


def run_retry_journey(turns: Sequence[Mapping[str, Any]], *, retry_index: int = 0) -> dict:
    """Deterministic journey from the chat.py retry path to the cockpit.

    1. the caller emits one receipt per turn (``caller_turn_receipt``), in
       conversation turn-sequence order;
    2. the retry path re-emits the admitted turn at ``retry_index`` after the
       whole thread (``caller_retry_receipt``) -- the lost-ack resend /
       restart recovery case, where a late re-emission follows newer turns;
    3. the cockpit projection consumes the resulting stream.

    Returns the emissions, the retry re-emission and the projection, all
    JSON-safe and byte-reproducible.
    """
    if isinstance(turns, (str, bytes, Mapping)) or not isinstance(turns, Sequence):
        raise TurnOrderRefusal("JOURNEY_TURNS_INVALID", type(turns).__name__)
    if not turns:
        raise TurnOrderRefusal("JOURNEY_TURNS_EMPTY", "0")
    if type(retry_index) is not int or not 0 <= retry_index < len(turns):
        raise TurnOrderRefusal("JOURNEY_RETRY_INDEX_INVALID", _brief(retry_index))
    emissions = [caller_turn_receipt(turn) for turn in turns]
    retried = caller_retry_receipt(turns[retry_index], emissions[retry_index])
    stream = list(emissions) + [retried]
    projection = project_receipts(stream, conversation=emissions[0]["conversation"])
    return {
        "emissions": emissions,
        "retried": retried,
        "stream": stream,
        "projection": projection,
    }


def _safe_request(receipt: Any) -> str:
    """Bounded, JSON-safe turn id extracted from a possibly invalid receipt."""
    if isinstance(receipt, Mapping):
        value = receipt.get("request")
        if isinstance(value, str) and ID_RE.fullmatch(value):
            return value
    return ""


def _safe_turn_seq(receipt: Any) -> int | None:
    """Bounded, JSON-safe turn sequence extracted from a possibly invalid receipt."""
    if isinstance(receipt, Mapping):
        value = receipt.get(TURN_SEQ_FIELD)
        if type(value) is int and not isinstance(value, bool) and value >= 1:
            return value
    return None
