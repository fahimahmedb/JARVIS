"""M05 mobile orientation pending-confirm binding gate (PRODUCT:F05).

Local, DEV-candidate-only contract for the mobile orientation-change
journey of a cockpit confirmation: a pending confirmation created on one
conversation turn must stay bound to that originating turn across a
portrait/landscape rotation, exactly one confirm control must remain
focused, a stale confirmation after rotation must be refused without any
side effect, and a duplicate confirm must be idempotent (one receipt).

What this module states
-----------------------
* :func:`build_action_request` / :func:`require_action_request` -- the
  mobile action caller side: one request carries the conversation id, the
  turn id it belongs to, the action identity and the paraphrase text sealed
  by its ``paraphrase_sha256``.  A request missing the digest (or carrying a
  digest that does not match the paraphrase bytes) is refused before any
  confirmation exists.
* :func:`build_confirmation` / :func:`require_confirmation` /
  :func:`seal_confirmation` -- the explicit human confirmation side, sealed
  over ``(conversation, turn, action_id, paraphrase_sha256,
  confirmation_id)`` so it can only ever be valid for one exact quadruple.
* :func:`check_binding` -- a stateless verdict: ``BOUND`` only when the
  confirmation matches the action request on conversation, turn id, action
  id and paraphrase digest; anything else is ``BLOCKED`` with a stable
  reason.  Currency of the turn is deliberately **not** part of this stateless
  verdict -- only the executing gate enforces it.
* :class:`OrientationPendingConfirmGate` -- the fixed path.  ``begin`` seals
  one pending confirmation and mounts exactly one focused confirm control;
  ``rotate`` re-renders the view **preserving the sealed confirmation and
  the single control identity**, so the binding to the originating turn
  survives any number of orientation changes; ``confirm`` commits exactly
  one receipt and is idempotent on replay; a confirmation whose originating
  turn is no longer the conversation's current turn is refused with
  ``CONFIRMATION_STALE`` before any receipt or control mutation.
* :class:`CurrentCandidateOrientationPath` -- the current (pre-fix)
  candidate: its ``rotate`` mounts an additional confirm control and seals
  a *second* confirmation over the same pending action, so the journey
  across an orientation change emits two receipts for one user intent.  The
  regression fixture (:func:`run_current_candidate_journey` vs
  :func:`run_fixed_journey`) pins that difference: duplicate vs one receipt.

Acceptance mapping
------------------
* N nominal -- an orientation-change journey (portrait -> landscape ->
  portrait) keeps the pending confirmation bound to the originating turn
  and leaves exactly one confirm control mounted and focused.
* R regression -- the current-candidate journey duplicates the confirm
  control on rotation and emits two receipts while the fixed journey emits
  exactly one receipt from one control.
* X negative -- a stale confirmation after rotation is refused with no
  action and no receipt mutation: receipts, digest, mounted and focused
  controls stay byte-identical.
* X negative -- a duplicate confirm after rotation is idempotent and
  produces exactly one receipt (the replayed call returns the same sealed
  receipt).
* B boundary -- exact 32-hex ids, 64-hex digest/seal shape, the 6000-byte
  paraphrase bound (chat.py ``submit``), action-name shape, explicitness,
  schema separation and strict field sets.
* C determinism -- canonical JSON export, identical digest and receipt on
  two fresh gates replaying the same journey.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock, no
production mutation, no secrets, no receipt/log/metadata files written.
Local regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import re
from typing import Any

# --- Contract identifiers -------------------------------------------------

SCHEMA = "jarvis.m05-mobile-orientation-pending-confirm-binding-gate.v1"
SOURCE_REFS = ("PRODUCT:F05",)

REQUEST_SCHEMA = "jarvis.m05-mobile-action-request.v1"
CONFIRMATION_SCHEMA = "jarvis.m05-mobile-confirmation.v1"
RECEIPT_SCHEMA = "jarvis.m05-mobile-receipt.v1"

VERDICT_BOUND = "BOUND"
VERDICT_BLOCKED = "BLOCKED"

#: The two orientation values a mobile viewport can report.
ORIENTATION_PORTRAIT = "portrait"
ORIENTATION_LANDSCAPE = "landscape"
ORIENTATIONS = (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE)

#: Prefix of the (single, stable) confirm control identity.
CONTROL_PREFIX = "confirm-"

#: Request fields, in frozen order.  ``paraphrase_sha256`` is the digest
#: every confirmation is bound to; it is never optional.
REQUEST_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action",
    "action_id",
    "paraphrase",
    "paraphrase_sha256",
)
#: Confirmation fields.  ``confirmation_sha256`` seals the whole core, so a
#: confirmation can only ever be replayed as-is -- never retargeted.
CONFIRMATION_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action_id",
    "paraphrase_sha256",
    "confirmation_id",
    "explicit",
    "confirmation_sha256",
)
#: Execution receipt fields.  ``receipt_sha256`` seals the canonical core.
RECEIPT_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action",
    "action_id",
    "confirmation_id",
    "paraphrase_sha256",
    "receipt_sha256",
)
CONFIRMATION_CORE_FIELDS = tuple(f for f in CONFIRMATION_FIELDS if f != "confirmation_sha256")
RECEIPT_CORE_FIELDS = tuple(f for f in RECEIPT_FIELDS if f != "receipt_sha256")

#: chat.py ``submit`` refuses questions longer than 6000 bytes; the
#: paraphrase carrying the action intent shares that bound.
MAX_PARAPHRASE_BYTES = 6000
MAX_ACTION_CHARS = 64

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
_NAME_RE = re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z")

# --- Stable refusal reasons ------------------------------------------------

ERROR_NOT_MAPPING = "REQUEST_NOT_MAPPING"
ERROR_REQUEST_FIELD_MISSING = "REQUEST_FIELD_MISSING"
ERROR_REQUEST_FIELD_UNKNOWN = "REQUEST_FIELD_UNKNOWN"
ERROR_REQUEST_SCHEMA_MISMATCH = "REQUEST_SCHEMA_MISMATCH"
ERROR_CONVERSATION_INVALID = "CONVERSATION_INVALID"
ERROR_TURN_INVALID = "TURN_INVALID"
ERROR_ACTION_INVALID = "ACTION_INVALID"
ERROR_ACTION_ID_INVALID = "ACTION_ID_INVALID"
ERROR_PARAPHRASE_TEXT_INVALID = "PARAPHRASE_TEXT_INVALID"
ERROR_PARAPHRASE_TOO_LONG = "PARAPHRASE_TOO_LONG"
ERROR_PARAPHRASE_MISSING = "PARAPHRASE_DIGEST_MISSING"
ERROR_PARAPHRASE_SHAPE = "PARAPHRASE_DIGEST_SHAPE"
ERROR_PARAPHRASE_MISMATCH = "PARAPHRASE_DIGEST_MISMATCH"

ERROR_CONFIRMATION_NOT_MAPPING = "CONFIRMATION_NOT_MAPPING"
ERROR_CONFIRMATION_MISSING = "CONFIRMATION_MISSING"
ERROR_CONFIRMATION_FIELD_MISSING = "CONFIRMATION_FIELD_MISSING"
ERROR_CONFIRMATION_FIELD_UNKNOWN = "CONFIRMATION_FIELD_UNKNOWN"
ERROR_CONFIRMATION_SCHEMA_MISMATCH = "CONFIRMATION_SCHEMA_MISMATCH"
ERROR_CONFIRMATION_ID_INVALID = "CONFIRMATION_ID_INVALID"
ERROR_CONFIRMATION_SEAL_SHAPE = "CONFIRMATION_SEAL_SHAPE"
ERROR_CONFIRMATION_SEAL_MISMATCH = "CONFIRMATION_SEAL_MISMATCH"
ERROR_CONFIRMATION_NOT_EXPLICIT = "CONFIRMATION_NOT_EXPLICIT"

ERROR_CONFIRMATION_CONVERSATION_MISMATCH = "CONFIRMATION_CONVERSATION_MISMATCH"
ERROR_CONFIRMATION_TURN_MISMATCH = "CONFIRMATION_TURN_MISMATCH"
ERROR_CONFIRMATION_ACTION_MISMATCH = "CONFIRMATION_ACTION_MISMATCH"
ERROR_CONFIRMATION_PARAPHRASE_BOND = "CONFIRMATION_PARAPHRASE_UNBOUND"

ERROR_PENDING_MISSING = "PENDING_CONFIRM_MISSING"
ERROR_PENDING_ALREADY_OPEN = "PENDING_CONFIRM_ALREADY_OPEN"
ERROR_PENDING_TURN_STALE = "PENDING_CONFIRM_TURN_STALE"
ERROR_CONFIRMATION_NOT_PENDING = "CONFIRMATION_NOT_PENDING"
ERROR_CONFIRMATION_STALE = "CONFIRMATION_STALE"
ERROR_ORIENTATION_INVALID = "ORIENTATION_INVALID"
ERROR_CONTROL_UNKNOWN = "CONFIRM_CONTROL_UNKNOWN"


class OrientationBindingRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised before any gate state changes; both paths commit a receipt only
    once the whole pair, the control mount and the turn currency are
    admissible.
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


def paraphrase_digest(text: str) -> str:
    """The paraphrase digest every confirmation is bound to."""
    return sha(text)


def export_json(report: Any) -> str:
    """Canonical JSON export of a report (round-trips through ``json.loads``)."""
    return canonical(report)


# --- Primitive validation --------------------------------------------------


def _require_id(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise OrientationBindingRefusal(reason, repr(value)[:64])
    return value


def _require_orientation(value: Any) -> str:
    if not isinstance(value, str) or value not in ORIENTATIONS:
        raise OrientationBindingRefusal(ERROR_ORIENTATION_INVALID, repr(value)[:64])
    return value


def _require_paraphrase_digest(value: Any) -> str:
    if not isinstance(value, str):
        raise OrientationBindingRefusal(ERROR_PARAPHRASE_SHAPE, type(value).__name__)
    if not _HEX64_RE.fullmatch(value):
        raise OrientationBindingRefusal(ERROR_PARAPHRASE_SHAPE, repr(value)[:64])
    return value


def _require_paraphrase_text(value: Any) -> str:
    if not isinstance(value, str):
        raise OrientationBindingRefusal(
            ERROR_PARAPHRASE_TEXT_INVALID, type(value).__name__
        )
    if not value.strip():
        raise OrientationBindingRefusal(ERROR_PARAPHRASE_TEXT_INVALID, repr(value)[:64])
    if len(value.encode("utf-8")) > MAX_PARAPHRASE_BYTES:
        raise OrientationBindingRefusal(
            ERROR_PARAPHRASE_TOO_LONG, str(len(value.encode("utf-8")))
        )
    return value


def _require_action(value: Any) -> str:
    if not isinstance(value, str) or not _NAME_RE.fullmatch(value):
        raise OrientationBindingRefusal(ERROR_ACTION_INVALID, repr(value)[:64])
    return value


# --- Request side (mobile action caller) -----------------------------------


def build_action_request(
    action: str,
    *,
    conversation: str,
    turn: str,
    action_id: str,
    paraphrase: str,
) -> dict:
    """Build one mobile action request with its paraphrase digest computed.

    The digest is always derived from the exact paraphrase bytes, so a
    downstream caller can never receive a request without a matching
    ``paraphrase_sha256``.
    """
    return require_action_request(
        {
            "schema": REQUEST_SCHEMA,
            "conversation": conversation,
            "turn": turn,
            "action": action,
            "action_id": action_id,
            "paraphrase": paraphrase,
            "paraphrase_sha256": paraphrase_digest(paraphrase)
            if isinstance(paraphrase, str)
            else paraphrase,
        }
    )


def require_action_request(obj: Any) -> dict:
    """Validate and return a well-formed action request; refuse anything.

    The schema boundary: exact ``REQUEST_SCHEMA``, exact field set, exact
    32-hex ids, a bounded paraphrase and a ``paraphrase_sha256`` that
    matches the paraphrase bytes.  A request missing the digest is refused
    with ``PARAPHRASE_DIGEST_MISSING`` -- no confirmation can ever be sealed
    from it.
    """
    if not isinstance(obj, Mapping):
        raise OrientationBindingRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [f for f in REQUEST_FIELDS if f not in obj]
    if "paraphrase_sha256" in missing:
        raise OrientationBindingRefusal(ERROR_PARAPHRASE_MISSING, ",".join(missing))
    if missing:
        raise OrientationBindingRefusal(ERROR_REQUEST_FIELD_MISSING, ",".join(missing))
    unknown = [k for k in obj if k not in REQUEST_FIELDS]
    if unknown:
        raise OrientationBindingRefusal(
            ERROR_REQUEST_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != REQUEST_SCHEMA:
        raise OrientationBindingRefusal(
            ERROR_REQUEST_SCHEMA_MISMATCH, repr(obj["schema"])[:64]
        )
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_action(obj["action"])
    _require_paraphrase_text(obj["paraphrase"])
    _require_paraphrase_digest(obj["paraphrase_sha256"])
    if paraphrase_digest(obj["paraphrase"]) != obj["paraphrase_sha256"]:
        raise OrientationBindingRefusal(
            ERROR_PARAPHRASE_MISMATCH, obj["paraphrase_sha256"][:16]
        )
    return {k: obj[k] for k in REQUEST_FIELDS}


# --- Confirmation side -----------------------------------------------------


def build_confirmation(
    *,
    conversation: str,
    turn: str,
    action_id: str,
    paraphrase_sha256: str,
    confirmation_id: str,
    explicit: bool = True,
) -> dict:
    """Seal a confirmation over one exact (conversation, turn, action, digest).

    The seal covers every other field, so a confirmation re-sealed for a
    different turn or digest is a *different* confirmation, not a replay of
    this one.
    """
    _require_id(confirmation_id, ERROR_CONFIRMATION_ID_INVALID)
    core = {
        "schema": CONFIRMATION_SCHEMA,
        "conversation": conversation,
        "turn": turn,
        "action_id": action_id,
        "paraphrase_sha256": paraphrase_sha256,
        "confirmation_id": confirmation_id,
        "explicit": explicit,
    }
    confirmation = dict(core)
    confirmation["confirmation_sha256"] = sha(canonical(core))
    return confirmation


def seal_confirmation(request: Any, confirmation_id: str) -> dict:
    """Seal a confirmation bound to exactly this validated request."""
    req = require_action_request(request)
    return build_confirmation(
        conversation=req["conversation"],
        turn=req["turn"],
        action_id=req["action_id"],
        paraphrase_sha256=req["paraphrase_sha256"],
        confirmation_id=confirmation_id,
    )


def require_confirmation(obj: Any) -> dict:
    """Validate and return a well-formed confirmation; refuse anything.

    Exact field set, ``CONFIRMATION_SCHEMA``, exact ids, a 64-hex
    paraphrase digest **present**, ``explicit is True`` and a seal that
    recomputes over the whole core.
    """
    if not isinstance(obj, Mapping):
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_NOT_MAPPING, type(obj).__name__
        )
    missing = [f for f in CONFIRMATION_FIELDS if f not in obj]
    if "paraphrase_sha256" in missing:
        raise OrientationBindingRefusal(ERROR_PARAPHRASE_MISSING, ",".join(missing))
    if missing:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_FIELD_MISSING, ",".join(missing)
        )
    unknown = [k for k in obj if k not in CONFIRMATION_FIELDS]
    if unknown:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != CONFIRMATION_SCHEMA:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_SCHEMA_MISMATCH, repr(obj["schema"])[:64]
        )
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_id(obj["confirmation_id"], ERROR_CONFIRMATION_ID_INVALID)
    _require_paraphrase_digest(obj["paraphrase_sha256"])
    if obj["explicit"] is not True:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_NOT_EXPLICIT, repr(obj["explicit"])[:64]
        )
    seal = obj["confirmation_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise OrientationBindingRefusal(ERROR_CONFIRMATION_SEAL_SHAPE, repr(seal)[:64])
    recomputed = sha(canonical({k: obj[k] for k in CONFIRMATION_CORE_FIELDS}))
    if recomputed != seal:
        raise OrientationBindingRefusal(ERROR_CONFIRMATION_SEAL_MISMATCH, seal[:16])
    return {k: obj[k] for k in CONFIRMATION_FIELDS}


def _validate_pair(request: Any, confirmation: Any) -> tuple[dict, dict]:
    """Validate request then confirmation, then the four binding fields.

    Order matters for the regression fixture: the turn id comparison runs
    before the action/paraphrase comparisons, so a confirmation whose turn
    id differs from the action request is refused with
    ``CONFIRMATION_TURN_MISMATCH`` even when its own seal is valid.
    """
    req = require_action_request(request)
    if confirmation is None:
        raise OrientationBindingRefusal(ERROR_CONFIRMATION_MISSING, "None")
    conf = require_confirmation(confirmation)
    if conf["conversation"] != req["conversation"]:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_CONVERSATION_MISMATCH, conf["conversation"]
        )
    if conf["turn"] != req["turn"]:
        raise OrientationBindingRefusal(ERROR_CONFIRMATION_TURN_MISMATCH, conf["turn"])
    if conf["action_id"] != req["action_id"]:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_ACTION_MISMATCH, conf["action_id"]
        )
    if conf["paraphrase_sha256"] != req["paraphrase_sha256"]:
        raise OrientationBindingRefusal(
            ERROR_CONFIRMATION_PARAPHRASE_BOND, conf["paraphrase_sha256"][:16]
        )
    return req, conf


def check_binding(request: Any, confirmation: Any) -> dict:
    """Stateless verdict: ``BOUND`` only on an exact confirmation binding.

    Never mutates anything and never consults turn currency -- the executing
    gate is what refuses a stale confirmation.  The ``BLOCKED`` verdict
    carries the stable refusal reason.
    """
    try:
        req, conf = _validate_pair(request, confirmation)
    except OrientationBindingRefusal as exc:
        return {
            "verdict": VERDICT_BLOCKED,
            "reason": exc.reason,
            "detail": exc.detail,
            "confirmation_id": None,
            "turn": None,
            "paraphrase_sha256": None,
        }
    return {
        "verdict": VERDICT_BOUND,
        "reason": "",
        "detail": "",
        "confirmation_id": conf["confirmation_id"],
        "turn": req["turn"],
        "paraphrase_sha256": req["paraphrase_sha256"],
    }


# --- Receipt helpers -------------------------------------------------------


def _derive_confirmation_id(request: Mapping, sequence: int) -> str:
    """Deterministic 32-hex confirmation id for one pending control mount."""
    return sha(
        canonical(
            {
                "conversation": request["conversation"],
                "turn": request["turn"],
                "action_id": request["action_id"],
                "paraphrase_sha256": request["paraphrase_sha256"],
                "sequence": sequence,
            }
        )
    )[:32]


def _seal_receipt(request: Mapping, confirmation_id: str) -> dict:
    core = {
        "schema": RECEIPT_SCHEMA,
        "conversation": request["conversation"],
        "turn": request["turn"],
        "action": request["action"],
        "action_id": request["action_id"],
        "confirmation_id": confirmation_id,
        "paraphrase_sha256": request["paraphrase_sha256"],
    }
    receipt = dict(core)
    receipt["receipt_sha256"] = sha(canonical(core))
    return receipt


def verify_receipt(receipt: Any) -> bool:
    """Recompute a receipt's seal (structural check only)."""
    if not isinstance(receipt, Mapping):
        return False
    if [f for f in RECEIPT_FIELDS if f not in receipt] or [
        k for k in receipt if k not in RECEIPT_FIELDS
    ]:
        return False
    if receipt.get("schema") != RECEIPT_SCHEMA:
        return False
    seal = receipt.get("receipt_sha256")
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        return False
    return sha(canonical({k: receipt[k] for k in RECEIPT_CORE_FIELDS})) == seal


