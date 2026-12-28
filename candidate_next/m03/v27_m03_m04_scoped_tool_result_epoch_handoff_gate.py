"""M03->M04 scoped tool result epoch handoff continuity gate."""
from __future__ import annotations
import copy, hashlib, json
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
from typing import Any


def _canonical_json(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise HandoffRefusal('INVALID_PAYLOAD', f'non-serializable payload: {exc}') from exc


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


@dataclass
class LeaseFence:
    fence_id: str
    epoch: int
    lease_token: str


@dataclass
class ScopedToolResult:
    conversation_id: str
    idempotency_key: str
    epoch: int
    lease_fence: LeaseFence
    payload: dict
    total_minor_units: int
    phase_weights: list


@dataclass
class ContinuityReceipt:
    receipt_id: str
    conversation_id: str
    idempotency_key: str
    epoch: int
    fence_id: str
    allocations: list
    residual: int
    fingerprint: str


class HandoffRefusal(ValueError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason


def _validate_weight(w: Any, idx: int) -> Decimal:
    if isinstance(w, bool) or not isinstance(w, (int, float, Decimal)):
        raise HandoffRefusal('INVALID_WEIGHT', f'weight[{idx}] must be numeric, got {type(w).__name__}')
    d = Decimal(str(w))
    if not d.is_finite():
        raise HandoffRefusal('INVALID_WEIGHT', f'weight[{idx}] is non-finite')
    if d <= 0:
        raise HandoffRefusal('INVALID_WEIGHT', f'weight[{idx}] must be positive, got {d}')
    return d


def _validate_lease_fence(obj: Any) -> None:
    if not isinstance(obj, LeaseFence):
        raise HandoffRefusal('INVALID_FENCE', f'lease_fence must be LeaseFence, got {type(obj).__name__}')
    if not isinstance(obj.fence_id, str) or not obj.fence_id:
        raise HandoffRefusal('INVALID_FENCE', 'fence_id must be non-empty str')
    if isinstance(obj.epoch, bool) or not isinstance(obj.epoch, int) or obj.epoch < 0:
        raise HandoffRefusal('INVALID_FENCE', 'lease_fence.epoch must be non-negative int')


def emit_scoped_tool_result(turn: dict, lease_fence: LeaseFence, payload: dict,
                            total_minor_units: int, phase_weights: list) -> ScopedToolResult:
    if not isinstance(turn, dict):
        raise HandoffRefusal('INVALID_TURN', 'turn must be a dict')
    for f in ('conversation_id', 'idempotency_key', 'epoch'):
        if f not in turn:
            raise HandoffRefusal('INVALID_TURN', f'missing field {f}')
    if isinstance(turn['epoch'], bool) or type(turn['epoch']) is not int or turn['epoch'] < 0:
        raise HandoffRefusal('INVALID_EPOCH', 'epoch must be non-negative int, never bool')
    if not isinstance(lease_fence, LeaseFence):
        raise HandoffRefusal('INVALID_FENCE', f'lease_fence must be LeaseFence, got {type(lease_fence).__name__}')
    _validate_lease_fence(lease_fence)
    if lease_fence.epoch != turn['epoch']:
        raise HandoffRefusal('EPOCH_MISMATCH', f'fence epoch {lease_fence.epoch} != turn epoch {turn["epoch"]}')
    if not isinstance(payload, dict):
        raise HandoffRefusal('INVALID_PAYLOAD', 'payload must be a dict')
    if isinstance(total_minor_units, bool) or type(total_minor_units) is not int or total_minor_units < 0:
        raise HandoffRefusal('INVALID_UNITS', 'total_minor_units must be non-negative int')
    if not phase_weights:
        raise HandoffRefusal('EMPTY_PHASES', 'phase_weights must not be empty')
    for i, w in enumerate(phase_weights):
        _validate_weight(w, i)
    return ScopedToolResult(
        conversation_id=turn['conversation_id'],
        idempotency_key=turn['idempotency_key'],
        epoch=turn['epoch'],
        lease_fence=lease_fence,
        payload=copy.deepcopy(payload),
        total_minor_units=total_minor_units,
        phase_weights=list(phase_weights),
    )


def consume_scoped_tool_result(result: ScopedToolResult, expected_epoch: Any,
                               expected_fence_id: Any) -> ContinuityReceipt:
    if result is None:
        raise HandoffRefusal('MISSING_RECEIPT', 'scoped tool result is None')
    if not isinstance(result, ScopedToolResult):
        raise HandoffRefusal('INVALID_RECEIPT', f'not a ScopedToolResult, got {type(result).__name__}')
    if isinstance(expected_epoch, bool) or not isinstance(expected_epoch, int) or expected_epoch < 0:
        raise HandoffRefusal('INVALID_EPOCH', f'expected_epoch must be non-negative int, got {type(expected_epoch).__name__}')
    if not isinstance(expected_fence_id, str) or not expected_fence_id:
        raise HandoffRefusal('INVALID_FENCE', 'expected_fence_id must be non-empty str')
    if isinstance(result.epoch, bool) or not isinstance(result.epoch, int) or result.epoch < 0:
        raise HandoffRefusal('INVALID_EPOCH', 'result epoch invalid')
    _validate_lease_fence(result.lease_fence)
    if result.epoch != expected_epoch:
        raise HandoffRefusal('EPOCH_MISMATCH', f'result epoch {result.epoch} != expected {expected_epoch}')
    if result.lease_fence.fence_id != expected_fence_id:
        raise HandoffRefusal('STALE_FENCE', f'fence {result.lease_fence.fence_id} != expected {expected_fence_id}')
    if result.lease_fence.epoch != result.epoch:
        raise HandoffRefusal('FENCE_EPOCH_DRIFT', 'lease_fence.epoch != result.epoch')
    if isinstance(result.total_minor_units, bool) or not isinstance(result.total_minor_units, int) or result.total_minor_units < 0:
        raise HandoffRefusal('INVALID_UNITS', 'result total_minor_units must be non-negative int')
    if not isinstance(result.payload, dict):
        raise HandoffRefusal('INVALID_PAYLOAD', 'result payload must be a dict')
    allocations = _allocate_residual(result.total_minor_units, result.phase_weights)
    residual = result.total_minor_units - sum(a[1] for a in allocations)
    core = {'cid': result.conversation_id, 'iid': result.idempotency_key,
            'epoch': result.epoch, 'fence': expected_fence_id, 'alloc': allocations,
            'res': residual, 'payload': result.payload, 'units': result.total_minor_units}
    fingerprint = _sha256(_canonical_json(core))
    return ContinuityReceipt(
        receipt_id=fingerprint[:16], conversation_id=result.conversation_id,
        idempotency_key=result.idempotency_key, epoch=result.epoch,
        fence_id=expected_fence_id, allocations=allocations, residual=residual,
        fingerprint=fingerprint,
    )


def _allocate_residual(total: int, weights: list) -> list:
    if not weights:
        raise HandoffRefusal('EMPTY_PHASES', 'phase_weights must not be empty')
    decimal_weights = [_validate_weight(w, i) for i, w in enumerate(weights)]
    tw = sum(decimal_weights)
    if tw <= 0 or not tw.is_finite():
        raise HandoffRefusal('INVALID_WEIGHTS', 'total weight must be positive and finite')
    rows = []
    for i, w in enumerate(decimal_weights):
        unrounded = Decimal(total) * w / tw
        floored = int(unrounded.to_integral_value(rounding=ROUND_FLOOR))
        rows.append((f'p{i}', floored, unrounded - Decimal(floored)))
    rows.sort(key=lambda r: (-r[2], r[0]))
    remainder = total - sum(r[1] for r in rows)
    out = []
    for rank, (pid, floor_val, frac) in enumerate(rows):
        extra = 1 if rank < remainder else 0
        out.append((pid, floor_val + extra, extra))
    out.sort(key=lambda a: a[0])
    return out


def handoff_m03_to_m04(rollback_turn: dict, lease_fence: LeaseFence, payload: dict,
                       total_minor_units: int, phase_weights: list) -> ContinuityReceipt:
    result = emit_scoped_tool_result(rollback_turn, lease_fence, payload, total_minor_units, phase_weights)
    return consume_scoped_tool_result(result, rollback_turn['epoch'], lease_fence.fence_id)


def validate_m03_turn_shape(turn: Any) -> bool:
    """Confirm turn matches M03 validate_turn field contract without importing it."""
    if not isinstance(turn, dict):
        return False
    required = ('schema', 'conversation_id', 'idempotency_key', 'epoch', 'request')
    return all(f in turn for f in required)


def validate_m04_phase_shape(phase_id: Any, weight: Any) -> bool:
    """Confirm parameters satisfy M04 allocate_phases PhaseInput constraints."""
    if not isinstance(phase_id, str) or not phase_id:
        return False
    if isinstance(weight, bool) or not isinstance(weight, (int, float, Decimal)):
        return False
    d = Decimal(str(weight))
    return d.is_finite() and d > 0
