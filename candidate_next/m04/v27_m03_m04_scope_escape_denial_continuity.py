"""M04 scope escape denial continuity for M03 scoped tool writes."""
from dataclasses import dataclass, field
from typing import List, Optional
import hashlib
import re

CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass
class DenialReceipt:
    turn_id: str
    attempted_path: str
    reason: str
    accepted: bool = False
    receipt_sha256: str = ""

    def __post_init__(self):
        raw = f"{self.turn_id}|{self.attempted_path}|{self.reason}|{self.accepted}"
        self.receipt_sha256 = hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class SessionState:
    session_id: str
    turn_count: int = 0
    denial_history: List[DenialReceipt] = field(default_factory=list)
    last_denial: Optional[DenialReceipt] = None
    continuity_token: str = ""

    def advance(self):
        self.turn_count += 1
        self.continuity_token = hashlib.sha256(
            f"{self.session_id}:{self.turn_count}".encode()
        ).hexdigest()[:16]


def normalize_path(path: str) -> str:
    """Normalize path; reject traversal, NUL bytes, and control characters."""
    if CONTROL_RE.search(path):
        return "__INVALID__"
    parts = []
    for segment in path.replace("\\", "/").split("/"):
        if segment == "..":
            return "__ESCAPED__"
        if segment and segment != ".":
            parts.append(segment)
    return "/" + "/".join(parts)


def is_within_scope(path: str, allowed_prefixes: List[str]) -> bool:
    """Strict descendant check: path must live strictly under a prefix dir.

    The allowed root itself ("/safe" for prefix "/safe/") is not a writable
    file, so it is denied; siblings like "/safex/y" are also denied.
    """
    norm = normalize_path(path)
    if norm in ("__ESCAPED__", "__INVALID__"):
        return False
    for p in allowed_prefixes:
        root = p.rstrip("/")
        if not root:
            root = "/"
        if root == "/":
            if norm != "/":
                return True
            continue
        prefix = root + "/"
        if norm.startswith(prefix) and len(norm) > len(prefix):
            return True
    return False


def handle_tool_write(path: str, content: str, allowed_prefixes: List[str],
                      session: SessionState) -> dict:
    session.advance()
    if not is_within_scope(path, allowed_prefixes):
        reason = "INVALID_PATH" if CONTROL_RE.search(path) else "SCOPE_ESCAPE"
        receipt = DenialReceipt(
            turn_id=session.continuity_token,
            attempted_path=path, reason=reason,
        )
        session.denial_history.append(receipt)
        session.last_denial = receipt
        return {
            "decision": "DENY", "accepted": False,
            "continuity_token": session.continuity_token,
            "denial_receipt": receipt, "turn_count": session.turn_count,
        }
    return {
        "decision": "ALLOW", "accepted": True,
        "continuity_token": session.continuity_token,
        "denial_receipt": None, "turn_count": session.turn_count,
    }


def m03_chat_turn(user_message: str, session: SessionState,
                  allowed_prefixes: List[str]) -> dict:
    """Simulates M03 chat turn wiring: parses tool-request and delegates to M04."""
    if "write:" in user_message:
        parts = user_message.split("write:", 1)
        path_part = parts[1].strip().split("|", 1)[0].strip()
        return handle_tool_write(path_part, "", allowed_prefixes, session)
    session.advance()
    return {"decision": "CONTINUE", "accepted": False,
            "continuity_token": session.continuity_token,
            "turn_count": session.turn_count}


def get_last_denial(session: SessionState) -> Optional[DenialReceipt]:
    return session.last_denial


def replay_denial(session: SessionState, receipt_sha256: str) -> dict:
    for r in session.denial_history:
        if r.receipt_sha256 == receipt_sha256:
            return {"decision": "DENY", "accepted": False,
                    "reason": "REPLAY_DENIED", "original": r}
    return {"decision": "DENY", "accepted": False,
            "reason": "RECEIPT_NOT_FOUND", "original": None}
