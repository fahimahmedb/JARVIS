"""Scoped tool reconnect digest continuity gate."""
from __future__ import annotations
import hashlib, json
from dataclasses import dataclass, field
from typing import Any


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class GateRefusal(ValueError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass
class ToolResult:
    turn_id: str
    tool_id: str
    output: Any
    result_digest: str = field(init=False)

    def __post_init__(self) -> None:
        self.result_digest = _sha256(_canonical({'turn_id': self.turn_id, 'tool_id': self.tool_id, 'output': self.output}))


@dataclass
class CompletionReceipt:
    turn_id: str
    tool_id: str
    result_digest: str
    idempotency_key: str


@dataclass
class ReconnectRequest:
    turn_id: str
    tool_id: str
    result_digest: str
    idempotency_key: str


class ScopedToolReconnectGate:
    def __init__(self) -> None:
        self._results: dict[str, ToolResult] = {}
        self._receipts: dict[str, CompletionReceipt] = {}
        self._exec_count: dict[str, int] = {}

    def _key(self, turn_id: str, tool_id: str) -> str:
        return f'{turn_id}:{tool_id}'

    def execute_scoped_tool(self, turn_id: str, tool_id: str, output: Any, idempotency_key: str) -> CompletionReceipt:
        key = self._key(turn_id, tool_id)
        if key in self._results:
            return self._receipts[key]
        result = ToolResult(turn_id=turn_id, tool_id=tool_id, output=output)
        receipt = CompletionReceipt(turn_id=turn_id, tool_id=tool_id, result_digest=result.result_digest, idempotency_key=idempotency_key)
        self._results[key] = result
        self._receipts[key] = receipt
        self._exec_count[key] = self._exec_count.get(key, 0) + 1
        return receipt

    def reconnect(self, req: ReconnectRequest) -> CompletionReceipt:
        key = self._key(req.turn_id, req.tool_id)
        if key not in self._results:
            raise GateRefusal('no_persisted_result', f'no result for {req.turn_id}:{req.tool_id}')
        stored = self._results[key]
        if stored.result_digest != req.result_digest:
            raise GateRefusal('digest_mismatch', f'expected={req.result_digest} stored={stored.result_digest}')
        return self._receipts[key]

    def verify_m04_agreement(self, req: ReconnectRequest, allocated_turn_id: str, allocated_digest: str) -> bool:
        key = self._key(req.turn_id, req.tool_id)
        if key not in self._results:
            return False
        stored = self._results[key]
        return stored.turn_id == allocated_turn_id == req.turn_id and stored.result_digest == allocated_digest == req.result_digest

    def get_exec_count(self, turn_id: str, tool_id: str) -> int:
        return self._exec_count.get(self._key(turn_id, tool_id), 0)
