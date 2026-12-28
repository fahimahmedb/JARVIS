"""M05 mobile swipe-cancel focus gate."""
from __future__ import annotations
from typing import Any, Dict, List, Optional

from v27_m05_cockpit_confirmation_turn_binding_gate import (
    ConfirmationBindingRefusal,
    require_action_request,
    confirm_for_request,
    require_confirmation,
    canonical as cockpit_canonical,
    sha as cockpit_sha,
)


class SwipeCancelRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


class SwipeCancelGate:
    CLOSED = 'CLOSED'
    PENDING = 'PENDING'
    CANCELLED = 'CANCELLED'

    def __init__(self) -> None:
        self._state: str = self.CLOSED
        self._trigger_id: Optional[str] = None
        self._pending_request: Optional[dict] = None
        self._events: List[dict] = []
        self._focus: str = 'body'
        self._screen_reader: str = ''
        self._commit_receipts: List[dict] = []
        self._sealed_confirmation: Optional[dict] = None

    @property
    def state(self) -> str:
        return self._state

    @property
    def focus(self) -> str:
        return self._focus

    @property
    def screen_reader(self) -> str:
        return self._screen_reader

    @property
    def commit_receipts(self) -> List[dict]:
        return list(self._commit_receipts)

    @property
    def events(self) -> List[dict]:
        return list(self._events)

    @property
    def sealed_confirmation(self) -> Optional[dict]:
        return self._sealed_confirmation

    def open_sheet(self, trigger_id: str, request: dict) -> None:
        if not isinstance(trigger_id, str) or not trigger_id.strip():
            raise SwipeCancelRefusal('TRIGGER_ID_REQUIRED')
        if self._state != self.CLOSED:
            raise SwipeCancelRefusal('ALREADY_OPEN', self._state)
        self._pending_request = require_action_request(request)
        self._trigger_id = trigger_id.strip()
        self._state = self.PENDING
        self._focus = 'confirm-sheet'
        self._screen_reader = ''
        self._events.append({'type': 'sheet_opened', 'trigger_id': self._trigger_id})

    def swipe_dismiss(self) -> dict:
        if self._state != self.PENDING:
            raise SwipeCancelRefusal('NO_PENDING_CONFIRM', self._state)
        trigger = self._trigger_id
        self._state = self.CANCELLED
        self._focus = trigger
        self._screen_reader = 'cancelled'
        self._pending_request = None
        event = {'type': 'swipe_cancel', 'trigger_id': trigger}
        self._events.append(event)
        return event

    def back_gesture(self) -> dict:
        if self._state != self.PENDING:
            raise SwipeCancelRefusal('NO_PENDING_CONFIRM', self._state)
        return self.swipe_dismiss()

    def confirm(self, confirmation_id: str) -> dict:
        if self._state != self.PENDING:
            raise SwipeCancelRefusal('NO_PENDING_CONFIRM', self._state)
        if not isinstance(confirmation_id, str) or not confirmation_id.strip():
            raise SwipeCancelRefusal('CONFIRMATION_ID_REQUIRED')
        sealed = confirm_for_request(self._pending_request, confirmation_id.strip())
        require_confirmation(sealed)
        self._sealed_confirmation = sealed
        trigger = self._trigger_id
        receipt = {
            'type': 'commit',
            'confirmation': sealed,
            'receipt_id': cockpit_sha(cockpit_canonical(sealed))[:16],
        }
        self._commit_receipts.append(receipt)
        self._events.append({'type': 'confirmed', 'trigger_id': trigger})
        self._focus = trigger
        self._screen_reader = 'confirmed'
        self._state = self.CLOSED
        self._pending_request = None
        return receipt

    def reset(self) -> None:
        if self._state != self.CANCELLED:
            raise SwipeCancelRefusal('NOT_CANCELLED', self._state)
        self._state = self.CLOSED
        self._trigger_id = None
        self._pending_request = None
        self._sealed_confirmation = None
        self._events.clear()
        self._commit_receipts.clear()
        self._focus = 'body'
        self._screen_reader = ''


def swipe_cancel(trigger_id: str, request: dict, *, back_gesture: bool = False) -> dict:
    gate = SwipeCancelGate()
    gate.open_sheet(trigger_id, request)
    if back_gesture:
        gate.back_gesture()
    else:
        gate.swipe_dismiss()
    return {
        'event': gate.events[-1],
        'focus': gate.focus,
        'screen_reader': gate.screen_reader,
        'commit_receipts': gate.commit_receipts,
        'state': gate.state,
        'sealed_confirmation': gate.sealed_confirmation,
    }


def confirm_sheet(trigger_id: str, request: dict, confirmation_id: str) -> dict:
    gate = SwipeCancelGate()
    gate.open_sheet(trigger_id, request)
    receipt = gate.confirm(confirmation_id)
    return {
        'event': gate.events[-1],
        'focus': gate.focus,
        'screen_reader': gate.screen_reader,
        'commit_receipts': gate.commit_receipts,
        'state': gate.state,
        'sealed_confirmation': gate.sealed_confirmation,
    }
