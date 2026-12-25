"""Native transcript records for the Hermes SQLite profile.

Scalar strings are stored directly in the ``content`` column; structured
values use the reserved ``\\x00json:`` prefix followed by canonical JSON. A
string that itself starts with that prefix is stored as a JSON string literal
after it, so every string round-trips as a string.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

JSON_PREFIX = "\x00json:"


@dataclass(frozen=True)
class NewMessage:
    """One immutable message to append to a session transcript."""

    message_uid: str
    role: str
    content: object = ""

    @classmethod
    def from_live(cls, payload: dict) -> "NewMessage":
        if type(payload) is not dict or not {"role", "content", "message_uid"} <= set(payload):
            raise ValueError("MESSAGE_PAYLOAD_INVALID")
        return cls(
            message_uid=payload["message_uid"],
            role=payload["role"],
            content=payload["content"],
        )

    def __post_init__(self):
        if not isinstance(self.message_uid, str) or not self.message_uid:
            raise ValueError("MESSAGE_UID_INVALID")
        if not isinstance(self.role, str) or not self.role:
            raise ValueError("MESSAGE_ROLE_INVALID")
        encode(self.content)


@dataclass(frozen=True)
class TranscriptRead:
    """Selection for one transcript read; no inference, no writes."""

    after_id: int = 0
    limit: int = field(default=0)

    def __post_init__(self):
        if type(self.after_id) is not int or self.after_id < 0:
            raise ValueError("TRANSCRIPT_OFFSET_INVALID")
        if type(self.limit) is not int or self.limit < 0:
            raise ValueError("TRANSCRIPT_LIMIT_INVALID")


def encode(content: object) -> str:
    """Store JSON scalar strings directly; prefix only escaped or structured values.

    A string that would collide with the reserved ``\\x00json:`` prefix is stored
    after that prefix as its own JSON string literal, so ``decode`` returns it
    verbatim as a string instead of a forged structured value.
    """
    if isinstance(content, str) and not content.startswith(JSON_PREFIX):
        return content
    return JSON_PREFIX + json.dumps(
        content, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def decode(content: str) -> object:
    """Return the archived value: prefixed JSON decodes, including the JSON
    string literal that preserves a colliding string as a string."""
    if isinstance(content, str) and content.startswith(JSON_PREFIX):
        return json.loads(content[len(JSON_PREFIX):])
    return content
