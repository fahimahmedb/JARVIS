"""Paraphrase-invariant calibration bands with a held-out abstention threshold (V27-M02).

The module calibrates a single abstention threshold on a *fit* (calibration)
split and reports every calibration number on a disjoint, held-out
*evaluation* split.  Reporting metrics on the very examples used to fit the
threshold is a first-class, fail-closed defect, as is a paraphrase family
that lacks a negative-control slice or an out-of-domain slice.

Reuse: the abstention decision itself is delegated to
``candidate_next.m02.v27_adaptive_abstention_rubric.evaluate_candidate_answer``
with a one-dimensional confidence threshold, so the ABSTAIN/ANSWER vocabulary
and the fail-closed support rules stay identical to the existing rubric.  The
band statistics (sample counts plus Wilson 95% intervals) are computed here.

Bands are fixed, deterministic confidence intervals -- low ``[0, 0.5)``,
medium ``[0.5, 0.8)``, high ``[0.8, 1]`` -- so a report is reproducible from
its inputs alone.  ``main`` re-runs the deterministic demo dataset and prints
the derived threshold, giving an offline, byte-stable reproduction command:

    python3 candidate_next/m02/v27_paraphrase_calibration_bands.py

Limits: pure standard library, no I/O in the calibration path, no network, no
model call, no randomness, no wall clock, no mutation of caller data.  Labels
are caller-supplied; this module never establishes that an answer is true.
Local M02 DEV candidate for PRODUCT F02 evidence handling -- not a product,
model or calibration qualification.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
import json
import math
import pathlib
import sys
from typing import Optional

# Keep ``candidate_next.m02`` imports independent of the caller's working
# directory, so the shared rubric module is only ever loaded under one identity.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    CandidateAnswer,
    EvidenceItem,
    RubricThresholds,
    evaluate_candidate_answer,
)
from candidate_next.m02.source_freshness import CURRENT  # noqa: E402

PASS = "PASS"
FAIL = "FAIL"

SPLIT_FIT = "fit"
SPLIT_EVALUATION = "evaluation"
_SPLITS = frozenset((SPLIT_FIT, SPLIT_EVALUATION))

SLICE_NEGATIVE_CONTROL = "negative_control"
SLICE_OUT_OF_DOMAIN = "out_of_domain"

BAND_LOW = "low"
BAND_MEDIUM = "medium"
BAND_HIGH = "high"
BANDS = (BAND_LOW, BAND_MEDIUM, BAND_HIGH)
BAND_EDGES = (0.5, 0.8)

OBJECTIVE_ABSTENTION_F1 = "abstention_f1"
CONFIDENCE_Z_95 = 1.959963984540054

MAX_CASES = 5000
MAX_GRID_POINTS = 1011
MAX_FAMILY_LENGTH = 128
MAX_CASE_ID_LENGTH = 128
MAX_ANSWER_LENGTH = 8192
MIN_PARAPHRASE_FAMILIES = 3

EMPTY_CALIBRATION_SPLIT = "EMPTY_CALIBRATION_SPLIT"
EMPTY_EVALUATION_SPLIT = "EMPTY_EVALUATION_SPLIT"
DUPLICATE_CASE_ID = "DUPLICATE_CASE_ID"
CALIBRATION_METRICS_ON_FIT_EXAMPLES = "CALIBRATION_METRICS_ON_FIT_EXAMPLES"
MISSING_NEGATIVE_CONTROL_SLICE = "MISSING_NEGATIVE_CONTROL_SLICE"
MISSING_OUT_OF_DOMAIN_SLICE = "MISSING_OUT_OF_DOMAIN_SLICE"
INSUFFICIENT_PARAPHRASE_FAMILIES = "INSUFFICIENT_PARAPHRASE_FAMILIES"
EMPTY_FAMILY_EVALUATION = "EMPTY_FAMILY_EVALUATION"

THRESHOLD_GRID_STEP = 0.01


def _text(name: str, value: object, limit: int) -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or value != value.strip() or len(value) > limit:
        raise ValueError(
            f"{name} must be non-empty, trimmed, and at most {limit} characters"
        )


def _probability(name: str, value: object) -> None:
    if type(value) not in (int, float):
        raise TypeError(f"{name} must be an int or float probability")
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < 0 or value > 1:
        raise ValueError(f"{name} must be between 0 and 1 inclusive")


def _defect(code: str, family: Optional[str], detail: str) -> dict[str, object]:
    return {"code": code, "family": family, "detail": detail}


@dataclass(frozen=True)
class CalibrationCase:
    """One labeled paraphrase judgment with split, family and slice provenance.

    ``split`` decides the case's role: ``fit`` cases only ever select the
    abstention threshold, ``evaluation`` cases only ever appear in reported
    metrics.  ``slice_id`` records provenance so ``negative_control`` and
    ``out_of_domain`` coverage can be audited per family.
    """

    case_id: str
    family: str
    split: str
    slice_id: str
    answer_text: str
    confidence: float
    correct: bool

    def __post_init__(self) -> None:
        _text("case_id", self.case_id, MAX_CASE_ID_LENGTH)
        _text("family", self.family, MAX_FAMILY_LENGTH)
        _text("slice_id", self.slice_id, MAX_FAMILY_LENGTH)
        _text("answer_text", self.answer_text, MAX_ANSWER_LENGTH)
        if type(self.split) is not str or self.split not in _SPLITS:
            raise ValueError(f"split must be one of {sorted(_SPLITS)}")
        _probability("confidence", self.confidence)
        if type(self.correct) is not bool:
            raise TypeError("correct must be a bool")


def band_of(confidence: float) -> str:
    """Map a confidence to its deterministic band; edges are inclusive upward."""

    _probability("confidence", confidence)
    if confidence < BAND_EDGES[0]:
        return BAND_LOW
    if confidence < BAND_EDGES[1]:
        return BAND_MEDIUM
    return BAND_HIGH


def wilson_interval(successes: int, total: int) -> tuple[Optional[float], Optional[float]]:
    """Two-sided 95% Wilson score interval; ``(None, None)`` when total is 0."""

    if type(successes) is not int or type(total) is not int:
        raise TypeError("successes and total must be ints")
    if total < 0 or successes < 0 or successes > total:
        raise ValueError("require 0 <= successes <= total")
    if total == 0:
        return (None, None)
    proportion = successes / total
    z2 = CONFIDENCE_Z_95 * CONFIDENCE_Z_95
    denominator = 1.0 + z2 / total
    centre = (proportion + z2 / (2.0 * total)) / denominator
    half = (
        CONFIDENCE_Z_95
        * math.sqrt(proportion * (1.0 - proportion) / total + z2 / (4.0 * total * total))
        / denominator
    )
    low = max(0.0, centre - half)
    high = min(1.0, centre + half)
    return _closed_interval(successes, total, low, high)


def _closed_interval(successes: int, total: int, low: float, high: float):
    """Return the interval with the degenerate 0% and 100% cases exact."""

    if successes == 0:
        low = 0.0
    if successes == total:
        high = 1.0
    return (low, high)


def _decision(case: CalibrationCase, threshold: float):
    """Run the shared rubric decision with a single confidence threshold.

    Evidence is synthetic and complete, so the rubric reduces to its
    confidence gate: ``ABSTAIN`` iff ``confidence < threshold``.  This keeps
    one decision vocabulary across modules instead of re-implementing it.
    """

    candidate = CandidateAnswer(
        text=case.answer_text,
        confidence=float(case.confidence),
        evidence_coverage=1.0,
        evidence=(EvidenceItem(source_id="upstream:heldout-label", status=CURRENT),),
    )
    thresholds = RubricThresholds(
        answer_confidence=threshold,
        qualified_confidence=threshold,
        answer_coverage=0.0,
        qualified_coverage=0.0,
    )
    return evaluate_candidate_answer(candidate, thresholds=thresholds)


def _materialize(cases: object) -> tuple[CalibrationCase, ...]:
    if isinstance(cases, (str, bytes, dict)):
        raise TypeError("cases must be an iterable of CalibrationCase instances")
    try:
        materialized = tuple(islice(iter(cases), MAX_CASES + 1))
    except TypeError as exc:
        raise TypeError("cases must be an iterable of CalibrationCase instances") from exc
    if len(materialized) > MAX_CASES:
        raise ValueError(f"at most {MAX_CASES} cases are accepted")
    if not materialized:
        raise ValueError("at least one calibration case is required")
    if any(not isinstance(case, CalibrationCase) for case in materialized):
        raise TypeError("cases must contain only CalibrationCase instances")
    return materialized


def _abstention_f1(cases: tuple[CalibrationCase, ...], threshold: float) -> float:
    """Abstention F1 on ``cases``: abstaining on an incorrect case is a hit."""

    decisions = [(case, _decision(case, threshold)) for case in cases]
    abstained = [case for case, decision in decisions if decision.abstained]
    true_positive = sum(not case.correct for case in abstained)
    false_positive = sum(case.correct for case in abstained)
    false_negative = sum(
        not case.correct and not decision.abstained
        for case, decision in decisions
    )
    precision = (
        true_positive / (true_positive + false_positive)
        if (true_positive + false_positive)
        else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if (true_positive + false_negative)
        else 0.0
    )
    if precision + recall == 0.0:
        return 0.0
    return 2.0 * precision * recall / (precision + recall)


def fit_threshold(fit_cases: object) -> dict[str, object]:
    """Select the abstention threshold on fit-split cases only.

    The grid is the deterministic sequence ``0.00, 0.01, ..., 1.00``.  The
    best abstention F1 wins; ties prefer the larger threshold, i.e. the more
    fail-closed choice.  Callers must never feed evaluation cases here; the
    caller-level split audit is what makes that mistake observable.
    """

    materialized = _materialize(fit_cases)
    if any(case.split != SPLIT_FIT for case in materialized):
        raise ValueError("fit_threshold accepts only fit-split cases")
    grid = [round(point * THRESHOLD_GRID_STEP, 2) for point in range(101)]
    best_threshold = grid[0]
    best_score = _abstention_f1(materialized, best_threshold)
    for point in grid[1:]:
        score = _abstention_f1(materialized, point)
        if score > best_score or (score == best_score and point > best_threshold):
            best_threshold, best_score = point, score
    return {
        "threshold": best_threshold,
        "objective": OBJECTIVE_ABSTENTION_F1,
        "objective_value": best_score,
        "fit_case_count": len(materialized),
        "grid_points": len(grid),
    }


def _band_report(
    cases: tuple[CalibrationCase, ...], threshold: Optional[float]
) -> dict[str, object]:
    bands: dict[str, dict[str, object]] = {}
    for band in BANDS:
        members = [case for case in cases if band_of(case.confidence) == band]
        # Without a fitted threshold no case may be answered: fail closed.
        answered = (
            []
            if threshold is None
            else [
                case
                for case in members
                if not _decision(case, threshold).abstained
            ]
        )
        answered_count = len(answered)
        correct_answered = sum(case.correct for case in answered)
        answer_low, answer_high = wilson_interval(answered_count, len(members))
        accuracy = (
            correct_answered / answered_count if answered_count else None
        )
        accuracy_low, accuracy_high = wilson_interval(correct_answered, answered_count)
        bands[band] = {
            "sample_count": len(members),
            "answered_count": answered_count,
            "answer_rate": (
                answered_count / len(members) if members else None
            ),
            "answer_rate_ci95": [answer_low, answer_high],
            "accuracy": accuracy,
            "accuracy_ci95": [accuracy_low, accuracy_high],
        }
    return bands


def calibrate_and_report(cases: object) -> dict[str, object]:
    """Fit on the fit split, report on the disjoint evaluation split.

    Returns a JSON-serializable report with per-family, per-band sample counts
    and 95% Wilson intervals.  Any split-leakage, missing slice, or missing
    family coverage sets ``status`` to ``FAIL`` with a stable defect code;
    metrics are still reported so the defect is diagnosable.
    """

    materialized = _materialize(cases)
    fit_cases = tuple(case for case in materialized if case.split == SPLIT_FIT)
    evaluation = tuple(
        case for case in materialized if case.split == SPLIT_EVALUATION
    )

    fit_ids = {case.case_id for case in fit_cases}
    evaluation_ids = [case.case_id for case in evaluation]
    defects: list[dict[str, object]] = []

    seen: set[str] = set()
    for case in materialized:
        if case.case_id in seen:
            defects.append(
                _defect(DUPLICATE_CASE_ID, case.family, f"duplicate case_id {case.case_id}")
            )
        seen.add(case.case_id)

    leakage = fit_ids & set(evaluation_ids)
    if leakage:
        defects.append(
            _defect(
                CALIBRATION_METRICS_ON_FIT_EXAMPLES,
                None,
                "fit and evaluation splits share case ids: "
                + ", ".join(sorted(leakage)[:5]),
            )
        )
    if not fit_cases:
        defects.append(
            _defect(EMPTY_CALIBRATION_SPLIT, None, "no fit-split case to derive a threshold")
        )
    if not evaluation:
        defects.append(
            _defect(EMPTY_EVALUATION_SPLIT, None, "no held-out evaluation case to report on")
        )

    selection = fit_threshold(fit_cases) if fit_cases else {
        "threshold": None,
        "objective": OBJECTIVE_ABSTENTION_F1,
        "objective_value": None,
        "fit_case_count": 0,
        "grid_points": 0,
    }
    threshold = selection["threshold"]

    families = sorted({case.family for case in evaluation})
    if len(families) < MIN_PARAPHRASE_FAMILIES:
        defects.append(
            _defect(
                INSUFFICIENT_PARAPHRASE_FAMILIES,
                None,
                f"at least {MIN_PARAPHRASE_FAMILIES} paraphrase families are required, "
                f"found {len(families)}",
            )
        )

    family_reports: dict[str, object] = {}
    for family in families:
        members = tuple(case for case in evaluation if case.family == family)
        if not members:
            defects.append(
                _defect(EMPTY_FAMILY_EVALUATION, family, "family has no evaluation case")
            )
        slices = {case.slice_id for case in members}
        if SLICE_NEGATIVE_CONTROL not in slices:
            defects.append(
                _defect(
                    MISSING_NEGATIVE_CONTROL_SLICE,
                    family,
                    "family lacks a negative-control slice",
                )
            )
        if SLICE_OUT_OF_DOMAIN not in slices:
            defects.append(
                _defect(
                    MISSING_OUT_OF_DOMAIN_SLICE,
                    family,
                    "family lacks an out-of-domain slice",
                )
            )
        bands = _band_report(members, threshold) if members else {}
        family_reports[family] = {
            "sample_count": len(members),
            "slice_ids": sorted(slices),
            "bands": bands,
        }

    defects.sort(key=lambda item: (item["code"], item["family"] or "", item["detail"]))
    return {
        "status": FAIL if defects else PASS,
        "threshold": threshold,
        "threshold_selection": selection,
        "band_edges": list(BAND_EDGES),
        "families": family_reports,
        "family_count": len(families),
        "evaluation_case_count": len(evaluation),
        "fit_case_count": len(fit_cases),
        "defects": defects,
    }


def build_demo_dataset() -> tuple[CalibrationCase, ...]:
    """Deterministic three-family demo dataset used by the reproduction command.

    Each family carries fit and evaluation cases plus negative-control and
    out-of-domain evaluation slices, so the dataset passes every coverage gate
    and yields a stable threshold.
    """

    slices = (SLICE_NEGATIVE_CONTROL, SLICE_OUT_OF_DOMAIN, "nominal")
    confidences = (0.95, 0.85, 0.75, 0.65, 0.55, 0.45, 0.35, 0.25, 0.15, 0.05)
    cases: list[CalibrationCase] = []
    for family_index, family in enumerate(
        ("family:lexical", "family:syntactic", "family:semantic")
    ):
        for case_index, confidence in enumerate(confidences):
            correct = confidence >= 0.55
            cases.append(
                CalibrationCase(
                    case_id=f"fit-{family_index}-{case_index}",
                    family=family,
                    split=SPLIT_FIT,
                    slice_id=slices[case_index % len(slices)],
                    answer_text=f"demo answer {family_index}-{case_index}",
                    confidence=confidence,
                    correct=correct,
                )
            )
            cases.append(
                CalibrationCase(
                    case_id=f"eval-{family_index}-{case_index}",
                    family=family,
                    split=SPLIT_EVALUATION,
                    slice_id=slices[case_index % len(slices)],
                    answer_text=f"demo answer {family_index}-{case_index}",
                    confidence=confidence,
                    correct=correct,
                )
            )
    return tuple(cases)


def main(argv: list[str] | None = None) -> int:
    """Print the deterministic threshold reproduction as one JSON object."""

    del argv  # No arguments: the command must stay byte-stable.
    report = calibrate_and_report(build_demo_dataset())
    payload = {
        "command": "v27_paraphrase_calibration_bands.py",
        "status": report["status"],
        "threshold": report["threshold"],
        "objective": report["threshold_selection"]["objective"],
        "objective_value": report["threshold_selection"]["objective_value"],
        "family_count": report["family_count"],
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if report["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "BAND_EDGES",
    "BANDS",
    "BAND_HIGH",
    "BAND_LOW",
    "BAND_MEDIUM",
    "CalibrationCase",
    "CALIBRATION_METRICS_ON_FIT_EXAMPLES",
    "DUPLICATE_CASE_ID",
    "EMPTY_CALIBRATION_SPLIT",
    "EMPTY_EVALUATION_SPLIT",
    "EMPTY_FAMILY_EVALUATION",
    "FAIL",
    "INSUFFICIENT_PARAPHRASE_FAMILIES",
    "MAX_CASES",
    "MISSING_NEGATIVE_CONTROL_SLICE",
    "MISSING_OUT_OF_DOMAIN_SLICE",
    "MIN_PARAPHRASE_FAMILIES",
    "OBJECTIVE_ABSTENTION_F1",
    "PASS",
    "SLICE_NEGATIVE_CONTROL",
    "SLICE_OUT_OF_DOMAIN",
    "SPLIT_EVALUATION",
    "SPLIT_FIT",
    "band_of",
    "build_demo_dataset",
    "calibrate_and_report",
    "fit_threshold",
    "main",
    "wilson_interval",
]
