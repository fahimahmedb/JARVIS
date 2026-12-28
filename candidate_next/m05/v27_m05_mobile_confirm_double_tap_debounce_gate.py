"""Mobile confirm double-tap debounce gate with receipt digest readback."""
import hashlib, json, time, re
from types import MappingProxyType
from typing import Optional

_HEX64 = re.compile(r'^[0-9a-f]{64}$')

class DebounceRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def _canonical(value: dict) -> str:
    """Canonical JSON matching cockpit gate's canonical() exactly."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def _canonical_confirm(confirmation_id: str) -> str:
    return _canonical({'confirmation_id': confirmation_id, 'schema': 'm05.mobile.confirm.v1'})

def receipt_stable(gate: 'DoubleTapDebounceGate', expected_id: str) -> bool:
    r = gate.receipt
    return r is not None and r['confirmation_id'] == expected_id and bool(_HEX64.fullmatch(r['receipt_digest']))

class DoubleTapDebounceGate:
    """Arms on first tap; second tap within window emits one confirm + receipt."""

    def __init__(self, debounce_window_s: float = 0.5) -> None:
        if not isinstance(debounce_window_s, (int, float)) or debounce_window_s <= 0:
            raise DebounceRefusal('INVALID_WINDOW', str(debounce_window_s))
        self._window = float(debounce_window_s)
        self._state: str = 'IDLE'
        self._armed_at: Optional[float] = None
        self._confirm_id: Optional[str] = None
        self._receipt: Optional[dict] = None
        self._receipt_proxy: Optional[MappingProxyType] = None
        self._clock = time.monotonic

    @property
    def state(self) -> str:
        return self._state

    @property
    def receipt(self) -> Optional[MappingProxyType]:
        return self._receipt_proxy

    def tap(self, confirmation_id: str, now: Optional[float] = None) -> Optional[MappingProxyType]:
        if not isinstance(confirmation_id, str) or not _HEX64.fullmatch(confirmation_id):
            raise DebounceRefusal('INVALID_CONFIRMATION_ID', repr(confirmation_id)[:32])
        t = self._clock() if now is None else now
        if not isinstance(t, (int, float)):
            raise DebounceRefusal('INVALID_CLOCK_VALUE', repr(t)[:32])
        if self._state == 'IDLE':
            self._state = 'ARMED'
            self._armed_at = t
            self._confirm_id = confirmation_id
            return None
        if self._state == 'ARMED':
            delta = t - self._armed_at
            if delta < 0:
                raise DebounceRefusal('CLOCK_REGRESSION', f'delta={delta}')
            if delta > self._window:
                self._state = 'ARMED'
                self._armed_at = t
                self._confirm_id = confirmation_id
                return None
            self._state = 'IN_FLIGHT'
            digest = _sha(_canonical_confirm(self._confirm_id))
            self._receipt = {'confirmation_id': self._confirm_id, 'receipt_digest': digest}
            self._receipt_proxy = MappingProxyType(self._receipt)
            return self._receipt_proxy
        if self._state == 'IN_FLIGHT':
            return None
        raise DebounceRefusal('UNKNOWN_STATE', self._state)

    def cancel(self) -> None:
        if self._state == 'ARMED':
            self._state = 'IDLE'
            self._armed_at = None
            self._confirm_id = None
        elif self._state == 'IN_FLIGHT':
            raise DebounceRefusal('CANCEL_AFTER_EMIT', 'confirm already emitted')

    def dismiss(self) -> None:
        if self._state == 'ARMED':
            self._state = 'IDLE'
            self._armed_at = None
            self._confirm_id = None
        elif self._state == 'IN_FLIGHT':
            raise DebounceRefusal('DISMISS_AFTER_EMIT', 'confirm already emitted')
