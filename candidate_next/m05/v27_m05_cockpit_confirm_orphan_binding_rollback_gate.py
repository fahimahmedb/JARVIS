"""M05 cockpit confirmation orphan-binding gate after M03 turn crash rollback.

Local, DEV-candidate-only contract (PRODUCT:F05) that closes one specific hole
between the cockpit confirmation flow and the M03 rollback boundary
(``candidate_next/m03/v27_m03_conversation_turn_crash_idempotent_rollback.py``):
after M03's crash-idempotent rollback has unwound a conversation turn, every
cockpit confirmation still bound to that turn id is an **orphan binding** and
must never produce a confirmation receipt.

What this module states
-----------------------
* :func:`validate_m03_receipt` -- data-level admission of the durable
  rollback-boundary receipts emitted by the M03 boundary.  The exact receipt
  field set, the ``ROLLBACK_BOUNDARY_RECEIPT`` kind, the 32-hex identities,
  the ``rollback_safe`` flag, the semantic shape of each status (a
  ``ROLLED_BACK`` receipt carries no turn result and a non-empty refusal
  reason) and the ``receipt_sha256`` seal are all verified before any state
  changes -- corrupt or forged evidence is refused, never ingested.
* :class:`CockpitOrphanBindingRollbackGate` -- the executing gate.
  ``record_m03_commit`` / ``record_m03_rollback`` wire the M03 outcomes into
  the cockpit view: a commit arms the conversation's active turn, a first
  rollback registration disarms it (the crash rewound the conversation, so
  every confirmation is stale until M03 commits a new turn) and permanently
  marks the rolled-back turn id as dead.
* :meth:`CockpitOrphanBindingRollbackGate.bind` -- the confirmation side.
  In fixed order, before any state change: structural pair validation
  (reused from the sibling turn-binding gate), the rollback registry
  (``TURN_ROLLED_BACK`` for a confirmation bound to a rolled-back turn),
  turn currency (``TURN_NOT_ACTIVE`` -- including a stale confirmation using
  the pre-rollback turn id), then duplicate-binding detection.  Only a fully
  admissible pair commits a sealed binding and emits exactly one confirmation
  receipt; every refusal raises :class:`OrphanBindingRefusal` and leaves the
  cockpit state byte-identical -- **a confirmation bound to a rolled-back
  turn is rejected and emits no confirmation receipt**.
* :meth:`CockpitOrphanBindingRollbackGate.replay_rolled_back_turn` --
  replaying a crashed turn id after rollback returns the *original* rollback
  record byte-for-byte, creates no second confirmation binding and mutates
  nothing -- and a duplicate crash-rollback replay never deletes a newer
  valid confirmation binding for a different turn id.

Acceptance mapping
------------------
* N nominal -- a confirmation bound to a turn already rolled back by M03 is
  refused (``TURN_ROLLED_BACK``) with zero confirmation receipts emitted.
* N nominal -- replaying the same crashed turn id after rollback returns the
  original rollback record without creating a second binding.
* X negative -- a stale confirmation using the pre-rollback turn id fails
  closed with ``TURN_NOT_ACTIVE`` and does not mutate cockpit state.
* X negative -- a duplicate crash-rollback replay (same receipt, re-emitted)
  is an idempotent read: the newer valid binding for a different turn id and
  the conversation's re-armed active turn both survive untouched.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock, no
production mutation, no secrets, no receipt/log/metadata files written.
Local regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
import copy
import hashlib
import json
import re
from typing import Any

# The structural request/confirmation contract is REUSEd verbatim from the
# sibling turn-binding gate: this module never re-implements its validation.
import v27_m05_cockpit_confirmation_turn_binding_gate as binding_gate

# --- Contract identifiers -------------------------------------------------

SCHEMA = "jarvis.m05-cockpit-confirm-orphan-binding-rollback-gate.v1"
SOURCE_REFS = ("PRODUCT:F05",)

#: Sealed record the gate stores for one M03 rollback receipt.
ROLLBACK_RECORD_SCHEMA = "jarvis.m05-m03-rollback-record.v1"
#: Sealed record the gate stores for one M03 committed turn receipt.
COMMIT_RECORD_SCHEMA = "jarvis.m05-m03-commit-record.v1"
#: Sealed cockpit binding of one confirmation to one exact conversation turn.
BINDING_SCHEMA = "jarvis.m05-cockpit-confirmation-binding.v1"
#: Confirmation receipt emitted once -- and only once -- per binding.
CONFIRMATION_RECEIPT_SCHEMA = "jarvis.m05-cockpit-confirmation-receipt.v1"

# --- M03 rollback-boundary evidence format (data level) --------------------

M03_TURN_SCHEMA = "jarvis.m03.conversation-turn-crash-idempotent-rollback.v1"
M03_RECEIPT_SCHEMA = "jarvis.m03.conversation-turn-rollback-receipt.v1"
M03_ACK_SCHEMA = "jarvis.m03.conversation-turn-acknowledgement.v1"
M03_RECEIPT_KIND = "ROLLBACK_BOUNDARY_RECEIPT"
M03_STATUS_COMMITTED = "COMMITTED"
M03_STATUS_ROLLED_BACK = "ROLLED_BACK"
#: Stable reason the M03 boundary returns when a rolled-back turn id is
#: replayed after its rollback (``TurnRefusal`` reason constant).
M03_ROLLBACK_REPLAY_REASON = "DUPLICATE_TURN_AFTER_ROLLBACK"

#: Exact field set of the M03 durable receipt (``_make_receipt`` in the M03
#: candidate).  A receipt missing or carrying any other field is refused.
M03_RECEIPT_FIELDS = (
    "schema",
    "kind",
    "status",
    "reason",
    "conversation_id",
    "idempotency_key",
    "epoch",
    "request_sha256",
    "turn_result",
    "before_state_sha256",
    "after_state_sha256",
    "rollback_safe",
    "source_refs",
    "receipt_sha256",
)
M03_RECEIPT_SEALED_FIELDS = tuple(f for f in M03_RECEIPT_FIELDS if f != "receipt_sha256")

# --- Gate record field sets ------------------------------------------------

BINDING_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action_id",
    "confirmation_id",
    "paraphrase_sha256",
    "confirmation_sha256",
    "binding_sha256",
)
BINDING_CORE_FIELDS = tuple(f for f in BINDING_FIELDS if f != "binding_sha256")
COMMIT_RECORD_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "epoch",
    "request_sha256",
    "receipt_sha256",
)
ROLLBACK_RECORD_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "epoch",
    "request_sha256",
    "reason",
    "receipt_sha256",
    "rollback_digest",
)
CONFIRMATION_RECEIPT_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action_id",
    "confirmation_id",
    "paraphrase_sha256",
    "binding_sha256",
    "receipt_sha256",
)
CONFIRMATION_RECEIPT_CORE_FIELDS = tuple(
    f for f in CONFIRMATION_RECEIPT_FIELDS if f != "receipt_sha256"
)

# --- Verdicts and stable refusal reasons -----------------------------------

VERDICT_BOUND = "BOUND"
VERDICT_REFUSED = "REFUSED"

#: A confirmation bound to a turn already rolled back by M03 (orphan binding).
REASON_TURN_ROLLED_BACK = "TURN_ROLLED_BACK"
#: A confirmation whose turn is not the conversation's active turn -- in
#: particular a stale confirmation using the pre-rollback turn id, or any
#: confirmation while the conversation is disarmed after a rollback.
REASON_TURN_NOT_ACTIVE = "TURN_NOT_ACTIVE"
#: A second, different confirmation for a turn that already holds a binding.
REASON_CONFIRMATION_DUPLICATE = "CONFIRMATION_DUPLICATE"
#: M03 receipt malformed, tampered, or of the wrong status.
REASON_M03_RECEIPT_INVALID = "M03_RECEIPT_INVALID"
#: A committed receipt for a turn already registered as rolled back.
REASON_COMMIT_AFTER_ROLLBACK = "COMMIT_AFTER_ROLLBACK"
#: Two different commit receipts for the same conversation turn.
REASON_COMMIT_CONFLICT = "COMMIT_RECEIPT_CONFLICT"
#: A rollback receipt for a currently committed (active) turn, or two
#: different rollback receipts for the same turn.
REASON_ROLLBACK_CONFLICT = "ROLLBACK_RECEIPT_CONFLICT"
#: Replay requested for a turn that was never rolled back.
REASON_TURN_NOT_ROLLED_BACK = "TURN_NOT_ROLLED_BACK"
#: Malformed 32-hex conversation or turn id on a direct replay call.
REASON_ID_INVALID = "TURN_ID_INVALID"

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


class OrphanBindingRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised before any gate state changes; the gate commits a binding and its
    confirmation receipt only once the whole pair, the rollback registry, the
    turn currency and the duplicate state are admissible.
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


def sha_hex(text: str) -> str:
    """SHA-256 hex digest of a str (same convention as the M03 boundary)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def export_json(report: Any) -> str:
    """Canonical JSON export of a report (round-trips through ``json.loads``)."""
    return canonical(report)


