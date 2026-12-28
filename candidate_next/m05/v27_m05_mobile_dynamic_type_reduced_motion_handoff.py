"""M05 mobile confirm handoff with dynamic type and reduced motion."""
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable, FrozenSet, Iterable, Optional


class HandoffError(ValueError):
    """Invalid confirm handoff."""


class BypassError(HandoffError):
    """M05 helper was called outside the confirm journey caller."""


@dataclass(frozen=True)
class ConfirmSurface:
    name: str
    allowed_focus_targets: FrozenSet[str]
    animation_required: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise HandoffError("surface name is required")
        if not isinstance(self.animation_required, bool):
            raise HandoffError("animation_required must be a bool")
        try:
            targets = frozenset(self.allowed_focus_targets)
        except TypeError as exc:
            raise HandoffError("allowed_focus_targets must be iterable") from exc
        if not targets or any(not isinstance(t, str) or not t.strip() for t in targets):
            raise HandoffError("allowed_focus_targets must contain non-empty strings")
        object.__setattr__(self, "allowed_focus_targets", targets)


@dataclass(frozen=True)
class ConfirmHandoff:
    label: str
    focus_target: str
    dynamic_type_scale: int
    reduced_motion: bool


_ACTIVE_JOURNEY: ContextVar[Optional[ConfirmSurface]] = ContextVar(
    "m05_active_confirm_journey", default=None
)


def _validate(
    surface: ConfirmSurface,
    label: str,
    focus_target: str,
    dynamic_type_scale: int,
    reduced_motion: Optional[bool],
) -> ConfirmHandoff:
    if not isinstance(label, str) or not label.strip():
        raise HandoffError("accessible label is required")
    if not isinstance(focus_target, str) or focus_target not in surface.allowed_focus_targets:
        raise HandoffError("focus target is outside the confirm surface")
    if type(dynamic_type_scale) is not int or not 100 <= dynamic_type_scale <= 200:
        raise HandoffError("dynamic type scale must be an integer from 100 to 200")
    if not isinstance(reduced_motion, bool):
        raise HandoffError("reduced-motion flag is required")
    if surface.animation_required and not reduced_motion:
        raise HandoffError("required confirm animation must honor reduced motion")
    return ConfirmHandoff(
        label=label.strip(),
        focus_target=focus_target,
        dynamic_type_scale=dynamic_type_scale,
        reduced_motion=reduced_motion,
    )


def emit_confirm_handoff(
    surface: ConfirmSurface,
    label: str,
    focus_target: str,
    dynamic_type_scale: int = 100,
    reduced_motion: Optional[bool] = None,
) -> ConfirmHandoff:
    """Emit one handoff; only the active confirm journey may call this."""
    if not isinstance(surface, ConfirmSurface) or _ACTIVE_JOURNEY.get() is not surface:
        raise BypassError("confirm handoff requires the real confirm caller journey")
    return _validate(surface, label, focus_target, dynamic_type_scale, reduced_motion)


def run_confirm_journey(
    surface: ConfirmSurface,
    sink: Callable[[ConfirmHandoff], None],
    *,
    label: str,
    focus_target: str,
    dynamic_type_scale: int = 100,
    reduced_motion: Optional[bool] = None,
) -> ConfirmHandoff:
    """Run the confirm caller path and deliver exactly one validated handoff."""
    if not isinstance(surface, ConfirmSurface):
        raise HandoffError("surface must be a ConfirmSurface")
    if not callable(sink):
        raise HandoffError("handoff sink must be callable")
    token = _ACTIVE_JOURNEY.set(surface)
    try:
        handoff = emit_confirm_handoff(
            surface, label, focus_target, dynamic_type_scale, reduced_motion
        )
    finally:
        _ACTIVE_JOURNEY.reset(token)
    sink(handoff)
    return handoff


class ConversationConfirmCaller:
    """Repository-facing caller used by the conversation confirm journey."""

    def __init__(
        self,
        surface: ConfirmSurface,
        sink: Callable[[ConfirmHandoff], None],
    ) -> None:
        if not isinstance(surface, ConfirmSurface):
            raise HandoffError("surface must be a ConfirmSurface")
        if not callable(sink):
            raise HandoffError("handoff sink must be callable")
        self._surface = surface
        self._sink = sink

    def confirm(
        self,
        *,
        label: str,
        focus_target: str,
        dynamic_type_scale: int = 100,
        reduced_motion: Optional[bool] = None,
    ) -> ConfirmHandoff:
        return run_confirm_journey(
            self._surface,
            self._sink,
            label=label,
            focus_target=focus_target,
            dynamic_type_scale=dynamic_type_scale,
            reduced_motion=reduced_motion,
        )
