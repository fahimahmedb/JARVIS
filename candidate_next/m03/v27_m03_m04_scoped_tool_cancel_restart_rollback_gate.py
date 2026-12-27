"""Scoped tool cancel/restart rollback continuity gate (M03/M04)."""
from __future__ import annotations
import hashlib, time, uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional


class ExecutionState(Enum):
    PENDING = "pending"
    RUNNING = "running"
    CANCELLED = "cancelled"
    COMMITTED = "committed"
    QUARANTINED = "quarantined"


class GateError(Exception): pass
class DuplicateExecution(GateError): pass
class QuarantinedTool(GateError): pass
class InvalidReceipt(GateError): pass


@dataclass(frozen=True)
class RollbackReceipt:
    idempotency_key: str
    tool_id: str
    effect_hash: str
    timestamp: float
    valid: bool = True

    @staticmethod
    def compute_hash(effect: Any) -> str:
        return hashlib.sha256(repr(effect).encode()).hexdigest()


@dataclass
class ToolRecord:
    tool_id: str
    idempotency_key: str
    state: ExecutionState = ExecutionState.PENDING
    effect: Any = None
    receipt: Optional[RollbackReceipt] = None
    callable: Optional[Callable] = None
    rollback_fn: Optional[Callable] = None
    quarantine_reason: str = ""
    started: bool = False


class ToolExecutionGate:
    MAX_AGE = 3600.0

    def __init__(self):
        self._registry: Dict[str, ToolRecord] = {}

    def register_tool(self, tool_id: str, fn: Callable,
                      rollback_fn: Optional[Callable] = None) -> None:
        self._registry[tool_id] = ToolRecord(
            tool_id=tool_id, idempotency_key=str(uuid.uuid4()),
            callable=fn, rollback_fn=rollback_fn)

    def _resolve(self, tool_id: str) -> ToolRecord:
        rec = self._registry.get(tool_id)
        if rec is None:
            raise GateError(f"Unknown tool: {tool_id}")
        return rec

    def start(self, tool_id: str) -> None:
        rec = self._resolve(tool_id)
        if rec.state in (ExecutionState.RUNNING, ExecutionState.CANCELLED, ExecutionState.QUARANTINED):
            raise GateError(f"Cannot start tool in {rec.state.value}")
        if rec.state == ExecutionState.COMMITTED:
            raise DuplicateExecution(f"Tool {tool_id} already committed")
        rec.state = ExecutionState.RUNNING
        rec.started = True

    def execute(self, tool_id: str) -> Any:
        rec = self._resolve(tool_id)
        if rec.state != ExecutionState.RUNNING:
            raise GateError(f"Cannot execute tool in {rec.state.value}")
        if rec.effect is not None:
            raise GateError("Tool already executed, call commit or cancel")
        rec.effect = rec.callable()
        return rec.effect

    def commit(self, tool_id: str) -> RollbackReceipt:
        rec = self._resolve(tool_id)
        if rec.state != ExecutionState.RUNNING:
            raise GateError(f"Cannot commit tool in {rec.state.value}")
        if rec.effect is None:
            raise GateError("Cannot commit without effect, call execute first")
        rec.state = ExecutionState.COMMITTED
        receipt = RollbackReceipt(
            idempotency_key=rec.idempotency_key, tool_id=tool_id,
            effect_hash=RollbackReceipt.compute_hash(rec.effect), timestamp=time.time())
        rec.receipt = receipt
        return receipt

    def invoke(self, tool_id: str) -> RollbackReceipt:
        rec = self._resolve(tool_id)
        if rec.state == ExecutionState.COMMITTED:
            raise DuplicateExecution(f"Duplicate invoke for {tool_id}")
        if rec.state == ExecutionState.QUARANTINED:
            raise QuarantinedTool(f"Tool {tool_id} quarantined")
        if rec.state == ExecutionState.CANCELLED:
            raise GateError(f"Tool {tool_id} cancelled, use restart first")
        if rec.state == ExecutionState.RUNNING:
            raise GateError(f"Tool {tool_id} already running, use start/execute/commit")
        rec.state = ExecutionState.RUNNING
        rec.started = True
        rec.effect = rec.callable()
        rec.state = ExecutionState.COMMITTED
        receipt = RollbackReceipt(
            idempotency_key=rec.idempotency_key, tool_id=tool_id,
            effect_hash=RollbackReceipt.compute_hash(rec.effect), timestamp=time.time())
        rec.receipt = receipt
        return receipt

    def cancel(self, tool_id: str) -> bool:
        rec = self._resolve(tool_id)
        if rec.state == ExecutionState.PENDING:
            rec.state = ExecutionState.CANCELLED
            return True
        if rec.state == ExecutionState.RUNNING:
            if rec.effect is not None and rec.rollback_fn is not None:
                rec.rollback_fn(rec.effect)
            rec.effect = None
            rec.state = ExecutionState.CANCELLED
            rec.started = False
            return True
        if rec.state == ExecutionState.CANCELLED:
            raise GateError(f"Tool {tool_id} already cancelled")
        return False

    def restart(self, tool_id: str) -> None:
        rec = self._resolve(tool_id)
        if rec.state != ExecutionState.CANCELLED:
            raise GateError(f"Cannot restart tool in {rec.state.value}")
        rec.state = ExecutionState.PENDING
        rec.effect = None
        rec.receipt = None
        rec.started = False

    def resume(self, tool_id: str, receipt: Optional[RollbackReceipt]) -> Dict[str, Any]:
        rec = self._resolve(tool_id)
        if rec.state == ExecutionState.QUARANTINED:
            raise QuarantinedTool(f"Tool {tool_id} is quarantined: {rec.quarantine_reason}")
        if receipt is None or not getattr(receipt, "valid", False):
            rec.state = ExecutionState.QUARANTINED
            rec.quarantine_reason = "malformed_or_missing_receipt"
            raise InvalidReceipt("missing or invalid receipt")
        if receipt.tool_id != rec.tool_id:
            rec.state = ExecutionState.QUARANTINED
            rec.quarantine_reason = "tool_id_mismatch"
            raise InvalidReceipt("tool_id mismatch")
        if receipt.idempotency_key != rec.idempotency_key:
            rec.state = ExecutionState.QUARANTINED
            rec.quarantine_reason = "idempotency_key_mismatch"
            raise InvalidReceipt("idempotency_key mismatch")
        if abs(time.time() - receipt.timestamp) > self.MAX_AGE:
            rec.state = ExecutionState.QUARANTINED
            rec.quarantine_reason = "receipt_expired"
            raise InvalidReceipt("receipt expired")
        if rec.effect is None or receipt.effect_hash != RollbackReceipt.compute_hash(rec.effect):
            rec.state = ExecutionState.QUARANTINED
            rec.quarantine_reason = "effect_hash_mismatch"
            raise InvalidReceipt("effect hash mismatch")
        rec.state = ExecutionState.COMMITTED
        return {"status": "resumed", "tool_id": tool_id,
                "receipt": rec.receipt, "effect": rec.effect}

    def get_state(self, tool_id: str) -> ExecutionState:
        return self._resolve(tool_id).state