def _require_hex32(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise OrphanBindingRefusal(reason, repr(value)[:64])
    return value


# --- M03 receipt admission (data level) ------------------------------------


def validate_m03_receipt(receipt: Any, expected_status: str) -> dict:
    """Validate one durable M03 rollback-boundary receipt; refuse anything.

    Exact field set, ``M03_RECEIPT_SCHEMA``, ``ROLLBACK_BOUNDARY_RECEIPT``
    kind, the expected status, 32-hex identities, non-bool non-negative
    epoch, 64-hex digests, ``rollback_safe is True``, per-status semantics
    (``ROLLED_BACK`` carries a non-empty refusal reason and no turn result;
    ``COMMITTED`` carries a JSON-object turn result and no reason) and a
    ``receipt_sha256`` seal that recomputes over the whole sealed core.
    """
    if not isinstance(receipt, Mapping):
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, type(receipt).__name__)
    keys = set(receipt)
    expected_keys = set(M03_RECEIPT_FIELDS)
    if keys != expected_keys:
        missing = sorted(expected_keys - keys)
        unknown = sorted(keys - expected_keys)
        raise OrphanBindingRefusal(
            REASON_M03_RECEIPT_INVALID,
            f"missing={missing},unknown={unknown}"[:240],
        )
    if receipt["schema"] != M03_RECEIPT_SCHEMA:
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, repr(receipt["schema"])[:64])
    if receipt["kind"] != M03_RECEIPT_KIND:
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, repr(receipt["kind"])[:64])
    if receipt["status"] != expected_status:
        raise OrphanBindingRefusal(
            REASON_M03_RECEIPT_INVALID,
            f"status={receipt['status']!r},expected={expected_status!r}",
        )
    _require_hex32(receipt["conversation_id"], REASON_M03_RECEIPT_INVALID)
    _require_hex32(receipt["idempotency_key"], REASON_M03_RECEIPT_INVALID)
    epoch = receipt["epoch"]
    if type(epoch) is not int or epoch < 0:
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, repr(epoch)[:64])
    for field in ("request_sha256", "before_state_sha256", "after_state_sha256",
                  "receipt_sha256"):
        value = receipt[field]
        if not isinstance(value, str) or not _HEX64_RE.fullmatch(value):
            raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, f"{field}={value!r}"[:64])
    if receipt["rollback_safe"] is not True:
        raise OrphanBindingRefusal(
            REASON_M03_RECEIPT_INVALID, repr(receipt["rollback_safe"])[:64]
        )
    source_refs = receipt["source_refs"]
    if (
        not isinstance(source_refs, list)
        or not source_refs
        or any(not isinstance(ref, str) for ref in source_refs)
    ):
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, "source_refs")
    reason = receipt["reason"]
    if not isinstance(reason, str):
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, "reason type")
    if expected_status == M03_STATUS_ROLLED_BACK:
        if not reason:
            raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, "empty rollback reason")
        if receipt["turn_result"] is not None:
            raise OrphanBindingRefusal(
                REASON_M03_RECEIPT_INVALID, "rolled-back turn carries a result"
            )
    else:
        if reason:
            raise OrphanBindingRefusal(
                REASON_M03_RECEIPT_INVALID, "committed receipt carries a reason"
            )
        if not isinstance(receipt["turn_result"], dict):
            raise OrphanBindingRefusal(
                REASON_M03_RECEIPT_INVALID, "committed turn_result is not an object"
            )
    body = {key: receipt[key] for key in M03_RECEIPT_SEALED_FIELDS}
    try:
        recomputed = sha_hex(canonical(body))
    except (TypeError, ValueError, OverflowError) as exc:
        raise OrphanBindingRefusal(REASON_M03_RECEIPT_INVALID, "non-canonical receipt") from exc
    if recomputed != receipt["receipt_sha256"]:
        raise OrphanBindingRefusal(
            REASON_M03_RECEIPT_INVALID, receipt["receipt_sha256"][:16]
        )
    return {
        "conversation_id": receipt["conversation_id"],
        "idempotency_key": receipt["idempotency_key"],
        "epoch": receipt["epoch"],
        "request_sha256": receipt["request_sha256"],
        "reason": reason,
        "receipt_sha256": receipt["receipt_sha256"],
    }


