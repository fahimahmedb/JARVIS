"""Live-region announcement gate for mobile confirm expiry."""
import enum
import time


class AnnouncementState(enum.Enum):
    IDLE = "idle"
    PENDING = "pending"
    RESOLVED = "resolved"
    EXPIRED = "expired"


class LiveRegionAnnouncementGate:
    """Announces confirm action + remaining seconds exactly once per state change."""

    def __init__(self, *, action_label: str, expiry_seconds: int, clock=time.monotonic):
        if not isinstance(action_label, str) or not action_label:
            raise ValueError("action_label must be non-empty str")
        if not isinstance(expiry_seconds, int) or expiry_seconds <= 0:
            raise ValueError("expiry_seconds must be positive int")
        self._action_label = action_label
        self._expiry_seconds = expiry_seconds
        self._clock = clock
        self._state = AnnouncementState.IDLE
        self._last_announcement = ""
        self._start_time = None
        self._resolved = False

    @property
    def state(self) -> AnnouncementState:
        return self._state

    @property
    def last_announcement(self) -> str:
        return self._last_announcement

    def transition_to_pending(self) -> str:
        if self._state == AnnouncementState.PENDING:
            return self._last_announcement
        if self._state != AnnouncementState.IDLE:
            raise RuntimeError(f"cannot transition {self._state.value} -> pending")
        self._state = AnnouncementState.PENDING
        self._start_time = self._clock()
        self._resolved = False
        return self._announce_pending()

    def tick(self) -> str:
        if self._state != AnnouncementState.PENDING:
            return self._last_announcement
        elapsed = int(self._clock() - self._start_time)
        remaining = self._expiry_seconds - elapsed
        if remaining <= 0:
            return self._announce_expired()
        return self._announce_pending(remaining=remaining)

    def resolve(self) -> str:
        if self._state != AnnouncementState.PENDING:
            raise RuntimeError(f"cannot resolve from {self._state.value}")
        self._resolved = True
        self._last_announcement = ""
        self._state = AnnouncementState.RESOLVED
        return ""

    def _announce_pending(self, remaining=None) -> str:
        if remaining is None:
            remaining = self._expiry_seconds
        announcement = f"{self._action_label} {remaining}s"
        if announcement == self._last_announcement:
            return announcement
        self._last_announcement = announcement
        return announcement

    def _announce_expired(self) -> str:
        self._state = AnnouncementState.EXPIRED
        cancellation = f"cancelled: {self._action_label}"
        self._last_announcement = cancellation
        return cancellation

    def re_render(self) -> str:
        if self._state == AnnouncementState.RESOLVED:
            return ""
        return self._last_announcement


class MobileConfirmSession:
    """Wires the live-region gate into a mobile confirm session lifecycle."""

    def __init__(self, *, action_label: str, expiry_seconds: int, clock=time.monotonic):
        self._gate = LiveRegionAnnouncementGate(
            action_label=action_label, expiry_seconds=expiry_seconds, clock=clock,
        )
        self._focus_on_confirm = True

    @property
    def focus_on_confirm(self) -> bool:
        return self._focus_on_confirm

    @property
    def gate(self) -> LiveRegionAnnouncementGate:
        return self._gate

    def open(self) -> str:
        """Begin a confirmation prompt; focus stays on confirm control."""
        self._focus_on_confirm = True
        return self._gate.transition_to_pending()

    def tick(self) -> str:
        """Periodic tick: announce remaining or detect expiry."""
        result = self._gate.tick()
        if self._gate.state == AnnouncementState.EXPIRED:
            self._focus_on_confirm = False
        return result

    def confirm(self) -> str:
        """User confirms; clear announcement, release focus."""
        self._focus_on_confirm = False
        return self._gate.resolve()

    def re_render(self) -> str:
        """Re-render without duplicating announcements."""
        return self._gate.re_render()
