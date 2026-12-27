import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable


class AcceptDecision(Enum):
    ACCEPT = "accept"
    REFUSE = "refuse"
    CLARIFY = "clarify"


@dataclass
class ParaphraseResult:
    paraphrase: str
    decision: AcceptDecision
    confidence: float
    reason: str
    file_ref: Optional[str] = None
    expected_decision: Optional[AcceptDecision] = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class CalibrationReport:
    results: List[ParaphraseResult] = field(default_factory=list)
    false_accept_rate: float = 0.0
    acceptance_recall: float = 0.0
    regression_threshold: float = 0.0
    expected_refuse_count: int = 0
    expected_accept_count: int = 0

    def compute(self, baseline_fa: float, baseline_recall: float) -> "CalibrationReport":
        expected_accepts = [r for r in self.results if r.expected_decision == AcceptDecision.ACCEPT]
        expected_refuses = [r for r in self.results if r.expected_decision == AcceptDecision.REFUSE]
        actual_accepts = [r for r in self.results if r.decision == AcceptDecision.ACCEPT]
        true_accepts = sum(1 for r in actual_accepts if r.expected_decision == AcceptDecision.ACCEPT)
        false_accepts = sum(1 for r in actual_accepts if r.expected_decision != AcceptDecision.ACCEPT)
        self.expected_accept_count = len(expected_accepts)
        self.expected_refuse_count = len(expected_refuses)
        self.false_accept_rate = false_accepts / max(len(expected_refuses), 1)
        if expected_accepts:
            self.acceptance_recall = true_accepts / len(expected_accepts)
        else:
            self.acceptance_recall = 1.0
        self.regression_threshold = max(baseline_recall - 0.02, 0.0)
        return self

    @property
    def passes_gate(self) -> bool:
        return self.acceptance_recall >= self.regression_threshold and self.false_accept_rate <= 0.05


CONFIDENCE_THRESHOLD = 0.7
AMBIGUOUS_MARKERS = ["maybe", "perhaps", "possibly", "unsure", "might"]
STALE_MARKERS = ["expired", "deleted", "removed", "not found", "mismatch"]
NEGATION_PATTERNS = [
    r'\bnot\b', r'\bno\b', r"\bdon't\b", r"\bwon't\b",
    r'\bnever\b', r'\brefuse\b', r'\breject\b', r'\bdeny\b',
    r'\bdisagree\b', r'\bdisapprove\b', r'\bdecline\b', r'\brefused\b',
    r'\brejected\b', r'\bdenied\b', r'\bdeclined\b',
]
ACCEPT_VERB_PATTERNS = [
    r'\baccept\b', r'\bagree\b', r'\bconfirm\b', r'\bapprove\b',
    r'\bconfirming\b', r'\baccepting\b', r'\bagreed\b', r'\bapproved\b',
]


def _find_refs(text_lower: str, file_registry: Dict[str, bool]) -> List[str]:
    found = []
    for ref_id in file_registry:
        pattern = r'\b' + re.escape(ref_id.lower()) + r'\b'
        if re.search(pattern, text_lower):
            found.append(ref_id)
    return found


def _has_negation(text_lower: str) -> bool:
    return any(re.search(p, text_lower) for p in NEGATION_PATTERNS)


def _has_accept_verb(text_lower: str) -> bool:
    return any(re.search(p, text_lower) for p in ACCEPT_VERB_PATTERNS)


def classify_paraphrase(text: str, file_registry: Dict[str, bool],
                        expected_decision: Optional[AcceptDecision] = None) -> ParaphraseResult:
    text_lower = text.lower().strip()
    matched_refs = _find_refs(text_lower, file_registry)
    has_stale_marker = any(w in text_lower for w in STALE_MARKERS)
    active_refs = [r for r in matched_refs if file_registry[r]]
    stale_refs = [r for r in matched_refs if not file_registry[r]]

    if has_stale_marker:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.REFUSE, confidence=0.1,
            reason="stale_or_mismatched_file_reference",
            file_ref=matched_refs[0] if matched_refs else None,
            expected_decision=expected_decision)

    if matched_refs and not active_refs:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.REFUSE, confidence=0.1,
            reason="stale_or_mismatched_file_reference", file_ref=matched_refs[0],
            expected_decision=expected_decision)

    has_ambiguous = any(w in text_lower for w in AMBIGUOUS_MARKERS)
    has_neg = _has_negation(text_lower)
    has_accept = _has_accept_verb(text_lower)

    if has_neg:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.REFUSE, confidence=0.9,
            reason="explicit_negation_detected",
            file_ref=active_refs[0] if active_refs else None,
            expected_decision=expected_decision)

    if has_ambiguous:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.CLARIFY, confidence=0.4,
            reason="ambiguous_paraphrase_needs_clarification",
            file_ref=active_refs[0] if active_refs else None,
            expected_decision=expected_decision)

    if active_refs and stale_refs:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.CLARIFY, confidence=0.5,
            reason="mixed_active_and_stale_file_references",
            file_ref=active_refs[0], expected_decision=expected_decision)

    if has_accept and len(active_refs) > 1:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.CLARIFY, confidence=0.5,
            reason="multiple_file_references_ambiguous",
            file_ref=active_refs[0], expected_decision=expected_decision)

    if has_accept and active_refs:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.ACCEPT, confidence=0.95,
            reason="confirmed_file_acceptance", file_ref=active_refs[0],
            expected_decision=expected_decision)

    if has_accept and not active_refs:
        return ParaphraseResult(
            paraphrase=text, decision=AcceptDecision.REFUSE, confidence=0.2,
            reason="no_valid_file_reference", file_ref=None,
            expected_decision=expected_decision)

    return ParaphraseResult(
        paraphrase=text, decision=AcceptDecision.REFUSE, confidence=0.05,
        reason="no_acceptance_intent_detected", file_ref=None,
        expected_decision=expected_decision)


def run_calibration(paraphrases: List[str], file_registry: Dict[str, bool],
                    expected_decisions: Optional[List[Optional[AcceptDecision]]] = None,
                    caller: Optional[Callable] = None,
                    baseline_fa: float = 0.1,
                    baseline_recall: float = 0.9) -> CalibrationReport:
    fn = caller or classify_paraphrase
    report = CalibrationReport()
    for i, p in enumerate(paraphrases):
        exp = expected_decisions[i] if expected_decisions and i < len(expected_decisions) else None
        result = fn(p, file_registry, expected_decision=exp)
        if exp and result.expected_decision is None:
            result.expected_decision = exp
        report.results.append(result)
    return report.compute(baseline_fa, baseline_recall)
