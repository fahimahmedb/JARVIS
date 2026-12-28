"""Mobile confirm double-tap debounce gate wired to real M05 cockpit binding and M06 readback."""

import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

_M05_DIR = str(Path(__file__).resolve().parent)
_M06_DIR = str(Path(__file__).resolve().parent.parent / 'm06')
for _p in (_M05_DIR, _M06_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from v27_m05_cockpit_confirmation_turn_binding_gate import (
    build_action_request, confirm_for_request, require_action_request,
    require_confirmation, check_binding, ConfirmationBindingRefusal, sha, canonical,
)
from owner_1227d_review_receipt_digest_readback import (
    read_review_identity, build_local_receipt,
)

DEFAULT_DEBOUNCE_MS = 400


class MobileConfirmDebounced(RuntimeError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


class MobileConfirmDoubleTapDebounceGate:
    """Gate: debounce first, then cockpit binding, then M06 readback before confirm dispatch."""

    def __init__(self, *, debounce_ms: int = DEFAULT_DEBOUNCE_MS,
                 readback_fn: Optional[Any] = None) -> None:
        self._debounce_ms = debounce_ms
        self._readback_fn = readback_fn or read_review_identity
        self._last_dispatch_ts: Optional[float] = None
        self._dispatch_count = 0
        self._readback_call_count = 0
        self._focus = 'cancel'
        self._last_receipt: Optional[Dict[str, Any]] = None

    @property
    def dispatch_count(self) -> int:
        return self._dispatch_count

    @property
    def readback_call_count(self) -> int:
        return self._readback_call_count

    @property
    def focus(self) -> str:
        return self._focus

    def reset(self) -> None:
        self._last_dispatch_ts = None
        self._dispatch_count = 0
        self._readback_call_count = 0
        self._focus = 'cancel'
        self._last_receipt = None

    def invoke_readback(self, receipt: Any, handoff: Any,
                        expected_sha256: Optional[str]) -> Dict[str, Any]:
        result = self._readback_fn(receipt, handoff, expected_sha256)
        self._readback_call_count += 1
        self._last_receipt = result
        return result

    def attempt_confirm(self, *, receipt: Any, handoff: Any,
                        expected_sha256: Optional[str],
                        now_ms: Optional[float] = None,
                        request: Optional[dict] = None,
                        confirmation: Optional[dict] = None) -> Dict[str, Any]:
        if now_ms is None:
            now_ms = time.monotonic() * 1000
        if self._last_dispatch_ts is not None:
            elapsed = now_ms - self._last_dispatch_ts
            if elapsed < self._debounce_ms:
                self._focus = 'cancel'
                return {'dispatched': False, 'reason': 'DOUBLE_TAP_SUPPRESSED',
                        'focus': self._focus, 'dispatch_count': self._dispatch_count,
                        'readback_called': False}
        if request is not None and confirmation is not None:
            try:
                verdict = check_binding(request, confirmation)
                if verdict.get('verdict') != 'BOUND':
                    self._focus = 'cancel'
                    return {'dispatched': False, 'reason': 'BINDING_NOT_BOUND',
                            'focus': self._focus, 'dispatch_count': self._dispatch_count,
                            'readback_called': False}
            except (ConfirmationBindingRefusal, Exception) as exc:
                self._focus = 'cancel'
                return {'dispatched': False, 'reason': 'BINDING_REFUSED',
                        'focus': self._focus, 'dispatch_count': self._dispatch_count,
                        'readback_called': False}
        rb = self.invoke_readback(receipt, handoff, expected_sha256)
        if not rb.get('positive', False):
            self._focus = 'cancel'
            return {'dispatched': False, 'reason': rb.get('reason', 'READBACK_FAILED'),
                    'focus': self._focus, 'dispatch_count': self._dispatch_count,
                    'readback_called': True}
        self._last_dispatch_ts = now_ms
        self._dispatch_count += 1
        self._focus = 'confirmed'
        return {'dispatched': True, 'reason': None,
                'focus': self._focus, 'dispatch_count': self._dispatch_count,
                'readback_called': True}