def _receipts_digest(receipts: Mapping[str, dict]) -> str:
    """Canonical, order-independent digest over the recorded receipts."""
    return sha(canonical({"schema": RECEIPT_SCHEMA, "receipts": dict(receipts)}))


def _receipt_list(receipts: Mapping[str, dict]) -> list:
    return sorted(receipts.values(), key=lambda r: r["confirmation_id"])


# --- Fixed path: orientation-safe pending confirm gate ---------------------


class OrientationPendingConfirmGate:
    """The fixed path: rotation preserves one pending confirm, one focus.

    ``begin`` seals exactly one pending confirmation and mounts exactly one
    confirm control (stable identity ``confirm-N``) with focus on it.
    ``rotate`` re-renders the view: it unmounts and remounts **the same
    control identity with the same sealed confirmation**, so after any
    sequence of orientation changes the journey still shows one mounted,
    focused control and the confirmation is still bound to the originating
    turn.  ``confirm`` commits a single receipt and is idempotent:

    1. structure/seal validation (:func:`require_confirmation`);
    2. an already-consumed confirmation returns its recorded receipt with
       **no mutation** (duplicate confirm after rotation is idempotent);
    3. the confirmation must be the pending one, bound to the pending
       request on conversation, turn, action id and paraphrase digest;
    4. turn currency -- the originating turn must still be the
       conversation's current turn, else ``CONFIRMATION_STALE`` with
       receipts, digest, mounted and focused controls untouched;
    5. only then the receipt is sealed and recorded.
    """

    def __init__(self) -> None:
        self._request: dict | None = None
        self._confirmation: dict | None = None
        self._orientation = ORIENTATION_PORTRAIT
        self._controls: dict[str, dict] = {}
        self._focus: str | None = None
        self._control_seq = 0
        self._receipts: dict[str, dict] = {}
        self._turns: dict[str, str] = {}
        self._rotations = 0

    # --- read-only state ---------------------------------------------------

    @property
    def orientation(self) -> str:
        return self._orientation

    @property
    def rotations(self) -> int:
        return self._rotations

    @property
    def receipt_count(self) -> int:
        return len(self._receipts)

    @property
    def receipts(self) -> dict:
        """Copy of the recorded receipts, keyed by confirmation id."""
        return dict(self._receipts)

    @property
    def side_effect_count(self) -> int:
        return len(self._receipts)

    @property
    def digest(self) -> str:
        """Canonical digest over the receipt table."""
        return _receipts_digest(self._receipts)

    @property
    def pending_confirmation(self) -> dict | None:
        """The single sealed confirmation a tap must carry (copy)."""
        return dict(self._confirmation) if self._confirmation else None

    def mounted_controls(self) -> tuple:
        """All confirm controls currently mounted (exactly one when open)."""
        return tuple(self._controls)

    def focused_controls(self) -> tuple:
        """Controls holding focus; the fixed path keeps exactly one."""
        return (self._focus,) if self._focus is not None else ()

    def current_turn(self, conversation: str) -> str | None:
        """Current turn id for one conversation, or ``None`` if never seen."""
        return self._turns.get(conversation)

    def pending(self) -> dict | None:
        """Pending view: binding to the originating turn plus the focus set."""
        if self._request is None or self._confirmation is None:
            return None
        return {
            "orientation": self._orientation,
            "rotations": self._rotations,
            "conversation": self._request["conversation"],
            "turn": self._request["turn"],
            "action_id": self._request["action_id"],
            "paraphrase_sha256": self._request["paraphrase_sha256"],
            "confirmation_id": self._confirmation["confirmation_id"],
            "mounted_controls": self.mounted_controls(),
            "focused_controls": self.focused_controls(),
        }

    def read_receipt(self, confirmation_id: str | None = None) -> dict | None:
        """Receipt readback: recorded receipt, or ``None`` when absent."""
        key = confirmation_id
        if key is None and self._confirmation is not None:
            key = self._confirmation["confirmation_id"]
        receipt = self._receipts.get(key)
        return dict(receipt) if receipt is not None else None

    # --- journey -----------------------------------------------------------

    def begin(self, request: Any) -> dict:
        """Open one pending confirmation; mount and focus one control."""
        if self._request is not None:
            raise OrientationBindingRefusal(
                ERROR_PENDING_ALREADY_OPEN, "one journey per gate"
            )
        req = require_action_request(request)
        current = self._turns.get(req["conversation"])
        if current is not None and current != req["turn"]:
            raise OrientationBindingRefusal(
                ERROR_PENDING_TURN_STALE, f"{req['turn']}!={current}"
            )
        self._turns.setdefault(req["conversation"], req["turn"])
        self._request = req
        self._confirmation = build_confirmation(
            conversation=req["conversation"],
            turn=req["turn"],
            action_id=req["action_id"],
            paraphrase_sha256=req["paraphrase_sha256"],
            confirmation_id=_derive_confirmation_id(req, self._control_seq + 1),
        )
        self._control_seq += 1
        control_id = f"{CONTROL_PREFIX}{self._control_seq}"
        self._controls = {control_id: dict(self._confirmation)}
        self._focus = control_id
        return self.pending()

    def rotate(self, orientation: str) -> dict:
        """Re-render for one orientation change without losing the binding.

        Fixed path: the single control identity is remounted with the very
        same sealed confirmation, so the pending confirmation stays bound to
        the originating turn and exactly one control remains focused.
        """
        _require_orientation(orientation)
        if self._request is None or self._confirmation is None:
            raise OrientationBindingRefusal(ERROR_PENDING_MISSING, "rotate")
        control_id, confirmation = next(iter(self._controls.items()))
        self._orientation = orientation
        self._controls = {control_id: dict(confirmation)}
        self._focus = control_id
        self._rotations += 1
        return self.pending()

    def advance(self, conversation: str, turn: str) -> str:
        """Move one conversation to a new turn id (user sent a message)."""
        _require_id(conversation, ERROR_CONVERSATION_INVALID)
        _require_id(turn, ERROR_TURN_INVALID)
        self._turns[conversation] = turn
        return turn

    def confirm(self, confirmation: Any) -> dict:
        """Commit one action under its confirmation; refuse atomically.

        Returns the recorded receipt (a copy).  A confirmation already in
        the receipt table returns that same receipt without any mutation --
        duplicate confirm is idempotent and can never produce a second
        receipt.
        """
        if self._request is None or self._confirmation is None:
            raise OrientationBindingRefusal(ERROR_PENDING_MISSING, "confirm")
        if confirmation is None:
            raise OrientationBindingRefusal(ERROR_CONFIRMATION_MISSING, "None")
        conf = require_confirmation(confirmation)
        if conf["confirmation_id"] in self._receipts:
            return dict(self._receipts[conf["confirmation_id"]])
        if conf["confirmation_id"] != self._confirmation["confirmation_id"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_NOT_PENDING, conf["confirmation_id"]
            )
        req = self._request
        if conf["conversation"] != req["conversation"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_CONVERSATION_MISMATCH, conf["conversation"]
            )
        if conf["turn"] != req["turn"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_TURN_MISMATCH, conf["turn"]
            )
        if conf["action_id"] != req["action_id"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_ACTION_MISMATCH, conf["action_id"]
            )
        if conf["paraphrase_sha256"] != req["paraphrase_sha256"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_PARAPHRASE_BOND, conf["paraphrase_sha256"][:16]
            )
        current = self._turns.get(req["conversation"])
        if current is not None and current != req["turn"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_STALE, f"{req['turn']}!={current}"
            )
        receipt = _seal_receipt(req, conf["confirmation_id"])
        self._receipts[conf["confirmation_id"]] = receipt
        return dict(receipt)


