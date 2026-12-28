"""Attenuated tool-result scope continuity gate (M04/F04)."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

_HEX32 = re.compile(r'^[0-9a-f]{32}$')


def _valid_hex32(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX32.match(value))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class ScopeViolation(ValueError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass
class ScopeRecord:
    scope_id: str
    turn_id: str
    granted_at: int
    revoked: bool = False


@dataclass
class AcceptedResult:
    scope_id: str
    turn_id: str
    result_sha256: str
    payload: Any


class AttenuatedScopeGate:
    """Accepts tool results only under the latest attenuated scope for a turn."""

    def __init__(self) -> None:
        self._scopes: dict[str, ScopeRecord] = {}
        self._turn_current: dict[str, str] = {}
        self._accepted: dict[str, AcceptedResult] = {}
        self._seen_keys: set[str] = set()

    def issue_scope(self, turn_id: str, scope_id: str, granted_at: int) -> None:
        if not _valid_hex32(scope_id):
            raise ScopeViolation('INVALID_SCOPE_ID', scope_id)
        if not _valid_hex32(turn_id):
            raise ScopeViolation('INVALID_TURN_ID', turn_id)
        if not isinstance(granted_at, int) or granted_at < 0:
            raise ScopeViolation('INVALID_GRANTED_AT', str(granted_at))
        self._scopes[scope_id] = ScopeRecord(scope_id, turn_id, granted_at)
        self._turn_current[turn_id] = scope_id

    def attenuate_scope(self, turn_id: str, new_scope_id: str, granted_at: int) -> None:
        if turn_id not in self._turn_current:
            raise ScopeViolation('UNKNOWN_TURN', turn_id)
        old = self._turn_current[turn_id]
        self._scopes[old].revoked = True
        self.issue_scope(turn_id, new_scope_id, granted_at)

    def accept_result(self, *, scope_id: Any, turn_id: Any, idempotency_key: Any, payload: Any) -> AcceptedResult:
        if not _valid_hex32(scope_id):
            raise ScopeViolation('MISSING_OR_INVALID_SCOPE_ID', str(scope_id))
        if not _valid_hex32(turn_id):
            raise ScopeViolation('MISSING_OR_INVALID_TURN_ID', str(turn_id))
        if not _valid_hex32(idempotency_key):
            raise ScopeViolation('MISSING_OR_INVALID_IDEMPOTENCY_KEY', str(idempotency_key))
        if idempotency_key in self._seen_keys:
            raise ScopeViolation('DUPLICATE_REPLAY', idempotency_key)
        current = self._turn_current.get(turn_id)
        if current is None:
            raise ScopeViolation('UNKNOWN_TURN', turn_id)
        if scope_id != current:
            raise ScopeViolation('SCOPE_MISMATCH', f'result scope {scope_id} != current {current}')
        rec = self._scopes.get(scope_id)
        if rec is None or rec.revoked:
            raise ScopeViolation('SCOPE_REVOKED', scope_id)
        self._seen_keys.add(idempotency_key)
        result = AcceptedResult(
            scope_id=scope_id,
            turn_id=turn_id,
            result_sha256=_sha256(_canonical_json(payload)),
            payload=copy.deepcopy(payload),
        )
        self._accepted[idempotency_key] = result
        return result

    def snapshot(self) -> dict:
        return {
            'scopes': {k: copy.deepcopy(v) for k, v in self._scopes.items()},
            'turn_current': dict(self._turn_current),
            'accepted': {k: copy.deepcopy(v) for k, v in self._accepted.items()},
            'seen_keys': set(self._seen_keys),
        }
