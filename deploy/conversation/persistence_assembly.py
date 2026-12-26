"""Assemble the native Hermes persistence for one private conversation profile.

``profile_scope`` fixes the profile directory; ``open_persistence`` opens its
native SQLite store (``state.db``) as a context manager. Nothing else is read,
written or exposed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from persistence.conversation.store import NativeStore


@dataclass(frozen=True)
class ProfileScope:
    home: Path

    def __post_init__(self):
        path = Path(self.home)
        if path.is_symlink():
            raise ValueError("PROFILE_SCOPE_SYMLINK_REFUSED")
        object.__setattr__(self, "home", path)


def profile_scope(*, home) -> ProfileScope:
    return ProfileScope(home=Path(home))


class Persistence:
    """Context manager yielding the opened native store."""

    def __init__(self, scope: ProfileScope, *, eager: bool = True):
        if not isinstance(scope, ProfileScope):
            raise ValueError("PROFILE_SCOPE_INVALID")
        self.scope = scope
        self.eager = eager
        self.store = None

    def __enter__(self) -> NativeStore:
        self.store = NativeStore(self.scope.home, eager=self.eager)
        self.store._connect()
        return self.store

    def __exit__(self, *_):
        if self.store is not None:
            self.store.close()
            self.store = None
        return False


def open_persistence(scope: ProfileScope, *, eager: bool = True) -> Persistence:
    return Persistence(scope, eager=eager)
