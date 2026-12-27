from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol

LIVE_REGION = "polite"
CONFIRM_FOCUS_TARGET = "confirm"


@dataclass(frozen=True)
class OfflineDraft:
    session_id: str
    text: str
    offline: bool = True


@dataclass(frozen=True)
class Announcement:
    delivered: bool
    live_region: str = LIVE_REGION


@dataclass(frozen=True)
class RecoveryReceipt:
    status: str
    ok: bool
    negative: bool
    announced: bool = False
    focus_target: str | None = None
    confirm_enabled: bool = False
    reason: str = ""


class AnnounceFunction(Protocol):
    def __call__(
        self, text: str, *, live_region: str
    ) -> bool | Announcement: ...


class DraftRecoveryController:
    """Coordinates offline draft restoration and confirmation accessibility."""

    def __init__(
        self,
        announce: AnnounceFunction,
        restore_draft: Callable[[str], bool],
        focus_confirm: Callable[[], None],
        set_confirm_enabled: Callable[[bool], None],
    ) -> None:
        self._announce = announce
        self._restore_draft = restore_draft
        self._focus_confirm = focus_confirm
        self._set_confirm_enabled = set_confirm_enabled
        self.receipts: list[RecoveryReceipt] = []

    def _record(self, receipt: RecoveryReceipt) -> RecoveryReceipt:
        self.receipts.append(receipt)
        return receipt

    def _disable_confirmation_safely(self) -> None:
        try:
            self._set_confirm_enabled(False)
        except Exception:
            pass

    def recover(
        self, draft: OfflineDraft, current_session_id: str
    ) -> RecoveryReceipt:
        if not current_session_id or draft.session_id != current_session_id:
            return self._record(
                RecoveryReceipt(
                    status="rejected_stale",
                    ok=False,
                    negative=True,
                    reason="draft session does not match current session",
                )
            )
        if not draft.offline:
            return self._record(
                RecoveryReceipt(
                    status="rejected_not_offline",
                    ok=False,
                    negative=True,
                    reason="draft is not an offline draft",
                )
            )
        if not draft.text.strip():
            return self._record(
                RecoveryReceipt(
                    status="rejected_empty",
                    ok=False,
                    negative=True,
                    reason="draft text is empty",
                )
            )
        try:
            restored = self._restore_draft(draft.text)
        except Exception as exc:
            return self._record(
                RecoveryReceipt(
                    status="restore_failed",
                    ok=False,
                    negative=True,
                    reason=type(exc).__name__,
                )
            )
        if not restored:
            return self._record(
                RecoveryReceipt(
                    status="restore_failed",
                    ok=False,
                    negative=True,
                    reason="restore callback returned false",
                )
            )
        try:
            result = self._announce(
                f"Offline draft restored: {draft.text}",
                live_region=LIVE_REGION,
            )
        except Exception:
            result = False
        delivered = (
            bool(result.delivered)
            if isinstance(result, Announcement)
            else result is True
        )
        if not delivered:
            self._disable_confirmation_safely()
            return self._record(
                RecoveryReceipt(
                    status="announcement_missing",
                    ok=False,
                    negative=True,
                    announced=False,
                    confirm_enabled=False,
                    reason="screenreader live-region announcement was not delivered",
                )
            )
        try:
            self._focus_confirm()
            self._set_confirm_enabled(True)
        except Exception as exc:
            self._disable_confirmation_safely()
            return self._record(
                RecoveryReceipt(
                    status="confirmation_setup_failed",
                    ok=False,
                    negative=True,
                    announced=True,
                    confirm_enabled=False,
                    reason=type(exc).__name__,
                )
            )
        return self._record(
            RecoveryReceipt(
                status="restored",
                ok=True,
                negative=False,
                announced=True,
                focus_target=CONFIRM_FOCUS_TARGET,
                confirm_enabled=True,
            )
        )


__all__ = [
    "Announcement",
    "CONFIRM_FOCUS_TARGET",
    "DraftRecoveryController",
    "LIVE_REGION",
    "OfflineDraft",
    "RecoveryReceipt",
]
