"""M03 -> M05 cockpit abstention restart idempotency (PRODUCT:F05, PRODUCT:F06).

Local, DEV-candidate-only contract for the abstention receipt emitted by the
M03 conversation caller (``deploy/conversation/chat.py``-style turn handling,
mirrored read-only by ``candidate_next/m03/v27_m03_m05_paraphrase_transfer_cockpit_regression.py``)
and the M05 cockpit projection that must stay **idempotent across restarts**.

What this module states
-----------------------
* :func:`abstention_receipt` -- the M03 caller side: one abstention turn
  (``ABSTAIN`` decision, ``refuse`` boundary, verbatim reasons, byte-bound
  question/answer digests) becomes a receipt sealed by ``receipt_sha256``
  over its canonical core.  No wall clock, no implicit default.
* :func:`require_abstention_receipt` -- the schema boundary.  The receipt
  schema (``RECEIPT_SCHEMA``) and the projection schema
  (``PROJECTION_SCHEMA``) are distinct and both enforced: missing, unknown,
  wrongly-schemed, inconsistent or digest-forged receipts are refused before
  any cockpit state exists.
* :class:`CockpitProjection` -- the M05 cockpit state.  ``apply`` /
  ``apply_batch`` are **atomic**: a malformed or duplicate receipt, or any
  failure inside a batch, is refused *and rolled back* so the prior receipts
  and the projection digest stay byte-identical.  A replayed receipt log
  after a restart yields the same digest (order-independent, canonical JSON).
* :func:`project_entry` -- one receipt projected to one cockpit entry.  The
  ``PROFILE_CANDIDATE_CURRENT`` profile drops the abstention ``reasons``
  exactly like the shipped candidate defect; :func:`verify_cockpit_projection`
  then fails closed (``FAIL_CLOSED``, receipt ``None``) -- never a cockpit
  success receipt.

Verdicts: ``IDEMPOTENT`` (caller/projection parity holds and the entry digest
matches), ``MISMATCH`` (valid projection of a *different* receipt),
``FAIL_CLOSED`` (structural refusal, no receipt).

Acceptance mapping
------------------
* N nominal -- M03 caller emits an abstention receipt, restart, cockpit
  projection idempotent with the same digest.
* R regression -- failing regression test tied to the two m01 integration
  targets: a projection missing the abstention reasons (candidate defect)
  never yields a cockpit success receipt, and the chain stays bound to
  ``test_v27_m01_m02_context_health_abstention_bridge.py`` (ABSTAIN verdict,
  PRODUCT:F05) and ``test_v27_m01_m02_context_freshness_synthesis.py``.
* X negative -- malformed/duplicate receipt rejected without mutating cockpit
  state; rollback after a failed projection leaves the prior receipt and
  digest unchanged.
* B boundary -- receipt vs projection schema separation, exact byte/length
  bounds (question, intent, reasons count), ``max_entries`` limit.
* C determinism -- canonical JSON export, same receipt log => same digest
  regardless of replay order.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock, no
production mutation, no secrets, no receipt/log/metadata files written.
Local regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
import re
from typing import Any

# --- Contract identifiers -------------------------------------------------

SCHEMA = "jarvis.m03-m05-cockpit-abstention-restart-idempotency.v1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")

RECEIPT_SCHEMA = "jarvis.m03-m05-abstention-receipt.v1"
PROJECTION_SCHEMA = "jarvis.m03-m05-cockpit-projection.v1"

DECISION_ABSTAIN = "ABSTAIN"
DECISIONS = (DECISION_ABSTAIN,)
REFUSAL_BOUNDARY_REFUSE = "refuse"
REFUSAL_BOUNDARIES = ("allow", "refuse")

PROFILE_CALIBRATED = "calibrated"
PROFILE_CANDIDATE_CURRENT = "candidate_current"
PROFILES = (PROFILE_CALIBRATED, PROFILE_CANDIDATE_CURRENT)

VERDICT_IDEMPOTENT = "IDEMPOTENT"
VERDICT_MISMATCH = "MISMATCH"
VERDICT_FAIL_CLOSED = "FAIL_CLOSED"

#: Receipt fields, in frozen order.  ``receipt_sha256`` seals the canonical
#: core (every other field); the two schema literals are *never* shared
#: between caller and projection -- that separation is the schema boundary.
RECEIPT_FIELDS = (
    "schema",
    "conversation",
    "request",
    "decision",
    "intent",
    "refusal_boundary",
    "reasons",
    "question_sha256",
    "answer_sha256",
    "receipt_sha256",
)
#: Core fields bound by ``receipt_sha256`` (everything but the seal itself).
CORE_FIELDS = tuple(f for f in RECEIPT_FIELDS if f != "receipt_sha256")
#: Caller <-> projection parity: identical values required, own schema each.
PARITY_FIELDS = tuple(f for f in RECEIPT_FIELDS if f != "schema")

#: chat.py ``submit`` refuses questions longer than 6000 bytes.
MAX_QUESTION_BYTES = 6000
MAX_ANSWER_BYTES = 64 * 1024
MAX_INTENT_CHARS = 200
MAX_REASON_CHARS = 200
MAX_REASONS = 8
DEFAULT_MAX_ENTRIES = 4096

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")

# --- Stable refusal reasons ------------------------------------------------

ERROR_NOT_MAPPING = "RECEIPT_NOT_MAPPING"
ERROR_FIELD_MISSING = "RECEIPT_FIELD_MISSING"
ERROR_FIELD_UNKNOWN = "RECEIPT_FIELD_UNKNOWN"
ERROR_SCHEMA_MISMATCH = "RECEIPT_SCHEMA_MISMATCH"
ERROR_TURN_FIELD_MISSING = "TURN_FIELD_MISSING"
ERROR_CONVERSATION_INVALID = "CONVERSATION_INVALID"
ERROR_REQUEST_INVALID = "REQUEST_INVALID"
ERROR_DECISION_INVALID = "DECISION_INVALID"
ERROR_REFUSAL_BOUNDARY_INVALID = "REFUSAL_BOUNDARY_INVALID"
ERROR_REFUSAL_BOUNDARY_INCONSISTENT = "REFUSAL_BOUNDARY_INCONSISTENT"
ERROR_INTENT_INVALID = "INTENT_INVALID"
ERROR_REASONS_INVALID = "REASONS_INVALID"
ERROR_QUESTION_INVALID = "QUESTION_INVALID"
ERROR_QUESTION_TOO_LONG = "QUESTION_TOO_LONG"
ERROR_ANSWER_INVALID = "ANSWER_INVALID"
ERROR_ANSWER_TOO_LONG = "ANSWER_TOO_LONG"
ERROR_QUESTION_SHA_INVALID = "QUESTION_SHA256_INVALID"
ERROR_ANSWER_SHA_INVALID = "ANSWER_SHA256_INVALID"
ERROR_SEAL_SHAPE_INVALID = "RECEIPT_SEAL_SHAPE_INVALID"
ERROR_DIGEST_MISMATCH = "RECEIPT_DIGEST_MISMATCH"
ERROR_DUPLICATE_RECEIPT = "DUPLICATE_RECEIPT"
ERROR_RECEIPT_CONFLICT = "RECEIPT_CONFLICT"
ERROR_LIMIT_EXCEEDED = "PROJECTION_LIMIT_EXCEEDED"
ERROR_NOT_SEQUENCE = "RECEIPTS_NOT_SEQUENCE"
ERROR_PROFILE_UNKNOWN = "PROFILE_UNKNOWN"

ERROR_PROJECTION_NOT_MAPPING = "PROJECTION_NOT_MAPPING"
ERROR_PROJECTION_FIELD_MISSING = "PROJECTION_FIELD_MISSING"
ERROR_PROJECTION_FIELD_INVALID = "PROJECTION_FIELD_INVALID"
ERROR_PROJECTION_SCHEMA_MISMATCH = "PROJECTION_SCHEMA_MISMATCH"
ERROR_PROJECTION_SEAL_MISMATCH = "PROJECTION_SEAL_MISMATCH"
ERROR_CALLER_PREFIX = "CALLER_"

REASON_PARITY_OK = "PARITY_OK"
REASON_PROJECTION_CALLER_MISMATCH = "PROJECTION_CALLER_MISMATCH"
REASON_ENTRY_DIGEST_MISMATCH = "ENTRY_DIGEST_MISMATCH"


class AbstentionReceiptRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised only on caller-supplied input; the cockpit state is never mutated
    when this propagates (``apply`` / ``apply_batch`` commit atomically).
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


def entry_digest(value: Any) -> str:
    """Digest of a canonical projection entry (or projection state)."""
    return sha(canonical(value))


def export_json(report: Any) -> str:
    """Canonical JSON export of a report (round-trips through ``json.loads``)."""
    return canonical(report)


# --- Field validators ------------------------------------------------------


def _validate_reasons(value: Any) -> list:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise AbstentionReceiptRefusal(ERROR_REASONS_INVALID, type(value).__name__)
    if not 1 <= len(value) <= MAX_REASONS:
        raise AbstentionReceiptRefusal(ERROR_REASONS_INVALID, f"count={len(value)}")
    for reason in value:
        if not isinstance(reason, str) or not reason.strip() or len(reason) > MAX_REASON_CHARS:
            raise AbstentionReceiptRefusal(
                ERROR_REASONS_INVALID, repr(reason)[:64]
            )
    return list(value)


def _validate_refusal_pair(decision: Any, boundary: Any) -> str:
    if decision not in DECISIONS:
        raise AbstentionReceiptRefusal(ERROR_DECISION_INVALID, repr(decision)[:64])
    if boundary not in REFUSAL_BOUNDARIES:
        raise AbstentionReceiptRefusal(ERROR_REFUSAL_BOUNDARY_INVALID, repr(boundary)[:64])
    if boundary != REFUSAL_BOUNDARY_REFUSE:
        raise AbstentionReceiptRefusal(
            ERROR_REFUSAL_BOUNDARY_INCONSISTENT, str(decision)
        )
    return boundary


def refusal_boundary(decision: str) -> str:
    """Map a decision to its refusal boundary class (ABSTAIN -> refuse)."""
    if decision not in DECISIONS:
        raise AbstentionReceiptRefusal(ERROR_DECISION_INVALID, repr(decision)[:64])
    return REFUSAL_BOUNDARY_REFUSE


# --- M03 caller side -------------------------------------------------------


def abstention_receipt(turn: Mapping[str, Any]) -> dict:
    """Build the M03 caller-side abstention receipt for one turn.

    ``turn`` keys: ``conversation``, ``request`` (32 lowercase hex, chat.py
    ``valid_id``), ``text``, ``answer``, ``intent``, ``reasons``.  The
    receipt seals the exact bytes of ``text``/``answer``; no wall clock and
    no implicit default.  Every refusal is an :class:`AbstentionReceiptRefusal`
    before any receipt exists.
    """
    if not isinstance(turn, Mapping):
        raise AbstentionReceiptRefusal(ERROR_NOT_MAPPING, type(turn).__name__)
    missing = [
        k for k in ("conversation", "request", "text", "answer", "intent", "reasons")
        if k not in turn
    ]
    if missing:
        raise AbstentionReceiptRefusal(ERROR_TURN_FIELD_MISSING, ",".join(missing))
    conversation, request = turn["conversation"], turn["request"]
    if not (isinstance(conversation, str) and _ID_RE.fullmatch(conversation or "")):
        raise AbstentionReceiptRefusal(ERROR_CONVERSATION_INVALID, repr(conversation)[:64])
    if not (isinstance(request, str) and _ID_RE.fullmatch(request or "")):
        raise AbstentionReceiptRefusal(ERROR_REQUEST_INVALID, repr(request)[:64])
    text, answer = turn["text"], turn["answer"]
    if not isinstance(text, str) or not text.strip():
        raise AbstentionReceiptRefusal(ERROR_QUESTION_INVALID, repr(text)[:64])
    if len(text.encode("utf-8")) > MAX_QUESTION_BYTES:
        raise AbstentionReceiptRefusal(
            ERROR_QUESTION_TOO_LONG, str(len(text.encode("utf-8")))
        )
    if not isinstance(answer, str) or not answer.strip():
        raise AbstentionReceiptRefusal(ERROR_ANSWER_INVALID, repr(answer)[:64])
    if len(answer.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise AbstentionReceiptRefusal(
            ERROR_ANSWER_TOO_LONG, str(len(answer.encode("utf-8")))
        )
    intent = turn["intent"]
    if (
        not isinstance(intent, str)
        or not intent.strip()
        or len(intent) > MAX_INTENT_CHARS
    ):
        raise AbstentionReceiptRefusal(ERROR_INTENT_INVALID, repr(intent)[:64])
    reasons = _validate_reasons(turn["reasons"])
    boundary = refusal_boundary(DECISION_ABSTAIN)
    core = {
        "schema": RECEIPT_SCHEMA,
        "conversation": conversation,
        "request": request,
        "decision": DECISION_ABSTAIN,
        "intent": intent,
        "refusal_boundary": boundary,
        "reasons": reasons,
        "question_sha256": sha(text),
        "answer_sha256": sha(answer),
    }
    receipt = dict(core)
    receipt["receipt_sha256"] = sha(canonical(core))
    return receipt


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Recompute the ``receipt_sha256`` seal over a receipt's core fields."""
    return sha(canonical({k: receipt[k] for k in CORE_FIELDS}))


