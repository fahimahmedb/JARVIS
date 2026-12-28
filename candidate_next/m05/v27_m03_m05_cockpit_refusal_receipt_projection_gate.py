"""M03 refusal receipt projection into M05 cockpit conversation state.

Pure, deterministic state projection for PRODUCT:F03.  No network, no I/O,
no production mutation: callers provide a transport callable and a clock value.
"""
from dataclasses import dataclass, replace
from typing import Any, Mapping, Optional

KIND_REFUSAL = "refusal"
KIND_SUCCESS = "success"


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@dataclass(frozen=True)
class RefusalReceipt:
    """Receipt returned by M03 for a conversation turn."""

    turn_id: Optional[str] = None
    kind: str = KIND_REFUSAL
    issued_at: Any = None
    reason: str = ""

    def as_dict(self) -> dict:
        return {
            "turn_id": self.turn_id,
            "kind": self.kind,
            "issued_at": self.issued_at,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class CockpitConversationState:
    """Projectable cockpit state.  Optimistic spinner is explicit."""

    active_turn_id: Optional[str] = None
    spinner_active: bool = False
    retry_blocked: bool = False
    last_receipt: Optional[dict] = None


def _coerce_receipt(raw: Any) -> Optional[RefusalReceipt]:
    if raw is None:
        return None
    if isinstance(raw, RefusalReceipt):
        return raw
    if isinstance(raw, Mapping):
        return RefusalReceipt(
            turn_id=raw.get("turn_id"),
            kind=raw.get("kind", ""),
            issued_at=raw.get("issued_at"),
            reason=raw.get("reason", "") or "",
        )
    return None


def _is_stale(receipt: RefusalReceipt, now: Any, ttl: Any) -> bool:
    if not _is_number(receipt.issued_at) or not _is_number(now) or not _is_number(ttl):
        return True
    if ttl < 0:
        return True
    age = now - receipt.issued_at
    return age < 0 or age > ttl


def _is_valid_receipt(
    receipt: Optional[RefusalReceipt],
    expected_turn_id: Optional[str],
    now: Any,
    ttl: Any,
) -> bool:
    if receipt is None:
        return False
    if not isinstance(receipt.turn_id, str) or not receipt.turn_id:
        return False
    if receipt.kind not in (KIND_REFUSAL, KIND_SUCCESS):
        return False
    if expected_turn_id is not None and receipt.turn_id != expected_turn_id:
        return False
    return not _is_stale(receipt, now, ttl)


def project_receipt(
    state: CockpitConversationState,
    receipt: Any,
    *,
    expected_turn_id: Optional[str] = None,
    now: Any,
    ttl: float = 300.0,
) -> CockpitConversationState:
    """Project an M03 receipt into cockpit state.

    Success: clear spinner, do not clear a valid active turn, allow retry.
    Refusal, missing, stale, mismatched or malformed: clear active state and
    block retry so the cockpit never retains an optimistic spinner.
    """
    parsed = _coerce_receipt(receipt)
    if _is_valid_receipt(parsed, expected_turn_id, now, ttl) and parsed.kind == KIND_SUCCESS:
        return replace(
            state,
            spinner_active=False,
            retry_blocked=False,
            last_receipt=parsed.as_dict(),
        )
    projected = parsed.as_dict() if parsed is not None else None
    return replace(
        state,
        active_turn_id=None,
        spinner_active=False,
        retry_blocked=True,
        last_receipt=projected,
    )


def send_turn(
    state: CockpitConversationState,
    turn_id: str,
    m03_callable,
    *,
    now: Any,
    ttl: float = 300.0,
) -> CockpitConversationState:
    """Send a turn through M03 and project the returned receipt.

    An optimistic active spinner is set before the call.  If retry is already
    blocked, M03 is not called and the blocked state is preserved.
    """
    if state.retry_blocked:
        return state
    optimistic = replace(
        state,
        active_turn_id=turn_id,
        spinner_active=True,
        retry_blocked=False,
    )
    receipt = m03_callable(turn_id)
    return project_receipt(
        optimistic,
        receipt,
        expected_turn_id=turn_id,
        now=now,
        ttl=ttl,
    )
