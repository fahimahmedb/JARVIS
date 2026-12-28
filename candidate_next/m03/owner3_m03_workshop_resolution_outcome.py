"""Typed candidate resolution outcome for workshop.resolve() and chat.process().

Scope: isolated DEV candidate (candidate_next/m03 only). No production file, no
network, no provider, no user data, no qualification claim.

Actual contracts mirrored (read, never modified):

* ``deploy/conversation/workshop.py::resolve(db, epoch, question, docs)``
  returns ``(text, receipt)`` or ``None`` for three different situations:
  no rule selected (line 361), no active rule for the target (line 365), and
  an active rule that failed ``require(row["status"] == "live")`` / ``verify()``
  / ``runtime.run()`` and was rolled back (line 380-381). The receipt literal
  is ``{"skill", "candidate", "version", "model": None,
  "model_evidence": "verified_git_fields", "model_calls": 0}``.
* ``deploy/conversation/chat.py::process()`` (line 833-839) interprets
  ``result is None`` as "call ``generate(messages)``" (``model_calls = 1``)
  and anything else as ``(answer, identity)``. Hence the ambiguity: an
  invalidated active rule currently triggers model fallback.

This candidate replaces the bare ``None`` with a typed outcome:

* ``NO_RULE``        - nothing active; the only status whose next action may
  be model fallback, and only with a fresh, explicit model readiness AND
  authority for this exact turn (``ModelPermission.permits(turn_id)``).
* ``VALID``          - exact rule text plus a zero-model receipt.
* ``REJECTED_REVOKED`` - active rule whose source/status is not live; mapped
  with an explicit rollback witness, never a fallback, never a promotion.
* ``UNKNOWN``        - active rule whose build/plan/report or execution failed
  the integrity check; explicit rollback witness, no inferred proof, no
  fallback, no promotion. The witness records
  ``model_fallback_authorized=False`` and can never authorize the model.

``ResolutionLedger`` makes replay idempotent: emitting an outcome, recording
rollback evidence, or promoting happens at most once per identity, so
replaying the same outcome or rollback evidence never duplicates a side
effect and never promotes an uncertain rule.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

__all__ = [
    "NO_RULE",
    "VALID",
    "REJECTED_REVOKED",
    "UNKNOWN",
    "STATUSES",
    "ACTION_EMIT_RULE_TEXT",
    "ACTION_MODEL_FALLBACK",
    "ACTION_HOLD_NO_MODEL_PERMISSION",
    "ACTION_REJECT_REVOKED",
    "ACTION_HOLD_UNKNOWN",
    "REASON_NO_ACTIVE_RULE",
    "REASON_RULE_VERIFIED",
    "REASON_SOURCE_REVOKED",
    "REASON_INTEGRITY_UNVERIFIED",
    "REASON_MODEL_PERMISSION_STALE",
    "REASON_MODEL_UNAVAILABLE",
    "MODEL_REASONS",
    "ROLLBACK_REASON",
    "MSG_VERSION_INACTIVE",
    "Blocked",
    "require",
    "RollbackWitness",
    "ResolutionOutcome",
    "ModelPermission",
    "Decision",
    "ResolutionLedger",
    "resolve_typed",
    "choose_next_action",
    "advance",
]

# --- Statuses -------------------------------------------------------------

NO_RULE = "NO_RULE"
VALID = "VALID"
REJECTED_REVOKED = "REJECTED_REVOKED"
UNKNOWN = "UNKNOWN"
STATUSES = (NO_RULE, VALID, REJECTED_REVOKED, UNKNOWN)

# --- Next actions ---------------------------------------------------------

ACTION_EMIT_RULE_TEXT = "emit_rule_text"
ACTION_MODEL_FALLBACK = "model_fallback"
ACTION_HOLD_NO_MODEL_PERMISSION = "hold_no_model_permission"
ACTION_REJECT_REVOKED = "reject_revoked"
ACTION_HOLD_UNKNOWN = "hold_unknown"

# --- Reasons --------------------------------------------------------------

REASON_NO_ACTIVE_RULE = "no_active_rule"
REASON_RULE_VERIFIED = "rule_text_verified"
REASON_SOURCE_REVOKED = "rule_source_revoked"
REASON_INTEGRITY_UNVERIFIED = "rule_integrity_unverified"
REASON_MODEL_PERMISSION_STALE = "model_permission_missing_or_stale"
REASON_MODEL_UNAVAILABLE = "model_unavailable"

# Reasons that speak about the model; rule rejections must stay distinct.
MODEL_REASONS = frozenset({REASON_MODEL_PERMISSION_STALE, REASON_MODEL_UNAVAILABLE})

# Exact strings of the real workshop.py contract.
ROLLBACK_REASON = "Retour de sécurité, intégrité de la règle ou des sources"
MSG_VERSION_INACTIVE = "Version inactive"
RECEIPT_KEYS = (
    "skill",
    "candidate",
    "version",
    "model",
    "model_evidence",
    "model_calls",
)

ERRORS = (ValueError, KeyError, TypeError, OSError)


class Blocked(ValueError):
    """Same shape as workshop.Blocked (a ValueError subclass)."""


def require(ok, message):
    if not ok:
        raise Blocked(message)


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _digest(value) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _describe(exc: BaseException) -> str:
    return "%s: %s" % (type(exc).__name__, exc)


# --- Evidence --------------------------------------------------------------


@dataclass(frozen=True)
class RollbackWitness:
    """Explicit record that an active rule was invalidated and rolled back.

    ``model_fallback_authorized`` is a permanent, constructor-enforced False:
    an integrity rollback is evidence, never a model permission.
    """

    trial: str
    stage: str
    error: str
    reason: str = ROLLBACK_REASON
    model_fallback_authorized: bool = False

    def __post_init__(self):
        require(type(self.trial) is str and self.trial, "Witness requires a trial id")
        require(type(self.stage) is str and self.stage, "Witness requires a stage")
        require(type(self.error) is str and self.error, "Witness requires an error")
        require(self.reason == ROLLBACK_REASON, "Witness reason must match the real rollback")
        require(
            self.model_fallback_authorized is False,
            "A rollback witness can never authorize model fallback",
        )

    @property
    def id(self) -> str:
        return _digest(
            {
                "trial": self.trial,
                "stage": self.stage,
                "error": self.error,
                "reason": self.reason,
            }
        )


@dataclass(frozen=True)
class ResolutionOutcome:
    """Typed replacement for workshop.resolve()'s ambiguous ``None``."""

    status: str
    reason: str
    text: Optional[str] = None
    receipt: Optional[Dict[str, Any]] = None
    trial: Optional[str] = None
    role: Optional[str] = None
    target: Optional[str] = None
    rollback: Optional[RollbackWitness] = None

    def __post_init__(self):
        require(self.status in STATUSES, "Unknown outcome status: %r" % (self.status,))
        if self.status == VALID:
            require(self.reason == REASON_RULE_VERIFIED, "VALID requires the verified reason")
            require(type(self.text) is str and self.text, "VALID requires exact rule text")
            require(isinstance(self.receipt, dict), "VALID requires a receipt")
            require(
                set(self.receipt) == set(RECEIPT_KEYS),
                "Receipt must keep the real workshop receipt keys",
            )
            require(
                self.receipt["model"] is None and self.receipt["model_calls"] == 0,
                "VALID receipt must be zero-model",
            )
            require(
                self.receipt["model_evidence"] == "verified_git_fields",
                "Receipt must keep the real model_evidence",
            )
            require(self.rollback is None, "VALID must not carry a rollback witness")
            require(type(self.trial) is str and self.trial, "VALID requires its trial id")
        elif self.status == NO_RULE:
            require(self.reason == REASON_NO_ACTIVE_RULE, "NO_RULE requires the no-rule reason")
            require(self.text is None and self.receipt is None, "NO_RULE carries no output")
            require(self.rollback is None, "NO_RULE must not carry a rollback witness")
        else:  # REJECTED_REVOKED / UNKNOWN: an active rule was detected.
            require(
                self.reason in (REASON_SOURCE_REVOKED, REASON_INTEGRITY_UNVERIFIED),
                "Active-rule rejection requires a rule reason",
            )
            require(self.text is None and self.receipt is None, "Rejection carries no output")
            require(
                self.rollback is not None,
                "Active-rule rejection requires an explicit rollback witness",
            )
            require(
                self.reason == REASON_INTEGRITY_UNVERIFIED
                if self.status == UNKNOWN
                else self.reason == REASON_SOURCE_REVOKED,
                "Status and reason must agree",
            )
            require(
                self.rollback.model_fallback_authorized is False,
                "Rollback never authorizes model fallback",
            )

    @property
    def id(self) -> str:
        return _digest(
            {
                "status": self.status,
                "reason": self.reason,
                "text": self.text,
                "receipt": self.receipt,
                "trial": self.trial,
                "role": self.role,
                "target": self.target,
                "rollback": None if self.rollback is None else self.rollback.id,
            }
        )

    @property
    def uncertain(self) -> bool:
        return self.status in (REJECTED_REVOKED, UNKNOWN)


