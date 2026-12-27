"""M03 conversation abstention gate driven by M01 context budget frontier receipts."""
from __future__ import annotations
import hashlib, json, time
from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Dict, Any


class BudgetStatus(str, Enum):
    AVAILABLE = "available"
    EXHAUSTED = "exhausted"
    ABSENT = "absent"
    STALE = "stale"


M01_SCHEMA_PREFIX = "m01.context_budget_frontier"
M01_STATUS_ADMISSIBLE = "admissible"
M01_STATUS_DISQUALIFIED = "disqualified"


@dataclass(frozen=True)
class BudgetReceipt:
    schema: str = "m03.budget_receipt.v2"
    status: BudgetStatus = BudgetStatus.AVAILABLE
    headroom_mib: float = 0.0
    issued_at: float = 0.0
    ttl_seconds: float = 300.0
    frontier_sha256: str = ""
    provenance_verified: bool = False

    def is_stale(self, now: Optional[float] = None) -> bool:
        if now is None:
            now = time.time()
        return (now - self.issued_at) > self.ttl_seconds

    def effective_status(self, now: Optional[float] = None) -> BudgetStatus:
        if self.issued_at == 0.0:
            return BudgetStatus.ABSENT
        if self.status == BudgetStatus.EXHAUSTED:
            return BudgetStatus.EXHAUSTED
        if self.is_stale(now):
            return BudgetStatus.STALE
        return self.status


ABSTENTION_MESSAGE = "Context budget exhausted; abstaining from tool dispatch."
ABSTENTION_SCHEMA = "m03.abstention.v1"


@dataclass
class TurnRecord:
    turn_id: str
    user_message: str
    abstained: bool = False
    tool_invoked: bool = False
    attempt: int = 1


def ingest_m01_report(report: Dict[str, Any], min_headroom_mib: float = 0.0,
                      now: Optional[float] = None) -> BudgetReceipt:
    """Derive a verified BudgetReceipt from a real M01 frontier report dict."""
    if now is None:
        now = time.time()
    schema = report.get("schema", "")
    if not schema.startswith(M01_SCHEMA_PREFIX):
        raise ValueError(f"schema mismatch: expected {M01_SCHEMA_PREFIX}*, got {schema!r}")
    m01_status = report.get("status", "")
    sha = report.get("frontier_sha256", "")
    if not sha or len(sha) != 64:
        raise ValueError("missing or invalid frontier_sha256")
    canonical = json.dumps(
        {"schema": schema, "ceilings": report.get("ceilings", {}),
         "frontier": report.get("frontier", [])},
        sort_keys=True, separators=(",", ":")
    )
    recomputed = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    verified = (recomputed == sha)
    headroom = 0.0
    if not verified:
        # Unverified provenance is never assumed to have headroom.
        m01_status = M01_STATUS_DISQUALIFIED
    elif m01_status == M01_STATUS_ADMISSIBLE:
        rows = report.get("frontier", [])
        if rows:
            headroom = min(float(r.get("memory_headroom_mib", 0.0)) for r in rows)
        else:
            m01_status = M01_STATUS_DISQUALIFIED
    if headroom < min_headroom_mib:
        m01_status = M01_STATUS_DISQUALIFIED
    status = BudgetStatus.AVAILABLE if m01_status == M01_STATUS_ADMISSIBLE else BudgetStatus.EXHAUSTED
    return BudgetReceipt(
        status=status, headroom_mib=headroom, issued_at=now,
        ttl_seconds=300.0, frontier_sha256=sha, provenance_verified=verified,
    )


class ConversationAbstentionGate:
    def __init__(self, min_headroom_mib: float = 0.0, now_fn=None):
        self._min_headroom = min_headroom_mib
        self._receipt: Optional[BudgetReceipt] = None
        self._turns: List[TurnRecord] = []
        self._seen_turn_ids: set = set()
        self._now_fn = now_fn or time.time

    def ingest_receipt(self, receipt: BudgetReceipt) -> None:
        if not receipt.provenance_verified:
            raise ValueError("receipt not provenance-verified; call ingest_m01_report")
        self._receipt = receipt

    def ingest_m01(self, report: Dict[str, Any]) -> None:
        self._receipt = ingest_m01_report(report, self._min_headroom, self._now_fn())

    @property
    def current_receipt(self) -> Optional[BudgetReceipt]:
        return self._receipt

    def _effective_status(self) -> BudgetStatus:
        if self._receipt is None:
            return BudgetStatus.ABSENT
        return self._receipt.effective_status(self._now_fn())

    def check_budget(self) -> BudgetStatus:
        status = self._effective_status()
        if status == BudgetStatus.AVAILABLE:
            if not self._receipt.provenance_verified:
                return BudgetStatus.EXHAUSTED
            if self._receipt.headroom_mib < self._min_headroom:
                return BudgetStatus.EXHAUSTED
        return status

    def process_turn(self, turn_id: str, user_message: str, tool_fn=None) -> dict:
        if turn_id in self._seen_turn_ids:
            existing = next(t for t in self._turns if t.turn_id == turn_id)
            existing.attempt += 1
            return {"action": "deduplicated", "turn_id": turn_id,
                    "abstained": existing.abstained, "preserved": True}
        self._seen_turn_ids.add(turn_id)
        status = self.check_budget()
        abstain = status in (BudgetStatus.EXHAUSTED, BudgetStatus.ABSENT, BudgetStatus.STALE)
        record = TurnRecord(turn_id=turn_id, user_message=user_message, abstained=abstain)
        self._turns.append(record)
        if abstain:
            return {"schema": ABSTENTION_SCHEMA, "message": ABSTENTION_MESSAGE,
                    "budget_status": status.value, "turn_id": turn_id, "abstained": True}
        record.tool_invoked = True
        result = tool_fn(user_message) if tool_fn else {"result": "ok"}
        return {"schema": "m03.response.v1", "turn_id": turn_id,
                "tool_result": result, "abstained": False}

    @property
    def turns(self) -> List[TurnRecord]:
        return list(self._turns)

    @property
    def abstention_count(self) -> int:
        return sum(1 for t in self._turns if t.abstained)

    @property
    def tool_call_count(self) -> int:
        return sum(1 for t in self._turns if t.tool_invoked)
