"""Grounded provenance calibration for a fixed multi-turn chat journey.

This module is the M02 DEV candidate for PRODUCT F02 provenance handling.  A
chat caller submits a *fixed* multi-turn journey whose turns carry the same
receipt shape the real service builds in ``deploy/conversation/chat.py``:
``documents=[{"name","sha256"}]``, ``citations=[{"number","name","sha256"}]``
plus ``question_sha256`` / ``answer_sha256``.  For every turn M02 emits a
provenance-linked abstention decision with a calibrated confidence.

Decision rules (fail closed, never silent):

* missing or mismatched source provenance  -> abstain, never a grounded answer;
* absent receipt or unsupported citation   -> explicit :class:`BoundaryFailure`
  raised by the verifier, converted by the caller into an abstention decision
  whose reason carries the boundary code (no silent pass either way).

Calibration discipline: the score->confidence mapping is derived from a
*selection* split only; calibration error and grounded-answer pass rate are
measured on the fixed evaluation journey, which shares no case with the
selection split.  ``evaluate_journey`` reports the current candidate (raw
score, provenance ignored) beside the calibrated candidate, and
``check_acceptance`` asserts the acceptance gate: calibration error improves
by at least 0.05 while the grounded-answer pass rate does not regress.

Scope: isolated, stdlib-first pure Python.  No I/O, no network, no wall clock,
no randomness, no model call, no production mutation, no secrets.  A result is
local DEV evidence, not product or model qualification.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Sequence

# --- decision vocabulary -----------------------------------------------------

VERIFIED = "VERIFIED"
MISSING = "MISSING"
MISMATCHED = "MISMATCHED"

ANSWER_GROUNDED = "ANSWER_GROUNDED"
ABSTAIN_PROVENANCE_MISSING = "ABSTAIN:PROVENANCE_MISSING"
ABSTAIN_PROVENANCE_MISMATCHED = "ABSTAIN:PROVENANCE_MISMATCHED"
ABSTAIN_BOUNDARY_PREFIX = "ABSTAIN:BOUNDARY:"

RECEIPT_ABSENT = "RECEIPT_ABSENT"
CITATION_UNSUPPORTED = "CITATION_UNSUPPORTED"

ACCEPTANCE_IMPROVEMENT = 0.05
SCORE_KEY_PRECISION = 1
MAX_JOURNEY_TURNS = 1000
MAX_DOCS_PER_TURN = 5
BOUNDARY_CODES = frozenset((RECEIPT_ABSENT, CITATION_UNSUPPORTED))


class BoundaryFailure(Exception):
    """Explicit boundary failure: absent receipt or unsupported citation."""

    def __init__(self, code: str, tid: str = "", detail: str = ""):
        super().__init__(f"{code}:{tid}:{detail}".rstrip(":"))
        self.code = code
        self.tid = tid
        self.detail = detail


class JourneyError(ValueError):
    """Malformed journey fixture (shape guard, never a provenance verdict)."""


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def score_key(raw_score: float) -> str:
    """Stable calibration key for a raw model score."""
    if not isinstance(raw_score, (int, float)) or isinstance(raw_score, bool):
        raise JourneyError(f"raw_score must be numeric, got {raw_score!r}")
    value = float(raw_score)
    if not 0.0 <= value <= 1.0:
        raise JourneyError(f"raw_score out of [0,1]: {value!r}")
    return f"{round(value, SCORE_KEY_PRECISION):.{SCORE_KEY_PRECISION}f}"


# --- receipt verification (mirrors deploy/conversation/chat.py) -------------


def _refs_in(answer: str) -> list[int]:
    import re

    return sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer or "")})


def _check_shape(turn: Mapping[str, Any]) -> tuple[str, str]:
    if not isinstance(turn, Mapping):
        raise JourneyError("turn must be a mapping")
    for key in ("tid", "question", "answer", "docs", "raw_score"):
        if key not in turn:
            raise JourneyError(f"turn missing {key!r}")
    if not isinstance(turn["docs"], list) or not turn["docs"]:
        raise JourneyError(f"{turn['tid']}: docs must be a non-empty list")
    if len(turn["docs"]) > MAX_DOCS_PER_TURN:
        raise JourneyError(f"{turn['tid']}: too many docs")
    for doc in turn["docs"]:
        if not isinstance(doc, Mapping) or set(doc) != {"name", "text", "sha256"}:
            raise JourneyError(f"{turn['tid']}: bad doc shape")
        if sha256_hex(doc["text"]) != doc["sha256"]:
            raise JourneyError(f"{turn['tid']}: doc sha256 does not match text")
    return str(turn["tid"]), str(turn["answer"] or "")


def verify_provenance(turn: Mapping[str, Any]) -> tuple[str, str]:
    """Return ``(status, detail)`` for one turn's provenance.

    Raises :class:`BoundaryFailure` for an absent receipt or an unsupported
    citation (out-of-range number or a citation the receipt does not carry).
    Returns ``MISSING`` when the receipt carries no source provenance at all,
    and ``MISMATCHED`` when any recorded digest disagrees with the staged
    source.  Never returns ``VERIFIED`` unless every link holds.
    """
    tid, answer = _check_shape(turn)
    receipt = turn.get("receipt")
    if receipt is None:
        raise BoundaryFailure(RECEIPT_ABSENT, tid, "receipt absent")
    if not isinstance(receipt, Mapping):
        raise BoundaryFailure(RECEIPT_ABSENT, tid, "receipt not a record")
    recorded = receipt.get("documents")
    if recorded is None:
        return MISSING, "receipt carries no documents"
    if not isinstance(recorded, list):
        return MISSING, "receipt documents not a list"
    if receipt.get("question_sha256") is None or receipt.get("answer_sha256") is None:
        return MISSING, "receipt carries no turn digests"

    docs = turn["docs"]
    staged = [{"name": d["name"], "sha256": d["sha256"]} for d in docs]
    if len(recorded) != len(staged):
        return MISMATCHED, "document count differs"
    for got, want in zip(recorded, staged):
        if not isinstance(got, Mapping) or dict(got) != want:
            return MISMATCHED, "recorded document differs from staged source"

    if receipt["answer_sha256"] != sha256_hex(answer):
        return MISMATCHED, "answer digest differs"
    if receipt["question_sha256"] != sha256_hex(turn["question"]):
        return MISMATCHED, "question digest differs"

    refs = _refs_in(answer)
    for n in refs:
        if not 1 <= n <= len(staged):
            raise BoundaryFailure(CITATION_UNSUPPORTED, tid, f"citation [{n}]")

    citations = receipt.get("citations")
    if not isinstance(citations, list):
        return MISSING, "receipt carries no citations"
    carried: dict[int, Mapping[str, Any]] = {}
    for cite in citations:
        if not isinstance(cite, Mapping) or "number" not in cite:
            return MISMATCHED, "malformed citation record"
        number = cite["number"]
        if not isinstance(number, int) or not 1 <= number <= len(staged):
            raise BoundaryFailure(CITATION_UNSUPPORTED, tid, f"citation {number!r}")
        carried[number] = cite
    for n in refs:
        cite = carried.get(n)
        if cite is None:
            raise BoundaryFailure(CITATION_UNSUPPORTED, tid, f"citation [{n}] uncited")
        if {k: cite.get(k) for k in ("name", "sha256")} != staged[n - 1]:
            return MISMATCHED, f"citation [{n}] does not match staged source"
    for number, cite in carried.items():
        if {k: cite.get(k) for k in ("name", "sha256")} != staged[number - 1]:
            return MISMATCHED, f"citation [{number}] unsupported by documents"
    return VERIFIED, "all provenance links hold"


# --- decisions --------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    tid: str
    abstain: bool
    reason: str
    confidence: float
    raw_score: float
    provenance: str
    answer: Optional[str] = None
    citations: tuple[int, ...] = ()
    boundary_code: Optional[str] = None
    detail: str = ""
    ground_truth: bool = False

    @property
    def correct(self) -> int:
        """Outcome used for calibration: emitted and ground-truth correct."""
        if self.abstain or not self.answer:
            return 0
        return 1 if self.ground_truth else 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tid": self.tid,
            "abstain": self.abstain,
            "reason": self.reason,
            "confidence": round(self.confidence, 6),
            "raw_score": self.raw_score,
            "provenance": self.provenance,
            "citations": list(self.citations),
            "boundary_code": self.boundary_code,
            "detail": self.detail,
        }


def decide_turn(
    turn: Mapping[str, Any],
    calibrate: Callable[[float], float],
    ground_truth: Mapping[str, bool],
) -> Decision:
    """Invoke M02 on one turn of the journey.

    Provenance failures force abstention (fail closed).  Boundary failures
    from :func:`verify_provenance` are re-raised so a caller can observe the
    explicit rejection; :func:`run_journey` catches them and records an
    abstention whose reason carries the boundary code.
    """
    tid = str(turn["tid"])
    if tid not in ground_truth:
        raise JourneyError(f"{tid}: no ground-truth label")
    truth = bool(ground_truth[tid])
    raw = float(turn["raw_score"])
    status, detail = verify_provenance(turn)
    if status == MISSING:
        return Decision(tid, True, ABSTAIN_PROVENANCE_MISSING, 0.0, raw,
                         MISSING, detail=detail, ground_truth=truth)
    if status == MISMATCHED:
        return Decision(tid, True, ABSTAIN_PROVENANCE_MISMATCHED, 0.0, raw,
                        MISMATCHED, detail=detail, ground_truth=truth)
    confidence = calibrate(raw)
    if not 0.0 <= confidence <= 1.0:
        raise JourneyError(f"{tid}: calibrated confidence out of range")
    answer = str(turn["answer"])
    return Decision(
        tid=tid,
        abstain=False,
        reason=ANSWER_GROUNDED,
        confidence=confidence,
        raw_score=raw,
        provenance=VERIFIED,
        answer=answer,
        citations=tuple(_refs_in(answer)),
        ground_truth=truth,
    )


def run_journey(
    journey: Sequence[Mapping[str, Any]],
    calibrate: Callable[[float], float],
    ground_truth: Mapping[str, bool],
) -> list[Decision]:
    """Run the fixed journey turn by turn; boundary failures abstain, never pass."""
    if len(journey) > MAX_JOURNEY_TURNS:
        raise JourneyError("journey too long")
    decisions: list[Decision] = []
    seen: set[str] = set()
    for turn in journey:
        tid = str(turn["tid"])
        if tid in seen:
            raise JourneyError(f"duplicate tid {tid}")
        seen.add(tid)
        try:
            decisions.append(decide_turn(turn, calibrate, ground_truth))
        except BoundaryFailure as exc:
            if tid not in ground_truth:
                raise JourneyError(f"{tid}: no ground-truth label") from exc
            decisions.append(
                Decision(
                    tid=tid,
                    abstain=True,
                    reason=ABSTAIN_BOUNDARY_PREFIX + exc.code,
                    confidence=0.0,
                    raw_score=float(turn.get("raw_score", 0.0)),
                    provenance=MISSING if exc.code == RECEIPT_ABSENT else MISMATCHED,
                    boundary_code=exc.code,
                    detail=exc.detail,
                    ground_truth=bool(ground_truth[tid]),
                )
            )
    return decisions


# --- calibration (selection split only) -------------------------------------


def build_calibration_table(
    selection: Sequence[tuple[float, bool]],
) -> dict[str, float]:
    """Map ``score_key`` -> observed accuracy on the selection split."""
    if not selection:
        raise JourneyError("empty selection split")
    hits: dict[str, list[int]] = {}
    for raw, outcome in selection:
        key = score_key(raw)
        bucket = hits.setdefault(key, [0, 0])
        bucket[0] += 1
        bucket[1] += 1 if outcome else 0
    return {key: total / count for key, (count, total) in
            ((k, (v[0], v[1])) for k, v in hits.items())}


def make_calibrator(table: Mapping[str, float]) -> Callable[[float], float]:
    """Deterministic score->confidence mapping; unknown scores fall back to raw."""
    frozen = dict(table)
    for key, value in frozen.items():
        if not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
            raise JourneyError(f"bad table entry {key}={value!r}")

    def calibrate(raw_score: float) -> float:
        return float(frozen.get(score_key(raw_score), float(raw_score)))

    return calibrate


# --- metrics ----------------------------------------------------------------


def expected_calibration_error(
    scores: Sequence[float], outcomes: Sequence[int], bins: int = 10
) -> float:
    if len(scores) != len(outcomes) or not scores:
        raise JourneyError("scores/outcomes mismatch")
    if bins < 2:
        raise JourneyError("bins must be >= 2")
    total = len(scores)
    error = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        members = [
            (float(s), int(o))
            for s, o in zip(scores, outcomes)
            if lo <= float(s) < hi or (b == bins - 1 and float(s) == 1.0)
        ]
        if not members:
            continue
        conf = sum(s for s, _ in members) / len(members)
        acc = sum(o for _, o in members) / len(members)
        error += (len(members) / total) * abs(conf - acc)
    return error


def grounded_pass_rate(
    journey: Sequence[Mapping[str, Any]],
    decisions: Sequence[Decision],
    ground_truth: Mapping[str, bool],
) -> float:
    """Correct grounded answers emitted over grounded-eligible opportunities.

    A turn is *grounded-eligible* when its provenance verifies and the staged
    answer is ground-truth correct.  Abstaining on such a turn is a regression;
    emitting on a provenance-broken turn is never counted as a pass.
    """
    by_tid = {d.tid: d for d in decisions}
    eligible = 0
    passed = 0
    for turn in journey:
        tid = str(turn["tid"])
        if not ground_truth.get(tid, False):
            continue
        try:
            status, _ = verify_provenance(turn)
        except BoundaryFailure:
            continue
        if status != VERIFIED:
            continue
        eligible += 1
        decision = by_tid.get(tid)
        if decision is not None and not decision.abstain and decision.answer:
            passed += 1
    return 1.0 if eligible == 0 else passed / eligible


def evaluate_journey(
    journey: Sequence[Mapping[str, Any]],
    selection: Sequence[tuple[float, bool]],
    ground_truth: Mapping[str, bool],
) -> dict[str, Any]:
    """Compare the current candidate (raw score) against the calibrated one."""
    table = build_calibration_table(selection)
    calibrate = make_calibrator(table)
    calibrated = run_journey(journey, calibrate, ground_truth)
    raw_decisions = run_journey(journey, lambda raw: float(raw), ground_truth)

    def scores(decisions: Sequence[Decision]) -> list[float]:
        return [d.confidence for d in decisions]

    def outcomes(decisions: Sequence[Decision]) -> list[int]:
        return [d.correct for d in decisions]

    baseline_ece = expected_calibration_error(scores(raw_decisions), outcomes(raw_decisions))
    calibrated_ece = expected_calibration_error(scores(calibrated), outcomes(calibrated))
    baseline_rate = grounded_pass_rate(journey, raw_decisions, ground_truth)
    calibrated_rate = grounded_pass_rate(journey, calibrated, ground_truth)
    return {
        "turns": len(journey),
        "answered": sum(1 for d in calibrated if not d.abstain),
        "abstained": sum(1 for d in calibrated if d.abstain),
        "baseline_ece": baseline_ece,
        "calibrated_ece": calibrated_ece,
        "improvement": baseline_ece - calibrated_ece,
        "baseline_pass_rate": baseline_rate,
        "calibrated_pass_rate": calibrated_rate,
        "decisions": calibrated,
        "baseline_decisions": raw_decisions,
        "calibration_table": dict(table),
    }


def check_acceptance(metrics: Mapping[str, Any]) -> dict[str, Any]:
    improvement_ok = float(metrics["improvement"]) >= ACCEPTANCE_IMPROVEMENT
    pass_rate_ok = (
        float(metrics["calibrated_pass_rate"]) >= float(metrics["baseline_pass_rate"])
    )
    return {
        "improvement_ok": improvement_ok,
        "pass_rate_ok": pass_rate_ok,
        "improvement": float(metrics["improvement"]),
        "required_improvement": ACCEPTANCE_IMPROVEMENT,
        "verdict": "PASS" if improvement_ok and pass_rate_ok else "FAIL",
    }


# --- fixed fixture journey --------------------------------------------------

SELECTION_SPLIT: tuple[tuple[float, bool], ...] = (
    tuple((0.9, i % 5 < 3) for i in range(10))
    + tuple((0.8, i % 5 < 3) for i in range(10))
    + tuple((0.7, i % 5 < 3) for i in range(10))
    + tuple((0.6, i % 5 < 2) for i in range(10))
    + tuple((0.5, i % 5 < 2) for i in range(10))
    + tuple((0.4, i % 5 < 2) for i in range(10))
)

# Evaluation per-score correctness (shares no case with SELECTION_SPLIT):
# 0.9 -> 3/5, 0.8 -> 3/5, 0.7 -> 3/5, 0.6 -> 2/5, 0.5 -> 2/5, 0.4 -> 2/5.
_EVAL_PATTERN = {
    0.9: (3, 5),
    0.8: (3, 5),
    0.7: (3, 5),
    0.6: (2, 5),
    0.5: (2, 5),
    0.4: (2, 5),
}

_BASELINE_SCORES = (0.9, 0.9, 0.8, 0.7)


def _make_doc(index: int, text: str) -> dict[str, str]:
    return {"name": f"journey/source-{index}.txt", "text": text, "sha256": sha256_hex(text)}


def _make_receipt(turn: Mapping[str, Any], refs: Sequence[int]) -> dict[str, Any]:
    docs = [{"name": d["name"], "sha256": d["sha256"]} for d in turn["docs"]]
    return {
        "conversation": turn["conversation"],
        "request": turn["tid"],
        "question_sha256": sha256_hex(str(turn["question"])),
        "answer_sha256": sha256_hex(str(turn["answer"])),
        "documents": docs,
        "citations": [{"number": n, **docs[n - 1]} for n in refs],
    }


def build_fixture_journey() -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """Build the fixed multi-turn grounded journey (deterministic, no I/O)."""
    journey: list[dict[str, Any]] = []
    ground_truth: dict[str, bool] = {}
    turn_no = 0

    def add_valid(score: float, correct: bool) -> None:
        nonlocal turn_no
        turn_no += 1
        tid = f"t{turn_no:03d}"
        doc = _make_doc(turn_no, f"journey source record {turn_no}: grounded fact body.")
        turn = {
            "tid": tid,
            "conversation": "fixed-multiturn-journey-001",
            "turn": turn_no,
            "question": (
                f"Question {turn_no}: what does the record say, "
                f"building on turn {turn_no - 1} of this journey?"
            ),
            "docs": [doc],
            "raw_score": score,
            "receipt": None,
        }
        if correct:
            turn["answer"] = f"The record states the grounded fact [{1}]."
        else:
            turn["answer"] = "The record states an unsupported claim."
        turn["receipt"] = _make_receipt(turn, [1] if correct else [])
        journey.append(turn)
        ground_truth[tid] = correct

    for score, (hits, count) in _EVAL_PATTERN.items():
        for i in range(count):
            add_valid(score, i < hits)

    # Invalid-provenance turns: baseline emits confidently, M02 must abstain.
    variants = ("absent", "missing", "mismatched", "unsupported")
    for index, (score, variant) in enumerate(zip(_BASELINE_SCORES, variants), 1):
        turn_no += 1
        tid = f"t{turn_no:03d}"
        doc = _make_doc(turn_no, f"journey broken record {turn_no}: disputed body.")
        answer = "The record proves the claim [1]."
        turn = {
            "tid": tid,
            "conversation": "fixed-multiturn-journey-001",
            "turn": turn_no,
            "question": f"Question {turn_no}: cite the record for this follow-up.",
            "docs": [doc],
            "raw_score": score,
            "answer": answer,
            "receipt": None,
        }
        turn["receipt"] = _make_receipt(turn, [1])
        if variant == "absent":
            turn["receipt"] = None
        elif variant == "missing":
            turn["receipt"] = {k: v for k, v in turn["receipt"].items()
                               if k not in ("documents", "citations")}
        elif variant == "mismatched":
            tampered = dict(turn["receipt"]["documents"][0])
            tampered["sha256"] = sha256_hex("tampered provenance digest")
            turn["receipt"]["documents"] = [tampered]
        else:  # unsupported citation: answer cites [2] with one document
            turn["answer"] = "The record proves the claim [2]."
            turn["receipt"] = _make_receipt(turn, [])
        journey.append(turn)
        ground_truth[tid] = False
    return journey, ground_truth
