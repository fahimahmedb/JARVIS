"""Supersede streaming turn and restore cockpit focus with one receipt."""
import copy
import hashlib
import json
from typing import Any

REASON_SCHEMA_INVALID = 'SCHEMA_INVALID'
REASON_NO_ACTIVE_TURN = 'NO_ACTIVE_TURN'
REASON_ALREADY_SUPERSEDED = 'ALREADY_SUPERSEDED'
REASON_LATE_COMPLETION = 'LATE_COMPLETION'
REASON_SUPERSEDED = 'SUPERSEDED'
REASON_TURN_ID_CONFLICT = 'TURN_ID_CONFLICT'
STATUS_ACTIVE = 'ACTIVE'
STATUS_SUPERSEDED = 'SUPERSEDED'
STATUS_COMPLETED = 'COMPLETED'
RECEIPT_TYPE_SUPERSEDE = 'SUPERSEDE'
FOCUS_COMPOSER = 'COMPOSER'


class SupersedeRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 32 and all(c in '0123456789abcdef' for c in value)


def begin_turn(state: dict, conversation_id: str, turn_id: str, epoch: int) -> dict:
    if not _valid_id(conversation_id):
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'conversation_id must be 32 hex')
    if not _valid_id(turn_id):
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'turn_id must be 32 hex')
    if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 0:
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'epoch must be non-negative int')
    conv = state['conversations'].setdefault(conversation_id, {})
    if turn_id in conv:
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'turn_id already exists')
    conv[turn_id] = {'status': STATUS_ACTIVE, 'epoch': epoch, 'receipts': [], 'focus': None}
    state['active_turn'][conversation_id] = turn_id
    state['focus'] = 'STREAMING'
    return copy.deepcopy(conv[turn_id])


def supersede(state: dict, conversation_id: str, new_turn_id: str) -> dict:
    if not _valid_id(conversation_id) or not _valid_id(new_turn_id):
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'ids must be 32 hex')
    active = state['active_turn'].get(conversation_id)
    if active is None:
        raise SupersedeRefusal(REASON_NO_ACTIVE_TURN, 'no active turn to supersede')
    if new_turn_id == active:
        raise SupersedeRefusal(REASON_TURN_ID_CONFLICT, 'new_turn_id equals active turn')
    conv = state['conversations'][conversation_id]
    if new_turn_id in conv:
        raise SupersedeRefusal(REASON_TURN_ID_CONFLICT, f'turn {new_turn_id[:8]} already exists in conversation')
    active_data = conv[active]
    if active_data['status'] != STATUS_ACTIVE:
        raise SupersedeRefusal(REASON_ALREADY_SUPERSEDED, f'turn {active[:8]} is {active_data["status"]}')
    receipt = {
        'type': RECEIPT_TYPE_SUPERSEDE,
        'superseded_turn_id': active,
        'superseding_turn_id': new_turn_id,
        'conversation_id': conversation_id,
    }
    receipt['receipt_sha256'] = sha(canonical(receipt))
    active_data['status'] = STATUS_SUPERSEDED
    active_data['receipts'].append(copy.deepcopy(receipt))
    active_data['focus'] = FOCUS_COMPOSER
    state['active_turn'][conversation_id] = new_turn_id
    conv[new_turn_id] = {'status': STATUS_ACTIVE, 'epoch': active_data['epoch'] + 1, 'receipts': [], 'focus': None}
    state['focus'] = FOCUS_COMPOSER
    state['transcript'].append({'turn_id': active, 'event': 'superseded'})
    state['receipts'].append(copy.deepcopy(receipt))
    return copy.deepcopy(receipt)


def complete_turn(state: dict, conversation_id: str, turn_id: str) -> dict | None:
    if not _valid_id(conversation_id) or not _valid_id(turn_id):
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'ids must be 32 hex')
    conv = state['conversations'].get(conversation_id, {})
    turn = conv.get(turn_id)
    if turn is None:
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'unknown turn')
    if turn['status'] == STATUS_SUPERSEDED:
        raise SupersedeRefusal(REASON_LATE_COMPLETION, f'turn {turn_id[:8]} was superseded')
    if turn['status'] == STATUS_COMPLETED:
        raise SupersedeRefusal(REASON_SCHEMA_INVALID, 'already completed')
    turn['status'] = STATUS_COMPLETED
    active = state['active_turn'].get(conversation_id)
    if active == turn_id:
        del state['active_turn'][conversation_id]
        state['focus'] = FOCUS_COMPOSER
    return None


def supersede_receipt_count(state: dict, conversation_id: str) -> int:
    return sum(1 for r in state['receipts'] if r['type'] == RECEIPT_TYPE_SUPERSEDE and r['conversation_id'] == conversation_id)


def new_state() -> dict:
    return {'conversations': {}, 'active_turn': {}, 'focus': 'IDLE', 'transcript': [], 'receipts': []}
