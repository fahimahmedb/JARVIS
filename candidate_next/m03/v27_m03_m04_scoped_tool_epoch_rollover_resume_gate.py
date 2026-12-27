"""M03-M04 scoped tool epoch rollover resume gate.

Integration adapter for deploy/conversation/chat.py caller pattern:
    gate = EpochRolloverResumeGate()
    result = gate.handle_tool_call(request_id, scope, tool_executor)
    # on epoch boundary:
    gate.rollover()
    result = gate.resume_after_rollover(request_id, scope, tool_executor)
"""
import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Callable, Any


class GateDecision(Enum):
    PROCEED = "proceed"
    RESUME = "resume"
    REJECT_STALE = "reject_stale"
    QUARANTINE = "quarantine"


@dataclass
class EpochGrant:
    epoch: int
    request_id: str
    scope_digest: str
    granted_at: float = field(default_factory=time.time)


@dataclass
class CompletedRecord:
    request_id: str
    epoch: int
    scope_digest: str
    tool_result: Any


@dataclass
class GateResult:
    decision: GateDecision
    request_id: str
    tool_result: Optional[Any] = None
    retry_hint: Optional[str] = None


def compute_scope_digest(scope: dict) -> str:
    canonical = str(sorted(scope.items()))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


class EpochRolloverResumeGate:
    def __init__(self):
        self._epoch = 1
        self._active_grants: Dict[str, EpochGrant] = {}
        self._stale_grants: Dict[str, EpochGrant] = {}
        self._completed: Dict[str, CompletedRecord] = {}
        self._quarantined: Dict[str, str] = {}

    @property
    def epoch(self) -> int:
        return self._epoch

    def rollover(self):
        self._epoch += 1
        self._stale_grants.update(self._active_grants)
        self._active_grants.clear()

    def grant(self, request_id: str, scope: dict) -> EpochGrant:
        g = EpochGrant(epoch=self._epoch, request_id=request_id,
                       scope_digest=compute_scope_digest(scope))
        self._active_grants[request_id] = g
        return g

    def _is_quarantined(self, request_id: str) -> bool:
        return request_id in self._quarantined

    def evaluate(self, request_id: str, scope: dict,
                 tool_executor: Optional[Callable] = None) -> GateResult:
        digest = compute_scope_digest(scope)
        if self._is_quarantined(request_id):
            return GateResult(GateDecision.QUARANTINE, request_id,
                              retry_hint="retry required: prior quarantine persists")
        completed = self._completed.get(request_id)
        if completed is not None:
            if completed.scope_digest != digest:
                self._quarantined[request_id] = digest
                return GateResult(GateDecision.QUARANTINE, request_id,
                                  retry_hint="retry required: scope mismatch on resume")
            if completed.epoch != self._epoch:
                return GateResult(GateDecision.REJECT_STALE, request_id,
                                  retry_hint="retry: completed in prior epoch, rollover required")
            return GateResult(GateDecision.RESUME, request_id,
                              tool_result=completed.tool_result)
        stale = self._stale_grants.get(request_id)
        if stale is not None:
            return GateResult(GateDecision.REJECT_STALE, request_id,
                              retry_hint="retry: stale epoch grant rejected")
        grant = self._active_grants.get(request_id)
        if grant is None:
            self.grant(request_id, scope)
            if tool_executor:
                result = tool_executor(scope)
                self._completed[request_id] = CompletedRecord(
                    request_id, self._epoch, digest, result)
                return GateResult(GateDecision.PROCEED, request_id, result)
            return GateResult(GateDecision.PROCEED, request_id)
        if grant.scope_digest != digest:
            self._quarantined[request_id] = digest
            return GateResult(GateDecision.QUARANTINE, request_id,
                              retry_hint="retry required: scope mismatch quarantined")
        if tool_executor:
            result = tool_executor(scope)
            self._completed[request_id] = CompletedRecord(
                request_id, self._epoch, digest, result)
            return GateResult(GateDecision.PROCEED, request_id, result)
        return GateResult(GateDecision.PROCEED, request_id)

    def resume_after_rollover(self, request_id: str, scope: dict,
                              tool_executor: Optional[Callable] = None) -> GateResult:
        digest = compute_scope_digest(scope)
        if self._is_quarantined(request_id):
            return GateResult(GateDecision.QUARANTINE, request_id,
                              retry_hint="retry: prior quarantine persists")
        # Completed record takes precedence: a finished M04 execution continues
        # across the epoch boundary with the same request id and scope digest.
        completed = self._completed.get(request_id)
        if completed is not None:
            if completed.scope_digest != digest:
                self._quarantined[request_id] = digest
                return GateResult(GateDecision.QUARANTINE, request_id,
                                  retry_hint="retry required: scope mismatch on rollover resume")
            self.grant(request_id, scope)
            return GateResult(GateDecision.RESUME, request_id,
                              tool_result=completed.tool_result)
        stale = self._stale_grants.get(request_id)
        if stale is not None:
            if stale.scope_digest != digest:
                self._quarantined[request_id] = digest
                return GateResult(GateDecision.QUARANTINE, request_id,
                                  retry_hint="retry: stale grant scope mismatch")
            return GateResult(GateDecision.REJECT_STALE, request_id,
                              retry_hint="retry: stale epoch grant rejected pre-resume")
        self.grant(request_id, scope)
        if tool_executor:
            result = tool_executor(scope)
            self._completed[request_id] = CompletedRecord(
                request_id, self._epoch, digest, result)
            return GateResult(GateDecision.RESUME, request_id, result)
        return GateResult(GateDecision.RESUME, request_id)

    def handle_tool_call(self, request_id: str, scope: dict,
                         tool_executor: Callable) -> GateResult:
        """Single entry point matching chat.py caller pattern."""
        return self.evaluate(request_id, scope, tool_executor)