# --- Current (pre-fix) candidate: rotation duplicates the confirm ----------


class CurrentCandidateOrientationPath:
    """The current candidate: rotation mounts a *second* confirm control.

    Its ``rotate`` keeps the existing mounted control and mounts another
    one, sealing a **second** confirmation over the same pending action, so
    a journey that crosses an orientation change taps two controls and
    emits two receipts for one user intent.  This is the regression the
    fixed path (:class:`OrientationPendingConfirmGate`) removes.
    """

    def __init__(self) -> None:
        self._request: dict | None = None
        self._orientation = ORIENTATION_PORTRAIT
        self._controls: dict[str, dict] = {}
        self._focus: str | None = None
        self._control_seq = 0
        self._receipts: dict[str, dict] = {}
        self._turns: dict[str, str] = {}
        self._rotations = 0

    @property
    def receipt_count(self) -> int:
        return len(self._receipts)

    @property
    def receipts(self) -> dict:
        return dict(self._receipts)

    @property
    def digest(self) -> str:
        return _receipts_digest(self._receipts)

    @property
    def orientation(self) -> str:
        return self._orientation

    @property
    def rotations(self) -> int:
        return self._rotations

    def mounted_controls(self) -> tuple:
        return tuple(self._controls)

    def focused_controls(self) -> tuple:
        return (self._focus,) if self._focus is not None else ()

    def _mount(self) -> str:
        """Mount one more control and seal another confirmation (the bug)."""
        req = self._request
        self._control_seq += 1
        confirmation = build_confirmation(
            conversation=req["conversation"],
            turn=req["turn"],
            action_id=req["action_id"],
            paraphrase_sha256=req["paraphrase_sha256"],
            confirmation_id=_derive_confirmation_id(req, self._control_seq),
        )
        control_id = f"{CONTROL_PREFIX}{self._control_seq}"
        self._controls[control_id] = confirmation
        self._focus = control_id
        return control_id

    def begin(self, request: Any) -> dict:
        if self._request is not None:
            raise OrientationBindingRefusal(
                ERROR_PENDING_ALREADY_OPEN, "one journey per path"
            )
        req = require_action_request(request)
        current = self._turns.get(req["conversation"])
        if current is not None and current != req["turn"]:
            raise OrientationBindingRefusal(
                ERROR_PENDING_TURN_STALE, f"{req['turn']}!={current}"
            )
        self._turns.setdefault(req["conversation"], req["turn"])
        self._request = req
        self._mount()
        return self.view()

    def rotate(self, orientation: str) -> dict:
        _require_orientation(orientation)
        if self._request is None:
            raise OrientationBindingRefusal(ERROR_PENDING_MISSING, "rotate")
        self._orientation = orientation
        self._mount()  # regression: previous control stays mounted
        self._rotations += 1
        return self.view()

    def advance(self, conversation: str, turn: str) -> str:
        _require_id(conversation, ERROR_CONVERSATION_INVALID)
        _require_id(turn, ERROR_TURN_INVALID)
        self._turns[conversation] = turn
        return turn

    def confirm(self, control_id: str) -> dict:
        """Tap one mounted control; commit its sealed confirmation once."""
        if self._request is None:
            raise OrientationBindingRefusal(ERROR_PENDING_MISSING, "confirm")
        if control_id not in self._controls:
            raise OrientationBindingRefusal(
                ERROR_CONTROL_UNKNOWN, repr(control_id)[:64]
            )
        conf = require_confirmation(self._controls[control_id])
        if conf["confirmation_id"] in self._receipts:
            return dict(self._receipts[conf["confirmation_id"]])
        current = self._turns.get(conf["conversation"])
        if current is not None and current != conf["turn"]:
            raise OrientationBindingRefusal(
                ERROR_CONFIRMATION_STALE, f"{conf['turn']}!={current}"
            )
        receipt = _seal_receipt(self._request, conf["confirmation_id"])
        self._receipts[conf["confirmation_id"]] = receipt
        return dict(receipt)

    def confirm_all(self) -> list:
        """Tap every mounted control (what the duplicated UI ends up doing)."""
        return [self.confirm(control_id) for control_id in tuple(self._controls)]

    def view(self) -> dict:
        return {
            "orientation": self._orientation,
            "rotations": self._rotations,
            "turn": self._request["turn"] if self._request else None,
            "mounted_controls": self.mounted_controls(),
            "focused_controls": self.focused_controls(),
            "receipt_count": len(self._receipts),
        }


