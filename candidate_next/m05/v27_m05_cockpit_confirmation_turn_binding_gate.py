"""M05 cockpit confirmation turn binding gate (PRODUCT:F06).

Local, DEV-candidate-only contract for the cockpit action caller
(``deploy/cockpit/actions.py``-style confirmation flow, not present in this
workspace) that must bind every confirmation to the **exact conversation
turn id** and **paraphrase digest** of the action request before any action
executes.

What this module states
-----------------------
* :func:`build_action_request` / :func:`require_action_request` -- the
  cockpit action caller side: one action request carries the conversation id,
  the turn id it belongs to, the action identity and the paraphrase text
  sealed by its ``paraphrase_sha256``.  A request missing the paraphrase
  digest (or carrying a digest that does not match the paraphrase bytes) is
  refused before any confirmation exists -- **missing paraphrase digest
  blocks action execution**.
* :func:`build_confirmation` / :func:`require_confirmation` -- the explicit
  human confirmation side: sealed over ``(conversation, turn, action_id,
  paraphrase_sha256, confirmation_id)`` so it can only ever be valid for one
  exact (turn, action, paraphrase) triple.
* :func:`check_binding` -- a stateless verdict: ``BOUND`` only when the
  confirmation matches the action request on conversation, turn id,
  action id and paraphrase digest; anything else is ``BLOCKED`` with a
  stable reason (``TURN_MISMATCH`` when the confirmation turn id differs
  from the action request).
* :class:`ConfirmationTurnBindingGate` -- the executing gate.  ``execute``
  validates the whole pair, the current turn of the conversation and the
  replay state **before** committing, so every refusal raises
  :class:`ConfirmationBindingRefusal` with the executions, the turn table
  and the state digest byte-identical to before the attempt -- **a replayed
  confirmation from an older turn is rejected without side effects**.
* :func:`run_restart_execution` -- replaying an execution log on a fresh
  gate reproduces the same canonical, order-independent digest.

Acceptance mapping
------------------
* N nominal -- cockpit action caller binds confirmation to the exact
  conversation turn id and paraphrase digest: the execution receipt carries
  the turn id and the ``paraphrase_sha256`` of the request it confirmed.
* R regression -- the fixture where the confirmation turn id differs from
  the action request is refused on every forged pair (``TURN_MISMATCH``)
  while the correctly bound control pair executes.
* X negative -- a replayed confirmation from an older turn (consumed after
  the conversation advanced, or a fresh confirmation for a stale turn) is
  rejected with zero side effects: executions, turn table and digest
  unchanged.
* X negative -- a missing paraphrase digest on the request or on the
  confirmation blocks action execution (no receipt, no state).
* B boundary -- exact 32-hex id bounds, 64-hex seal shape, the 6000-byte
  paraphrase bound (chat.py ``submit``), explicitness, schema separation and
  strict field sets.
* C determinism -- canonical JSON export, restart replay digest parity.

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

SCHEMA = "jarvis.m05-cockpit-confirmation-turn-binding-gate.v1"
SOURCE_REFS = ("PRODUCT:F06",)

REQUEST_SCHEMA = "jarvis.m05-cockpit-action-request.v1"
CONFIRMATION_SCHEMA = "jarvis.m05-cockpit-confirmation.v1"
EXECUTION_SCHEMA = "jarvis.m05-cockpit-execution.v1"

VERDICT_BOUND = "BOUND"
VERDICT_BLOCKED = "BLOCKED"

#: Request fields, in frozen order.  ``paraphrase_sha256`` is the digest that
#: every confirmation must be bound to; it is never optional.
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
#: Execution receipt fields.  ``execution_sha256`` seals the canonical core.
EXECUTION_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action",
    "action_id",
    "confirmation_id",
    "paraphrase_sha256",
    "execution_sha256",
)
CONFIRMATION_CORE_FIELDS = tuple(f for f in CONFIRMATION_FIELDS if f != "confirmation_sha256")
EXECUTION_CORE_FIELDS = tuple(f for f in EXECUTION_FIELDS if f != "execution_sha256")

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
ERROR_PARAPHRASE_TEXT_MISSING = "PARAPHRASE_TEXT_MISSING"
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
ERROR_CONFIRMATION_SEAL_SHAPE = "CONFIRMATION_SEAL_SHAPE"
ERROR_CONFIRMATION_SEAL_MISMATCH = "CONFIRMATION_SEAL_MISMATCH"
ERROR_CONFIRMATION_NOT_EXPLICIT = "CONFIRMATION_NOT_EXPLICIT"

ERROR_CONVERSATION_MISMATCH = "CONFIRMATION_CONVERSATION_MISMATCH"
ERROR_TURN_MISMATCH = "CONFIRMATION_TURN_MISMATCH"
ERROR_ACTION_MISMATCH = "CONFIRMATION_ACTION_MISMATCH"
ERROR_PARAPHRASE_BOND = "CONFIRMATION_PARAPHRASE_UNBOUND"
ERROR_CONFIRMATION_REPLAYED = "CONFIRMATION_REPLAYED"
ERROR_TURN_STALE = "CONFIRMATION_TURN_STALE"
ERROR_CONVERSATION_UNKNOWN = "CONVERSATION_UNKNOWN"


class ConfirmationBindingRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised before any gate state changes; ``execute`` commits only once the
    whole pair, the turn table and the replay state are admissible.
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


# --- Request side (cockpit action caller) ----------------------------------


def _require_id(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ConfirmationBindingRefusal(reason, repr(value)[:64])
    return value


def _require_paraphrase_digest(value: Any) -> str:
    if not isinstance(value, str):
        raise ConfirmationBindingRefusal(ERROR_PARAPHRASE_SHAPE, type(value).__name__)
    if not _HEX64_RE.fullmatch(value):
        raise ConfirmationBindingRefusal(ERROR_PARAPHRASE_SHAPE, repr(value)[:64])
    return value


def _require_paraphrase_text(value: Any) -> str:
    if not isinstance(value, str):
        raise ConfirmationBindingRefusal(
            ERROR_PARAPHRASE_TEXT_INVALID, type(value).__name__
        )
    if not value.strip():
        raise ConfirmationBindingRefusal(ERROR_PARAPHRASE_TEXT_INVALID, repr(value)[:64])
    if len(value.encode("utf-8")) > MAX_PARAPHRASE_BYTES:
        raise ConfirmationBindingRefusal(
            ERROR_PARAPHRASE_TOO_LONG, str(len(value.encode("utf-8")))
        )
    return value


def build_action_request(
    action: str,
    *,
    conversation: str,
    turn: str,
    action_id: str,
    paraphrase: str,
) -> dict:
    """Build one cockpit action request with its paraphrase digest computed.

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
    with ``PARAPHRASE_DIGEST_MISSING`` -- the action never executes.
    """
    if not isinstance(obj, Mapping):
        raise ConfirmationBindingRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [f for f in REQUEST_FIELDS if f not in obj]
    if "paraphrase_sha256" in missing:
        raise ConfirmationBindingRefusal(
            ERROR_PARAPHRASE_MISSING, ",".join(missing)
        )
    if missing:
        raise ConfirmationBindingRefusal(ERROR_REQUEST_FIELD_MISSING, ",".join(missing))
    unknown = [k for k in obj if k not in REQUEST_FIELDS]
    if unknown:
        raise ConfirmationBindingRefusal(
            ERROR_REQUEST_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != REQUEST_SCHEMA:
        raise ConfirmationBindingRefusal(
            ERROR_REQUEST_SCHEMA_MISMATCH, repr(obj["schema"])[:64]
        )
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    action = obj["action"]
    if not isinstance(action, str) or not _NAME_RE.fullmatch(action):
        raise ConfirmationBindingRefusal(ERROR_ACTION_INVALID, repr(action)[:64])
    _require_paraphrase_text(obj["paraphrase"])
    _require_paraphrase_digest(obj["paraphrase_sha256"])
    if paraphrase_digest(obj["paraphrase"]) != obj["paraphrase_sha256"]:
        raise ConfirmationBindingRefusal(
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
    this one.  Callers wanting the binding convenience should use the
    request-derived form below (:func:`confirm_for_request`).
    """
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


