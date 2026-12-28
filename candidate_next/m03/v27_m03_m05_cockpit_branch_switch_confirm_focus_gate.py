"""M03 -> M05 cockpit branch-switch confirmation focus gate (PRODUCT:F02).

Local, DEV-candidate-only contract for the cockpit branch-switch event that
must invalidate a pending confirmation **before** any M05 focus restoration.
It connects two existing, read-only surfaces of this workspace:

* the M03 conversation-turn identity convention inspected at
  ``candidate_next/m03/v27_m03_conversation_turn_crash_idempotent_rollback.py``
  (32-lowercase-hex conversation/turn ids, canonical JSON, SHA-256 seals);
* the M05 confirmation surface inspected at
  ``candidate_next/m05/v27_m05_cockpit_confirmation_turn_binding_gate.py`` --
  :func:`require_pending_confirmation` here validates **exactly** that
  module's confirmation shape (same field set, same
  ``jarvis.m05-cockpit-confirmation.v1`` schema, same seal over the core
  fields), so a confirmation sealed by the real M05 builder validates
  unchanged in this gate.  Neither reference module is modified.

What this module states
-----------------------
* :func:`build_branch_switch_event` / :func:`require_branch_switch_event` --
  the branch-switch event: exact field set ``(schema, conversation,
  from_branch, to_branch, turn)``, exact 32-hex ids, a bounded branch name,
  and ``from_branch != to_branch``.  A missing ``turn`` fails with
  ``TURN_ID_MISSING``; any structural defect raises before the gate mutates
  focus, branch, or confirmation state.
* :func:`require_pending_confirmation` -- byte-compatible validation of one
  M05 confirmation sealed over ``(conversation, turn, action_id,
  paraphrase_sha256, confirmation_id, explicit)``.
* :class:`CockpitBranchSwitchConfirmFocusGate` -- the executing gate, in a
  fixed fail-closed order per switch:

  1. event structure (:func:`require_branch_switch_event`);
  2. context match -- the conversation must be open, the event branch must be
     the current branch, and the event turn id must equal the current turn
     (``TURN_ID_MISMATCH`` otherwise);
  3. invalidation -- one caller-supplied invalidation port (default: the
     built-in supersession of this conversation's pending confirmation) runs
     **before** anything else changes;
  4. stale verification -- any confirmation of this conversation that is still
     actionable after invalidation rejects the whole switch with a
     ``STALE_CONFIRM_RECEIPT``: no branch change, no focus restoration;
  5. only then: apply the new branch and restore focus to the composer,
     recording a focus-restoration entry whose ``stale_confirm_count`` is
     measurable and zero.

* :func:`verify_receipt` -- recomputes a branch-switch receipt seal.

Acceptance mapping
------------------
* N1 nominal -- a cockpit pending confirmation bound to conversation turn T is
  invalidated by the branch switch **before** any M05 focus restoration
  (ordering observable in ``trace`` and in the focus-restoration record).
* N2 nominal -- the M03 branch-switch receipt records the superseded turn id,
  and the M05 gate returns focus to the composer with a measurable zero
  stale-confirm count (receipt field, focus-restoration record and gate
  counter all read ``0``).
* X1 negative -- a branch switch that would leave the old confirmation
  actionable (invalidation port that does not invalidate) is rejected with a
  stale-confirm receipt and no focus restoration.
* X2 negative -- a missing or mismatched turn id in the branch-switch event
  fails closed (refusal raised) without mutating cockpit focus.
* B boundary -- exact 32-hex id bounds, 64-hex seal shape, branch-name bounds,
  ``explicit is True`` (never ``1``), strict field sets, one pending
  confirmation per conversation, conversation isolation.
* C determinism -- canonical JSON receipts and a gate digest: identical
  operations on fresh gates yield byte-identical receipts.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock, no
production mutation, no secrets, no receipt/log/metadata files written.
Local regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import hashlib
import json
import re
from typing import Any

# --- Contract identifiers -------------------------------------------------

SCHEMA = "jarvis.m03-m05-cockpit-branch-switch-confirm-focus-gate.v1"
EVENT_SCHEMA = "jarvis.m03-cockpit-branch-switch-event.v1"
RECEIPT_SCHEMA = "jarvis.m03-m05-cockpit-branch-switch-receipt.v1"
FOCUS_SCHEMA = "jarvis.m05-cockpit-focus-restoration.v1"
#: Byte-compatible with candidate_next/m05/v27_m05_cockpit_confirmation_
#: turn_binding_gate.py CONFIRMATION_SCHEMA.
CONFIRMATION_SCHEMA = "jarvis.m05-cockpit-confirmation.v1"
SOURCE_REFS = ("PRODUCT:F02",)

FOCUS_COMPOSER = "composer"

EVENT_FIELDS = (
    "schema",
    "conversation",
    "from_branch",
    "to_branch",
    "turn",
)
#: Exact M05 confirmation field set (order mirrors the M05 gate).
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
CONFIRMATION_CORE_FIELDS = tuple(
    field for field in CONFIRMATION_FIELDS if field != "confirmation_sha256"
)

RECEIPT_KIND_SWITCH = "BRANCH_SWITCH_RECEIPT"
RECEIPT_KIND_STALE = "STALE_CONFIRM_RECEIPT"
RECEIPT_COMMITTED = "COMMITTED"
RECEIPT_REJECTED = "REJECTED"

CONFIRMATION_PENDING = "PENDING"
CONFIRMATION_SUPERSEDED = "SUPERSEDED"

#: Trace steps appended by ``switch_branch`` in execution order.
STEP_VALIDATED = "validate_event"
STEP_MATCHED = "match_context"
STEP_INVALIDATED = "invalidate_pending"
STEP_VERIFIED = "verify_no_stale"
STEP_REJECTED = "reject_stale_confirm"
STEP_BRANCH_APPLIED = "apply_branch"
STEP_FOCUS_RESTORED = "restore_focus"

MAX_DETAIL = 120
MAX_BRANCH_CHARS = 128
MAX_FOCUS_CHARS = 32

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
_BRANCH_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}\Z")
_FOCUS_RE = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")

# --- Stable refusal reasons ------------------------------------------------

ERROR_NOT_MAPPING = "EVENT_NOT_MAPPING"
ERROR_FIELD_MISSING = "EVENT_FIELD_MISSING"
ERROR_FIELD_UNKNOWN = "EVENT_FIELD_UNKNOWN"
ERROR_SCHEMA_MISMATCH = "EVENT_SCHEMA_MISMATCH"
ERROR_CONVERSATION_INVALID = "CONVERSATION_INVALID"
ERROR_TURN_MISSING = "TURN_ID_MISSING"
ERROR_TURN_INVALID = "TURN_ID_INVALID"
ERROR_TURN_MISMATCH = "TURN_ID_MISMATCH"
ERROR_BRANCH_INVALID = "BRANCH_INVALID"
ERROR_BRANCH_NOOP = "BRANCH_SWITCH_NOOP"
ERROR_BRANCH_MISMATCH = "CURRENT_BRANCH_MISMATCH"
ERROR_CONVERSATION_UNKNOWN = "CONVERSATION_UNKNOWN"
ERROR_CONVERSATION_ALREADY_OPEN = "CONVERSATION_ALREADY_OPEN"
ERROR_INVALIDATOR_FAILED = "INVALIDATOR_FAILED"
ERROR_STALE_CONFIRM = "STALE_CONFIRM_REJECTED"
ERROR_CONFIRMATION_NOT_MAPPING = "CONFIRMATION_NOT_MAPPING"
ERROR_CONFIRMATION_FIELD_MISSING = "CONFIRMATION_FIELD_MISSING"
ERROR_CONFIRMATION_FIELD_UNKNOWN = "CONFIRMATION_FIELD_UNKNOWN"
ERROR_CONFIRMATION_SCHEMA_MISMATCH = "CONFIRMATION_SCHEMA_MISMATCH"
ERROR_CONFIRMATION_ID_INVALID = "CONFIRMATION_ID_INVALID"
ERROR_ACTION_ID_INVALID = "ACTION_ID_INVALID"
ERROR_PARAPHRASE_MISSING = "PARAPHRASE_DIGEST_MISSING"
ERROR_PARAPHRASE_SHAPE = "PARAPHRASE_DIGEST_SHAPE"
ERROR_CONFIRMATION_SEAL_SHAPE = "CONFIRMATION_SEAL_SHAPE"
ERROR_CONFIRMATION_SEAL_MISMATCH = "CONFIRMATION_SEAL_MISMATCH"
ERROR_CONFIRMATION_NOT_EXPLICIT = "CONFIRMATION_NOT_EXPLICIT"
ERROR_CONFIRMATION_DUPLICATE = "CONFIRMATION_DUPLICATE"
ERROR_CONFIRMATION_TURN_STALE = "CONFIRMATION_TURN_STALE"
ERROR_CONFIRMATION_PENDING_EXISTS = "PENDING_CONFIRMATION_EXISTS"
ERROR_CONFIRMATION_UNKNOWN = "CONFIRMATION_UNKNOWN"
ERROR_FOCUS_INVALID = "FOCUS_INVALID"


class BranchSwitchRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised before any gate state changes, so a refused attempt never mutates
    focus, branch, or confirmation status.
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


# --- Field validators ------------------------------------------------------


def _require_id(value: Any, reason: str) -> str:
    if not (isinstance(value, str) and _ID_RE.fullmatch(value)):
        raise BranchSwitchRefusal(reason, _brief(value))
    return value


def _require_branch(value: Any) -> str:
    """A bounded branch name: no empty, no leading/trailing/double slash.

    No ``..`` path component, so a branch name can never look like a path
    traversal of another branch.
    """
    if not isinstance(value, str) or not _BRANCH_RE.fullmatch(value):
        raise BranchSwitchRefusal(ERROR_BRANCH_INVALID, _brief(value))
    components = value.split("/")
    if value.startswith("/") or value.endswith("/") or "//" in value:
        raise BranchSwitchRefusal(ERROR_BRANCH_INVALID, _brief(value))
    if any(component in (".", "..") for component in components):
        raise BranchSwitchRefusal(ERROR_BRANCH_INVALID, _brief(value))
    return value


def require_focus(value: Any) -> str:
    """A cockpit focus target: bounded lowercase token (``composer``...)."""
    if not isinstance(value, str) or not _FOCUS_RE.fullmatch(value):
        raise BranchSwitchRefusal(ERROR_FOCUS_INVALID, _brief(value))
    return value


# --- Branch-switch event ---------------------------------------------------


def build_branch_switch_event(
    conversation: str, from_branch: str, to_branch: str, turn: str
) -> dict:
    """Build one branch-switch event with its exact field set."""
    return require_branch_switch_event(
        {
            "schema": EVENT_SCHEMA,
            "conversation": conversation,
            "from_branch": from_branch,
            "to_branch": to_branch,
            "turn": turn,
        }
    )


def require_branch_switch_event(obj: Any) -> dict:
    """Validate and return one exact branch-switch event; refuse anything.

    Fail-closed order: mapping shape -> **turn id presence** -> remaining
    field presence -> unknown fields -> schema -> ids -> branch names ->
    ``from_branch != to_branch``.  The turn id is checked before every other
    missing-field error, so a missing turn id always reports
    ``TURN_ID_MISSING`` rather than a generic field error.
    """
    if not isinstance(obj, Mapping):
        raise BranchSwitchRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [field for field in EVENT_FIELDS if field not in obj]
    if "turn" in missing:
        raise BranchSwitchRefusal(ERROR_TURN_MISSING, ",".join(missing))
    if missing:
        raise BranchSwitchRefusal(ERROR_FIELD_MISSING, ",".join(missing))
    unknown = [key for key in obj if key not in EVENT_FIELDS]
    if unknown:
        raise BranchSwitchRefusal(
            ERROR_FIELD_UNKNOWN, ",".join(sorted(str(key) for key in unknown))
        )
    if obj["schema"] != EVENT_SCHEMA:
        raise BranchSwitchRefusal(ERROR_SCHEMA_MISMATCH, _brief(obj["schema"]))
    conversation = _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    turn = _require_id(obj["turn"], ERROR_TURN_INVALID)
    from_branch = _require_branch(obj["from_branch"])
    to_branch = _require_branch(obj["to_branch"])
    if from_branch == to_branch:
        raise BranchSwitchRefusal(ERROR_BRANCH_NOOP, from_branch)
    return {
        "schema": EVENT_SCHEMA,
        "conversation": conversation,
        "from_branch": from_branch,
        "to_branch": to_branch,
        "turn": turn,
    }


# --- Pending confirmation (byte-compatible with the M05 gate) --------------


def build_confirmation(
    conversation: str,
    turn: str,
    action_id: str,
    paraphrase_sha256: str,
    confirmation_id: str,
    explicit: bool = True,
) -> dict:
    """Seal one M05-compatible confirmation over its exact core fields.

    Produces the same shape as the read-only M05 builder
    ``v27_m05_cockpit_confirmation_turn_binding_gate.build_confirmation``.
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
    return require_pending_confirmation(confirmation)


