"""M01 Activation-Denial Rollback with Retained Evidence for M06 handoff."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class RollbackEvidence:
    session_id: str
    denial_reason: str
    rolled_back_at: float
    state_checksum: str
    payload: dict = field(default_factory=dict)

    def integrity_hash(self) -> str:
        raw = json.dumps(
            {"sid": self.session_id, "reason": self.denial_reason,
             "ts": self.rolled_back_at, "payload": self.payload}, sort_keys=True
        ).encode()
        return hashlib.sha256(raw).hexdigest()[:16]

    def verify(self) -> bool:
        return self.state_checksum == self.integrity_hash()


class BoundedRefusal(Exception):
    pass


class RollbackStore:
    def __init__(self) -> None:
        self._sessions: Dict[str, List[RollbackEvidence]] = {}

    def record(self, ev: RollbackEvidence) -> None:
        self._sessions.setdefault(ev.session_id, []).append(ev)

    def retrieve(self, session_id: str) -> List[RollbackEvidence]:
        return list(self._sessions.get(session_id, []))

    def retrieve_by_reason(self, session_id: str, reason: str) -> Optional[RollbackEvidence]:
        for ev in self._sessions.get(session_id, []):
            if ev.denial_reason == reason:
                return ev
        return None

    def exists(self, session_id: str, reason: str) -> bool:
        return self.retrieve_by_reason(session_id, reason) is not None

    def clear(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    @property
    def session_count(self) -> int:
        return len(self._sessions)

    @property
    def total_evidence_count(self) -> int:
        return sum(len(v) for v in self._sessions.values())


class M06RecetteAdapter:
    def __init__(self) -> None:
        self._received: List[RollbackEvidence] = []
        self._handed_off: set = set()

    def receive(self, evidence: List[RollbackEvidence]) -> dict:
        if not evidence:
            raise BoundedRefusal("M06 received empty evidence")
        for ev in evidence:
            if not ev.verify():
                raise BoundedRefusal("M06 integrity validation failed")
        new_items = [e for e in evidence if e.session_id not in self._handed_off]
        self._received.extend(new_items)
        self._handed_off.add(evidence[0].session_id)
        return {"accepted": len(new_items), "total_received": len(self._received),
                "session_ids": sorted({e.session_id for e in evidence})}

    @property
    def received(self) -> List[RollbackEvidence]:
        return list(self._received)

    @property
    def handed_off_sessions(self) -> int:
        return len(self._handed_off)


class ActivationDenialRollback:
    def __init__(self, store: Optional[RollbackStore] = None,
                 m06_adapter: Optional[M06RecetteAdapter] = None) -> None:
        self._store = store or RollbackStore()
        self._m06 = m06_adapter or M06RecetteAdapter()

    def detect_denial(self, activation_result) -> Optional[str]:
        if not isinstance(activation_result, dict):
            return "malformed_activation_response"
        if activation_result.get("status") == "denied":
            return activation_result.get("reason", "unknown_denial")
        return None

    def execute_rollback(self, session_id: str, denial_reason: str,
                         state_snapshot: dict) -> RollbackEvidence:
        if not session_id:
            raise BoundedRefusal("session_id required")
        if not denial_reason:
            raise BoundedRefusal("denial_reason required")
        existing = self._store.retrieve_by_reason(session_id, denial_reason)
        if existing is not None:
            return existing
        evidence = RollbackEvidence(
            session_id=session_id, denial_reason=denial_reason,
            rolled_back_at=time.time(), state_checksum="",
            payload=dict(state_snapshot),
        )
        evidence.state_checksum = evidence.integrity_hash()
        self._store.record(evidence)
        return evidence

    def handoff_to_m06(self, session_id: str) -> dict:
        evidence = self._store.retrieve(session_id)
        if not evidence:
            raise BoundedRefusal("no rollback evidence for session")
        valid = [e for e in evidence if e.verify()]
        if len(valid) != len(evidence):
            raise BoundedRefusal("evidence integrity check failed")
        return self._m06.receive(valid)

    @property
    def m06_received(self) -> List[RollbackEvidence]:
        return self._m06.received

    @property
    def regression_metric(self) -> dict:
        return {"sessions": self._store.session_count,
                "evidence": self._store.total_evidence_count,
                "m06_total": len(self._m06.received),
                "m06_sessions": self._m06.handed_off_sessions}


def on_activation_denied(session_id: str, activation_result: dict,
                         state_snapshot: dict, rb: ActivationDenialRollback) -> dict:
    """Integration entry point callable from deploy/conversation/chat.py."""
    reason = rb.detect_denial(activation_result)
    if reason is None:
        return {"status": "no_denial"}
    rb.execute_rollback(session_id, reason, state_snapshot)
    return rb.handoff_to_m06(session_id)
