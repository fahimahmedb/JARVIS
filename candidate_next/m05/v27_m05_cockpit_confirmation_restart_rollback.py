"""Cockpit confirmation restart rollback and idempotent replay (M05 / F05).

Stdlib-only. Pure in-memory engine; no network, no external effects.
"""
from __future__ import annotations

import copy

BLOCKED_MARKER = "recovery_required"


class ConfirmationRefused(Exception):
    """Raised when a confirmation id is unknown, expired, mismatched or blocked."""


class CockpitConfirmationEngine:
    """Confirmation lifecycle: register -> confirm (once) -> replay (idempotent).

    ``action(state, payload) -> new_state`` is the downstream cockpit action.
    Any exception from ``action`` triggers rollback to the prior state and a
    receipt. If rollback itself fails, a recovery marker is set and every
    further confirmation is blocked.
    """

    def __init__(self, action, initial_state=None, rollback_hook=None):
        self._action = action
        self._rollback_hook = rollback_hook or (lambda s: copy.deepcopy(s))
        self.state = copy.deepcopy(initial_state or {})
        self._pending = {}
        self._receipts = {}
        self.recovery_marker = None

    # ---- restart support -------------------------------------------------
    def snapshot(self):
        return {
            "state": copy.deepcopy(self.state),
            "pending": copy.deepcopy(self._pending),
            "receipts": copy.deepcopy(self._receipts),
            "recovery_marker": self.recovery_marker,
        }

    @classmethod
    def restore(cls, action, snap, rollback_hook=None):
        eng = cls(action, snap["state"], rollback_hook=rollback_hook)
        eng._pending = copy.deepcopy(snap["pending"])
        eng._receipts = copy.deepcopy(snap["receipts"])
        eng.recovery_marker = snap.get("recovery_marker")
        return eng

    # ---- lifecycle -------------------------------------------------------
    def register(self, confirm_id, payload, expires_at, now):
        if self.recovery_marker is not None:
            raise ConfirmationRefused("blocked: recovery marker present")
        if confirm_id in self._receipts:
            raise ConfirmationRefused("duplicate confirmation id")
        if expires_at <= now:
            raise ConfirmationRefused("confirmation expired at registration")
        self._pending[confirm_id] = {
            "payload": copy.deepcopy(payload),
            "expires_at": expires_at,
        }
        return confirm_id

    def confirm(self, confirm_id, now, payload=None):
        if confirm_id in self._receipts:
            return copy.deepcopy(self._receipts[confirm_id])
        if self.recovery_marker is not None:
            raise ConfirmationRefused("blocked: recovery marker present")
        rec = self._pending.get(confirm_id)
        if rec is None:
            raise ConfirmationRefused("unknown confirmation id")
        if payload is not None and payload != rec["payload"]:
            raise ConfirmationRefused("payload mismatch")
        if now >= rec["expires_at"]:
            raise ConfirmationRefused("confirmation expired")
        before = copy.deepcopy(self.state)
        try:
            new_state = self._action(copy.deepcopy(self.state), copy.deepcopy(rec["payload"]))
            if not isinstance(new_state, dict):
                raise ValueError("action must return a dict state")
            self.state = new_state
        except Exception as exc:  # downstream failure -> rollback
            restored = self._restore(before)
            receipt = {
                "confirm_id": confirm_id,
                "status": "rolled_back" if restored else "rollback_failed",
                "error": str(exc),
                "state": copy.deepcopy(self.state),
            }
            if not restored:
                self.recovery_marker = BLOCKED_MARKER
                receipt["recovery_marker"] = BLOCKED_MARKER
            self._receipts[confirm_id] = receipt
            self._pending.pop(confirm_id, None)
            return copy.deepcopy(receipt)
        receipt = {
            "confirm_id": confirm_id,
            "status": "applied",
            "state": copy.deepcopy(self.state),
        }
        self._receipts[confirm_id] = receipt
        self._pending.pop(confirm_id, None)
        return copy.deepcopy(receipt)

    def _restore(self, before):
        try:
            restored = self._rollback_hook(copy.deepcopy(before))
            if not isinstance(restored, dict) or restored != before:
                raise ValueError("rollback state mismatch")
            self.state = restored
            return True
        except Exception:
            return False


def handoff_from_chat(chat_message, confirm_id, expires_at, now):
    """Build the conversation -> cockpit confirmation envelope.

    Mirrors the confirm.py intake shape: confirmation_id + payload + expiry.
    """
    if not confirm_id or expires_at <= now:
        raise ConfirmationRefused("invalid or expired confirmation handoff")
    return {
        "confirmation_id": confirm_id,
        "payload": {"message": chat_message},
        "expires_at": expires_at,
        "created_at": now,
    }


def register_handoff(engine, envelope, now):
    """Register a handoff envelope on an engine; idempotent for same id."""
    if envelope["confirmation_id"] in engine._receipts:
        return envelope["confirmation_id"]
    return engine.register(
        envelope["confirmation_id"],
        envelope["payload"],
        envelope["expires_at"],
        now,
    )
