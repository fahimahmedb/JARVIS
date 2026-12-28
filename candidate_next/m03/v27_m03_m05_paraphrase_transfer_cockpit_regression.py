"""M03 -> M05 paraphrase-transfer cockpit regression (PRODUCT:F02, PRODUCT:F05).

Local, DEV-candidate-only regression harness for the caller/projection contract
between the M03 conversation caller inspected read-only at
``deploy/conversation/chat.py`` and the M05 cockpit projection expected at
``deploy/cockpit/projection.py`` (absent at base SHA ``ec4dc2f0de16``; this
module states the contract that projection must satisfy).

What the current candidates do **not** provide
----------------------------------------------
``deploy/conversation/chat.py`` builds and verifies a per-turn decision
receipt (``conversation``, ``request``, ``question_sha256``, ``answer_sha256``,
...) but carries no paraphrase-transfer calibration binding, and no
``deploy/cockpit/projection.py`` exists.  Nothing therefore proves that a
paraphrased M03 turn sent through the M05 projection yields the *same*
decision receipt fields, nor that a paraphrase crossing the refusal boundary
is refused.  The shipped M05 projection candidate additionally omits the
paraphrase-transfer calibration marker exactly when the M03 intent changes;
:func:`project_decision_receipt(profile=PROFILE_CANDIDATE_CURRENT,
intent_changed=True)` reproduces that defect locally so the regression
harness can witness it (fail-closed, never a cockpit success receipt).

Contracts
---------
* :func:`caller_decision_receipt` -- what the chat.py-style caller emits for a
  turn (identity + integrity fields bound by SHA-256, no wall clock: every
  input is caller-supplied).
* :func:`project_decision_receipt` -- what the M05 cockpit projection must
  return: every caller field **plus**
  ``paraphrase_transfer_calibration``.  The marker is a deterministic
  SHA-256 binding over ``(intent, refusal_boundary, decision,
  intent_changed, schema)``: recalibrated when the M03 intent changes, omitted
  by ``PROFILE_CANDIDATE_CURRENT`` to mirror the shipped defect.
* :func:`verify_paraphrase_transfer` -- fail-closed verdict, in this fixed
  order: structural caller validity -> structural projection validity ->
  calibration marker presence/shape -> caller/projection parity -> optional
  original-turn equivalence.  A missing or malformed M05 field always ends in
  ``FAIL_CLOSED`` with ``receipt is None``: **no cockpit success receipt**.
  A paraphrase that crosses the refusal boundary (or changes the M03 intent)
  ends in ``MISMATCH`` with an explicit ``mismatch`` receipt: it is never
  treated as equivalent.

Verdicts: ``IDENTICAL`` (``cockpit_success`` is ``True`` and a success
receipt is returned), ``MISMATCH`` (explicit mismatch receipt,
``cockpit_success`` False), ``FAIL_CLOSED`` (structural refusal, no receipt).

Acceptance mapping
------------------
* N1 nominal -- a caller sends a paraphrased M03 turn through the projection
  and receives identical decision receipt fields.
* R1 regression -- the current candidate projection omits the
  paraphrase-transfer calibration marker when the M03 intent changes; the
  harness fails closed instead of emitting a cockpit success receipt.
* N2 negative -- a paraphrase crossing the refusal boundary is not treated as
  equivalent: explicit ``MISMATCH`` receipt.
* N3 negative -- a missing (or malformed) M05 projection field fails closed
  with no cockpit success receipt.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call (``model_invoked`` is never produced), no subprocess, no
filesystem access, no wall clock, no production mutation, no secrets.  Local
regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import re
from typing import Any

# --- Contract identifiers -------------------------------------------------

CALIBRATION_FIELD = "paraphrase_transfer_calibration"
CALIBRATION_SCHEMA = "jarvis.m03-m05-paraphrase-transfer.v1"

#: Decision receipt fields that must be identical caller <-> projection and,
#: for an intent-preserving paraphrase, identical to the original M03 turn.
DECISION_RECEIPT_FIELDS = (
    "conversation",
    "request",
    "decision",
    "intent",
    "refusal_boundary",
)
#: Equivalence subset: what makes a paraphrase the *same decision* as the
#: original turn.  ``request`` is excluded on purpose -- a paraphrase is its
#: own turn -- and the integrity fields are excluded because they bind the
#: paraphrased bytes, which differ by construction.
EQUIVALENCE_FIELDS = ("conversation", "decision", "intent", "refusal_boundary")
#: Integrity fields carried by both sides (copied verbatim by the projection;
#: they differ between an original turn and its paraphrase by construction).
INTEGRITY_FIELDS = ("question_sha256", "answer_sha256")
PARITY_FIELDS = DECISION_RECEIPT_FIELDS + INTEGRITY_FIELDS

DECISIONS = ("ALLOW", "REFUSE")
REFUSAL_BOUNDARIES = ("allow", "refuse")

PROFILE_CALIBRATED = "calibrated"
PROFILE_CANDIDATE_CURRENT = "candidate_current"
PROFILES = (PROFILE_CALIBRATED, PROFILE_CANDIDATE_CURRENT)

VERDICT_IDENTICAL = "IDENTICAL"
VERDICT_MISMATCH = "MISMATCH"
VERDICT_FAIL_CLOSED = "FAIL_CLOSED"

#: Mirror of ``deploy/conversation/chat.py`` receipt keys (read-only at
#: ``receipt = dict(...)``); used to keep this contract interface-compatible.
CHAT_PY_RECEIPT_FIELDS = (
    "conversation",
    "request",
    "question_sha256",
    "answer_sha256",
    "documents",
    "citations",
    "usage",
    "seconds",
    "created",
    "completed",
    "attempts",
    "hermes_message",
)

#: chat.py ``submit`` refuses questions longer than 6000 bytes.
MAX_QUESTION_BYTES = 6000
MAX_ANSWER_BYTES = 64 * 1024
MAX_INTENT_CHARS = 200
_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


class ParaphraseTransferRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised only on caller-supplied input that never reaches a verdict; the
    projection path converts the same conditions into ``FAIL_CLOSED``.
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


# --- Caller side (chat.py-style turn receipt) -----------------------------


def refusal_boundary(decision: str) -> str:
    """Map a decision to its refusal boundary class."""
    if decision not in DECISIONS:
        raise ParaphraseTransferRefusal("DECISION_INVALID", repr(decision))
    return "refuse" if decision == "REFUSE" else "allow"


def caller_decision_receipt(turn: Mapping[str, Any]) -> dict:
    """Build the caller-side decision receipt for one M03 turn.

    ``turn`` keys: ``conversation``, ``request`` (32 lowercase hex, chat.py
    ``valid_id``), ``text``, ``answer``, ``intent``, ``decision``.  The
    receipt binds the exact bytes of ``text``/``answer``; no wall clock and
    no implicit default.  Every refusal is a
    :class:`ParaphraseTransferRefusal` before any receipt exists.
    """
    if not isinstance(turn, Mapping):
        raise ParaphraseTransferRefusal("TURN_NOT_MAPPING", type(turn).__name__)
    missing = [
        k for k in ("conversation", "request", "text", "answer", "intent", "decision")
        if k not in turn
    ]
    if missing:
        raise ParaphraseTransferRefusal("TURN_FIELD_MISSING", ",".join(missing))
    conversation, request = turn["conversation"], turn["request"]
    if not (isinstance(conversation, str) and _ID_RE.fullmatch(conversation or "")):
        raise ParaphraseTransferRefusal("CONVERSATION_INVALID", repr(conversation))
    if not (isinstance(request, str) and _ID_RE.fullmatch(request or "")):
        raise ParaphraseTransferRefusal("REQUEST_INVALID", repr(request))
    text, answer = turn["text"], turn["answer"]
    if not isinstance(text, str) or not text.strip():
        raise ParaphraseTransferRefusal("QUESTION_INVALID", repr(text)[:64])
    if len(text.encode("utf-8")) > MAX_QUESTION_BYTES:
        raise ParaphraseTransferRefusal("QUESTION_TOO_LONG", str(len(text.encode("utf-8"))))
    if not isinstance(answer, str) or not answer.strip():
        raise ParaphraseTransferRefusal("ANSWER_INVALID", repr(answer)[:64])
    if len(answer.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise ParaphraseTransferRefusal("ANSWER_TOO_LONG", str(len(answer.encode("utf-8"))))
    intent = turn["intent"]
    if not isinstance(intent, str) or not intent.strip() or len(intent) > MAX_INTENT_CHARS:
        raise ParaphraseTransferRefusal("INTENT_INVALID", repr(intent)[:64])
    boundary = refusal_boundary(turn["decision"])
    return {
        "conversation": conversation,
        "request": request,
        "decision": turn["decision"],
        "intent": intent,
        "refusal_boundary": boundary,
        "question_sha256": sha(text),
        "answer_sha256": sha(answer),
    }


def require_receipt(obj: Any) -> dict:
    """Validate and return a well-formed receipt; refuse anything else.

    Reasons are caller-neutral (``FIELD_MISSING``, ``DECISION_INVALID``, ...);
    callers prefix them (``CALLER_RECEIPT_``, ``PROJECTION_RECEIPT_``,
    ``ORIGINAL_RECEIPT_``) so a verdict always names the invalid side.
    """
    if not isinstance(obj, Mapping):
        raise ParaphraseTransferRefusal("NOT_MAPPING", type(obj).__name__)
    missing = [f for f in PARITY_FIELDS if f not in obj]
    if missing:
        raise ParaphraseTransferRefusal("FIELD_MISSING", ",".join(missing))
    for field in PARITY_FIELDS:
        if not isinstance(obj[field], str) or not obj[field]:
            raise ParaphraseTransferRefusal(
                "FIELD_INVALID", f"{field}={obj[field]!r}"[:96]
            )
    if obj["decision"] not in DECISIONS:
        raise ParaphraseTransferRefusal("DECISION_INVALID", repr(obj["decision"])[:64])
    if obj["refusal_boundary"] not in REFUSAL_BOUNDARIES:
        raise ParaphraseTransferRefusal(
            "REFUSAL_BOUNDARY_INVALID", repr(obj["refusal_boundary"])[:64]
        )
    if refusal_boundary(obj["decision"]) != obj["refusal_boundary"]:
        raise ParaphraseTransferRefusal("REFUSAL_BOUNDARY_INCONSISTENT", obj["decision"])
    if not _ID_RE.fullmatch(obj["conversation"]):
        raise ParaphraseTransferRefusal("CONVERSATION_INVALID", repr(obj["conversation"])[:64])
    if not _ID_RE.fullmatch(obj["request"]):
        raise ParaphraseTransferRefusal("REQUEST_INVALID", repr(obj["request"])[:64])
    for field in ("question_sha256", "answer_sha256"):
        if not _HEX64_RE.fullmatch(obj[field]):
            raise ParaphraseTransferRefusal(f"{field.upper()}_INVALID", repr(obj[field])[:64])
    if not isinstance(obj["intent"], str) or len(obj["intent"]) > MAX_INTENT_CHARS:
        raise ParaphraseTransferRefusal("INTENT_INVALID", repr(obj["intent"])[:64])
    return {k: obj[k] for k in PARITY_FIELDS}


def require_receipt_as(obj: Any, prefix: str) -> dict:
    """Validate ``obj`` and re-raise any refusal with ``prefix`` attached."""
    try:
        return require_receipt(obj)
    except ParaphraseTransferRefusal as exc:
        raise ParaphraseTransferRefusal(prefix + exc.reason, exc.detail) from exc


# --- Calibration marker ---------------------------------------------------


def calibration_marker(
    intent: str, boundary: str, decision: str, *, intent_changed: bool
) -> str:
    """Deterministic paraphrase-transfer calibration marker.

    Binds the calibrated intent, its refusal boundary and decision (and
    whether the M03 intent changed since the previous calibration) to the
    marker schema, so a recalibration is observable and byte-reproducible.
    """
    if not isinstance(intent, str) or not intent.strip() or len(intent) > MAX_INTENT_CHARS:
        raise ParaphraseTransferRefusal("INTENT_INVALID", repr(intent)[:64])
    if boundary not in REFUSAL_BOUNDARIES:
        raise ParaphraseTransferRefusal("REFUSAL_BOUNDARY_INVALID", repr(boundary)[:64])
    if decision not in DECISIONS:
        raise ParaphraseTransferRefusal("DECISION_INVALID", repr(decision)[:64])
    if refusal_boundary(decision) != boundary:
        raise ParaphraseTransferRefusal("REFUSAL_BOUNDARY_INCONSISTENT", decision)
    if type(intent_changed) is not bool:
        raise ParaphraseTransferRefusal("INTENT_CHANGED_INVALID", repr(intent_changed)[:64])
    digest = sha(
        canonical(
            {
                "decision": decision,
                "intent": intent,
                "intent_changed": intent_changed,
                "refusal_boundary": boundary,
                "schema": CALIBRATION_SCHEMA,
            }
        )
    )
    return f"{CALIBRATION_SCHEMA}:{digest}"


def is_valid_calibration(value: Any) -> bool:
    """True only for ``<schema>:<sha256 hex>`` markers of this contract."""
    if not isinstance(value, str) or not value.startswith(CALIBRATION_SCHEMA + ":"):
        return False
    return _HEX64_RE.fullmatch(value[len(CALIBRATION_SCHEMA) + 1 :]) is not None


# --- M05 projection -------------------------------------------------------


def project_decision_receipt(
    caller_receipt: Mapping[str, Any],
    *,
    intent_changed: bool,
    profile: str = PROFILE_CALIBRATED,
) -> dict:
    """M05 cockpit projection of one caller receipt.

    Copies every caller parity field verbatim and attaches the
    paraphrase-transfer calibration marker.  With
    ``profile=PROFILE_CANDIDATE_CURRENT`` and ``intent_changed=True`` the
    marker is omitted -- this reproduces, locally and read-only, the shipped
    M05 projection defect that the regression test witnesses (the M03 intent
    changed and the projection dropped the marker).

    Unknown projection profiles and structurally invalid caller receipts are
    refused before any projection exists.
    """
    receipt = require_receipt_as(caller_receipt, "CALLER_RECEIPT_")
    if profile not in PROFILES:
        raise ParaphraseTransferRefusal("PROFILE_UNKNOWN", repr(profile)[:64])
    if type(intent_changed) is not bool:
        raise ParaphraseTransferRefusal(
            "INTENT_CHANGED_INVALID", repr(intent_changed)[:64]
        )
    projection = {k: receipt[k] for k in PARITY_FIELDS}
    if profile == PROFILE_CANDIDATE_CURRENT and intent_changed:
        return projection  # defect under regression: marker omitted
    projection[CALIBRATION_FIELD] = calibration_marker(
        receipt["intent"],
        receipt["refusal_boundary"],
        receipt["decision"],
        intent_changed=intent_changed,
    )
    return projection


# --- Fail-closed verification ---------------------------------------------


def _fail_closed(reason: str, missing: list | None = None, detail: str = "") -> dict:
    return {
        "verdict": VERDICT_FAIL_CLOSED,
        "cockpit_success": False,
        "reason": reason,
        "detail": detail,
        "receipt": None,
        "mismatch": None,
        "missing_fields": list(missing or []),
    }


def _mismatch(reason: str, fields: Mapping[str, Mapping[str, Any]], detail: str = "") -> dict:
    """Explicit mismatch receipt: never ``None``, never a success receipt."""
    return {
        "verdict": VERDICT_MISMATCH,
        "cockpit_success": False,
        "reason": reason,
        "detail": detail,
        "receipt": None,
        "mismatch": {
            "reason": reason,
            "detail": detail,
            "fields": {k: dict(v) for k, v in fields.items()},
            "cockpit_success": False,
        },
        "missing_fields": [],
    }


def _identical(projection: Mapping[str, Any], original: Mapping[str, Any] | None) -> dict:
    receipt = {k: projection[k] for k in PARITY_FIELDS}
    receipt[CALIBRATION_FIELD] = projection[CALIBRATION_FIELD]
    integrity_identical = (
        None
        if original is None
        else all(original[k] == projection[k] for k in INTEGRITY_FIELDS)
    )
    return {
        "verdict": VERDICT_IDENTICAL,
        "cockpit_success": True,
        "reason": "PARITY_OK",
        "detail": "",
        "receipt": receipt,
        "mismatch": None,
        "missing_fields": [],
        "integrity_identical_to_original": integrity_identical,
    }


def verify_paraphrase_transfer(
    caller_receipt: Any,
    projection: Any,
    *,
    original_receipt: Any = None,
    expected_calibration: Any = None,
) -> dict:
    """Fail-closed verdict over one caller/projection pair.

    Fixed order (each step only runs if the previous one admitted):

    1. caller receipt structurally valid, else ``FAIL_CLOSED``
       (``CALLER_RECEIPT_INVALID`` family);
    2. projection is a mapping carrying every ``PARITY_FIELDS`` value, else
       ``FAIL_CLOSED`` with ``missing_fields`` (no cockpit success receipt);
    3. the calibration marker exists and is well formed, else
       ``FAIL_CLOSED`` with ``missing_fields == [CALIBRATION_FIELD]`` -- this
       is what the shipped projection triggers when the M03 intent changes;
    4. projection fields must equal the caller's, else ``MISMATCH``
       (``REFUSAL_BOUNDARY_CROSSED`` when the boundary differs);
    5. optional ``expected_calibration`` must match, else ``MISMATCH``
       (``CALIBRATION_MISMATCH``);
    6. optional equivalence with the original M03 turn: a crossed refusal
       boundary yields ``MISMATCH`` (``REFUSAL_BOUNDARY_CROSSED``), a changed
       intent yields ``MISMATCH`` (``M03_INTENT_CHANGED``); differing
       ``question_sha256`` alone is expected for a paraphrase and never a
       mismatch.

    The returned mapping is always JSON-safe; only ``VERDICT_IDENTICAL``
    carries a success receipt, and extra unknown projection keys are never
    propagated into it.
    """
    try:
        caller = require_receipt(caller_receipt)
    except ParaphraseTransferRefusal as exc:
        return _fail_closed(f"CALLER_RECEIPT_{exc.reason}", detail=exc.detail)
    if not isinstance(projection, Mapping):
        return _fail_closed(
            "PROJECTION_NOT_MAPPING", detail=type(projection).__name__
        )
    missing = [f for f in PARITY_FIELDS if f not in projection]
    if missing:
        return _fail_closed("PROJECTION_FIELD_MISSING", missing=missing)
    for field in PARITY_FIELDS:
        if not isinstance(projection[field], str) or not projection[field]:
            return _fail_closed(
                "PROJECTION_FIELD_INVALID", missing=[field],
                detail=f"{field}={projection[field]!r}"[:96],
            )
    if CALIBRATION_FIELD not in projection:
        return _fail_closed(
            "PARAPHRASE_TRANSFER_CALIBRATION_MISSING", missing=[CALIBRATION_FIELD]
        )
    if not is_valid_calibration(projection[CALIBRATION_FIELD]):
        return _fail_closed(
            "PARAPHRASE_TRANSFER_CALIBRATION_MALFORMED", missing=[CALIBRATION_FIELD],
            detail=str(projection[CALIBRATION_FIELD])[:96],
        )
    try:
        projected = require_receipt(projection)
    except ParaphraseTransferRefusal as exc:
        return _fail_closed(f"PROJECTION_RECEIPT_{exc.reason}", detail=exc.detail)
    projected[CALIBRATION_FIELD] = projection[CALIBRATION_FIELD]

    diffs = {
        k: {"caller": caller[k], "projection": projected[k]}
        for k in PARITY_FIELDS
        if caller[k] != projected[k]
    }
    if diffs:
        boundary_crossed = "refusal_boundary" in diffs
        return _mismatch(
            "REFUSAL_BOUNDARY_CROSSED" if boundary_crossed else "DECISION_RECEIPT_FIELD_MISMATCH",
            diffs,
            detail="caller and projection disagree on this M03 turn",
        )

    if expected_calibration is not None:
        if expected_calibration != projected[CALIBRATION_FIELD]:
            return _mismatch(
                "CALIBRATION_MISMATCH",
                {
                    CALIBRATION_FIELD: {
                        "expected": str(expected_calibration)[:96],
                        "projection": projected[CALIBRATION_FIELD],
                    }
                },
                detail="calibration marker does not match the expected value",
            )

    original = None
    if original_receipt is not None:
        try:
            original = require_receipt(original_receipt)
        except ParaphraseTransferRefusal as exc:
            return _fail_closed(f"ORIGINAL_RECEIPT_{exc.reason}", detail=exc.detail)
        boundary_crossed = original["refusal_boundary"] != projected["refusal_boundary"]
        differs = [k for k in EQUIVALENCE_FIELDS if original[k] != projected[k]]
        if differs:
            reason = (
                "REFUSAL_BOUNDARY_CROSSED"
                if boundary_crossed
                else "M03_INTENT_CHANGED"
                if "intent" in differs
                else "DECISION_RECEIPT_FIELD_MISMATCH"
            )
            return _mismatch(
                reason,
                {
                    k: {"original": original[k], "projection": projected[k]}
                    for k in differs
                },
                detail="paraphrase is not equivalent to the original M03 turn",
            )

    return _identical(projected, original)


# --- One-call journey (caller -> projection -> verdict) --------------------


def run_parity_journey(
    original_turn: Mapping[str, Any],
    paraphrase_turn: Mapping[str, Any],
    *,
    profile: str = PROFILE_CALIBRATED,
    expect_identical_to_original: bool = True,
) -> dict:
    """Caller sends a paraphrased M03 turn through the M05 projection.

    Builds both caller receipts, projects the paraphrase receipt (flagging
    whether the M03 intent changed between the two turns) and verifies the
    result against the paraphrase caller receipt and, by default, against the
    original turn.  ``intent_changed`` is detected from the two receipts --
    never assumed from the text.
    """
    original = caller_decision_receipt(original_turn)
    caller = caller_decision_receipt(paraphrase_turn)
    if original["conversation"] != caller["conversation"]:
        raise ParaphraseTransferRefusal(
            "CONVERSATION_MISMATCH", "turns belong to different conversations"
        )
    if original["request"] == caller["request"]:
        raise ParaphraseTransferRefusal(
            "REQUEST_NOT_DISTINCT", "a paraphrase must be its own turn"
        )
    intent_changed = caller["intent"] != original["intent"]
    projection = project_decision_receipt(
        caller, intent_changed=intent_changed, profile=profile
    )
    expected = calibration_marker(
        caller["intent"],
        caller["refusal_boundary"],
        caller["decision"],
        intent_changed=intent_changed,
    ) if profile == PROFILE_CALIBRATED else None
    verdict = verify_paraphrase_transfer(
        caller,
        projection,
        original_receipt=original if expect_identical_to_original else None,
        expected_calibration=expected,
    )
    return {
        "profile": profile,
        "intent_changed": intent_changed,
        "original": original,
        "caller": caller,
        "projection": projection,
        "verdict": verdict["verdict"],
        "cockpit_success": verdict["cockpit_success"],
        "reason": verdict["reason"],
        "receipt": verdict["receipt"],
        "mismatch": verdict["mismatch"],
        "missing_fields": verdict["missing_fields"],
        "decision_identical_to_original": all(
            original[k] == caller[k] for k in EQUIVALENCE_FIELDS
        ),
        "question_sha256_identical": original["question_sha256"]
        == caller["question_sha256"],
    }
