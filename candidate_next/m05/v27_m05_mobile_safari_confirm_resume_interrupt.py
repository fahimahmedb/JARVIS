"""M05 Mobile Safari confirm/resume interrupt handler.

Models the state machine for a mobile confirm dialog that must survive
page interruption (tab switch, reload) and require explicit user
confirmation exactly once before committing an action.

Integrates with deploy/conversation/chat.py confirm semantics and
deploy/web/mobile_confirm.js bridge patterns.
"""
import hashlib
import time


class InterruptedConfirmError(Exception):
    """Raised when state transitions are illegal."""


class DuplicateConfirmError(Exception):
    """Raised on double-tap / duplicate acknowledgement (Safari quirk)."""


class ConfirmStateMachine:
    """Tracks a single pending confirm across interruption boundaries."""

    IDLE = "idle"
    PENDING = "pending"
    INTERRUPTED = "interrupted"
    CONFIRMED = "confirmed"
    COMMITTED = "committed"

    def __init__(self):
        self._state = self.IDLE
        self._action_id = None
        self._confirm_token = None
        self._commit_count = 0
        self._ack_count = 0

    @property
    def state(self):
        return self._state

    @property
    def action_id(self):
        return self._action_id

    @property
    def commit_count(self):
        return self._commit_count

    def _token(self):
        return hashlib.sha256(
            f"{self._action_id}:{self._state}:{id(self)}:{time.monotonic_ns()}".encode()
        ).hexdigest()[:16]

    def initiate(self, action_id):
        """Begin a confirmable action. Returns a confirm token."""
        if not isinstance(action_id, str) or not action_id:
            raise InterruptedConfirmError("action_id must be a non-empty string")
        if self._state not in (self.IDLE, self.COMMITTED):
            raise InterruptedConfirmError(f"cannot initiate from state {self._state}")
        self._action_id = action_id
        self._confirm_token = self._token()
        self._state = self.PENDING
        self._commit_count = 0
        self._ack_count = 0
        return self._confirm_token

    def interrupt(self):
        """Simulate Safari tab switch / page unload."""
        if self._state != self.PENDING:
            raise InterruptedConfirmError(f"cannot interrupt from state {self._state}")
        self._state = self.INTERRUPTED

    def reload(self):
        """Simulate page reload after interruption. Does NOT auto-submit."""
        if self._state != self.INTERRUPTED:
            raise InterruptedConfirmError(f"cannot reload from state {self._state}")
        self._confirm_token = self._token()
        self._ack_count = 0
        return self._confirm_token

    def acknowledge(self, token):
        """User taps the visible confirm control.

        First tap: PENDING/INTERRUPTED -> CONFIRMED.
        Second tap: raises DuplicateConfirmError (Safari double-tap guard).
        """
        if self._state == self.COMMITTED:
            raise DuplicateConfirmError("action already committed")
        if self._state == self.CONFIRMED:
            raise DuplicateConfirmError("duplicate acknowledgement detected")
        if self._state not in (self.PENDING, self.INTERRUPTED):
            raise InterruptedConfirmError(f"cannot acknowledge from state {self._state}")
        if token != self._confirm_token:
            raise InterruptedConfirmError("invalid confirm token")
        self._ack_count += 1
        self._state = self.CONFIRMED

    def confirm(self, token):
        """Explicit final confirmation. Commits exactly once."""
        if self._state == self.COMMITTED:
            raise DuplicateConfirmError("action already committed")
        if self._state != self.CONFIRMED:
            raise InterruptedConfirmError(f"cannot confirm from state {self._state}")
        if token != self._confirm_token:
            raise InterruptedConfirmError("invalid confirm token")
        self._state = self.COMMITTED
        self._commit_count += 1
        return True


class MobileConfirmBridge:
    """Simulates the JS-to-Python bridge used by deploy/web/mobile_confirm.js
    and deploy/conversation/chat.py confirm flow."""

    IDLE = ConfirmStateMachine.IDLE
    PENDING = ConfirmStateMachine.PENDING
    INTERRUPTED = ConfirmStateMachine.INTERRUPTED
    CONFIRMED = ConfirmStateMachine.CONFIRMED
    COMMITTED = ConfirmStateMachine.COMMITTED

    def __init__(self, viewport="safari-iphone"):
        self._sm = ConfirmStateMachine()
        self._pending_action = None
        self._viewport = viewport

    @property
    def state(self):
        return self._sm.state

    @property
    def commit_count(self):
        return self._sm.commit_count

    @property
    def viewport(self):
        return self._viewport

    def js_post_message(self, payload):
        """Entry point matching mobile_confirm.js postMessage contract."""
        if not isinstance(payload, dict):
            raise InterruptedConfirmError("payload must be a mapping")
        action_id = payload.get("action_id")
        if not action_id:
            raise InterruptedConfirmError("missing action_id in payload")
        self._pending_action = dict(payload)
        return self._sm.initiate(action_id)

    def handle_safari_interruption(self):
        self._sm.interrupt()

    def handle_page_reload(self):
        return self._sm.reload()

    def handle_user_tap(self, token):
        self._sm.acknowledge(token)

    def handle_confirm(self, token):
        return self._sm.confirm(token)

    def get_pending_state(self):
        """Returns current pending state; None when idle. Never submits."""
        if self._sm.state == ConfirmStateMachine.IDLE:
            return None
        return {
            "action_id": self._sm.action_id,
            "state": self._sm.state,
            "commit_count": self._sm.commit_count,
            "viewport": self._viewport,
        }
