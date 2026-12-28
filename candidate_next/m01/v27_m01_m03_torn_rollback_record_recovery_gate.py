"""M01->M03 torn rollback record recovery gate.

Validates rollback records before turn state advances. Rejects truncated,
checksum-mismatched, or schema-invalid records. Guarantees idempotent replay
after simulated restart with no duplicate side effects.
"""
from __future__ import annotations
import copy
import hashlib
import json
import re
from typing import Any

REASON_TORN = 'TORN_ROLLBACK_RECORD'
REASON_VERSION = 'UNKNOWN_ROLLBACK_VERSION'
REASON_MISSING_FIELD = 'MISSING_REQUIRED_FIELD'
REASON_CHECKSUM = 'CHECKSUM_MISMATCH'
REASON_EPOCH_REGRESSION = 'EPOCH_REGRESSION'
REASON_SCHEMA_INVALID = 'ROLLBACK_SCHEMA_INVALID'
REASON_DUPLICATE_REPLAY = 'DUPLICATE_REPLAY_CONFLICT'
REASON_STATUS_INVALID = 'INVALID_STATUS'

ROLLBACK_VERSION = 1
REQUIRED_FIELDS = ('version', 'idempotency_key', 'epoch', 'status', 'digest')
VALID_STATUSES = ('rolled_back', 'committed', 'pending')
_HEX32 = re.compile(r'^[0-9a-f]{32}$')
DIGEST_LEN = 64


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


class GateRefusal(ValueError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


def compute_digest(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != 'digest'}
    return sha256_hex(canonical_json(body))


def _is_truncated(record: dict) -> bool:
    if not isinstance(record, dict):
        return False
    for f in REQUIRED_FIELDS:
        if f not in record:
            return True
    d = record.get('digest')
    if isinstance(d, str) and 0 < len(d) < DIGEST_LEN:
        return True
    return False


def validate_rollback_record(record: Any) -> dict:
    if not isinstance(record, dict):
        raise GateRefusal(REASON_SCHEMA_INVALID, 'rollback record must be a dict')
    if _is_truncated(record):
        missing = [f for f in REQUIRED_FIELDS if f not in record]
        d = record.get('digest')
        trunc_detail = ''
        if missing:
            trunc_detail = f'missing fields {missing}'
        elif isinstance(d, str) and len(d) < DIGEST_LEN:
            trunc_detail = f'digest truncated to {len(d)} chars'
        raise GateRefusal(REASON_TORN, trunc_detail)
    extra = sorted(set(record) - set(REQUIRED_FIELDS))
    if extra:
        raise GateRefusal(REASON_SCHEMA_INVALID, f'extra fields: {extra}')
    if record['version'] != ROLLBACK_VERSION:
        raise GateRefusal(REASON_VERSION, f'unsupported version {record["version"]!r}')
    ik = record['idempotency_key']
    if not isinstance(ik, str) or not _HEX32.match(ik):
        raise GateRefusal(REASON_SCHEMA_INVALID, 'idempotency_key must be 32 lowercase hex')
    ep = record['epoch']
    if type(ep) is not int or ep < 0:
        raise GateRefusal(REASON_SCHEMA_INVALID, 'epoch must be non-negative int, not bool')
    st = record['status']
    if st not in VALID_STATUSES:
        raise GateRefusal(REASON_STATUS_INVALID, f'status {st!r} not in {VALID_STATUSES}')
    dg = record['digest']
    if not isinstance(dg, str) or len(dg) != DIGEST_LEN:
        raise GateRefusal(REASON_SCHEMA_INVALID, 'digest must be 64-char hex string')
    expected = compute_digest(record)
    if dg != expected:
        raise GateRefusal(REASON_CHECKSUM, f'expected {expected}, got {dg}')
    return dict(record)


class RecoveryGate:
    def __init__(self) -> None:
        self._committed: dict[str, dict] = {}
        self._epochs: dict[str, int] = {}

    def commit_rollback(self, record: Any, conversation_id: str) -> dict:
        validated = validate_rollback_record(record)
        key = validated['idempotency_key']
        epoch = validated['epoch']
        if key in self._committed:
            if self._committed[key] == validated:
                return {'status': 'idempotent_replay', 'key': key, 'side_effect': False}
            raise GateRefusal(REASON_DUPLICATE_REPLAY, f'key {key} committed with different payload')
        current_epoch = self._epochs.get(conversation_id, -1)
        if epoch <= current_epoch:
            raise GateRefusal(REASON_EPOCH_REGRESSION, f'epoch {epoch} <= current {current_epoch} for {conversation_id}')
        self._epochs[conversation_id] = epoch
        self._committed[key] = copy.deepcopy(validated)
        return {'status': 'gate_passed', 'key': key, 'epoch': epoch}

    def replay(self, record: Any, conversation_id: str) -> dict:
        return self.commit_rollback(record, conversation_id)

    def snapshot(self) -> dict:
        return {'committed': copy.deepcopy(self._committed), 'epochs': dict(self._epochs)}

    @classmethod
    def from_snapshot(cls, snap: dict) -> 'RecoveryGate':
        if not isinstance(snap, dict):
            raise GateRefusal(REASON_SCHEMA_INVALID, 'snapshot must be dict')
        g = cls()
        c = snap.get('committed')
        e = snap.get('epochs')
        if not isinstance(c, dict) or not isinstance(e, dict):
            raise GateRefusal(REASON_SCHEMA_INVALID, 'snapshot must have committed and epochs dicts')
        g._committed = copy.deepcopy(c)
        g._epochs = dict(e)
        return g

    @property
    def committed(self) -> dict:
        return copy.deepcopy(self._committed)

    @property
    def epochs(self) -> dict:
        return dict(self._epochs)