def require_pending_confirmation(obj: Any) -> dict:
    """Validate one pending confirmation in the exact M05 gate shape.

    Exact field set, exact ``jarvis.m05-cockpit-confirmation.v1`` schema,
    exact 32-hex ids, a 64-hex paraphrase digest **present** (missing ->
    ``PARAPHRASE_DIGEST_MISSING``), a missing ``turn`` ->
    ``TURN_ID_MISSING``, ``explicit is True`` (``1`` is refused), and a seal
    that recomputes over the whole core.
    """
    if not isinstance(obj, Mapping):
        raise BranchSwitchRefusal(
            ERROR_CONFIRMATION_NOT_MAPPING, type(obj).__name__
        )
    missing = [field for field in CONFIRMATION_FIELDS if field not in obj]
    if "turn" in missing:
        raise BranchSwitchRefusal(ERROR_TURN_MISSING, ",".join(missing))
    if "paraphrase_sha256" in missing:
        raise BranchSwitchRefusal(ERROR_PARAPHRASE_MISSING, ",".join(missing))
    if missing:
        raise BranchSwitchRefusal(
            ERROR_CONFIRMATION_FIELD_MISSING, ",".join(missing)
        )
    unknown = [key for key in obj if key not in CONFIRMATION_FIELDS]
    if unknown:
        raise BranchSwitchRefusal(
            ERROR_CONFIRMATION_FIELD_UNKNOWN,
            ",".join(sorted(str(key) for key in unknown)),
        )
    if obj["schema"] != CONFIRMATION_SCHEMA:
        raise BranchSwitchRefusal(
            ERROR_CONFIRMATION_SCHEMA_MISMATCH, _brief(obj["schema"])
        )
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_id(obj["confirmation_id"], ERROR_CONFIRMATION_ID_INVALID)
    paraphrase = obj["paraphrase_sha256"]
    if not isinstance(paraphrase, str):
        raise BranchSwitchRefusal(ERROR_PARAPHRASE_SHAPE, type(paraphrase).__name__)
    if not _HEX64_RE.fullmatch(paraphrase):
        raise BranchSwitchRefusal(ERROR_PARAPHRASE_SHAPE, _brief(paraphrase))
    if obj["explicit"] is not True:
        raise BranchSwitchRefusal(
            ERROR_CONFIRMATION_NOT_EXPLICIT, _brief(obj["explicit"])
        )
    seal = obj["confirmation_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise BranchSwitchRefusal(ERROR_CONFIRMATION_SEAL_SHAPE, _brief(seal))
    recomputed = sha(canonical({k: obj[k] for k in CONFIRMATION_CORE_FIELDS}))
    if recomputed != seal:
        raise BranchSwitchRefusal(ERROR_CONFIRMATION_SEAL_MISMATCH, seal[:16])
    return {field: obj[field] for field in CONFIRMATION_FIELDS}


# --- Receipt verification --------------------------------------------------


def verify_receipt(receipt: Any) -> bool:
    """Recompute a branch-switch receipt's seal (structural check only)."""
    if not isinstance(receipt, Mapping):
        return False
    if receipt.get("schema") != RECEIPT_SCHEMA:
        return False
    if receipt.get("status") not in (RECEIPT_COMMITTED, RECEIPT_REJECTED):
        return False
    if receipt.get("kind") not in (RECEIPT_KIND_SWITCH, RECEIPT_KIND_STALE):
        return False
    seal = receipt.get("receipt_sha256")
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        return False
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    try:
        return sha(canonical(body)) == seal
    except (TypeError, ValueError, OverflowError):
        return False


# --- The gate --------------------------------------------------------------


class CockpitBranchSwitchConfirmFocusGate:
    """Fail-closed branch-switch gate over confirmations and cockpit focus.

    One gate models the cockpit focus surface shared by the M03 conversation
    caller and the M05 confirmation gate.  ``switch_branch`` commits only
    after the event matches the context, the invalidation port ran, and the
    stale verification found **zero** actionable confirmations left in this
    conversation -- and only then does focus return to the composer.  Every
    refusal raises :class:`BranchSwitchRefusal` with focus, branch and
    confirmation state byte-identical to before the attempt.
    """

    def __init__(self, *, focus: str = FOCUS_COMPOSER) -> None:
        self._focus = require_focus(focus)
        self._conversations: dict[str, dict] = {}
        self._confirmations: dict[str, dict] = {}
        self._receipts: list[dict] = []
        self._focus_restorations: list[dict] = []
        self._trace: list[str] = []
        self._stale_confirm_count = 0

    # -- observation ------------------------------------------------------

    @property
    def focus(self) -> str:
        """Current cockpit focus target (mutated only by a committed switch)."""
        return self._focus

    @property
    def trace(self) -> list[str]:
        """Ordered step names of every ``switch_branch`` attempt so far."""
        return list(self._trace)

    @property
    def stale_confirm_count(self) -> int:
        """Cumulative count of stale confirmations detected (measurable)."""
        return self._stale_confirm_count

    @property
    def digest(self) -> str:
        """Canonical digest over receipts, focus and the stale counter."""
        return sha(
            canonical(
                {
                    "schema": SCHEMA,
                    "receipts": self._receipts,
                    "focus": self._focus,
                    "stale_confirm_count": self._stale_confirm_count,
                }
            )
        )

    def receipts(self) -> list[dict]:
        return [dict(receipt) for receipt in self._receipts]

    def focus_restorations(self) -> list[dict]:
        """M05 focus-restoration records, each carrying a stale count."""
        return [dict(record) for record in self._focus_restorations]

    def current_branch(self, conversation: str) -> str | None:
        record = self._conversations.get(conversation)
        return None if record is None else record["branch"]

    def current_turn(self, conversation: str) -> str | None:
        record = self._conversations.get(conversation)
        return None if record is None else record["turn"]

    def confirmation_status(self, confirmation_id: str) -> str:
        record = self._confirmations.get(confirmation_id)
        if record is None:
            raise BranchSwitchRefusal(
                ERROR_CONFIRMATION_UNKNOWN, confirmation_id
            )
        return record["status"]

    def pending_confirmation(self, conversation: str) -> dict | None:
        """The conversation's actionable confirmation, or ``None``."""
        for record in self._confirmations.values():
            if (
                record["conversation"] == conversation
                and record["status"] == CONFIRMATION_PENDING
            ):
                return dict(record["confirmation"])
        return None

    # -- setup -------------------------------------------------------------

    def open_branch(self, conversation: str, branch: str, turn: str) -> dict:
        """Seat one conversation on a branch at a turn id (idempotent).

        Re-opening with the identical (branch, turn) is a no-op; any other
        re-open is refused so the context a switch must match never drifts.
        """
        _require_id(conversation, ERROR_CONVERSATION_INVALID)
        branch = _require_branch(branch)
        _require_id(turn, ERROR_TURN_INVALID)
        record = self._conversations.get(conversation)
        if record is not None:
            if record["branch"] == branch and record["turn"] == turn:
                return dict(record)
            raise BranchSwitchRefusal(ERROR_CONVERSATION_ALREADY_OPEN, conversation)
        self._conversations[conversation] = {"branch": branch, "turn": turn}
        return {"branch": branch, "turn": turn}

    def set_focus(self, target: str) -> str:
        """Move cockpit focus explicitly (caller action, never implicit)."""
        self._focus = require_focus(target)
        return self._focus

    def arm_confirmation(self, confirmation: Any) -> dict:
        """Bind one valid confirmation as this conversation's pending one.

        The confirmation must belong to an open conversation, must be bound
        to that conversation's **current** turn (a stale turn is refused), and
        there may be at most one actionable confirmation at a time -- exactly
        like one cockpit confirmation dialog.
        """
        core = require_pending_confirmation(confirmation)
        conversation = core["conversation"]
        record = self._conversations.get(conversation)
        if record is None:
            raise BranchSwitchRefusal(ERROR_CONVERSATION_UNKNOWN, conversation)
        if core["turn"] != record["turn"]:
            raise BranchSwitchRefusal(
                ERROR_CONFIRMATION_TURN_STALE,
                f"{core['turn']}!={record['turn']}",
            )
        if core["confirmation_id"] in self._confirmations:
            raise BranchSwitchRefusal(
                ERROR_CONFIRMATION_DUPLICATE, core["confirmation_id"]
            )
        if self.pending_confirmation(conversation) is not None:
            raise BranchSwitchRefusal(ERROR_CONFIRMATION_PENDING_EXISTS, conversation)
        self._confirmations[core["confirmation_id"]] = {
            "conversation": conversation,
            "turn": core["turn"],
            "status": CONFIRMATION_PENDING,
            "confirmation": dict(core),
        }
        return dict(core)

    # -- invalidation port --------------------------------------------------

    def invalidate_pending(self, conversation: str, turn: str) -> None:
        """Default invalidation port: supersede this conversation's pending.

        Confirmation records and statuses are mutated here -- never focus,
        never the branch.  A caller-supplied port can replace this callable
        through ``switch_branch(..., invalidate=...)``; whatever it does, the
        stale verification afterwards still decides the verdict.  The default
        port is exposed so callers (and tests) can compose it inside a
        custom port while observing the pre-invalidation state.
        """
        for record in self._confirmations.values():
            if (
                record["conversation"] == conversation
                and record["turn"] == turn
                and record["status"] == CONFIRMATION_PENDING
            ):
                record["status"] = CONFIRMATION_SUPERSEDED

    # -- the switch ---------------------------------------------------------

    def switch_branch(
        self, event: Any, *, invalidate: Callable[[str, str], Any] | None = None
    ) -> dict:
        """Apply one branch switch; refuse or reject without side effects.

        Returns the branch-switch receipt: ``COMMITTED`` once focus is
        restored to the composer (stale-confirm count measured as zero), or
        ``REJECTED`` with a ``STALE_CONFIRM_RECEIPT`` when the invalidation
        port left the old confirmation actionable -- in which case the branch
        and the focus are untouched.  Structural defects and context
        mismatches raise :class:`BranchSwitchRefusal` before any mutation.
        """
        if invalidate is not None and not callable(invalidate):
            raise BranchSwitchRefusal(
                ERROR_INVALIDATOR_FAILED, type(invalidate).__name__
            )
        event = require_branch_switch_event(event)
        self._trace.append(STEP_VALIDATED)
        conversation = event["conversation"]
        record = self._conversations.get(conversation)
        if record is None:
            raise BranchSwitchRefusal(ERROR_CONVERSATION_UNKNOWN, conversation)
        if record["branch"] != event["from_branch"]:
            raise BranchSwitchRefusal(
                ERROR_BRANCH_MISMATCH, f"{event['from_branch']}!={record['branch']}"
            )
        if record["turn"] != event["turn"]:
            raise BranchSwitchRefusal(
                ERROR_TURN_MISMATCH, f"{event['turn']}!={record['turn']}"
            )
        self._trace.append(STEP_MATCHED)

        pending_before = sorted(
            confirmation_id
            for confirmation_id, pending in self._confirmations.items()
            if pending["conversation"] == conversation
            and pending["status"] == CONFIRMATION_PENDING
        )
        self._trace.append(STEP_INVALIDATED)
        port = self.invalidate_pending if invalidate is None else invalidate
        try:
            port(conversation, event["turn"])
        except BranchSwitchRefusal:
            raise
        except Exception as exc:  # a failing port never becomes a success
            raise BranchSwitchRefusal(
                ERROR_INVALIDATOR_FAILED, _brief(exc)
            ) from exc

        still_pending = sorted(
            confirmation_id
            for confirmation_id, pending in self._confirmations.items()
            if pending["conversation"] == conversation
            and pending["status"] == CONFIRMATION_PENDING
        )
        superseded = [
            confirmation_id
            for confirmation_id in pending_before
            if confirmation_id not in set(still_pending)
        ]
        self._trace.append(STEP_VERIFIED)
        if still_pending:
            # The old confirmation is still actionable: reject the whole
            # switch with a stale-confirm receipt -- no branch change, no
            # focus restoration.
            self._stale_confirm_count += len(still_pending)
            self._trace.append(STEP_REJECTED)
            receipt = self._build_receipt(
                event,
                status=RECEIPT_REJECTED,
                kind=RECEIPT_KIND_STALE,
                reason=ERROR_STALE_CONFIRM,
                confirmation_id=still_pending[0],
                superseded_turn=None,
                invalidated=False,
                stale_count=len(still_pending),
                focus_restored=False,
            )
            self._receipts.append(receipt)
            return receipt

        # Full admissibility reached: apply the branch, then restore focus.
        self._trace.append(STEP_BRANCH_APPLIED)
        record["branch"] = event["to_branch"]
        self._focus = FOCUS_COMPOSER
        self._trace.append(STEP_FOCUS_RESTORED)
        self._focus_restorations.append(
            {
                "schema": FOCUS_SCHEMA,
                "conversation": conversation,
                "focus": FOCUS_COMPOSER,
                "stale_confirm_count": 0,
                "superseded_confirmation_id": superseded[0] if superseded else None,
            }
        )
        receipt = self._build_receipt(
            event,
            status=RECEIPT_COMMITTED,
            kind=RECEIPT_KIND_SWITCH,
            reason="",
            confirmation_id=superseded[0] if superseded else None,
            superseded_turn=event["turn"],
            invalidated=bool(superseded),
            stale_count=0,
            focus_restored=True,
        )
        self._receipts.append(receipt)
        return receipt

    def _build_receipt(
        self,
        event: Mapping[str, Any],
        *,
        status: str,
        kind: str,
        reason: str,
        confirmation_id: str | None,
        superseded_turn: str | None,
        invalidated: bool,
        stale_count: int,
        focus_restored: bool,
    ) -> dict:
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "kind": kind,
            "status": status,
            "reason": reason,
            "conversation": event["conversation"],
            "from_branch": event["from_branch"],
            "to_branch": event["to_branch"],
            "superseded_turn": superseded_turn,
            "confirmation_id": confirmation_id,
            "confirmation_invalidated": invalidated,
            "stale_confirm_count": stale_count,
            "focus": FOCUS_COMPOSER if focus_restored else self._focus,
            "focus_restored": focus_restored,
        }
        receipt["receipt_sha256"] = sha(canonical(receipt))
        return receipt
