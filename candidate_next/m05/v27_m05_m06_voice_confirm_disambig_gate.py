"""M05 Voice Confirm Disambiguation Gate for Mobile Voice Control (F05/F06)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, List, Optional


class GateState(Enum):
    IDLE = auto()
    DISAMBIGUATING = auto()
    FOCUSED = auto()


@dataclass
class PendingAction:
    action_id: str
    label: str
    dispatched: bool = False
    cancelled: bool = False


class ConfirmDispatchError(Exception):
    pass


@dataclass
class GateResult:
    dispatched: List[PendingAction] = field(default_factory=list)
    cancelled: List[PendingAction] = field(default_factory=list)
    prompt: Optional[str] = None
    focus_index: int = -1


class VoiceConfirmDisambigGate:
    def __init__(self, dispatch_fn: Optional[Callable[[PendingAction], None]] = None) -> None:
        self._pending: List[PendingAction] = []
        self._state: GateState = GateState.IDLE
        self._focus: int = -1
        self._total_dispatches: int = 0
        self._dispatch_fn = dispatch_fn

    @property
    def state(self) -> GateState:
        return self._state

    @property
    def pending(self) -> List[PendingAction]:
        return [a for a in self._pending if not a.dispatched and not a.cancelled]

    @property
    def focus_index(self) -> int:
        return self._focus

    @property
    def total_dispatches(self) -> int:
        return self._total_dispatches

    def add_pending(self, action_id: str, label: str) -> None:
        self._pending.append(PendingAction(action_id=action_id, label=label))

    def handle_voice_command(self, utterance: str) -> GateResult:
        return self.receive(utterance)

    def _build_prompt(self) -> str:
        labels = ", ".join(a.label for a in self.pending)
        return f"Disambiguate: [{labels}]"

    def _undispatched_indices(self) -> List[int]:
        return [i for i, a in enumerate(self._pending) if not a.dispatched and not a.cancelled]

    def _cancel_focused(self, result: GateResult) -> None:
        if 0 <= self._focus < len(self._pending):
            action = self._pending[self._focus]
            if not action.dispatched and not action.cancelled:
                action.cancelled = True
                result.cancelled.append(action)
        remaining = self._undispatched_indices()
        if not remaining:
            self._state = GateState.IDLE
            self._focus = -1
        else:
            self._focus = remaining[0]
            if self._state != GateState.DISAMBIGUATING:
                self._state = GateState.FOCUSED

    def receive(self, utterance: str) -> GateResult:
        result = GateResult()
        u = utterance.strip().lower()

        if self._state == GateState.IDLE:
            if u == "confirm" and len(self.pending) > 1:
                self._state = GateState.DISAMBIGUATING
                indices = self._undispatched_indices()
                self._focus = indices[0] if indices else -1
                result.prompt = self._build_prompt()
                result.focus_index = self._focus
            elif u == "confirm" and len(self.pending) == 1:
                indices = self._undispatched_indices()
                self._dispatch(self._pending[indices[0]], result)
                self._cleanup_after_dispatch(indices[0])
            return result

        if self._state == GateState.DISAMBIGUATING:
            if u == "confirm":
                result.focus_index = self._focus
                result.prompt = self._build_prompt()
                return result
            if u == "cancel":
                self._state = GateState.IDLE
                self._focus = -1
                return result
            if u == "timeout":
                self._cancel_focused(result)
                return result
            sel = self._parse_selection(u)
            if sel is not None:
                self._select_or_dispatch(sel, result)
            return result

        if self._state == GateState.FOCUSED:
            if u in ("cancel", "timeout"):
                self._cancel_focused(result)
                return result
            if u == "confirm":
                indices = self._undispatched_indices()
                if len(indices) == 1:
                    self._dispatch(self._pending[indices[0]], result)
                    self._cleanup_after_dispatch(indices[0])
                elif len(indices) > 1:
                    self._state = GateState.DISAMBIGUATING
                    self._focus = indices[0]
                    result.prompt = self._build_prompt()
                    result.focus_index = self._focus
                return result
            sel = self._parse_selection(u)
            if sel is not None:
                self._select_or_dispatch(sel, result)
            return result

        return result

    def _select_or_dispatch(self, absolute_index: int, result: GateResult) -> None:
        if not (0 <= absolute_index < len(self._pending)):
            return
        action = self._pending[absolute_index]
        if action.cancelled:
            return
        if action.dispatched:
            raise ConfirmDispatchError(f"Duplicate dispatch: {action.action_id}")
        self._state = GateState.FOCUSED
        self._focus = absolute_index
        result.focus_index = absolute_index
        self._dispatch(action, result)
        self._cleanup_after_dispatch(absolute_index)

    def _parse_selection(self, u: str) -> Optional[int]:
        if u.startswith("confirm_"):
            try:
                return int(u.replace("confirm_", "", 1)) - 1
            except ValueError:
                return None
        if u in ("1", "2", "3", "4", "5"):
            return int(u) - 1
        return None

    def _dispatch(self, action: PendingAction, result: GateResult) -> None:
        if action.dispatched:
            raise ConfirmDispatchError(f"Duplicate dispatch: {action.action_id}")
        action.dispatched = True
        self._total_dispatches += 1
        result.dispatched.append(action)
        if self._dispatch_fn:
            self._dispatch_fn(action)

    def _cleanup_after_dispatch(self, dispatched_idx: int) -> None:
        remaining = self._undispatched_indices()
        if not remaining:
            self._state = GateState.IDLE
            self._focus = -1
        else:
            after = [i for i in remaining if i > dispatched_idx]
            self._focus = after[0] if after else remaining[0]