# --- Executing gate --------------------------------------------------------


class CockpitOrphanBindingRollbackGate:
    """Cockpit confirmation gate wired to the M03 crash-rollback boundary.

    State model (all in-memory, JSON-canonical, no wall clock):

    * ``_commits``   -- one sealed commit record per committed M03 turn;
    * ``_rollbacks`` -- one sealed rollback record per rolled-back turn id,
      the registry that makes a confirmation an orphan binding;
    * ``_active``    -- the currently armed conversation turn; a *first*
      rollback registration disarms it (the crash rewound the conversation)
      and only a subsequent M03 commit re-arms it;
    * ``_bindings``  -- at most one sealed confirmation binding per
      ``(conversation, turn)``;
    * ``_receipts``  -- the confirmation receipts, one per binding.

    ``bind`` refuses atomically: every refusal leaves the cockpit digest
    byte-identical to before the attempt.
    """

    def __init__(self) -> None:
        self._commits: dict = {}
        self._rollbacks: dict = {}
        self._bindings: dict = {}
        self._receipts: dict = {}
        self._active: dict = {}

    # -- M03 wiring ---------------------------------------------------------

    def record_m03_commit(self, receipt: Any) -> dict:
        """Arm one conversation turn from a durable M03 ``COMMITTED`` receipt.

        Idempotent for the same receipt; refuses a commit for a turn that the
        rollback registry already holds dead, and refuses two different
        commit receipts for the same turn.
        """
        normalized = validate_m03_receipt(receipt, M03_STATUS_COMMITTED)
        conversation = normalized["conversation_id"]
        turn = normalized["idempotency_key"]
        if turn in self._rollbacks.get(conversation, {}):
            raise OrphanBindingRefusal(
                REASON_COMMIT_AFTER_ROLLBACK, f"{conversation}/{turn}"
            )
        existing = self._commits.get(conversation, {}).get(turn)
        record = {
            "schema": COMMIT_RECORD_SCHEMA,
            "conversation": conversation,
            "turn": turn,
            "epoch": normalized["epoch"],
            "request_sha256": normalized["request_sha256"],
            "receipt_sha256": normalized["receipt_sha256"],
        }
        if existing is not None:
            if existing["receipt_sha256"] != record["receipt_sha256"]:
                raise OrphanBindingRefusal(
                    REASON_COMMIT_CONFLICT, f"{conversation}/{turn}"
                )
            return copy.deepcopy(existing)
        self._commits.setdefault(conversation, {})[turn] = record
        self._active[conversation] = turn
        return copy.deepcopy(record)

    def record_m03_rollback(self, receipt: Any) -> dict:
        """Register one durable M03 ``ROLLED_BACK`` receipt.

        The first registration permanently marks the turn id dead and
        disarms the conversation (fail closed: the crash rewound the
        conversation, so every pending confirmation is stale until M03
        commits a new turn).  A duplicate replay of the *same* receipt is a
        pure read returning the original record -- it never disarms the
        conversation again and never touches any binding.
        """
        normalized = validate_m03_receipt(receipt, M03_STATUS_ROLLED_BACK)
        conversation = normalized["conversation_id"]
        turn = normalized["idempotency_key"]
        registry = self._rollbacks.get(conversation, {})
        existing = registry.get(turn)
        record = {
            "schema": ROLLBACK_RECORD_SCHEMA,
            "conversation": conversation,
            "turn": turn,
            "epoch": normalized["epoch"],
            "request_sha256": normalized["request_sha256"],
            "reason": normalized["reason"],
            "receipt_sha256": normalized["receipt_sha256"],
            "rollback_digest": sha_hex(canonical(dict(receipt))),
        }
        if existing is not None:
            if existing["receipt_sha256"] != record["receipt_sha256"]:
                raise OrphanBindingRefusal(
                    REASON_ROLLBACK_CONFLICT, f"{conversation}/{turn}"
                )
            return copy.deepcopy(existing)
        if self._active.get(conversation) == turn:
            raise OrphanBindingRefusal(
                REASON_ROLLBACK_CONFLICT, f"committed turn {conversation}/{turn}"
            )
        self._rollbacks.setdefault(conversation, {})[turn] = record
        self._active.pop(conversation, None)
        return copy.deepcopy(record)

    def replay_rolled_back_turn(self, conversation: Any, turn: Any) -> dict:
        """Return the original rollback record for a crashed turn id.

        Pure: the returned record is byte-identical on every replay, no
        second confirmation binding is created and no cockpit state changes.
        """
        _require_hex32(conversation, REASON_ID_INVALID)
        _require_hex32(turn, REASON_ID_INVALID)
        record = self._rollbacks.get(conversation, {}).get(turn)
        if record is None:
            raise OrphanBindingRefusal(REASON_TURN_NOT_ROLLED_BACK, f"{conversation}/{turn}")
        return copy.deepcopy(record)

    # -- Cockpit confirmation side ------------------------------------------

    def _admit(self, request: Any, confirmation: Any) -> tuple[dict, dict, dict | None]:
        """Validate the pair against the rollback state; refuse or admit.

        Fixed order before any state change: structural pair validation
        (REUSEd verbatim from the sibling turn-binding gate via
        :func:`binding_gate.check_binding`, so every structural refusal
        carries the sibling contract's stable reason), then the rollback
        registry, then turn currency, then duplicate binding.  Returns
        ``(request, confirmation, existing_binding_or_None)`` where a
        non-None binding means an exact replay of the same confirmation for
        the same still-active turn.
        """
        pair = binding_gate.check_binding(request, confirmation)
        if pair["verdict"] != binding_gate.VERDICT_BOUND:
            raise OrphanBindingRefusal(pair["reason"], pair["detail"])
        req = binding_gate.require_action_request(request)
        conf = binding_gate.require_confirmation(confirmation)
        conversation = req["conversation"]
        turn = req["turn"]
        if turn in self._rollbacks.get(conversation, {}):
            raise OrphanBindingRefusal(
                REASON_TURN_ROLLED_BACK, f"{conversation}/{turn}"
            )
        active = self._active.get(conversation)
        if active != turn:
            detail = "conversation has no active turn" if active is None else f"{turn}!={active}"
            raise OrphanBindingRefusal(REASON_TURN_NOT_ACTIVE, detail)
        existing = self._bindings.get(conversation, {}).get(turn)
        if existing is not None:
            if (
                existing["confirmation_id"] == conf["confirmation_id"]
                and existing["confirmation_sha256"] == conf["confirmation_sha256"]
            ):
                return req, conf, existing
            raise OrphanBindingRefusal(
                REASON_CONFIRMATION_DUPLICATE, f"{conversation}/{turn}"
            )
        return req, conf, None

    def evaluate(self, request: Any, confirmation: Any) -> dict:
        """Stateless verdict for one confirmation against the rollback state.

        Never raises and never mutates: ``REFUSED`` carries the stable reason
        (``TURN_ROLLED_BACK`` for an orphan binding, ``TURN_NOT_ACTIVE`` for
        a stale pre-rollback confirmation) plus the ``rolled_back`` flag and
        the conversation's current active turn.
        """
        verdict = {
            "schema": SCHEMA,
            "status": VERDICT_REFUSED,
            "reason": "",
            "detail": "",
            "conversation": None,
            "turn": None,
            "confirmation_id": None,
            "paraphrase_sha256": None,
            "active_turn": None,
            "rolled_back": False,
            "replay": False,
        }
        if isinstance(request, Mapping):
            verdict["conversation"] = request.get("conversation")
            verdict["turn"] = request.get("turn")
        if isinstance(confirmation, Mapping):
            verdict["confirmation_id"] = confirmation.get("confirmation_id")
        try:
            req, conf, existing = self._admit(request, confirmation)
        except OrphanBindingRefusal as exc:
            verdict["reason"] = exc.reason
            verdict["detail"] = exc.detail
            conversation = verdict["conversation"]
            if isinstance(conversation, str):
                verdict["active_turn"] = self._active.get(conversation)
                turn = verdict["turn"]
                if isinstance(turn, str):
                    verdict["rolled_back"] = (
                        turn in self._rollbacks.get(conversation, {})
                    )
            return verdict
        verdict.update(
            {
                "status": VERDICT_BOUND,
                "conversation": req["conversation"],
                "turn": req["turn"],
                "confirmation_id": conf["confirmation_id"],
                "paraphrase_sha256": req["paraphrase_sha256"],
                "active_turn": self._active.get(req["conversation"]),
                "replay": existing is not None,
            }
        )
        return verdict

    def bind(self, request: Any, confirmation: Any) -> dict:
        """Bind one confirmation to its exact active turn; refuse atomically.

        On success returns the confirmation receipt -- emitted exactly once
        per binding; an exact replay of the same confirmation for the same
        still-active turn returns the original receipt without creating a
        second binding.  Every refusal raises :class:`OrphanBindingRefusal`
        and leaves the cockpit state byte-identical.
        """
        req, conf, existing = self._admit(request, confirmation)
        if existing is not None:
            return copy.deepcopy(self._receipts[existing["confirmation_id"]])
        conversation = req["conversation"]
        turn = req["turn"]
        binding_core = {
            "schema": BINDING_SCHEMA,
            "conversation": conversation,
            "turn": turn,
            "action_id": req["action_id"],
            "confirmation_id": conf["confirmation_id"],
            "paraphrase_sha256": req["paraphrase_sha256"],
            "confirmation_sha256": conf["confirmation_sha256"],
        }
        binding = dict(binding_core)
        binding["binding_sha256"] = sha_hex(canonical(binding_core))
        receipt_core = {
            "schema": CONFIRMATION_RECEIPT_SCHEMA,
            "conversation": conversation,
            "turn": turn,
            "action_id": req["action_id"],
            "confirmation_id": conf["confirmation_id"],
            "paraphrase_sha256": req["paraphrase_sha256"],
            "binding_sha256": binding["binding_sha256"],
        }
        receipt = dict(receipt_core)
        receipt["receipt_sha256"] = sha_hex(canonical(receipt_core))
        self._bindings.setdefault(conversation, {})[turn] = binding
        self._receipts[conf["confirmation_id"]] = receipt
        return copy.deepcopy(receipt)

    # -- Introspection --------------------------------------------------------

    @property
    def rollback_registry(self) -> dict:
        """Rolled-back turn ids per conversation, with their sealed records."""
        return {
            conversation: dict(turns)
            for conversation, turns in self._rollbacks.items()
        }

    @property
    def bindings(self) -> dict:
        """Sealed confirmation bindings per conversation and turn."""
        return {
            conversation: dict(turns)
            for conversation, turns in self._bindings.items()
        }

    @property
    def confirmation_receipts(self) -> dict:
        """Confirmation receipts emitted so far, keyed by confirmation id."""
        return dict(self._receipts)

    @property
    def active_turns(self) -> dict:
        """Currently armed turn per conversation (absent when disarmed)."""
        return dict(self._active)

    def active_turn(self, conversation: str) -> str | None:
        """Active turn of one conversation, or ``None`` when disarmed."""
        return self._active.get(conversation)

    @property
    def binding_count(self) -> int:
        return sum(len(turns) for turns in self._bindings.values())

    @property
    def digest(self) -> str:
        """Canonical digest over the whole cockpit rollback-gate state."""
        return sha_hex(
            canonical(
                {
                    "schema": SCHEMA,
                    "commits": self._commits,
                    "rollbacks": self._rollbacks,
                    "bindings": self._bindings,
                    "receipts": self._receipts,
                    "active": self._active,
                }
            )
        )

    def verify_confirmation_receipt(self, receipt: Any) -> bool:
        """Recompute a confirmation receipt's seal (structural check only)."""
        if not isinstance(receipt, Mapping):
            return False
        if [f for f in CONFIRMATION_RECEIPT_FIELDS if f not in receipt] or [
            k for k in receipt if k not in CONFIRMATION_RECEIPT_FIELDS
        ]:
            return False
        if receipt.get("schema") != CONFIRMATION_RECEIPT_SCHEMA:
            return False
        seal = receipt.get("receipt_sha256")
        if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
            return False
        return (
            sha_hex(canonical({k: receipt[k] for k in CONFIRMATION_RECEIPT_CORE_FIELDS}))
            == seal
        )
