"""M02 refusal calibration -> M06 focus restore gate (pure, stdlib-only)."""

from collections.abc import Mapping
from dataclasses import dataclass, asdict

_MISSING = object()
_REFUSAL_WORDS = frozenset({"refuse", "refused", "refusal", "block", "blocked", "abort", "aborted"})


@dataclass(frozen=True)
class FocusRestoreOutcome:
    refused: bool
    restored: bool
    target: str | None
    focus: str | None
    reason: str
    confirm_receipt: None = None

    def as_dict(self) -> dict:
        return asdict(self)


def _field(result, name):
    if isinstance(result, Mapping):
        return result.get(name, _MISSING)
    return getattr(result, name, _MISSING)


def _as_refusal_flag(value) -> bool:
    if value is _MISSING or value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1", "refused", "refuse"}
    return bool(value)


def is_refusal(result) -> bool:
    """Accept M02 mapping/object refusal results, including calibration aliases."""
    for name in ("refused", "is_refused", "is_refusal", "refusal"):
        if _as_refusal_flag(_field(result, name)):
            return True
    for name in ("decision", "action", "status", "verdict", "calibration", "outcome"):
        value = _field(result, name)
        if isinstance(value, str) and value.strip().lower() in _REFUSAL_WORDS:
            return True
    return False


def _requested_target(result) -> str | None:
    values = []
    for name in ("safe_focus_target", "safe_control", "focus_target", "restore_focus"):
        value = _field(result, name)
        if value is _MISSING or value is None:
            continue
        if isinstance(value, (list, tuple, set, frozenset, dict)):
            return None  # ambiguous
        if isinstance(value, str) and value.strip():
            values.append(value.strip())
        elif value is not None:
            return None
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None


class RefusalCalibrationFocusRestoreGate:
    """Restore focus to a safe control after an M02 refusal, never to confirm."""

    def __init__(self, focus_manager, safe_control="safe_default", confirm_control="confirm",
                 available_controls=None):
        if focus_manager is None:
            raise ValueError("focus_manager is required")
        if not isinstance(safe_control, str) or not safe_control.strip():
            raise ValueError("safe_control must be non-empty")
        if not isinstance(confirm_control, str) or not confirm_control.strip():
            raise ValueError("confirm_control must be non-empty")
        safe_control = safe_control.strip()
        confirm_control = confirm_control.strip()
        if safe_control == confirm_control:
            raise ValueError("safe_control must differ from confirm_control")
        self.focus_manager = focus_manager
        self.safe_control = safe_control
        self.confirm_control = confirm_control
        self.available_controls = (
            frozenset(str(x).strip() for x in available_controls if str(x).strip())
            if available_controls is not None else None
        )

    def _available(self, control: str) -> bool:
        if control == self.confirm_control:
            return False
        if self.available_controls is not None:
            return control in self.available_controls
        for name, expected in (("is_enabled", True), ("is_available", True),
                               ("has_control", True), ("is_disabled", False)):
            attr = getattr(self.focus_manager, name, None)
            if callable(attr):
                if bool(attr(control)) is not expected:
                    return False
        return True

    def _current_focus(self) -> str | None:
        for name in ("get_focus", "current_focus", "focused"):
            attr = getattr(self.focus_manager, name, _MISSING)
            if attr is _MISSING:
                continue
            value = attr() if callable(attr) else attr
            return value.strip() if isinstance(value, str) and value.strip() else None
        return None

    def _set_focus(self, target: str) -> bool:
        for name in ("set_focus", "focus"):
            attr = getattr(self.focus_manager, name, None)
            if callable(attr):
                attr(target)
                return True
        return False

    def handle(self, refusal_result) -> FocusRestoreOutcome:
        current = self._current_focus()
        if not is_refusal(refusal_result):
            return FocusRestoreOutcome(False, False, None, current, "not_refused")
        requested = _requested_target(refusal_result)
        if requested and requested != self.confirm_control and self._available(requested):
            target, reason = requested, "requested_safe_control"
        else:
            target = self.safe_control
            reason = "ambiguous_target_safe_default" if requested is None else "safe_default"
        if not self._available(target):
            return FocusRestoreOutcome(True, False, None, current, "safe_control_unavailable")
        if not self._set_focus(target):
            return FocusRestoreOutcome(True, False, None, current, "focus_manager_unsupported")
        focus = self._current_focus() or target
        return FocusRestoreOutcome(True, focus == target, target, focus, reason)


def gate_confirm_refusal(refusal_result, focus_manager, safe_control="safe_default",
                         confirm_control="confirm", available_controls=None):
    """Caller-facing adapter for M06 confirm UI consuming an M02 refusal result."""
    return RefusalCalibrationFocusRestoreGate(
        focus_manager, safe_control, confirm_control, available_controls
    ).handle(refusal_result)


restore_focus_after_refusal = gate_confirm_refusal
