import hashlib
import json
import re
import sys
import pathlib
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm04'))

from v27_m03_conversation_turn_crash_idempotent_rollback import (
    ConversationState, TurnRefusal, STATE_SCHEMA, SimulatedCrash,
)
from civil_allocation_residual import (
    PhaseInput, PhaseAllocation, allocate_phases,
)
from decimal import Decimal

_HEX32 = re.compile(r'^[0-9a-f]{32}$')


class ResidualMismatch(Exception):
    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(f'residual mismatch: M03 emitted {expected}, M04 received {actual}')
        self.expected = expected
        self.actual = actual


class ResidualRejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _valid_hex32(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX32.match(value))


def _compute_digest(turn_id: str, count: int, effect_keys: list) -> str:
    return sha256_hex(canonical_json({'turn_id': turn_id, 'effect_count': count, 'effect_keys': effect_keys}))


def emit_scoped_residual(effect_keys: list, turn_id: str) -> dict:
    if not isinstance(effect_keys, list):
        raise ResidualRejected('effect_keys must be a list')
    if not _valid_hex32(turn_id):
        raise ResidualRejected('turn_id must be 32 lowercase hex characters')
    for k in effect_keys:
        if not isinstance(k, str):
            raise ResidualRejected(f'effect_key must be str, got {type(k).__name__}')
    sorted_keys = sorted(effect_keys)
    count = len(sorted_keys)
    digest = _compute_digest(turn_id, count, sorted_keys)
    return {'turn_id': turn_id, 'scoped_tool_residual_count': count,
            'residual_digest': digest, 'effect_keys': sorted_keys}


def persist_residual(residual: dict, store: dict) -> None:
    if not isinstance(residual, dict):
        raise ResidualRejected('cannot persist invalid residual')
    _validate_receipt_structure(residual)
    store[residual['residual_digest']] = dict(residual)


def _validate_receipt_structure(receipt: dict) -> None:
    for field in ('turn_id', 'scoped_tool_residual_count', 'residual_digest', 'effect_keys'):
        if field not in receipt:
            raise ResidualRejected(f'missing {field!r} in receipt')
    if not _valid_hex32(receipt['turn_id']):
        raise ResidualRejected('turn_id must be 32 lowercase hex characters')
    count = receipt['scoped_tool_residual_count']
    if type(count) is not int or count < 0:
        raise ResidualRejected(f'invalid residual count: {count!r}')
    if not isinstance(receipt['effect_keys'], list):
        raise ResidualRejected('effect_keys must be a list (present even when count=0)')
    if not isinstance(receipt['residual_digest'], str) or not receipt['residual_digest']:
        raise ResidualRejected('residual_digest must be non-empty string')


def _validate_receipt_integrity(receipt: dict) -> None:
    _validate_receipt_structure(receipt)
    expected_digest = _compute_digest(
        receipt['turn_id'], receipt['scoped_tool_residual_count'], receipt['effect_keys'])
    if expected_digest != receipt['residual_digest']:
        raise ResidualRejected('residual digest integrity check failed: digest mismatch')
    if len(receipt['effect_keys']) != receipt['scoped_tool_residual_count']:
        raise ResidualRejected('effect_keys length inconsistent with scoped_tool_residual_count')


def restore_residual(digest: str, store: dict) -> dict:
    if not isinstance(digest, str) or not digest:
        raise ResidualRejected('digest must be a non-empty string')
    if digest not in store:
        raise ResidualRejected(f'no persisted residual for digest {digest!r}')
    restored = dict(store[digest])
    _validate_receipt_integrity(restored)
    return restored


def consume_residual(receipt: dict, expected_count: int) -> dict:
    if not isinstance(receipt, dict):
        raise ResidualRejected('receipt must be a dict')
    _validate_receipt_integrity(receipt)
    actual = receipt['scoped_tool_residual_count']
    if type(expected_count) is not int or expected_count < 0:
        raise ResidualRejected(f'invalid expected count: {expected_count!r}')
    if actual != expected_count:
        raise ResidualMismatch(expected_count, actual)
    return {'status': 'consumed', 'residual_count': actual, 'digest': receipt['residual_digest']}


def replay_residual(receipt: dict) -> str:
    if not isinstance(receipt, dict):
        raise ResidualRejected('invalid receipt for replay')
    _validate_receipt_integrity(receipt)
    recomputed = _compute_digest(
        receipt['turn_id'], receipt['scoped_tool_residual_count'], receipt['effect_keys'])
    if recomputed != receipt['residual_digest']:
        raise ResidualRejected('replay digest mismatch: stored digest does not match recomputed')
    return recomputed


def handle_crash_rollback(state_snapshot: dict) -> dict:
    if not isinstance(state_snapshot, dict):
        raise ResidualRejected('state_snapshot must be a dict')
    schema = state_snapshot.get('schema')
    if not isinstance(schema, str) or not schema:
        raise ResidualRejected('invalid state snapshot schema')
    effect_keys = state_snapshot.get('effect_keys')
    if not isinstance(effect_keys, list):
        raise ResidualRejected('state snapshot missing effect_keys list')
    turn_id = state_snapshot.get('turn_id')
    if turn_id is None:
        raise ResidualRejected('crash snapshot missing turn_id; refusing fallback')
    if not _valid_hex32(turn_id):
        raise ResidualRejected('crash snapshot turn_id invalid')
    return emit_scoped_residual(effect_keys, turn_id)


def handoff_to_m04_allocation(residual_receipt: dict, currency: str = 'EUR',
                              source_date: str = '2024-01-01') -> tuple:
    _validate_receipt_integrity(residual_receipt)
    total = residual_receipt['scoped_tool_residual_count']
    if total < 0:
        raise ResidualRejected(f'negative residual count rejected before allocation: {total!r}')
    if total == 0:
        return ([], 0)
    phases = [
        PhaseInput(phase_id=f'residual_unit_{i}', weight=Decimal(1),
                   currency=currency, source_date=source_date)
        for i in range(total)
    ]
    return allocate_phases(total, phases)


def m03_crash_to_m04_allocate(state: ConversationState, turn_id: str,
                              currency: str = 'EUR', source_date: str = '2024-01-01') -> dict:
    snapshot = state.snapshot()
    snapshot['turn_id'] = turn_id
    residual = handle_crash_rollback(snapshot)
    expected_count = residual['scoped_tool_residual_count']
    consumed = consume_residual(residual, expected_count)
    allocations, remainder = handoff_to_m04_allocation(residual, currency, source_date)
    return {
        'residual': residual,
        'consumption': consumed,
        'm04_allocations': [(a.phase_id, a.allocated_units, a.residual) for a in allocations],
        'm04_remainder': remainder,
    }
