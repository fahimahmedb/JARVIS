"""M05->M06 mobile keyboard focus escape and confirm-cancellation journey."""

import copy


class JourneyError(RuntimeError):
    """Base error for refused mobile journey actions."""


class FocusTargetError(JourneyError):
    """Raised when a required accessible focus target is missing."""


class StaleConfirmToken(JourneyError):
    """Raised when a confirm token is missing or no longer current."""


class MobileConfirmJourney:
    """Pure state machine for scan -> confirm focus -> Escape/confirm."""

    def __init__(self, scan_state, switch_id="scan-switch", confirm_id="confirm-action"):
        self._scan_state = copy.deepcopy(scan_state)
        self.switch_id = switch_id
        self.default_confirm_id = confirm_id
        self.focus_id = switch_id or None
        self.pending_token = None
        self.phase = "scanned"
        self.dispatch_count = 0
        self.aria_live = "Scan complete"
        self.error = ""
        self.focus_order = [switch_id] if switch_id else []
        self._seq = 0

    @property
    def scan_state(self):
        return copy.deepcopy(self._scan_state)

    def _refuse(self, error_cls, message):
        self.error = message
        self.aria_live = message
        raise error_cls(message)

    def focus_confirm(self, confirm_id=None):
        target = self.default_confirm_id if confirm_id is None else confirm_id
        if not target:
            self._refuse(FocusTargetError, "Confirm focus target is missing")
        # Refocusing while a confirm is pending issues a fresh token and makes
        # the previous token stale; only a dispatched journey cannot refocus.
        if self.phase not in ("scanned", "cancelled", "confirm_focus"):
            self._refuse(StaleConfirmToken, "Confirm is not available in current phase")
        self._seq += 1
        self.pending_token = f"{self.switch_id}>{target}:{self._seq}"
        self.focus_id = target
        self.phase = "confirm_focus"
        self.error = ""
        self.focus_order = [self.switch_id, target] if self.switch_id else [target]
        self.aria_live = (
            f"Confirm {target}. Press Enter to dispatch, Escape to cancel."
        )
        return self.pending_token

    def press_escape(self, token=None, return_focus=None):
        if self.phase != "confirm_focus" or self.pending_token is None:
            self._refuse(StaleConfirmToken, "No pending confirm to cancel")
        if token is not None and token != self.pending_token:
            self._refuse(StaleConfirmToken, "Stale confirm token refused")
        target = self.switch_id if return_focus is None else return_focus
        if not target:
            self._refuse(FocusTargetError, "Return focus target is missing")
        self.pending_token = None
        self.focus_id = target
        self.phase = "cancelled"
        self.error = ""
        self.focus_order = [target]
        self.aria_live = f"Cancelled without dispatch. Focus returned to {target}."
        return self.snapshot()

    def confirm(self, token):
        if self.phase != "confirm_focus" or self.pending_token is None:
            self._refuse(StaleConfirmToken, "No pending confirm to dispatch")
        if token != self.pending_token:
            self._refuse(StaleConfirmToken, "Stale confirm token refused")
        self.dispatch_count += 1
        self.pending_token = None
        self.phase = "dispatched"
        self.focus_id = self.switch_id or None
        self.error = ""
        self.focus_order = [self.switch_id] if self.switch_id else []
        self.aria_live = "Confirm dispatched."
        return self.snapshot()

    def accessible_focus_order(self):
        return list(self.focus_order)

    def snapshot(self):
        return {
            "scan_state": self.scan_state,
            "phase": self.phase,
            "focus_id": self.focus_id,
            "focus_order": list(self.focus_order),
            "pending_token": self.pending_token,
            "dispatch_count": self.dispatch_count,
            "aria_live": self.aria_live,
            "error": self.error,
        }


def drive_mobile_journey(scan_state, confirm_id="confirm-action",
                         switch_id="scan-switch", token=None):
    """Drive the standard scan -> confirm focus -> Escape cancellation journey."""
    journey = MobileConfirmJourney(scan_state, switch_id=switch_id,
                                   confirm_id=confirm_id)
    issued = journey.focus_confirm(confirm_id)
    journey.press_escape(token if token is not None else issued)
    return journey.snapshot()
