"""M03 conversation start gated by M01 release readiness receipt."""
from __future__ import annotations
import hashlib
import json
import time
import threading
from typing import Any, Dict, Optional, List

DECISION_PASS = "PASS"
DECISION_FAIL = "FAIL"
ABSTAIN = "ABSTAIN"

_registry_lock = threading.Lock()
_started_turns: set = set()


def reset_registry():
    """Clear the internal turn registry (for testing isolation)."""
    global _started_turns
    with _registry_lock:
        _started_turns = set()


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_receipt(decision: str, gate_sha256: str, source_refs: List[str],
                 now: Optional[float] = None, ttl: float = 300.0) -> Dict[str, Any]:
    ts = now if now is not None else time.time()
    receipt = {
        "receipt_id": _sha256(f"{gate_sha256}:{ts}:{decision}"),
        "decision": decision,
        "gate_sha256": gate_sha256,
        "source_refs": sorted(source_refs),
        "issued_at": ts,
        "expires_at": ts + ttl,
    }
    receipt["receipt_sha256"] = _sha256(_canonical(receipt))
    return receipt


def validate_receipt(receipt: Optional[Dict[str, Any]], now: Optional[float] = None) -> Dict[str, Any]:
    ts = now if now is not None else time.time()
    if receipt is None:
        return {"valid": False, "reason": "receipt_missing"}
    stored = receipt.get("receipt_sha256")
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    recomputed = _sha256(_canonical(body))
    if stored != recomputed:
        return {"valid": False, "reason": "receipt_integrity"}
    if receipt.get("decision") != DECISION_PASS:
        return {"valid": False, "reason": "receipt_decision_fail"}
    if ts >= receipt.get("expires_at", 0):
        return {"valid": False, "reason": "receipt_stale"}
    return {"valid": True, "reason": None}


def start_conversation_turn(
    readiness_receipt: Optional[Dict[str, Any]],
    turn_id: str,
    user_message: str,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Gate M03 conversation start on M01 readiness receipt.

    Duplicate detection is persistent via internal registry; no caller
    state injection required.
    """
    with _registry_lock:
        if turn_id in _started_turns:
            return {"status": ABSTAIN, "turn_id": turn_id, "receipt_id": None,
                    "reason": "duplicate_turn"}
        validation = validate_receipt(readiness_receipt, now=now)
        if not validation["valid"]:
            return {"status": ABSTAIN, "turn_id": turn_id, "receipt_id": None,
                    "reason": validation["reason"]}
        _started_turns.add(turn_id)
    turn = {
        "turn_id": turn_id,
        "user_message": user_message,
        "receipt_id": readiness_receipt["receipt_id"],
        "gate_sha256": readiness_receipt["gate_sha256"],
        "status": DECISION_PASS,
    }
    return {"status": DECISION_PASS, "turn": turn, "receipt_id": readiness_receipt["receipt_id"]}
