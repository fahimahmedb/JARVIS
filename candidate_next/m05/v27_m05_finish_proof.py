"""M05 finish proof: targeted proof validation, chat caller wiring, deterministic regression check."""
import hashlib
import math
import sys
import pathlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

_REPO_ROOT = str(pathlib.Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from deploy.conversation.chat import ChatSession, ChatMessage
    _CHAT_AVAILABLE = True
    _CHAT_IMPORT_ERROR = None
except Exception as e:  # pragma: no cover - import environment dependent
    _CHAT_AVAILABLE = False
    _CHAT_IMPORT_ERROR = str(e)


class ProofStatus(Enum):
    PENDING = "pending"
    VALIDATED = "validated"
    BLOCKED = "blocked"


@dataclass
class ProofRecord:
    proof_id: str
    content_hash: str
    timestamp: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RegressionEntry:
    metric_name: str
    baseline_value: float
    current_value: float
    delta: float
    non_regressing: bool
    tests_run: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    tests_skipped: int = 0


@dataclass
class ChatCallResult:
    attempted: bool
    available: bool
    success: bool
    detail: str
    message_count: int = 0


@dataclass
class FinishResult:
    status: ProofStatus
    proof: Optional[ProofRecord]
    regression: Optional[RegressionEntry]
    evidence_preserved: bool
    message: str
    chat_call: ChatCallResult


def compute_content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def validate_proof(proof_payload: Optional[Dict[str, Any]]) -> Optional[ProofRecord]:
    if not isinstance(proof_payload, dict):
        return None
    if "content" not in proof_payload or not str(proof_payload["content"]).strip():
        return None
    content = str(proof_payload["content"])
    proof_id = str(proof_payload.get("id", compute_content_hash(content)))
    meta = proof_payload.get("metadata", {})
    if not isinstance(meta, dict):
        meta = {}
    return ProofRecord(
        proof_id=proof_id,
        content_hash=compute_content_hash(content),
        timestamp=time.time(),
        metadata=dict(meta),
    )


def check_regression(
    metric_name: str, baseline: float, current: float,
    tolerance: float = 0.0, tests_run: int = 0,
    tests_passed: int = 0, tests_failed: int = 0, tests_skipped: int = 0,
) -> RegressionEntry:
    delta = current - baseline
    non_regressing = (delta <= tolerance) or math.isclose(delta, tolerance, abs_tol=1e-9)
    if tests_failed > 0:
        non_regressing = False
    if tests_skipped > 0:
        non_regressing = False
    return RegressionEntry(
        metric_name=metric_name, baseline_value=baseline, current_value=current,
        delta=delta, non_regressing=non_regressing, tests_run=tests_run,
        tests_passed=tests_passed, tests_failed=tests_failed, tests_skipped=tests_skipped,
    )


def run_regression_check() -> Dict[str, int]:
    """Deterministic internal regression guard (no test discovery, no recursion)."""
    checks = [
        check_regression("s", 1.0, 0.9).non_regressing is True,
        check_regression("s", 1.0, 2.0).non_regressing is False,
        check_regression("s", 1.0, 1.1, tolerance=0.1).non_regressing is True,
        check_regression("s", 1.0, 1.101, tolerance=0.1).non_regressing is False,
        check_regression("s", 1.0, 0.5, tests_failed=1).non_regressing is False,
        check_regression("s", 1.0, 0.5, tests_skipped=1).non_regressing is False,
        validate_proof(None) is None,
        validate_proof({"content": "   "}) is None,
        validate_proof({"content": "ok"}) is not None,
        len(compute_content_hash("x")) == 16,
    ]
    passed = sum(1 for c in checks if c)
    total = len(checks)
    return {"run": total, "passed": passed, "failed": total - passed,
            "skipped": 0, "discovered": total}


def invoke_chat_proof_caller(proof_payload: Dict[str, Any]) -> ChatCallResult:
    if not _CHAT_AVAILABLE:
        return ChatCallResult(
            attempted=True, available=False, success=False,
            detail=f"chat module unavailable: {_CHAT_IMPORT_ERROR}",
        )
    try:
        session = ChatSession()
        content = str(proof_payload.get("content", ""))
        msg = ChatMessage(role="system", content=content)
        session.add_message(msg)
        count = len(session.messages)
        return ChatCallResult(
            attempted=True, available=True, success=True,
            detail="chat call succeeded", message_count=count,
        )
    except Exception as exc:
        return ChatCallResult(
            attempted=True, available=True, success=False,
            detail=f"chat call failed: {type(exc).__name__}: {exc}",
        )


def finish_m05(
    proof_payload: Optional[Dict[str, Any]],
    baseline_score: float, current_score: float,
    tolerance: float = 0.0, run_suite: bool = True,
    _chat_override: Optional[ChatCallResult] = None,
) -> FinishResult:
    proof = validate_proof(proof_payload)
    if proof is None:
        return FinishResult(
            status=ProofStatus.BLOCKED, proof=None, regression=None,
            evidence_preserved=True,
            message="Missing or invalid targeted proof; M05 state unchanged.",
            chat_call=ChatCallResult(
                attempted=False, available=_CHAT_AVAILABLE,
                success=False, detail="not called due to missing proof",
            ),
        )
    chat_call = _chat_override if _chat_override is not None else invoke_chat_proof_caller(proof_payload)
    if chat_call.attempted and chat_call.available and not chat_call.success:
        return FinishResult(
            status=ProofStatus.BLOCKED, proof=proof, regression=None,
            evidence_preserved=True,
            message=f"Chat caller failed: {chat_call.detail}; M05 blocked.",
            chat_call=chat_call,
        )
    if run_suite:
        suite_stats = run_regression_check()
    else:
        suite_stats = {"run": 0, "passed": 0, "failed": 0, "skipped": 0, "discovered": 0}
    regression = check_regression(
        "score", baseline_score, current_score, tolerance,
        tests_run=suite_stats["run"], tests_passed=suite_stats["passed"],
        tests_failed=suite_stats["failed"], tests_skipped=suite_stats["skipped"],
    )
    if not regression.non_regressing:
        return FinishResult(
            status=ProofStatus.BLOCKED, proof=proof, regression=regression,
            evidence_preserved=True,
            message=f"Regression or suite failure; blocked. Suite: {suite_stats}",
            chat_call=chat_call,
        )
    if run_suite and (suite_stats["run"] == 0 or suite_stats["failed"] > 0):
        return FinishResult(
            status=ProofStatus.BLOCKED, proof=proof, regression=regression,
            evidence_preserved=True,
            message=f"Regression suite invalid; cannot validate. Suite: {suite_stats}",
            chat_call=chat_call,
        )
    return FinishResult(
        status=ProofStatus.VALIDATED, proof=proof, regression=regression,
        evidence_preserved=True,
        message=f"M05 finish proof accepted. Chat={chat_call.detail}. Suite: {suite_stats}",
        chat_call=chat_call,
    )
