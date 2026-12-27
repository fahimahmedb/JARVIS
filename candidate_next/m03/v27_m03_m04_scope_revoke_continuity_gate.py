"""M03→M04 scoped tool scope revocation continuity gate."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ScopeStatus(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"


@dataclass
class Scope:
    scope_id: str
    tool_name: str
    status: ScopeStatus = ScopeStatus.ACTIVE
    created_at: float = field(default_factory=time.time)
    revoked_at: Optional[float] = None

    def revoke(self) -> None:
        self.status = ScopeStatus.REVOKED
        self.revoked_at = time.time()

    @property
    def is_valid(self) -> bool:
        return self.status == ScopeStatus.ACTIVE


@dataclass
class ToolHandle:
    scope_id: str
    tool_name: str
    selected_at: float = field(default_factory=time.time)


@dataclass
class ExecutionReceipt:
    scope_id: str
    tool_name: str
    output_path: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class AcceptanceReceipt:
    scope_id: str
    output_path: str
    accepted: bool
    timestamp: float = field(default_factory=time.time)


class ScopeRegistry:
    def __init__(self) -> None:
        self._scopes: dict[str, Scope] = {}

    def register(self, scope: Scope) -> None:
        self._scopes[scope.scope_id] = scope

    def get(self, scope_id: str) -> Optional[Scope]:
        return self._scopes.get(scope_id)

    def revoke(self, scope_id: str) -> bool:
        s = self._scopes.get(scope_id)
        if s is None or s.status == ScopeStatus.REVOKED:
            return False
        s.revoke()
        return True


class ToolExecutionGate:
    """Two-phase: select (M03) then execute. Revoke between phases is tolerated
    at execute time; freshness is enforced again at M04 accept."""

    def __init__(self, registry: ScopeRegistry) -> None:
        self._registry = registry
        self._executions: list[ExecutionReceipt] = []

    def select(self, scope_id: str, tool_name: str) -> Optional[ToolHandle]:
        scope = self._registry.get(scope_id)
        if scope is None or not scope.is_valid:
            return None
        if scope.tool_name != tool_name:
            return None
        return ToolHandle(scope_id=scope_id, tool_name=tool_name)

    def execute(self, handle: ToolHandle, output_path: str) -> Optional[ExecutionReceipt]:
        r = ExecutionReceipt(scope_id=handle.scope_id, tool_name=handle.tool_name, output_path=output_path)
        self._executions.append(r)
        return r

    @property
    def executions(self) -> list[ExecutionReceipt]:
        return list(self._executions)


class M04AcceptanceContinuity:
    def __init__(self, registry: ScopeRegistry) -> None:
        self._registry = registry
        self._receipts: list[AcceptanceReceipt] = []
        self._transcript: list[str] = []

    def is_stale(self, execution: ExecutionReceipt) -> bool:
        scope = self._registry.get(execution.scope_id)
        return scope is None or not scope.is_valid

    def accept(self, execution: ExecutionReceipt) -> AcceptanceReceipt:
        stale = self.is_stale(execution)
        r = AcceptanceReceipt(scope_id=execution.scope_id, output_path=execution.output_path, accepted=not stale)
        if not stale:
            self._receipts.append(r)
            self._transcript.append(f"accepted:{execution.output_path}")
        return r

    @property
    def receipts(self) -> list[AcceptanceReceipt]:
        return list(self._receipts)

    @property
    def transcript(self) -> list[str]:
        return list(self._transcript)

    def is_continuous(self) -> bool:
        return all(r.accepted for r in self._receipts)


class ChatTurnPipeline:
    def __init__(self, registry: ScopeRegistry) -> None:
        self._registry = registry
        self._gate = ToolExecutionGate(registry)
        self._m04 = M04AcceptanceContinuity(registry)
        self._transcript: list[str] = []

    def run_turn(self, scope_id: str, tool_name: str, output_path: str,
                 revoke_hook=None) -> dict:
        handle = self._gate.select(scope_id, tool_name)
        if handle is None:
            self._transcript.append(f"denied:{tool_name}")
            return {"executed": False, "accepted": False, "replayed": False,
                    "stale": False, "transcript": list(self._transcript)}
        receipt = self._gate.execute(handle, output_path)
        if revoke_hook is not None:
            revoke_hook()
        if receipt is None:
            self._transcript.append(f"denied:{tool_name}")
            return {"executed": False, "accepted": False, "replayed": False,
                    "stale": False, "transcript": list(self._transcript)}
        if self._m04.is_stale(receipt):
            self._transcript.append(f"stale:{output_path}")
            return {"executed": True, "accepted": False, "replayed": False,
                    "stale": True, "transcript": list(self._transcript)}
        acc = self._m04.accept(receipt)
        self._transcript.append(f"accepted:{output_path}")
        return {"executed": True, "accepted": acc.accepted, "replayed": False,
                "stale": False, "transcript": list(self._transcript)}

    def replay(self, prior_receipt: ExecutionReceipt) -> dict:
        """Replay uses a stored receipt; M04 enforces freshness again."""
        if self._m04.is_stale(prior_receipt):
            self._transcript.append(f"stale_rejected:{prior_receipt.output_path}")
            return {"executed": False, "accepted": False, "replayed": True,
                    "stale": True, "transcript": list(self._transcript)}
        acc = self._m04.accept(prior_receipt)
        if acc.accepted:
            self._transcript.append(f"replay_accepted:{prior_receipt.output_path}")
        else:
            self._transcript.append(f"replay_rejected:{prior_receipt.output_path}")
        return {"executed": True, "accepted": acc.accepted, "replayed": True,
                "stale": False, "transcript": list(self._transcript)}

    @property
    def transcript(self) -> list[str]:
        return list(self._transcript)

    @property
    def continuity(self) -> bool:
        return self._m04.is_continuous()
