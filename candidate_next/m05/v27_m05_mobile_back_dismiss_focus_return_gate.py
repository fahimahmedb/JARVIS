"""Mobile back-dismiss focus-return gate for confirmation sheets."""
from __future__ import annotations
import hashlib, json
from typing import Any, Mapping, Optional

_SCHEMA = "jarvis.m05.back_dismiss.v1"
_RECEIPT_SCHEMA = "jarvis.m05.dismissal_receipt.v1"

class BackDismissRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail

def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

class ConfirmationSheetState:
    """Mutable state for one active confirmation sheet."""
    def __init__(self, turn_id: str, trigger_id: str, action_id: str) -> None:
        self.turn_id = turn_id
        self.trigger_id = trigger_id
        self.action_id = action_id
        self.pending: bool = True
        self.focus_on_sheet: bool = True

class BackDismissGate:
    """Handles back gestures on confirmation sheets, returning focus to trigger."""
    def __init__(self) -> None:
        self._active_sheet: Optional[ConfirmationSheetState] = None
        self._receipts: list[dict] = []
        self._focus_target: Optional[str] = None

    @property
    def active_sheet(self) -> Optional[ConfirmationSheetState]:
        return self._active_sheet

    @property
    def receipts(self) -> list[dict]:
        return list(self._receipts)

    @property
    def focus_target(self) -> Optional[str]:
        return self._focus_target

    def open_confirmation(self, turn_id: str, trigger_id: str, action_id: str) -> None:
        if not isinstance(turn_id, str) or not turn_id:
            raise BackDismissRefusal("INVALID_TURN_ID", repr(turn_id)[:64])
        if not isinstance(trigger_id, str) or not trigger_id:
            raise BackDismissRefusal("INVALID_TRIGGER_ID", repr(trigger_id)[:64])
        if not isinstance(action_id, str) or not action_id:
            raise BackDismissRefusal("INVALID_ACTION_ID", repr(action_id)[:64])
        self._active_sheet = ConfirmationSheetState(turn_id, trigger_id, action_id)
        self._focus_target = trigger_id  # sheet steals focus but trigger is origin

    def handle_back(self) -> Optional[dict]:
        if self._active_sheet is None:
            return None
        sheet = self._active_sheet
        sheet.pending = False
        sheet.focus_on_sheet = False
        self._focus_target = sheet.trigger_id
        receipt = {
            "schema": _RECEIPT_SCHEMA,
            "turn_id": sheet.turn_id,
            "action_id": sheet.action_id,
            "trigger_id": sheet.trigger_id,
            "dismissed": True,
            "confirmed": False,
            "pending": False,
        }
        receipt["receipt_sha256"] = sha(canonical(receipt))
        self._receipts.append(receipt)
        self._active_sheet = None
        return dict(receipt)

    def handle_back_with_event(self, event: Mapping[str, Any]) -> Optional[dict]:
        if not isinstance(event, Mapping):
            raise BackDismissRefusal("EVENT_NOT_MAPPING", type(event).__name__)
        if event.get("gesture") != "system_back":
            return None
        return self.handle_back()

    def reset(self) -> None:
        self._active_sheet = None
        self._receipts.clear()
        self._focus_target = None

def gate_back_dismiss(gate: BackDismissGate, event: Mapping[str, Any]) -> Optional[dict]:
    """Module-level convenience entry point."""
    return gate.handle_back_with_event(event)
