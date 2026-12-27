"""Conversation schema-boundary rejection with idempotent restart retry."""
from __future__ import annotations
import hashlib, json, os, tempfile
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class TurnState(Enum):
    COMMITTED = "committed"
    REJECTED = "rejected"


@dataclass
class Turn:
    role: str
    content: str
    tool_calls: list[dict] = field(default_factory=list)


class SchemaBoundaryError(Exception):
    pass


class IdempotencyMismatchError(SchemaBoundaryError):
    pass


_ALLOWED_TOOL_KEYS = frozenset({"name", "arguments"})


class ConversationEngine:
    MAX_CONTENT_LEN = 4096
    MAX_TOOL_CALLS = 16

    def __init__(self, store_path: str | None = None):
        self._store_path = store_path or os.path.join(tempfile.mkdtemp(), "conv.json")
        self._history: list[Turn] = []
        self._idempotency: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if os.path.isfile(self._store_path):
            with open(self._store_path, "r") as f:
                data = json.load(f)
            self._history = [Turn(**t) for t in data.get("history", [])]
            self._idempotency = data.get("idempotency", {})

    def _save(self) -> None:
        tmp = self._store_path + ".tmp"
        data = {
            "history": [asdict(t) for t in self._history],
            "idempotency": self._idempotency,
        }
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, self._store_path)

    def _validate_types(self, user_msg: Any, content: Any, tool_calls: Any) -> None:
        if not isinstance(user_msg, str) or len(user_msg) > self.MAX_CONTENT_LEN:
            raise SchemaBoundaryError("invalid user_msg")
        if not isinstance(content, str) or len(content) > self.MAX_CONTENT_LEN:
            raise SchemaBoundaryError("invalid assistant content")
        if not isinstance(tool_calls, list) or len(tool_calls) > self.MAX_TOOL_CALLS:
            raise SchemaBoundaryError("invalid tool_calls")
        for tc in tool_calls:
            if not isinstance(tc, dict) or set(tc.keys()) != _ALLOWED_TOOL_KEYS:
                raise SchemaBoundaryError("strict tool schema violation")
            if not isinstance(tc["name"], str) or not isinstance(tc["arguments"], dict):
                raise SchemaBoundaryError("tool schema type violation")

    @staticmethod
    def _safe_hash(user_msg: Any, content: Any, tool_calls: Any) -> str:
        try:
            raw = json.dumps([user_msg, content, tool_calls], sort_keys=True)
        except (TypeError, ValueError):
            raise SchemaBoundaryError("non-serializable payload")
        return hashlib.sha256(raw.encode()).hexdigest()

    @property
    def history(self) -> list[Turn]:
        return list(self._history)

    def process_turn(self, user_msg: Any, assistant_reply: Any,
                     tool_calls: Any = None, idempotency_key: str = "") -> TurnState:
        if tool_calls is None:
            tool_calls = []
        try:
            phash = self._safe_hash(user_msg, assistant_reply, tool_calls)
        except SchemaBoundaryError:
            return TurnState.REJECTED

        if idempotency_key and idempotency_key in self._idempotency:
            rec = self._idempotency[idempotency_key]
            if rec["state"] == TurnState.COMMITTED.value:
                if rec["hash"] != phash:
                    raise IdempotencyMismatchError("key reused with different payload")
                return TurnState.COMMITTED
            return TurnState.REJECTED

        try:
            self._validate_types(user_msg, assistant_reply, tool_calls)
        except SchemaBoundaryError:
            if idempotency_key:
                self._idempotency[idempotency_key] = {
                    "state": TurnState.REJECTED.value, "hash": phash,
                    "user_msg": user_msg if isinstance(user_msg, str) else "",
                }
                self._save()
            return TurnState.REJECTED

        self._history.append(Turn(role="user", content=user_msg))
        self._history.append(Turn(role="assistant", content=assistant_reply, tool_calls=tool_calls))
        if idempotency_key:
            self._idempotency[idempotency_key] = {
                "state": TurnState.COMMITTED.value, "hash": phash, "user_msg": user_msg,
            }
        self._save()
        return TurnState.COMMITTED

    def retry(self, user_msg: Any, assistant_reply: Any,
              tool_calls: Any = None, idempotency_key: str = "") -> TurnState:
        if not idempotency_key or idempotency_key not in self._idempotency:
            raise SchemaBoundaryError("retry requires a prior rejected idempotency key")
        rec = self._idempotency[idempotency_key]
        if rec["state"] == TurnState.COMMITTED.value:
            try:
                phash = self._safe_hash(user_msg, assistant_reply, tool_calls if tool_calls else [])
            except SchemaBoundaryError:
                raise IdempotencyMismatchError("non-serializable payload on committed key")
            if rec["hash"] != phash:
                raise IdempotencyMismatchError("retry payload differs from committed")
            return TurnState.COMMITTED
        del self._idempotency[idempotency_key]
        return self.process_turn(user_msg, assistant_reply, tool_calls, idempotency_key)
