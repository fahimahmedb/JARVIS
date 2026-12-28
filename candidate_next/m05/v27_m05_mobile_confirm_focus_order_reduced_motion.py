"""M05 mobile confirm screen-reader focus order and reduced-motion receipt.

Models a mobile confirmation dialog with ARIA scope-boundary enforcement
and media-query-driven reduced-motion preference for screen-reader journeys.

Reduced-motion semantics:
- prefers_reduced_motion=True AND animations_used=True → "reduced_motion_ignored"
- prefers_reduced_motion=True AND animations_used=False → success (honored)
- prefers_reduced_motion=False → animations allowed, success
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, FrozenSet


@dataclass
class MediaQueryEnvironment:
    """Simulates browser MediaQueryList for prefers-reduced-motion."""

    prefers_reduced_motion: bool = False
    source: str = "media-query"

    @classmethod
    def from_string(cls, value: str) -> "MediaQueryEnvironment":
        if value not in ("reduce", "no-preference"):
            raise ValueError(f"Invalid prefers-reduced-motion value: {value!r}")
        return cls(prefers_reduced_motion=(value == "reduce"))


@dataclass
class FocusableControl:
    control_id: str
    belongs_to: str
    aria_label: str = ""


@dataclass
class ConfirmationReceipt:
    focus_order: List[str] = field(default_factory=list)
    reduced_motion: bool = False
    reduced_motion_source: str = ""
    status: str = "pending"
    boundary_reason: Optional[str] = None
    modal_id: str = ""

    @property
    def is_success(self) -> bool:
        return self.status == "success" and self.boundary_reason is None


class MobileConfirmDialog:
    """A mobile confirmation modal with ARIA scope and registered controls."""

    def __init__(self, modal_id: str, controls: List[FocusableControl]):
        if not modal_id or not isinstance(modal_id, str):
            raise ValueError("modal_id must be a non-empty string")
        self.modal_id = modal_id
        self._controls: Dict[str, FocusableControl] = {}
        for c in controls:
            self._controls[c.control_id] = c

    @property
    def valid_controls(self) -> FrozenSet[str]:
        return frozenset(self._controls.keys())

    def is_within_scope(self, control_id: str) -> bool:
        ctrl = self._controls.get(control_id)
        return ctrl is not None and ctrl.belongs_to == self.modal_id

    def contains_control(self, control_id: str) -> bool:
        return control_id in self._controls


class ConfirmJourney:
    """Executes a confirmation journey, producing a receipt."""

    def __init__(
        self,
        dialog: MobileConfirmDialog,
        mq_env: MediaQueryEnvironment,
        animations_used: bool = False,
    ):
        self.dialog = dialog
        self.mq_env = mq_env
        self.animations_used = animations_used

    def run(self, focus_order: List[str]) -> ConfirmationReceipt:
        receipt = ConfirmationReceipt(
            focus_order=list(focus_order),
            reduced_motion=self.mq_env.prefers_reduced_motion,
            reduced_motion_source=self.mq_env.source,
            modal_id=self.dialog.modal_id,
        )

        if "cancel" not in focus_order:
            receipt.status = "refused"
            receipt.boundary_reason = "focus_order_skips_cancel"
            return receipt

        for ctrl_id in focus_order:
            if not self.dialog.is_within_scope(ctrl_id):
                receipt.status = "refused"
                receipt.boundary_reason = "focus_escapes_modal"
                return receipt

        if self.mq_env.prefers_reduced_motion and self.animations_used:
            receipt.status = "refused"
            receipt.boundary_reason = "reduced_motion_ignored"
            return receipt

        receipt.status = "success"
        return receipt


def run_confirmation(
    modal_id: str,
    controls: List[FocusableControl],
    focus_order: List[str],
    mq_env: MediaQueryEnvironment,
    animations_used: bool = False,
) -> ConfirmationReceipt:
    """Entry point for M05 mobile confirmation journey (PRODUCT:F05)."""
    dialog = MobileConfirmDialog(modal_id=modal_id, controls=controls)
    return ConfirmJourney(
        dialog=dialog, mq_env=mq_env, animations_used=animations_used
    ).run(focus_order)
