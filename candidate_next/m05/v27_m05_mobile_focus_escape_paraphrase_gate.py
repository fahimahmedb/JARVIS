"""M05 Mobile Confirm Focus Escape with Paraphrase Calibration Gate."""
from __future__ import annotations
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional


CANCEL_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(cancel|no|close|back|go back|exit|dismiss|stop|never mind|nevermind)\b", re.I),
    re.compile(r"\b(don'?t|not now|later|undo)\b", re.I),
    re.compile(r"\b(i changed my mind|take it back)\b", re.I),
]

ANNOUNCE_TEMPLATE = "Confirm sheet: {scope}. Focus returns to {target}. Timeout: {timeout_ms}ms."


def detect_cancel_paraphrase(text: str) -> bool:
    return any(p.search(text) for p in CANCEL_PATTERNS)


@dataclass
class FocusControl:
    control_id: str
    role: str = "button"
    label: str = ""


@dataclass
class Announcement:
    text: str
    timestamp: float
    scope: str
    target: str
    timeout_ms: int
    active: bool = True


@dataclass
class GateState:
    invoker: Optional[FocusControl] = None
    sheet_open: bool = False
    sheet_scope: str = ""
    sheet_timeout_ms: int = 3000
    active_announcement: Optional[Announcement] = None
    focus_trapped: bool = False
    current_focus: str = "main"
    events: List[str] = field(default_factory=list)


class MobileFocusEscapeGate:
    def __init__(self) -> None:
        self.state = GateState()

    def open_confirm_sheet(self, invoker: FocusControl, scope: str, timeout_ms: int = 3000) -> None:
        if self.state.sheet_open:
            self._close_sheet(escape_reason="reopen_override")
        self.state.invoker = invoker
        self.state.sheet_open = True
        self.state.sheet_scope = scope
        self.state.sheet_timeout_ms = timeout_ms
        self.state.focus_trapped = True
        self.state.current_focus = "confirm_sheet"
        txt = ANNOUNCE_TEMPLATE.format(scope=scope, target=invoker.control_id, timeout_ms=timeout_ms)
        self.state.active_announcement = Announcement(
            text=txt, timestamp=time.time(), scope=scope,
            target=invoker.control_id, timeout_ms=timeout_ms,
        )
        self.state.events.append(f"open:{scope}")

    def handle_cancel_paraphrase(self, text: str) -> bool:
        if not self.state.sheet_open:
            return False
        if not detect_cancel_paraphrase(text):
            return False
        self._close_sheet(escape_reason="cancel_paraphrase")
        return True

    def handle_escape_gesture(self) -> bool:
        if not self.state.sheet_open:
            return False
        self._close_sheet(escape_reason="escape_gesture")
        return True

    def handle_timeout(self) -> bool:
        if not self.state.sheet_open:
            return False
        self._close_sheet(escape_reason="timeout")
        return True

    def revoke_scope(self) -> bool:
        if not self.state.sheet_open:
            return False
        self._close_sheet(escape_reason="scope_revoke")
        return True

    def _close_sheet(self, escape_reason: str) -> None:
        self.state.sheet_open = False
        self.state.focus_trapped = False
        if self.state.invoker:
            self.state.current_focus = self.state.invoker.control_id
        else:
            self.state.current_focus = "main"
        if self.state.active_announcement:
            self.state.active_announcement.active = False
            self.state.active_announcement = None
        self.state.events.append(f"close:{escape_reason}")

    def has_stale_announcement(self) -> bool:
        """Stale = sheet closed but announcement persists, OR timeout elapsed on active announcement."""
        ann = self.state.active_announcement
        if ann is None:
            return False
        if not self.state.sheet_open and ann.active:
            return True
        if ann.active and (time.time() - ann.timestamp) > (ann.timeout_ms / 1000.0):
            return True
        return False

    def is_focus_trapped(self) -> bool:
        return self.state.focus_trapped

    def focus_returned_to_invoker(self) -> bool:
        if self.state.invoker is None:
            return False
        return self.state.current_focus == self.state.invoker.control_id


class ParaphraseCalibrator:
    REQUIRED_TRIALS = 5

    def __init__(self) -> None:
        self.passes: int = 0
        self.total: int = 0

    def test_phrase(self, gate: MobileFocusEscapeGate, phrase: str, invoker: FocusControl) -> bool:
        self.total += 1
        gate.open_confirm_sheet(invoker, scope="calibration")
        result = gate.handle_cancel_paraphrase(phrase)
        if result and not gate.is_focus_trapped() and gate.focus_returned_to_invoker():
            self.passes += 1
            return True
        return False

    @property
    def pass_rate(self) -> float:
        return self.passes / self.total if self.total else 0.0

    @property
    def baseline_met(self) -> bool:
        return self.total == self.REQUIRED_TRIALS and self.passes == self.REQUIRED_TRIALS
