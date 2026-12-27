"""Probe native Firefox F24 evidence via UA analysis wired through chat.py caller."""
import hashlib
from dataclasses import dataclass
from typing import Optional

F24_FIREFOX_MIN_MAJOR = 24
FIREFOX_UA_TOKEN = "Firefox/"
GECKO_TOKEN = "Gecko/"
SAFARI_TOKEN = "Safari/"
IPHONE_TOKEN = "iPhone"


@dataclass(frozen=True)
class ProbeReceipt:
    ua_string: str
    native_f24_marker: bool
    firefox_major_version: Optional[int]
    evidence_digest: str
    claims_safari: bool
    claims_iphone: bool
    verdict: str
    integration_status: str = "NOT_ATTEMPTED"


def _extract_firefox_major(ua: str) -> Optional[int]:
    idx = ua.find(FIREFOX_UA_TOKEN)
    if idx < 0:
        return None
    after = ua[idx + len(FIREFOX_UA_TOKEN):]
    num_str = ""
    for ch in after:
        if ch.isdigit():
            num_str += ch
        else:
            break
    return int(num_str) if num_str else None


def _digest(input_str: str) -> str:
    return hashlib.sha256(input_str.encode("utf-8")).hexdigest()


def probe_firefox_native_f24(ua_string: str) -> ProbeReceipt:
    """Classify UA for native Firefox F24 evidence. Fails closed on ambiguity."""
    if not isinstance(ua_string, str):
        coerced = repr(ua_string)
        return ProbeReceipt(ua_string=coerced, native_f24_marker=False,
                            firefox_major_version=None, evidence_digest=_digest(coerced),
                            claims_safari=False, claims_iphone=False,
                            verdict="FAIL_INVALID_INPUT")
    major = _extract_firefox_major(ua_string)
    has_gecko = GECKO_TOKEN in ua_string
    has_ff_token = FIREFOX_UA_TOKEN in ua_string
    has_safari = SAFARI_TOKEN in ua_string
    has_iphone = IPHONE_TOKEN in ua_string
    claims_safari = has_safari and not has_ff_token
    claims_iphone = has_iphone and not has_ff_token
    if major is not None and has_gecko and major >= F24_FIREFOX_MIN_MAJOR:
        verdict, native = "NATIVE_F24_CONFIRMED", True
    elif major is not None and has_gecko:
        verdict, native = "FIREFOX_PRE_F24", False
    elif has_ff_token and major is None:
        verdict, native = "MALFORMED_FIREFOX_VERSION", False
    elif has_ff_token and not has_gecko:
        verdict, native = "SYNTHETIC_FIREFOX_NO_GECKO", False
    elif not has_ff_token and not has_safari:
        verdict, native = "UNKNOWN_UA", False
    else:
        verdict, native = "NO_FIREFOX_EVIDENCE", False
    return ProbeReceipt(ua_string=ua_string, native_f24_marker=native,
                        firefox_major_version=major, evidence_digest=_digest(ua_string),
                        claims_safari=claims_safari, claims_iphone=claims_iphone, verdict=verdict)


class ChatPyIntegrationError(RuntimeError):
    """Raised when chat.py integration contract is violated."""


def chat_py_caller(ua_string: str) -> dict:
    """Probe UA and record via chat.py. Reports integration_status in result."""
    receipt = probe_firefox_native_f24(ua_string)
    result = {"native_f24": receipt.native_f24_marker, "digest": receipt.evidence_digest,
              "verdict": receipt.verdict, "firefox_major": receipt.firefox_major_version,
              "claims_safari": receipt.claims_safari, "claims_iphone": receipt.claims_iphone}
    try:
        from deploy.conversation.chat import record_conversation_turn
    except ImportError:
        result["integration_status"] = "MODULE_UNAVAILABLE"
        return result
    if not callable(record_conversation_turn):
        raise ChatPyIntegrationError("record_conversation_turn is not callable")
    try:
        record_conversation_turn("firefox_native_f24_probe", result)
    except TypeError as exc:
        raise ChatPyIntegrationError(f"signature mismatch: {exc}") from exc
    result["integration_status"] = "RECORDED"
    return result
