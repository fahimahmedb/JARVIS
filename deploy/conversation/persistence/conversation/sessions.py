"""Native conversation session records for the Hermes SQLite profile."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NewSession:
    """One durable conversation identity, created at most once."""

    session_id: str
    source: str = "jarvis"

    def __post_init__(self):
        if not isinstance(self.session_id, str) or not self.session_id:
            raise ValueError("SESSION_ID_INVALID")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("SESSION_SOURCE_INVALID")