@dataclass(frozen=True)
class ModelPermission:
    """Fresh, explicit model readiness AND authority, scoped to one turn."""

    ready: bool = False
    authorized: bool = False
    fresh_for: Optional[str] = None

    def permits(self, turn_id: str) -> bool:
        return bool(
            self.ready
            and self.authorized
            and type(self.fresh_for) is str
            and self.fresh_for == turn_id
        )


@dataclass(frozen=True)
class Decision:
    """Exactly one next action for one typed outcome in one turn."""

    action: str
    reason: str
    status: str
    allows_model_call: bool

    def __post_init__(self):
        require(self.status in STATUSES, "Decision requires a known status")
        pairing = {
            ACTION_EMIT_RULE_TEXT: (VALID, False, REASON_RULE_VERIFIED),
            ACTION_MODEL_FALLBACK: (NO_RULE, True, REASON_NO_ACTIVE_RULE),
            ACTION_HOLD_NO_MODEL_PERMISSION: (
                NO_RULE,
                False,
                REASON_MODEL_PERMISSION_STALE,
            ),
            ACTION_REJECT_REVOKED: (REJECTED_REVOKED, False, REASON_SOURCE_REVOKED),
            ACTION_HOLD_UNKNOWN: (UNKNOWN, False, REASON_INTEGRITY_UNVERIFIED),
        }
        require(self.action in pairing, "Unknown next action: %r" % (self.action,))
        status, allows, reason = pairing[self.action]
        require(self.status == status, "Action does not match outcome status")
        require(self.allows_model_call is allows, "Model-call flag mismatch")
        require(self.reason == reason, "Action does not match its reason")
        if self.status in (REJECTED_REVOKED, UNKNOWN):
            require(
                self.reason not in MODEL_REASONS,
                "A rule rejection reason must stay distinct from an unavailable model",
            )


