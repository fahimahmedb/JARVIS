"""M05 DEV candidate (OWNER-20261227-D-M05-WORKSHOP-TRIAL-BLOCKED-REASON).

Isolated, read-only presentation of a workshop trial blocked reason derived
from the versioned ``workshop.change`` contract.

Versioned interface inspected (read-only):
``deploy/conversation/workshop.py``
    ``change(db, trial, status, reason=None)`` writes
    ``UPDATE trials SET status=?,reason=? WHERE id=?`` and appends an event to
    ``changes``.  ``state(db, epoch)`` copies ``status`` and ``reason`` from
    the trial row as-is.  ``app.js`` renders ``if (trial.reason) item('p',
    trial.reason, row)``: a stored ``NULL`` / absent reason has no displayable
    motif, while a textual reason is displayed under the observed status.

This module never imports or calls the deployed workshop module, never opens a
database, never changes a trial status, never activates anything and never
performs a network call.  The caller hands it the observed row (``sqlite3.Row``
or mapping) and receives an immutable view:

* missing or ``NULL`` / blank reason -> ``state == NO_REASON`` and
  ``reason is None`` (explicit absence, distinct from an empty motif),
* non-blank textual reason -> ``state == DISPLAYABLE_REASON`` with the exact
  observed text preserved,
* missing/blank/non-textual status -> ``Refusal(STATUS_MISSING)``,
* non-textual reason (anything not ``str`` and not missing/``None``) ->
  ``Refusal(REASON_NOT_TEXT)``.

The observed status is propagated verbatim: no label mapping, no default,
no mutation, no qualification claim.  DEV candidate only.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

SCHEMA = "OWNER-20261227-D-M05-WORKSHOP-TRIAL-BLOCKED-REASON/1"

NO_REASON = "NO_REASON"
DISPLAYABLE_REASON = "DISPLAYABLE_REASON"
DISPLAY_STATES = (NO_REASON, DISPLAYABLE_REASON)

STATUS_MISSING = "STATUS_MISSING"
REASON_NOT_TEXT = "REASON_NOT_TEXT"
REASONS = (STATUS_MISSING, REASON_NOT_TEXT)

_MISSING = object()


class Refusal(ValueError):
    """Bounded refusal carrying a stable machine reason."""

    def __init__(self, reason: str, message: Optional[str] = None) -> None:
        if reason not in REASONS:
            raise ValueError("unknown refusal reason")
        self.reason = reason
        super().__init__(f"{reason}: {message}" if message else reason)


@dataclass(frozen=True)
class BlockedReasonView:
    """Observed status plus its explicit blocked-reason display state."""

    status: str
    state: str
    reason: Optional[str]

    @property
    def has_reason(self) -> bool:
        return self.state == DISPLAYABLE_REASON

    @property
    def display_text(self) -> Optional[str]:
        """Text the UI may display, or ``None`` when the motif is absent."""
        return self.reason

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "state": self.state,
            "reason": self.reason,
            "has_reason": self.has_reason,
        }


def _field(row: Any, name: str) -> Any:
    """Read one column without mutating or guessing the source object."""
    if isinstance(row, Mapping):
        return row.get(name, _MISSING)
    keys = getattr(row, "keys", None)
    if callable(keys):
        try:
            available = keys()
        except Exception:
            available = ()
        if name not in available:
            return _MISSING
    try:
        return row[name]
    except (KeyError, IndexError, TypeError):
        return _MISSING


def display_blocked_reason(row: Any) -> BlockedReasonView:
    """Return the blocked-reason view for an observed trial row.

    Refuses an absent/blank/non-textual status before inspecting the reason,
    then refuses a non-textual reason.  The row is only read.
    """
    status = _field(row, "status")
    if type(status) is not str or not status.strip():
        raise Refusal(STATUS_MISSING, "statut observé absent ou invalide")

    raw_reason = _field(row, "reason")
    if raw_reason is _MISSING or raw_reason is None:
        return BlockedReasonView(status=status, state=NO_REASON, reason=None)
    if type(raw_reason) is not str:
        raise Refusal(REASON_NOT_TEXT, "motif observé non textuel")
    if not raw_reason.strip():
        return BlockedReasonView(status=status, state=NO_REASON, reason=None)
    return BlockedReasonView(
        status=status, state=DISPLAYABLE_REASON, reason=raw_reason
    )