def require_abstention_receipt(obj: Any) -> dict:
    """Validate and return a well-formed abstention receipt; refuse anything.

    The schema boundary: only ``RECEIPT_SCHEMA`` receipts with exactly the
    known fields, a consistent ABSTAIN/refuse pair, bounded reasons and a
    verifiable seal are admitted.  Returns reasons normalized (``reasons``
    as ``list``) so downstream parity comparisons are value-based.
    """
    if not isinstance(obj, Mapping):
        raise AbstentionReceiptRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [f for f in RECEIPT_FIELDS if f not in obj]
    if missing:
        raise AbstentionReceiptRefusal(ERROR_FIELD_MISSING, ",".join(missing))
    unknown = [k for k in obj if k not in RECEIPT_FIELDS]
    if unknown:
        raise AbstentionReceiptRefusal(
            ERROR_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != RECEIPT_SCHEMA:
        raise AbstentionReceiptRefusal(
            ERROR_SCHEMA_MISMATCH, repr(obj["schema"])[:64]
        )
    for field in ("conversation", "request"):
        if not isinstance(obj[field], str) or not _ID_RE.fullmatch(obj[field]):
            raise AbstentionReceiptRefusal(
                ERROR_CONVERSATION_INVALID
                if field == "conversation"
                else ERROR_REQUEST_INVALID,
                repr(obj[field])[:64],
            )
    _validate_refusal_pair(obj["decision"], obj["refusal_boundary"])
    intent = obj["intent"]
    if (
        not isinstance(intent, str)
        or not intent.strip()
        or len(intent) > MAX_INTENT_CHARS
    ):
        raise AbstentionReceiptRefusal(ERROR_INTENT_INVALID, repr(intent)[:64])
    reasons = _validate_reasons(obj["reasons"])
    for field, err in (
        ("question_sha256", ERROR_QUESTION_SHA_INVALID),
        ("answer_sha256", ERROR_ANSWER_SHA_INVALID),
    ):
        if not isinstance(obj[field], str) or not _HEX64_RE.fullmatch(obj[field]):
            raise AbstentionReceiptRefusal(err, repr(obj[field])[:64])
    seal = obj["receipt_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise AbstentionReceiptRefusal(ERROR_SEAL_SHAPE_INVALID, repr(seal)[:64])
    recomputed = sha(
        canonical({k: obj[k] for k in CORE_FIELDS if k != "reasons"} | {"reasons": reasons})
    )
    if recomputed != seal:
        raise AbstentionReceiptRefusal(ERROR_DIGEST_MISMATCH, seal[:16])
    return {k: (reasons if k == "reasons" else obj[k]) for k in RECEIPT_FIELDS}


# --- M05 projection --------------------------------------------------------


def project_entry(
    receipt: Any, *, profile: str = PROFILE_CALIBRATED
) -> dict:
    """Project one validated caller receipt into one cockpit entry.

    Copies every parity field verbatim under ``PROJECTION_SCHEMA`` (never
    ``RECEIPT_SCHEMA`` -- the schema boundary holds on both sides).  With
    ``profile=PROFILE_CANDIDATE_CURRENT`` the ``reasons`` field is omitted --
    this reproduces, locally and read-only, the shipped M05 projection defect
    that the regression test witnesses (an abstention receipt projected
    without its abstention reasons).
    """
    valid = require_abstention_receipt(receipt)
    if profile not in PROFILES:
        raise AbstentionReceiptRefusal(ERROR_PROFILE_UNKNOWN, repr(profile)[:64])
    entry = {"schema": PROJECTION_SCHEMA}
    entry.update({k: valid[k] for k in PARITY_FIELDS})
    if profile == PROFILE_CANDIDATE_CURRENT:
        entry.pop("reasons", None)  # defect under regression: reasons omitted
    return entry


class CockpitProjection:
    """M05 cockpit state: an atomic, restart-idempotent receipt projection.

    ``apply`` / ``apply_batch`` validate and stage first, and commit only
    when the whole batch is admissible.  A malformed, duplicate or
    conflicting receipt -- or a batch containing one -- leaves every prior
    receipt and the projection digest unchanged (rollback).  ``digest`` is a
    canonical, order-independent SHA-256 binding: replaying the same receipt
    log on a fresh instance (restart) reproduces it byte-for-byte.
    """

    def __init__(self, *, max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        if type(max_entries) is not int or max_entries < 1:
            raise AbstentionReceiptRefusal(
                ERROR_LIMIT_EXCEEDED, f"max_entries={max_entries!r}"
            )
        self._max_entries = max_entries
        self._entries: dict = {}

    @property
    def max_entries(self) -> int:
        return self._max_entries

    @property
    def entries(self) -> dict:
        """Copy of the projected entries, keyed by request id."""
        return dict(self._entries)

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def digest(self) -> str:
        """Canonical digest over schema + entries (sorted keys)."""
        return sha(
            canonical({"schema": PROJECTION_SCHEMA, "entries": self._entries})
        )

    def get(self, request: str):
        """Projected entry for one request id, or ``None``."""
        return self._entries.get(request)

    def apply(self, receipt: Any) -> dict:
        """Project one receipt atomically; return its cockpit entry."""
        return self.apply_batch([receipt])[0]

    def apply_batch(self, receipts: Any) -> list:
        """Project a batch atomically (all-or-nothing rollback).

        Validates and stages every receipt against a copy of the state;
        commits only if all of them are admissible and the entry limit
        holds.  Any refusal propagates :class:`AbstentionReceiptRefusal`
        with the prior receipts and digest untouched.
        """
        if isinstance(receipts, (str, bytes)) or not isinstance(receipts, Sequence):
            raise AbstentionReceiptRefusal(
                ERROR_NOT_SEQUENCE, type(receipts).__name__
            )
        staged = dict(self._entries)
        applied: list = []
        for raw in receipts:
            receipt = require_abstention_receipt(raw)
            entry = project_entry(receipt)
            key = receipt["request"]
            if key in staged:
                if staged[key] == entry:
                    raise AbstentionReceiptRefusal(
                        ERROR_DUPLICATE_RECEIPT, key
                    )
                raise AbstentionReceiptRefusal(ERROR_RECEIPT_CONFLICT, key)
            staged[key] = entry
            applied.append(entry)
        if len(staged) > self._max_entries:
            raise AbstentionReceiptRefusal(
                ERROR_LIMIT_EXCEEDED,
                f"{len(staged)}>{self._max_entries}",
            )
        self._entries = staged  # commit only after full admissibility
        return applied


def run_restart_projection(receipts: Any) -> dict:
    """Rebuild the cockpit projection from a receipt log (restart replay).

    Applies the whole log to a fresh :class:`CockpitProjection` and returns
    the canonical report: same log => same ``digest``, independent of replay
    order, so a restart is idempotent by construction.
    """
    projection = CockpitProjection()
    applied = projection.apply_batch(receipts)
    # Canonical, order-independent rendering: sorted by request id, so a
    # replayed log after a restart is byte-identical whatever the order was.
    entries = sorted(applied, key=lambda entry: entry["request"])
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "projection_schema": PROJECTION_SCHEMA,
        "entry_count": len(applied),
        "digest": projection.digest,
        "entries": entries,
    }


# --- Fail-closed verification ----------------------------------------------


def _fail_closed(
    reason: str, missing: list | None = None, detail: str = ""
) -> dict:
    return {
        "verdict": VERDICT_FAIL_CLOSED,
        "idempotent": False,
        "reason": reason,
        "detail": detail,
        "receipt": None,
        "mismatch": None,
        "missing_fields": list(missing or []),
        "entry_digest": None,
    }


def _mismatch(reason: str, fields: Mapping[str, Mapping[str, Any]]) -> dict:
    """Mismatch receipt: never ``None``, never a cockpit success receipt."""
    return {
        "verdict": VERDICT_MISMATCH,
        "idempotent": False,
        "reason": reason,
        "detail": "caller and projection bind different abstention receipts",
        "receipt": None,
        "mismatch": {
            "reason": reason,
            "fields": {k: dict(v) for k, v in fields.items()},
        },
        "missing_fields": [],
        "entry_digest": None,
    }


def verify_cockpit_projection(
    caller_receipt: Any,
    projection: Any,
    *,
    expected_entry_digest: Any = None,
) -> dict:
    """Fail-closed verdict over one caller receipt / cockpit projection pair.

    Fixed order (each step only runs if the previous one admitted):

    1. caller receipt structurally valid, else ``FAIL_CLOSED``
       (``CALLER_RECEIPT_*`` family);
    2. projection is a mapping carrying ``PROJECTION_SCHEMA``, else
       ``FAIL_CLOSED`` -- the schema boundary: a receipt-shaped payload is
       never accepted as a cockpit entry;
    3. every ``PARITY_FIELDS`` value present, else ``FAIL_CLOSED`` with
       ``missing_fields`` (a candidate projection that dropped ``reasons``
       stops here -- no cockpit success receipt);
    4. field shapes and the copied seal verified, else ``FAIL_CLOSED``;
    5. parity vs the caller receipt, else ``MISMATCH``;
    6. optional ``expected_entry_digest`` must match, else ``MISMATCH``.

    Only ``VERDICT_IDEMPOTENT`` carries a receipt and ``idempotent=True``.
    """
    try:
        caller = require_abstention_receipt(caller_receipt)
    except AbstentionReceiptRefusal as exc:
        return _fail_closed(
            ERROR_CALLER_PREFIX + exc.reason, detail=exc.detail
        )
    if not isinstance(projection, Mapping):
        return _fail_closed(
            ERROR_PROJECTION_NOT_MAPPING, detail=type(projection).__name__
        )
    if "schema" not in projection:
        return _fail_closed(ERROR_PROJECTION_FIELD_MISSING, missing=["schema"])
    if projection["schema"] != PROJECTION_SCHEMA:
        return _fail_closed(
            ERROR_PROJECTION_SCHEMA_MISMATCH, detail=repr(projection["schema"])[:64]
        )
    missing = [f for f in PARITY_FIELDS if f not in projection]
    if missing:
        return _fail_closed(ERROR_PROJECTION_FIELD_MISSING, missing=missing)
    projected = {k: projection[k] for k in PARITY_FIELDS}
    for field in PARITY_FIELDS:
        value = projected[field]
        if field == "reasons":
            if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
                return _fail_closed(
                    ERROR_PROJECTION_FIELD_INVALID,
                    missing=["reasons"],
                    detail=type(value).__name__,
                )
            if not value:
                return _fail_closed(
                    ERROR_PROJECTION_FIELD_INVALID,
                    missing=["reasons"],
                    detail="empty",
                )
            try:
                projected["reasons"] = _validate_reasons(value)
            except AbstentionReceiptRefusal as exc:
                return _fail_closed(
                    ERROR_PROJECTION_FIELD_INVALID,
                    missing=["reasons"],
                    detail=exc.detail,
                )
            continue
        if not isinstance(value, str) or not value:
            return _fail_closed(
                ERROR_PROJECTION_FIELD_INVALID,
                missing=[field],
                detail=f"{field}={value!r}"[:96],
            )
    seal = projected["receipt_sha256"]
    if not _HEX64_RE.fullmatch(seal):
        return _fail_closed(
            ERROR_PROJECTION_SEAL_MISMATCH, detail=seal[:64]
        )
    recomputed = sha(
        canonical(
            {
                **{
                    k: projected[k]
                    for k in CORE_FIELDS
                    if k not in ("schema", "reasons")
                },
                "schema": RECEIPT_SCHEMA,
                "reasons": list(projected["reasons"]),
            }
        )
    )
    if recomputed != seal:
        return _fail_closed(
            ERROR_PROJECTION_SEAL_MISMATCH, detail=seal[:16]
        )
    diffs = {
        k: {"caller": caller[k], "projection": projected[k]}
        for k in PARITY_FIELDS
        if caller[k] != projected[k]
    }
    if diffs:
        return _mismatch(REASON_PROJECTION_CALLER_MISMATCH, diffs)
    digest = entry_digest({**projected, "schema": PROJECTION_SCHEMA})
    if expected_entry_digest is not None:
        if expected_entry_digest != digest:
            return {
                "verdict": VERDICT_MISMATCH,
                "idempotent": False,
                "reason": REASON_ENTRY_DIGEST_MISMATCH,
                "detail": "projected entry digest differs from the expected digest",
                "receipt": None,
                "mismatch": {
                    "reason": REASON_ENTRY_DIGEST_MISMATCH,
                    "fields": {
                        "entry_digest": {
                            "expected": str(expected_entry_digest)[:64],
                            "actual": digest,
                        }
                    },
                },
                "missing_fields": [],
                "entry_digest": digest,
            }
    return {
        "verdict": VERDICT_IDEMPOTENT,
        "idempotent": True,
        "reason": REASON_PARITY_OK,
        "detail": "",
        "receipt": {k: projected[k] for k in PARITY_FIELDS},
        "mismatch": None,
        "missing_fields": [],
        "entry_digest": digest,
    }