# --- Resolution -----------------------------------------------------------


def _perform_rollback(ledger, hooks, db, row, witness):
    """Execute the real rollback side effect at most once per witness identity."""
    if ledger is None:
        hooks.rollback(db, row, ROLLBACK_REASON)
        return
    seen = ledger.rollback_count
    ledger.note_rollback(witness)
    if ledger.rollback_count > seen:
        hooks.rollback(db, row, ROLLBACK_REASON)


def resolve_typed(db, epoch, question, docs, hooks, ledger=None):
    """Typed counterpart of workshop.resolve(db, epoch, question, docs).

    ``hooks`` exposes the exact real call surface:
    ``select(question)``, ``current(db, epoch, target)``, ``get(db, epoch, key)``,
    ``verify(row)``, ``run(plan, role, docs)``, ``rollback(db, row, reason)``.
    The control flow mirrors resolve(): no selection or no active key is a
    true NO_RULE (no rollback, fallback stays possible); anything after an
    active rule is detected either verifies into VALID or fails into
    REJECTED_REVOKED/UNKNOWN with an explicit rollback witness.

    When a ``ledger`` is supplied, replaying the same failure records the
    rollback evidence and executes the rollback side effect at most once.
    """
    selected = hooks.select(question)
    if not selected:
        return ResolutionOutcome(status=NO_RULE, reason=REASON_NO_ACTIVE_RULE)
    role, target = selected
    key = hooks.current(db, epoch, target)
    if not key:
        return ResolutionOutcome(status=NO_RULE, reason=REASON_NO_ACTIVE_RULE)
    row = hooks.get(db, epoch, key)  # Outside the try, like the real get().
    if row.get("status") != "live":
        witness = RollbackWitness(trial=key, stage="status", error=MSG_VERSION_INACTIVE)
        _perform_rollback(ledger, hooks, db, row, witness)
        return ResolutionOutcome(
            status=REJECTED_REVOKED,
            reason=REASON_SOURCE_REVOKED,
            trial=key,
            role=role,
            target=target,
            rollback=witness,
        )
    try:
        plan, report = hooks.verify(row)
        text = hooks.run(plan, role, docs)
        require(type(text) is str and text, "Texte de règle vide")
        receipt = {
            "skill": key,
            "candidate": report["candidate"],
            "version": row["build"],
            "model": None,
            "model_evidence": "verified_git_fields",
            "model_calls": 0,
        }
    except ERRORS as exc:
        witness = RollbackWitness(trial=key, stage="verify_run", error=_describe(exc))
        _perform_rollback(ledger, hooks, db, row, witness)
        return ResolutionOutcome(
            status=UNKNOWN,
            reason=REASON_INTEGRITY_UNVERIFIED,
            trial=key,
            role=role,
            target=target,
            rollback=witness,
        )
    return ResolutionOutcome(
        status=VALID,
        reason=REASON_RULE_VERIFIED,
        text=text,
        receipt=receipt,
        trial=key,
        role=role,
        target=target,
    )


