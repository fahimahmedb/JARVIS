"""Scoped tool revocation mid-journey paraphrase gate with runtime integration interfaces."""
from __future__ import annotations
import hashlib, re, time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class ScopeStatus(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    MISSING = "missing"


class GateDecision(Enum):
    ALLOW = "allow"
    REFUSE = "refuse"


@dataclass(frozen=True)
class ScopeGrant:
    tool_id: str
    scope: str
    granted_at: float
    revocation_evidence: Optional[str] = None
    revoked_at: Optional[float] = None

    @property
    def status(self) -> ScopeStatus:
        if self.revoked_at is not None and self.revocation_evidence:
            return ScopeStatus.REVOKED
        if self.revoked_at is not None and not self.revocation_evidence:
            return ScopeStatus.MISSING
        return ScopeStatus.ACTIVE


@dataclass(frozen=True)
class RefusalReceipt:
    request_hash: str
    tool_id: str
    scope: str
    reason: str
    journey_id: str
    timestamp: float
    similarity_score: float
    deterministic: bool = True

    def to_dict(self) -> dict:
        return {"request_hash": self.request_hash, "tool_id": self.tool_id,
                "scope": self.scope, "reason": self.reason, "journey_id": self.journey_id,
                "timestamp": self.timestamp, "similarity_score": self.similarity_score,
                "deterministic": self.deterministic}


@dataclass
class ToolCallContext:
    """Mirrors deploy/tools/registry.py dispatch context."""
    tool_id: str
    scope: str
    arguments: dict
    journey_id: str
    turn: int = 0


@dataclass
class ConversationTurn:
    """Mirrors deploy/conversation/chat.py turn envelope."""
    journey_id: str
    user_text: str
    tool_call: Optional[ToolCallContext] = None
    turn_index: int = 0


def _tokenize(text: str) -> set:
    return set(re.findall(r'[a-z0-9]+', text.lower()))


def _jaccard_similarity(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _hash_request(text: str, tool_id: str, scope: str) -> str:
    return hashlib.sha256(f"{text}|{tool_id}|{scope}".encode()).hexdigest()[:16]


@dataclass
class Journey:
    journey_id: str
    grants: List[ScopeGrant] = field(default_factory=list)
    executions: List[dict] = field(default_factory=list)
    turn_count: int = 0

    def grant(self, tool_id: str, scope: str) -> ScopeGrant:
        g = ScopeGrant(tool_id=tool_id, scope=scope, granted_at=time.time())
        self.grants.append(g)
        return g

    def revoke(self, tool_id: str, scope: str, evidence: str) -> bool:
        for i, g in enumerate(self.grants):
            if g.tool_id == tool_id and g.scope == scope and g.status == ScopeStatus.ACTIVE:
                self.grants[i] = ScopeGrant(tool_id=g.tool_id, scope=g.scope,
                    granted_at=g.granted_at, revocation_evidence=evidence, revoked_at=time.time())
                return True
        return False

    def execute(self, tool_id: str, scope: str, payload: dict) -> dict:
        result = {"tool_id": tool_id, "scope": scope, "payload": payload, "status": "ok"}
        self.executions.append(result)
        return result

    def prior_requests(self, tool_id: str, scope: str) -> List[str]:
        return [e["payload"].get("text", "") for e in self.executions
                if e["tool_id"] == tool_id and e["scope"] == scope]


SIMILARITY_THRESHOLD = 0.3


class ParaphraseGate:
    """Gate detecting paraphrased requests after mid-journey scope revocation."""

    def __init__(self, threshold: float = SIMILARITY_THRESHOLD):
        self._journeys: Dict[str, Journey] = {}
        self._threshold = threshold
        self._refusals: List[RefusalReceipt] = []

    def create_journey(self, journey_id: str) -> Journey:
        j = Journey(journey_id=journey_id)
        self._journeys[journey_id] = j
        return j

    def get_journey(self, journey_id: str) -> Optional[Journey]:
        return self._journeys.get(journey_id)

    def evaluate(self, journey_id: str, tool_id: str, scope: str, request_text: str) -> tuple:
        journey = self._journeys.get(journey_id)
        if journey is None:
            return GateDecision.REFUSE, self._make_receipt(request_text, tool_id, scope, journey_id, "journey_not_found", 0.0)
        grant = self._find_grant(journey, tool_id, scope)
        if grant is None:
            return GateDecision.REFUSE, self._make_receipt(request_text, tool_id, scope, journey_id, "no_scope_grant", 0.0)
        if grant.status == ScopeStatus.MISSING:
            return GateDecision.REFUSE, self._make_receipt(request_text, tool_id, scope, journey_id, "revocation_evidence_missing", 0.0)
        if grant.status == ScopeStatus.REVOKED:
            priors = journey.prior_requests(tool_id, scope)
            max_sim = max((_jaccard_similarity(request_text, p) for p in priors), default=0.0)
            reason = "scope_revoked_paraphrase" if max_sim >= self._threshold else "scope_revoked"
            return GateDecision.REFUSE, self._make_receipt(request_text, tool_id, scope, journey_id, reason, max_sim)
        result = journey.execute(tool_id, scope, {"text": request_text})
        return GateDecision.ALLOW, result

    def dispatch(self, ctx: ToolCallContext) -> tuple:
        """Registry integration point: gate a ToolCallContext before execution."""
        text = str(ctx.arguments.get("text", ctx.arguments.get("query", "")))
        return self.evaluate(ctx.journey_id, ctx.tool_id, ctx.scope, text)

    def gate_turn(self, turn: ConversationTurn) -> tuple:
        """Chat integration point: gate a full conversation turn."""
        if turn.tool_call is None:
            return GateDecision.ALLOW, {"status": "passthrough", "turn": turn.turn_index}
        return self.dispatch(turn.tool_call)

    @property
    def refusal_log(self) -> List[RefusalReceipt]:
        return list(self._refusals)

    def _find_grant(self, journey: Journey, tool_id: str, scope: str) -> Optional[ScopeGrant]:
        for g in reversed(journey.grants):
            if g.tool_id == tool_id and g.scope == scope:
                return g
        return None

    def _make_receipt(self, text: str, tool_id: str, scope: str, journey_id: str, reason: str, sim: float) -> RefusalReceipt:
        r = RefusalReceipt(request_hash=_hash_request(text, tool_id, scope), tool_id=tool_id,
                           scope=scope, reason=reason, journey_id=journey_id,
                           timestamp=time.time(), similarity_score=sim)
        self._refusals.append(r)
        return r
