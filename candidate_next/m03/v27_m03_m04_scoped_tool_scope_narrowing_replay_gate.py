"""Scoped tool scope narrowing replay gate for M03-M04."""
from __future__ import annotations
import hashlib, time, dataclasses
from typing import FrozenSet, Optional, List, Dict, Any


class ScopeViolationError(Exception):
    """Raised when scope widening is attempted or stale replay occurs without revalidation."""


@dataclasses.dataclass(frozen=True)
class ToolScope:
    allowed_paths: FrozenSet[str]
    version: int = 0

    def is_subset_of(self, other: ToolScope) -> bool:
        return self.allowed_paths <= other.allowed_paths

    def is_strict_subset_of(self, other: ToolScope) -> bool:
        return self.allowed_paths < other.allowed_paths


@dataclasses.dataclass(frozen=True)
class ContinuityReceipt:
    receipt_id: str
    narrow_from: ToolScope
    narrow_to: ToolScope
    stale_count: int
    timestamp: float
    session_id: str = ""

    def as_chat_record(self) -> Dict[str, Any]:
        return {
            "event": "scope_narrowed",
            "receipt_id": self.receipt_id,
            "session_id": self.session_id,
            "from_paths": sorted(self.narrow_from.allowed_paths),
            "to_paths": sorted(self.narrow_to.allowed_paths),
            "stale_results_invalidated": self.stale_count,
            "ts": self.timestamp,
        }


@dataclasses.dataclass
class _ResultEntry:
    scope: ToolScope
    revalidated: bool = False


class ScopeNarrowingGate:
    """Gate enforcing monotonic scope narrowing and revalidation before replay."""

    def __init__(self, session_id: str = "") -> None:
        self._session_id = session_id
        self._current_scope: Optional[ToolScope] = None
        self._results: Dict[int, _ResultEntry] = {}
        self._receipts: List[ContinuityReceipt] = []
        self._receipt_index: Dict[str, ContinuityReceipt] = {}
        self._narrowed: bool = False

    @property
    def current_scope(self) -> Optional[ToolScope]:
        return self._current_scope

    @property
    def receipts(self) -> tuple:
        return tuple(self._receipts)

    @property
    def is_narrowed(self) -> bool:
        return self._narrowed

    @property
    def session_id(self) -> str:
        return self._session_id

    def set_initial_scope(self, scope: ToolScope) -> None:
        if self._narrowed:
            raise ScopeViolationError(
                "Cannot re-initialize scope after narrowing; gate is locked."
            )
        self._current_scope = scope

    def narrow_scope(self, new_scope: ToolScope) -> ContinuityReceipt:
        if self._current_scope is None:
            raise ScopeViolationError("No active scope; cannot narrow.")
        if not new_scope.is_subset_of(self._current_scope):
            raise ScopeViolationError(
                f"Widening rejected: {sorted(new_scope.allowed_paths)} "
                f"exceeds current {sorted(self._current_scope.allowed_paths)}"
            )
        old_scope = self._current_scope
        ts = time.time()
        stale = sum(
            1 for e in self._results.values()
            if not e.scope.is_subset_of(new_scope)
        )
        for entry in self._results.values():
            if entry.revalidated:
                entry.revalidated = False
        self._current_scope = new_scope
        self._narrowed = True
        rid = hashlib.sha256(
            f"{id(old_scope)}:{id(new_scope)}:{stale}:{ts}:{self._session_id}".encode()
        ).hexdigest()[:16]
        receipt = ContinuityReceipt(
            rid, old_scope, new_scope, stale, ts, session_id=self._session_id
        )
        self._receipts.append(receipt)
        self._receipt_index[rid] = receipt
        return receipt

    def store_result(self, tool_id: int, result_scope: ToolScope) -> None:
        if self._current_scope is None:
            raise ScopeViolationError("No active scope.")
        if not result_scope.is_subset_of(self._current_scope):
            raise ScopeViolationError("Result exceeds current scope.")
        self._results[tool_id] = _ResultEntry(scope=result_scope)

    def revalidate_result(self, tool_id: int) -> None:
        if tool_id not in self._results:
            raise ScopeViolationError(f"No stored result for tool {tool_id}.")
        entry = self._results[tool_id]
        if not entry.scope.is_subset_of(self._current_scope):
            raise ScopeViolationError(
                f"Cannot revalidate: tool {tool_id} scope exceeds narrowed scope."
            )
        entry.revalidated = True

    def replay(self, tool_id: int) -> bool:
        if self._current_scope is None:
            raise ScopeViolationError("No active scope.")
        if tool_id not in self._results:
            return False
        entry = self._results[tool_id]
        if not entry.scope.is_subset_of(self._current_scope):
            raise ScopeViolationError(
                f"Replay blocked: tool {tool_id} result scope exceeds narrowed scope."
            )
        if not entry.revalidated:
            raise ScopeViolationError(
                f"Replay blocked: tool {tool_id} not revalidated after narrowing."
            )
        return True


class ChatIntegrationAdapter:
    """Adapter wiring gate to chat-style session logging."""

    def __init__(self, session_id: str) -> None:
        self._gate = ScopeNarrowingGate(session_id=session_id)
        self._chat_log: List[Dict[str, Any]] = []

    @property
    def gate(self) -> ScopeNarrowingGate:
        return self._gate

    @property
    def chat_log(self) -> List[Dict[str, Any]]:
        return list(self._chat_log)

    def initialize(self, scope: ToolScope) -> None:
        self._gate.set_initial_scope(scope)

    def narrow(self, scope: ToolScope) -> ContinuityReceipt:
        receipt = self._gate.narrow_scope(scope)
        self._chat_log.append(receipt.as_chat_record())
        return receipt

    def safe_replay(self, tool_id: int) -> bool:
        try:
            return self._gate.replay(tool_id)
        except ScopeViolationError:
            return False