# --- Next action -----------------------------------------------------------


def choose_next_action(outcome, turn_id, permission=None):
    """chat.process() branch chooser for the typed outcome.

    Model fallback is reachable only from NO_RULE and only with fresh explicit
    readiness AND authority for this exact turn. REJECTED_REVOKED/UNKNOWN halt
    regardless of any permission, including when a rollback witness exists.
    """
    if outcome.status == VALID:
        return Decision(
            ACTION_EMIT_RULE_TEXT, REASON_RULE_VERIFIED, VALID, False
        )
    if outcome.status == NO_RULE:
        if permission is not None and permission.permits(turn_id):
            return Decision(
                ACTION_MODEL_FALLBACK, REASON_NO_ACTIVE_RULE, NO_RULE, True
            )
        return Decision(
            ACTION_HOLD_NO_MODEL_PERMISSION,
            REASON_MODEL_PERMISSION_STALE,
            NO_RULE,
            False,
        )
    if outcome.status == REJECTED_REVOKED:
        return Decision(
            ACTION_REJECT_REVOKED, REASON_SOURCE_REVOKED, REJECTED_REVOKED, False
        )
    return Decision(
        ACTION_HOLD_UNKNOWN, REASON_INTEGRITY_UNVERIFIED, UNKNOWN, False
    )


def advance(outcome, turn_id, permission, ledger):
    """One turn step: decide, then perform the emission side effect once.

    Returns ``(decision, receipt)``; ``receipt`` is non-None only for
    EMIT_RULE_TEXT, and replaying the same outcome returns the identical
    receipt without duplicating the emission.
    """
    decision = choose_next_action(outcome, turn_id, permission)
    if decision.action == ACTION_EMIT_RULE_TEXT:
        return decision, ledger.emit_once(outcome)
    return decision, None


# --- Idempotent side effects ----------------------------------------------


class ResolutionLedger:
    """Deduplicates emission, rollback evidence and promotion per identity."""

    def __init__(self):
        self._receipts: Dict[str, Dict[str, Any]] = {}
        self._rollbacks: Dict[str, int] = {}
        self._promoted = set()
        self.emit_count = 0
        self.rollback_count = 0
        self.promote_count = 0

    def emit_once(self, outcome) -> Dict[str, Any]:
        """Emit a verified outcome at most once; never emit anything else."""
        require(
            isinstance(outcome, ResolutionOutcome) and outcome.status == VALID,
            "Only a verified rule outcome may be emitted",
        )
        identity = outcome.id
        if identity in self._receipts:
            return self._receipts[identity]
        receipt = dict(outcome.receipt)
        self._receipts[identity] = receipt
        self.emit_count += 1
        return receipt

    def note_rollback(self, witness) -> int:
        """Record rollback evidence once per witness identity; returns total."""
        require(isinstance(witness, RollbackWitness), "Rollback evidence required")
        if witness.id not in self._rollbacks:
            self._rollbacks[witness.id] = 1
            self.rollback_count += 1
        return self.rollback_count

    def promote_once(self, outcome) -> bool:
        """Promotion is reserved to a verified outcome and happens at most once.

        An uncertain rule (REJECTED_REVOKED/UNKNOWN) or a NO_RULE outcome can
        never be promoted, whatever the replay count.
        """
        if not isinstance(outcome, ResolutionOutcome) or outcome.status != VALID:
            return False
        if outcome.id in self._promoted:
            return False
        self._promoted.add(outcome.id)
        self.promote_count += 1
        return True
