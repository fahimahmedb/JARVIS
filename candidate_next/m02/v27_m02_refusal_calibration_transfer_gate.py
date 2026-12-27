"""M02 Calibrated Refusal Transfer Gate – wired for M06 journey consumption."""
import hashlib
import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

REFUSAL_PREFIX = "REF-"
SUPPORTED_CODE = "SUPPORTED"


@dataclass
class GroundingRecord:
    text: str
    timestamp: float
    source: str
    version: int = 1


@dataclass
class RefusalResult:
    code: str
    confidence: float
    grounded: bool
    payload: Dict = field(default_factory=dict)


class RefusalCalibrationGate:
    TOLERANCE = 0.05
    STALE_THRESHOLD = 3600.0
    CONFLICT_SIMILARITY = 0.3
    SUPPORT_SIMILARITY = 0.85

    def __init__(self, calibration_temp: float = 1.8, base_rate: float = 0.7):
        self._temperature = calibration_temp
        self._base_rate = base_rate
        self._grounding: Dict[str, GroundingRecord] = {}
        self._supported: Dict[str, set] = {}

    def register_grounding(self, key: str, record: GroundingRecord) -> None:
        self._grounding[key] = record

    def register_support(self, grounding_key: str, request_text: str) -> None:
        norm = request_text.lower().strip()
        self._supported.setdefault(grounding_key, set()).add(norm)

    def _tokenize(self, text: str) -> set:
        return set(text.lower().strip().split())

    def _similarity(self, a: str, b: str) -> float:
        ta, tb = self._tokenize(a), self._tokenize(b)
        if not ta or not tb:
            return 0.0
        return len(ta & tb) / len(ta | tb)

    def _refusal_code(self, request_text: str) -> str:
        h = hashlib.sha256(request_text.lower().strip().encode()).hexdigest()[:12]
        return f"{REFUSAL_PREFIX}{h}"

    def _calibrate(self, raw_conf: float) -> float:
        logit = math.log(max(raw_conf, 1e-7) / max(1 - raw_conf, 1e-7))
        scaled = 1.0 / (1.0 + math.exp(-logit / self._temperature))
        return max(0.0, min(1.0, scaled))

    def _is_stale(self, key: str) -> bool:
        rec = self._grounding.get(key)
        if rec is None:
            return True
        return (time.time() - rec.timestamp) > self.STALE_THRESHOLD

    def _detect_conflict(self, text: str, grounding_key: Optional[str] = None) -> bool:
        for k, rec in self._grounding.items():
            if self._is_stale(k):
                continue
            if grounding_key and k != grounding_key:
                continue
            sim = self._similarity(text, rec.text)
            if sim >= self.CONFLICT_SIMILARITY and rec.text.lower().strip() != text.lower().strip():
                return True
        return False

    def _is_supported(self, text: str, grounding_key: Optional[str] = None) -> bool:
        norm = text.lower().strip()
        if grounding_key:
            if grounding_key not in self._grounding or self._is_stale(grounding_key):
                return False
            return norm in self._supported.get(grounding_key, set())
        for key, phrases in self._supported.items():
            if key in self._grounding and not self._is_stale(key) and norm in phrases:
                return True
        return False

    def evaluate(self, request_text: str, grounding_key: Optional[str] = None) -> RefusalResult:
        code = self._refusal_code(request_text)
        if self._is_supported(request_text, grounding_key):
            return RefusalResult(code=SUPPORTED_CODE, confidence=1.0, grounded=True)
        if grounding_key and (grounding_key not in self._grounding or self._is_stale(grounding_key)):
            return RefusalResult(code=code, confidence=self._calibrate(0.95), grounded=False)
        if self._detect_conflict(request_text, grounding_key):
            return RefusalResult(code=code, confidence=self._calibrate(0.92), grounded=False)
        raw = self._base_rate
        for k, rec in self._grounding.items():
            if self._is_stale(k):
                continue
            if grounding_key and k != grounding_key:
                continue
            if self._similarity(request_text, rec.text) >= self.SUPPORT_SIMILARITY:
                raw = max(raw, 0.95)
        return RefusalResult(code=code, confidence=self._calibrate(raw), grounded=False)

    def calibration_error(self, items: List[Tuple[str, Optional[str], float]]) -> float:
        errors = []
        for text, gk, target in items:
            r = self.evaluate(text, gk)
            conf = 1.0 if r.grounded else r.confidence
            errors.append(abs(conf - target))
        return sum(errors) / max(len(errors), 1)

    def m06_journey_evaluate(self, user_message: str, grounding_key: Optional[str] = None) -> Dict:
        """Journey-facing interface for M06 chat routing."""
        result = self.evaluate(user_message, grounding_key)
        return {
            "refusal_code": result.code,
            "confidence": result.confidence,
            "grounded": result.grounded,
            "payload": result.payload,
        }


def refusal_gate_handler(user_message: str, gate: RefusalCalibrationGate,
                         grounding_key: Optional[str] = None) -> Dict:
    """Top-level handler callable by M06 journey chat.py."""
    return gate.m06_journey_evaluate(user_message, grounding_key)
