"""M04 rollback evidence negative boundary — production integration."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


class EvidenceOmissionError(Exception):
    """Raised when rollback evidence is omitted or invalid."""


class EvidenceIntegrityError(Exception):
    """Raised when provided hash does not match computed hash."""


class EvidenceDuplicateError(Exception):
    """Raised when an existing evidence slot would be overwritten."""


class RollbackExecutionError(Exception):
    """Raised when tool.rollback returns False (execution failure)."""


@runtime_checkable
class ToolRollbackPort(Protocol):
    """Contract matching deploy/conversation/chat.py rollback surface."""
    tool_id: str

    def rollback(self, scope: str) -> bool: ...


@dataclass
class RollbackAction:
    tool_id: str
    session_id: str
    scope: str
    evidence_hash: Optional[str] = None
    timestamp: float = field(default_factory=time.time)

    def compute_evidence(self) -> str:
        payload = f"{self.tool_id}:{self.session_id}:{self.scope}"
        return hashlib.sha256(payload.encode()).hexdigest()[:16]


@dataclass
class EvidenceRecord:
    action: RollbackAction
    evidence_hash: str
    retained_at: float = field(default_factory=time.time)


class RollbackEvidenceBoundary:
    def __init__(self) -> None:
        self._evidence_store: dict[str, EvidenceRecord] = {}

    def validate(self, action: RollbackAction) -> str:
        """Pre-flight validation: returns computed hash if all checks pass."""
        if not action.session_id:
            raise EvidenceOmissionError("Rollback rejected: empty session_id")
        if not action.scope:
            raise EvidenceOmissionError("Rollback rejected: empty scope")
        if not action.evidence_hash:
            raise EvidenceOmissionError(
                f"Rollback rejected: omitted evidence for tool={action.tool_id}")
        expected = action.compute_evidence()
        if action.evidence_hash != expected:
            raise EvidenceIntegrityError(
                f"Integrity violation: {action.evidence_hash!r} != {expected!r}")
        if action.evidence_hash in self._evidence_store:
            raise EvidenceDuplicateError(
                f"Evidence slot {action.evidence_hash!r} already occupied")
        return expected

    def submit_rollback(self, action: RollbackAction) -> EvidenceRecord:
        self.validate(action)
        record = EvidenceRecord(action=action, evidence_hash=action.evidence_hash)
        self._evidence_store[action.evidence_hash] = record
        return record

    def compensate(self, evidence_hash: str) -> bool:
        """Remove evidence on rollback failure — idempotent compensation."""
        if evidence_hash in self._evidence_store:
            del self._evidence_store[evidence_hash]
            return True
        return False

    def verify_evidence(self, evidence_hash: str, session_id: str) -> bool:
        record = self._evidence_store.get(evidence_hash)
        if record is None:
            return False
        return record.action.session_id == session_id

    def attempt_cross_session_replay(self, action: RollbackAction) -> bool:
        if not action.evidence_hash:
            raise EvidenceOmissionError("Replay rejected: omitted evidence")
        original = self._evidence_store.get(action.evidence_hash)
        if original is None:
            return False
        return original.action.session_id == action.session_id

    def get_rollback_count(self) -> int:
        return len(self._evidence_store)

    def measure_evidence_gap(self, actions: list[RollbackAction]) -> int:
        return sum(
            1 for a in actions
            if not a.evidence_hash or a.evidence_hash not in self._evidence_store
        )


class RollbackEvidenceIntegration:
    """Production-facing adapter: evidence gate BEFORE execution."""

    def __init__(self, session_id: str) -> None:
        if not session_id:
            raise EvidenceOmissionError("Integration requires non-empty session_id")
        self._session_id = session_id
        self._boundary = RollbackEvidenceBoundary()

    def execute_scoped_rollback(self, tool: ToolRollbackPort, scope: str) -> EvidenceRecord:
        """Evidence-gated rollback: validate first, execute second, compensate on failure."""
        if not scope:
            raise EvidenceOmissionError("scope must be non-empty")
        action = RollbackAction(
            tool_id=tool.tool_id, session_id=self._session_id, scope=scope)
        action.evidence_hash = action.compute_evidence()
        # Phase 1: pre-flight evidence validation (gate before execution)
        self._boundary.validate(action)
        # Phase 2: execute rollback via port
        result = tool.rollback(scope)
        # Phase 3: check boolean return — compensate and reject on failure
        if not result:
            raise RollbackExecutionError(
                f"Tool {tool.tool_id!r} returned False for scope={scope!r}")
        # Phase 4: retain evidence only after successful execution
        record = EvidenceRecord(action=action, evidence_hash=action.evidence_hash)
        self._boundary._evidence_store[action.evidence_hash] = record
        return record

    def verify(self, evidence_hash: str) -> bool:
        return self._boundary.verify_evidence(evidence_hash, self._session_id)

    def gap_count(self, actions: list[RollbackAction]) -> int:
        return self._boundary.measure_evidence_gap(actions)

    @property
    def rollback_count(self) -> int:
        return self._boundary.get_rollback_count()


def rollback_with_evidence_gate(
    boundary: RollbackEvidenceBoundary,
    tool_id: str,
    session_id: str,
    scope: str,
) -> EvidenceRecord:
    """Legacy entry-point preserved for backward compatibility."""
    action = RollbackAction(tool_id=tool_id, session_id=session_id, scope=scope)
    action.evidence_hash = action.compute_evidence()
    return boundary.submit_rollback(action)