# --- Journey fixtures (regression + nominal) -------------------------------


def _journey_report(
    path_name: str, gate: Any, receipts: dict, origin_turn: str | None
) -> dict:
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "path": path_name,
        "orientation": gate.orientation,
        "turn": origin_turn,
        "mounted_controls": list(gate.mounted_controls()),
        "focused_controls": list(gate.focused_controls()),
        "receipt_count": len(receipts),
        "receipts": _receipt_list(receipts),
        "digest": _receipts_digest(receipts),
    }


def run_current_candidate_journey(request: Any) -> dict:
    """Regression fixture: current candidate across an orientation change.

    ``begin -> rotate(portrait -> landscape) -> confirm every mounted
    control`` -- the duplicate mount makes this emit **two** receipts for
    one user intent.
    """
    path = CurrentCandidateOrientationPath()
    path.begin(request)
    path.rotate(ORIENTATION_LANDSCAPE)
    receipts = path.confirm_all()
    report = _journey_report(
        "current_candidate", path, path.receipts, path.view()["turn"]
    )
    report["receipt_readback"] = receipts
    return report


def run_fixed_journey(request: Any) -> dict:
    """Nominal fixture: fixed path across the same orientation change.

    ``begin -> rotate(portrait -> landscape) -> confirm`` emits exactly one
    receipt from the single focused control, and the pending confirmation
    is still bound to the originating turn.
    """
    gate = OrientationPendingConfirmGate()
    gate.begin(request)
    gate.rotate(ORIENTATION_LANDSCAPE)
    receipt = gate.confirm(gate.pending_confirmation)
    report = _journey_report("fixed", gate, gate.receipts, gate.pending()["turn"])
    report["receipt_readback"] = gate.read_receipt()
    pending = dict(gate.pending())
    # Report is exported as JSON: control tuples become lists.
    pending["mounted_controls"] = list(pending["mounted_controls"])
    pending["focused_controls"] = list(pending["focused_controls"])
    report["pending"] = pending
    report["verify_receipt"] = verify_receipt(receipt)
    return report