def confirm_for_request(request: Any, confirmation_id: str) -> dict:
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
    paraphrase digest **present** (a confirmation without it is refused),
    ``explicit is True`` and a seal that recomputes over the whole core.
    """
    if not isinstance(obj, Mapping):
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_NOT_MAPPING, type(obj).__name__
        )
    missing = [f for f in CONFIRMATION_FIELDS if f not in obj]
    if "paraphrase_sha256" in missing:
        raise ConfirmationBindingRefusal(
            ERROR_PARAPHRASE_MISSING, ",".join(missing)
        )
    if missing:
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_FIELD_MISSING, ",".join(missing)
        )
    unknown = [k for k in obj if k not in CONFIRMATION_FIELDS]
    if unknown:
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != CONFIRMATION_SCHEMA:
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_SCHEMA_MISMATCH, repr(obj["schema"])[:64]
        )
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_id(obj["confirmation_id"], "CONFIRMATION_ID_INVALID")
    _require_paraphrase_digest(obj["paraphrase_sha256"])
    if obj["explicit"] is not True:
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_NOT_EXPLICIT, repr(obj["explicit"])[:64]
        )
    seal = obj["confirmation_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise ConfirmationBindingRefusal(ERROR_CONFIRMATION_SEAL_SHAPE, repr(seal)[:64])
    recomputed = sha(
        canonical({k: obj[k] for k in CONFIRMATION_CORE_FIELDS})
    )
    if recomputed != seal:
        raise ConfirmationBindingRefusal(
            ERROR_CONFIRMATION_SEAL_MISMATCH, seal[:16]
        )
    return {k: obj[k] for k in CONFIRMATION_FIELDS}


# --- Binding check (stateless verdict) -------------------------------------


def _validate_pair(request: Any, confirmation: Any) -> tuple[dict, dict]:
    """Validate request then confirmation, then the four binding fields.

    Order matters for the regression fixture: the turn id comparison runs
    before the action/paraphrase comparisons, so a confirmation whose turn
    id differs from the action request is refused with ``TURN_MISMATCH``
    even when its own seal is perfectly valid.
    """
    req = require_action_request(request)
    if confirmation is None:
        raise ConfirmationBindingRefusal(ERROR_CONFIRMATION_MISSING, "None")
    conf = require_confirmation(confirmation)
    if conf["conversation"] != req["conversation"]:
        raise ConfirmationBindingRefusal(
            ERROR_CONVERSATION_MISMATCH, conf["conversation"]
        )
    if conf["turn"] != req["turn"]:
        raise ConfirmationBindingRefusal(ERROR_TURN_MISMATCH, conf["turn"])
    if conf["action_id"] != req["action_id"]:
        raise ConfirmationBindingRefusal(ERROR_ACTION_MISMATCH, conf["action_id"])
    if conf["paraphrase_sha256"] != req["paraphrase_sha256"]:
        raise ConfirmationBindingRefusal(
            ERROR_PARAPHRASE_BOND, conf["paraphrase_sha256"][:16]
        )
    return req, conf


def check_binding(request: Any, confirmation: Any) -> dict:
    """Stateless verdict: ``BOUND`` only on an exact confirmation binding.

    Never mutates anything; the ``BLOCKED`` verdict carries the stable
    refusal reason (``TURN_MISMATCH`` when the confirmation turn id differs
    from the action request).
    """
    try:
        req, conf = _validate_pair(request, confirmation)
    except ConfirmationBindingRefusal as exc:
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


# --- Executing gate --------------------------------------------------------


class ConfirmationTurnBindingGate:
    """The cockpit gate: execute an action only under an exact confirmation.

    ``execute`` runs, in fixed order, before any state change:

    1. request / confirmation / binding validation (:func:`_validate_pair`);
    2. replay state -- a consumed confirmation id is ``CONFIRMATION_REPLAYED``
       (a replayed confirmation from an older turn is rejected here);
    3. turn currency -- the request turn must be the conversation's current
       turn (``CONFIRMATION_TURN_STALE`` for a fresh confirmation aimed at
       an older turn), or the conversation is seeded on first sight.

    Only then does the gate commit: the execution receipt is recorded, the
    turn table updated and the digest recomputed -- atomically, so every
    refusal leaves ``executions``, ``current_turn`` and ``digest``
    byte-identical to before the attempt.
    """

    def __init__(self) -> None:
        self._executions: dict = {}
        self._turns: dict = {}

    @property
    def executions(self) -> dict:
        """Copy of the recorded execution receipts, keyed by confirmation id."""
        return dict(self._executions)

    @property
    def side_effect_count(self) -> int:
        return len(self._executions)

    @property
    def digest(self) -> str:
        """Canonical digest over schema + executions (sorted keys)."""
        return sha(
            canonical({"schema": EXECUTION_SCHEMA, "executions": self._executions})
        )

    def current_turn(self, conversation: str) -> str | None:
        """Current turn id for one conversation, or ``None`` if never seen."""
        return self._turns.get(conversation)

    def advance(self, conversation: str, turn: str) -> str:
        """Move one conversation to a new turn id (explicit caller action)."""
        _require_id(conversation, ERROR_CONVERSATION_INVALID)
        _require_id(turn, ERROR_TURN_INVALID)
        self._turns[conversation] = turn
        return turn

    def execute(self, request: Any, confirmation: Any) -> dict:
        """Execute one action under its confirmation; refuse atomically."""
        req, conf = _validate_pair(request, confirmation)
        if conf["confirmation_id"] in self._executions:
            raise ConfirmationBindingRefusal(
                ERROR_CONFIRMATION_REPLAYED, conf["confirmation_id"]
            )
        conversation = req["conversation"]
        current = self._turns.get(conversation)
        if current is not None and current != req["turn"]:
            raise ConfirmationBindingRefusal(
                ERROR_TURN_STALE, f"{req['turn']}!={current}"
            )
        # Full admissibility reached: commit turn and execution together.
        if conversation not in self._turns:
            self._turns[conversation] = req["turn"]
        core = {
            "schema": EXECUTION_SCHEMA,
            "conversation": req["conversation"],
            "turn": req["turn"],
            "action": req["action"],
            "action_id": req["action_id"],
            "confirmation_id": conf["confirmation_id"],
            "paraphrase_sha256": req["paraphrase_sha256"],
        }
        receipt = dict(core)
        receipt["execution_sha256"] = sha(canonical(core))
        self._executions[conf["confirmation_id"]] = receipt
        return receipt

    def verify_receipt(self, receipt: Any) -> bool:
        """Recompute an execution receipt's seal (structural check only)."""
        if not isinstance(receipt, Mapping):
            return False
        if [f for f in EXECUTION_FIELDS if f not in receipt] or [
            k for k in receipt if k not in EXECUTION_FIELDS
        ]:
            return False
        if receipt.get("schema") != EXECUTION_SCHEMA:
            return False
        seal = receipt.get("execution_sha256")
        if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
            return False
        return sha(canonical({k: receipt[k] for k in EXECUTION_CORE_FIELDS})) == seal


def run_restart_execution(pairs: Any) -> dict:
    """Replay an execution log ``(request, confirmation)`` on a fresh gate.

    Same log => same canonical, order-independent digest (sorted by
    confirmation id), so a restart of the cockpit caller is idempotent by
    construction.  A pair that refuses propagates
    :class:`ConfirmationBindingRefusal` with the fresh gate untouched.
    """
    gate = ConfirmationTurnBindingGate()
    for item in pairs:
        if isinstance(item, (str, bytes)) or not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ConfirmationBindingRefusal(
                ERROR_NOT_MAPPING, "execution_log_entry"
            )
        gate.execute(item[0], item[1])
    executions = sorted(gate.executions.values(), key=lambda r: r["confirmation_id"])
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "execution_schema": EXECUTION_SCHEMA,
        "entry_count": len(executions),
        "digest": gate.digest,
        "executions": executions,
    }
