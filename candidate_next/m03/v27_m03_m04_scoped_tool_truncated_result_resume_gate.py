"""Scoped tool truncated-result resume and restart rollback gate (wired to M03/M04)."""
from __future__ import annotations
import copy, hashlib, json, sys, pathlib
from typing import Any
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm04'))
from v27_m03_conversation_turn_crash_idempotent_rollback import (
    TurnRefusal, canonical_json, sha256_hex, validate_turn,
    ConversationState, TurnStore, SimulatedCrash, STATE_SCHEMA,
)
REASON_TRUNCATED = 'TRUNCATED_RESULT'
REASON_NO_TERMINAL = 'MISSING_TERMINAL_MARKER'
REASON_STALE_LEASE = 'STALE_LEASE_REJECTED'
REASON_COMMITTED = 'ALREADY_COMMITTED'
TERMINAL_MARKER = '__TOOL_RESULT_COMPLETE__'


class GateRefusal(TurnRefusal):
    pass


class ToolResultStream:
    def __init__(self, tool_name: str, idempotency_key: str, epoch: int) -> None:
        if not tool_name or type(tool_name) is not str:
            raise GateRefusal('SCHEMA_INVALID', 'tool_name must be non-empty str')
        if type(idempotency_key) is not str or len(idempotency_key) != 32:
            raise GateRefusal('SCHEMA_INVALID', 'idempotency_key must be 32 chars')
        if type(epoch) is not int or epoch < 0:
            raise GateRefusal('SCHEMA_INVALID', 'epoch must be non-negative int')
        self.tool_name, self.idempotency_key, self.epoch = tool_name, idempotency_key, epoch
        self._chunks: list[str] = []
        self._complete = False
        self._result: dict | None = None

    def append_chunk(self, chunk: str) -> None:
        if self._complete:
            raise GateRefusal(REASON_TRUNCATED, 'cannot append after completion')
        self._chunks.append(chunk)

    def finalize(self) -> dict:
        if not self._chunks:
            raise GateRefusal(REASON_TRUNCATED, 'empty result stream')
        if self._chunks[-1] != TERMINAL_MARKER:
            raise GateRefusal(REASON_NO_TERMINAL, 'missing terminal marker')
        if len(self._chunks) < 2:
            raise GateRefusal(REASON_TRUNCATED, 'no payload before terminal marker')
        try:
            payload = json.loads(''.join(self._chunks[:-1]))
        except (json.JSONDecodeError, ValueError) as e:
            raise GateRefusal(REASON_TRUNCATED, str(e))
        if type(payload) is not dict:
            raise GateRefusal('SCHEMA_INVALID', 'payload must be object')
        self._complete = True
        self._result = {'tool_name': self.tool_name, 'idempotency_key': self.idempotency_key,
                        'epoch': self.epoch, 'payload': payload,
                        'payload_sha256': sha256_hex(canonical_json(payload))}
        return self._result

    @property
    def is_complete(self): return self._complete
    @property
    def is_truncated(self): return bool(self._chunks) and not self._complete

    def snapshot(self) -> dict:
        return {'tool_name': self.tool_name, 'idempotency_key': self.idempotency_key,
                'epoch': self.epoch, 'chunks': list(self._chunks), 'complete': self._complete,
                'result': copy.deepcopy(self._result)}

    @classmethod
    def from_snapshot(cls, s: dict) -> 'ToolResultStream':
        o = cls(s['tool_name'], s['idempotency_key'], s['epoch'])
        o._chunks, o._complete, o._result = list(s['chunks']), s['complete'], copy.deepcopy(s.get('result'))
        return o


class ResumeGate:
    """Composes with TurnStore and ConversationState; uses state for mutations/rollbacks."""
    def __init__(self, store: TurnStore, state: ConversationState) -> None:
        self.store, self.state = store, state
        self.leases: dict[str, int] = {}
        self.replay_count = 0

    def acquire_lease(self, key: str, epoch: int, holder: str) -> None:
        prev = self.leases.get(key)
        if prev is not None and prev >= epoch:
            raise GateRefusal(REASON_STALE_LEASE, f'lease {prev}>={epoch}')
        self.leases[key] = epoch

    def _check_lease(self, key: str, epoch: int) -> None:
        lease = self.leases.get(key)
        if lease is not None and lease > epoch:
            self.replay_count += 1
            raise GateRefusal(REASON_STALE_LEASE, f'epoch {epoch}<lease {lease}')

    def commit_stream(self, stream: ToolResultStream) -> dict:
        key = stream.idempotency_key
        self._check_lease(key, stream.epoch)
        if key in self.store.success_receipts:
            raise GateRefusal(REASON_COMMITTED, 'already committed')
        if not stream.is_complete:
            reason = REASON_TRUNCATED if stream.is_truncated else REASON_NO_TERMINAL
            raise GateRefusal(reason, 'cannot commit incomplete stream')
        r = stream._result
        turn_result = {'status': 'COMMITTED', 'payload': r['payload'], 'tool_name': r['tool_name']}
        normalized_turn = {'conversation_id': key, 'idempotency_key': key, 'epoch': r['epoch'], 'request': {}}
        self.state.apply(normalized_turn, turn_result)
        receipt = {'status': 'COMMITTED', 'idempotency_key': key, 'epoch': r['epoch'],
                   'payload_sha256': r['payload_sha256'], 'tool_name': r['tool_name']}
        self.store.receipts[key] = receipt
        return receipt

    def resume_or_rollback(self, snapshot: dict) -> dict:
        stream = ToolResultStream.from_snapshot(snapshot)
        key = stream.idempotency_key
        self._check_lease(key, stream.epoch)
        if stream.is_complete:
            if key in self.store.success_receipts:
                raise GateRefusal(REASON_COMMITTED, 'no re-execution')
            if key in self.state.effect_keys:
                raise GateRefusal(REASON_COMMITTED, 'effect already applied; cannot re-execute')
            return {'action': 'commit', 'receipt': self.commit_stream(stream)}
        if stream.is_truncated:
            if key in self.store.success_receipts:
                raise GateRefusal(REASON_COMMITTED, 'committed; ignore truncated replay')
            self.replay_count += 1
            ev = {'status': 'ROLLED_BACK', 'idempotency_key': key, 'epoch': stream.epoch, 'reason': REASON_TRUNCATED}
            self.store.receipts[key] = ev
            return {'action': 'rollback', 'evidence': ev}
        self.replay_count += 1
        raise GateRefusal(REASON_NO_TERMINAL, 'incomplete without marker')
