"""Mobile offline draft restart recovery with accessible retry."""
from __future__ import annotations
import enum
from dataclasses import dataclass, field


class DraftState(enum.Enum):
    QUEUED = "queued"
    SENDING = "sending"
    DELIVERED = "delivered"
    FAILED = "failed"
    RECOVERED = "recovered"


class AccessibilityEvent(enum.Enum):
    ANNOUNCED_QUEUED = "announced_queued"
    ANNOUNCED_FAILED = "announced_failed"
    ANNOUNCED_RECOVERED = "announced_recovered"
    ERROR_SUMMARY = "error_summary"


@dataclass
class Draft:
    client_idempotency_key: str
    body: str
    state: DraftState = DraftState.QUEUED
    delivery_count: int = 0


@dataclass
class RetryResult:
    success: bool
    accessible_message: str
    accessibility_event: AccessibilityEvent


class OfflineDraftStore:
    """Persists drafts across restarts and enforces idempotent single delivery."""

    def __init__(self) -> None:
        self._drafts: dict[str, Draft] = {}
        self._sent_keys: set[str] = set()
        self._events: list[AccessibilityEvent] = []
        self._in_flight: set[str] = set()

    def queue_draft(self, key: str, body: str) -> Draft:
        if key in self._drafts:
            existing = self._drafts[key]
            if existing.state == DraftState.DELIVERED:
                raise ValueError("Idempotency key already delivered")
            return existing
        draft = Draft(client_idempotency_key=key, body=body, state=DraftState.QUEUED)
        self._drafts[key] = draft
        self._events.append(AccessibilityEvent.ANNOUNCED_QUEUED)
        return draft

    def restart(self) -> list[Draft]:
        """Simulate restart: in-flight submits roll back, queued drafts persist."""
        recovered: list[Draft] = []
        for key in list(self._in_flight):
            draft = self._drafts[key]
            draft.state = DraftState.QUEUED
            self._events.append(AccessibilityEvent.ANNOUNCED_FAILED)
        self._in_flight.clear()
        for draft in self._drafts.values():
            if draft.state == DraftState.QUEUED:
                recovered.append(draft)
                draft.state = DraftState.RECOVERED
                self._events.append(AccessibilityEvent.ANNOUNCED_RECOVERED)
        return recovered

    def attempt_send(self, key: str, body: str) -> RetryResult:
        """Attempt delivery. Returns result with accessible message. Duplicate sends are blocked."""
        if key in self._sent_keys:
            return RetryResult(
                success=False,
                accessible_message=f"Error: draft {key} already delivered. No duplicate send.",
                accessibility_event=AccessibilityEvent.ERROR_SUMMARY,
            )
        if key not in self._drafts:
            self._events.append(AccessibilityEvent.ERROR_SUMMARY)
            return RetryResult(
                success=False,
                accessible_message=f"Error: stale or mismatched idempotency key '{key}' rejected.",
                accessibility_event=AccessibilityEvent.ERROR_SUMMARY,
            )
        draft = self._drafts[key]
        if draft.body != body:
            self._events.append(AccessibilityEvent.ERROR_SUMMARY)
            return RetryResult(
                success=False,
                accessible_message=f"Error: body mismatch for key '{key}'. Rejected.",
                accessibility_event=AccessibilityEvent.ERROR_SUMMARY,
            )
        if draft.state == DraftState.DELIVERED:
            return RetryResult(
                success=False,
                accessible_message=f"Error: key '{key}' already delivered.",
                accessibility_event=AccessibilityEvent.ERROR_SUMMARY,
            )
        self._in_flight.add(key)
        draft.state = DraftState.SENDING
        draft.delivery_count += 1
        self._in_flight.discard(key)
        draft.state = DraftState.DELIVERED
        self._sent_keys.add(key)
        return RetryResult(
            success=True,
            accessible_message=f"Draft '{key}' delivered successfully.",
            accessibility_event=AccessibilityEvent.ANNOUNCED_RECOVERED,
        )

    def begin_in_flight(self, key: str) -> None:
        """Mark a key as in-flight (for testing restart mid-submit)."""
        if key not in self._drafts:
            raise KeyError(f"Unknown key: {key}")
        self._drafts[key].state = DraftState.SENDING
        self._in_flight.add(key)

    @property
    def events(self) -> list[AccessibilityEvent]:
        return list(self._events)

    def get_draft(self, key: str) -> Draft | None:
        return self._drafts.get(key)

    @property
    def sent_keys(self) -> set[str]:
        return set(self._sent_keys)
