"""Mobile confirm back-dismissal focus restore gate.

Wired to the cockpit confirmation turn binding gate (F02). Handles
back-navigation during a pending mobile confirmation:
- Cancels the pending turn without commit and restores focus.
- Emits one accessible cancellation announcement.
- Back after commit is a no-op (no rollback, no dialog re-open).
- Idempotent: repeated back events announce cancellation exactly once.
"""
from __future__ import annotations
import hashlib, json, re, sys, pathlib
from enum import Enum
from typing import Any, Mapping, Optional

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_cockpit_confirmation_turn_binding_gate import (
    ConfirmationBindingRefusal,
    build_action_request,
    confirm_for_request,
    check_binding,
    require_confirmation,
    require_action_request,
    canonical,
    sha,
)


class BackDismissalState(Enum):
    IDLE = "idle"
    PENDING = "pending"
    COMMITTED = "committed"
    DISMISSED = "dismissed"


class BackDismissalError(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def _validate_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise BackDismissalError("ID_INVALID", f"{label}={repr(value)[:40]}")
    return value


class MobileConfirmBackDismissalGate:
    """State machine governing back-dismissal, wired to cockpit binding gate."""

    def __init__(self, conversation_id: str, turn_id: str, trigger_id: str) -> None:
        self.conversation_id = _validate_id(conversation_id, "conversation")
        self.turn_id = _validate_id(turn_id, "turn")
        self.trigger_id = _validate_id(trigger_id, "trigger")
        self.state: BackDismissalState = BackDismissalState.IDLE
        self.focus_target: Optional[str] = trigger_id
        self.announcements: list[str] = []
        self._cancellation_announced: bool = False
        self._request: Optional[dict] = None
        self._confirmation: Optional[dict] = None

    def open_confirmation(self, action: str, action_id: str, paraphrase: str) -> dict:
        """Open a pending confirmation by binding a real action request via cockpit gate."""
        if self.state != BackDismissalState.IDLE:
            raise BackDismissalError("OPEN_INVALID_STATE", self.state.value)
        self._request = build_action_request(
            action,
            conversation=self.conversation_id,
            turn=self.turn_id,
            action_id=action_id,
            paraphrase=paraphrase,
        )
        self.state = BackDismissalState.PENDING
        self.focus_target = None
        return self._request

    def commit(self, confirmation_id: str) -> dict:
        """Seal confirmation via cockpit gate and validate binding."""
        if self.state != BackDismissalState.PENDING:
            raise BackDismissalError("COMMIT_INVALID_STATE", self.state.value)
        assert self._request is not None
        self._confirmation = confirm_for_request(self._request, confirmation_id)
        verdict = check_binding(self._request, self._confirmation)
        if verdict["verdict"] != "BOUND":
            raise BackDismissalError("BINDING_FAILED", verdict.get("reason", "unknown"))
        self.state = BackDismissalState.COMMITTED
        self.focus_target = self.trigger_id
        return verdict

    def back_dismissal(self) -> dict[str, Any]:
        """Handle a back-navigation event. Idempotent after dismiss or commit."""
        if self.state in (BackDismissalState.COMMITTED, BackDismissalState.DISMISSED):
            return {"action": "noop", "focus_restored": False, "announcement": None, "state": self.state.value}
        if self.state != BackDismissalState.PENDING:
            raise BackDismissalError("DISMISS_INVALID_STATE", self.state.value)
        self.state = BackDismissalState.DISMISSED
        self.focus_target = self.trigger_id
        if not self._cancellation_announced:
            self._cancellation_announced = True
            announcement = f"Confirmation cancelled for turn {self.turn_id}. Focus returned to trigger {self.trigger_id}."
            self.announcements.append(announcement)
            return {"action": "dismiss", "focus_restored": True, "announcement": announcement, "state": self.state.value}
        return {"action": "noop", "focus_restored": False, "announcement": None, "state": self.state.value}

    def report(self) -> dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            "trigger_id": self.trigger_id,
            "state": self.state.value,
            "focus_target": self.focus_target,
            "cancellation_announced": self._cancellation_announced,
            "announcement_count": len(self.announcements),
            "has_request": self._request is not None,
            "has_confirmation": self._confirmation is not None,
        }
