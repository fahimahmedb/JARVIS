"""Cockpit confirmation disambiguation after conversation turn rollback.

After M03 rolls back conversation turns, any cockpit confirmation bound to a
rolled-back turn is *stale* and must never be offered.  If multiple live
confirmations remain, explicit disambiguation is required.  Missing or
malformed rollback output fails closed with zero candidates offered.

Integration: consumes M03 TurnStore rollback_receipts and M05 gate confirmations.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from collections.abc import Mapping
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m03"))

try:
    from v27_m03_conversation_turn_crash_idempotent_rollback import TurnStore as _TurnStore
except ImportError:
    _TurnStore = None  # type: ignore[assignment,misc]

from v27_m05_cockpit_confirmation_turn_binding_gate import (
    require_confirmation,
    build_action_request,
    confirm_for_request,
)

_HEX32_RE = re.compile(r'^[0-9a-f]{32}$')

ERROR_NO_ROLLBACK_OUTPUT = 'NO_ROLLBACK_OUTPUT'
ERROR_MALFORMED_ROLLBACK = 'MALFORMED_ROLLBACK_OUTPUT'
ERROR_STALE_OFFERED = 'STALE_CONFIRMATION_OFFERED'
ERROR_AMBIGUOUS = 'AMBIGUOUS_CONFIRMATION'
ERROR_NO_CANDIDATES = 'NO_CANDIDATES_REMAIN'
ERROR_NOT_MAPPING = 'INPUT_NOT_MAPPING'
ERROR_CONFIRMATION_INVALID = 'CONFIRMATION_INVALID'


class DisambiguationRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX32_RE.fullmatch(value))


def _is_turnstore(obj: Any) -> bool:
    """Duck-type check for M03 TurnStore without hard import dependency."""
    if _TurnStore is not None and isinstance(obj, _TurnStore):
        return True
    return hasattr(obj, 'rollback_receipts') and isinstance(obj.rollback_receipts, dict)


def require_rollback_output(rollback: Any) -> frozenset[str]:
    """Extract rolled-back turn keys from M03 TurnStore rollback_receipts or raw list/dict."""
    if rollback is None:
        raise DisambiguationRefusal(ERROR_NO_ROLLBACK_OUTPUT, 'rollback output is None')
    if _is_turnstore(rollback):
        turns = list(rollback.rollback_receipts.keys())
    elif isinstance(rollback, Mapping):
        if 'rolled_back_turns' in rollback:
            turns = rollback['rolled_back_turns']
        else:
            turns = list(rollback.keys())
    elif isinstance(rollback, (list, tuple)):
        turns = list(rollback)
    else:
        raise DisambiguationRefusal(ERROR_MALFORMED_ROLLBACK, type(rollback).__name__)
    if not isinstance(turns, (list, tuple)):
        raise DisambiguationRefusal(ERROR_MALFORMED_ROLLBACK, 'turns not iterable')
    for t in turns:
        if not _valid_id(t):
            raise DisambiguationRefusal(ERROR_MALFORMED_ROLLBACK, f'invalid turn id: {t!r}')
    return frozenset(turns)


def validate_confirmation(conf: Any) -> dict:
    """Validate via M05 gate's require_confirmation; wrap failures."""
    try:
        return require_confirmation(conf)
    except Exception as exc:
        raise DisambiguationRefusal(ERROR_CONFIRMATION_INVALID, str(exc)[:128]) from exc


def disambiguate(rollback_output: Any, pending_confirmations: Any) -> dict:
    """Disambiguate confirmations after rollback using real M03/M05 interfaces."""
    rolled_back = require_rollback_output(rollback_output)
    if not isinstance(pending_confirmations, (list, tuple)):
        raise DisambiguationRefusal(ERROR_NOT_MAPPING, 'pending_confirmations must be iterable')
    live: list[dict] = []
    stale_count = 0
    for raw in pending_confirmations:
        conf = validate_confirmation(raw)
        if conf['turn'] in rolled_back:
            stale_count += 1
            continue
        live.append(conf)
    if len(live) == 0:
        raise DisambiguationRefusal(ERROR_NO_CANDIDATES, f'{stale_count} stale excluded, none remain')
    if len(live) == 1:
        return {'status': 'UNIQUE', 'confirmation': live[0], 'stale_excluded': stale_count}
    return {'status': 'AMBIGUOUS', 'candidates': live, 'stale_excluded': stale_count,
            'disambiguation_digest': _sha(_canonical([c['action_id'] for c in live]))}


def confirm_unique(rollback_output: Any, pending_confirmations: Any) -> dict:
    """Return single live confirmation or raise AMBIGUOUS/NO_CANDIDATES."""
    result = disambiguate(rollback_output, pending_confirmations)
    if result['status'] == 'AMBIGUOUS':
        raise DisambiguationRefusal(ERROR_AMBIGUOUS, f'{len(result["candidates"])} candidates remain')
    return result['confirmation']
