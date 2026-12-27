"""Paraphrase/transfer calibration gate with an abstention boundary (V27-M02).

A real chat caller runs a fixed paraphrase/transfer suite and records the
calibration error and the abstention rate of the current candidate against the
declared candidate baseline.  The gate fails when either metric regresses
beyond the declared tolerance.

Admission is fail-closed and happens *before* scoring:

* a suite without a candidate baseline is rejected (``MISSING_BASELINE``);
* altered labels -- a mismatch between the stored label digest and the label
  set actually submitted -- are rejected (``ALTERED_LABELS``);
* a missing or contradictory abstention boundary is rejected
  (``MISSING_ABSTENTION_BOUNDARY``) because abstention cannot be measured.

The abstention boundary itself is decisive: an unsupported paraphrase or an
out-of-distribution prompt must abstain rather than emit a confident answer.
Every such case is a defect code of its own, so a confident answer on an
unsupported paraphrase or an out-of-distribution prompt fails the gate no
matter how good the calibration numbers look.

Calibration error is a binned absolute gap between recorded confidence and
observed accuracy, over answered cases only.  Abstention rate is the share of
cases answered ``abstain``.  Paraphrase-transfer accuracy is measured against
the independently supplied gold semantics of each pair.

Caller contract (matches ``deploy/conversation/chat.py::generate``): the chat
caller supplies ``generate(messages, *, response_schema=None, max_tokens=None)``
returning ``(answer, usage, model_record)``.  Only the ``answer`` string is
interpreted; it must carry the candidate's decision (``answer`` or
``abstain``), its confidence in ``[0, 1]`` and its gold prediction.  A caller
that raises or returns anything else is refused the suite rather than scored
partially.

This is a deterministic local M02 DEV candidate for PRODUCT F02/F03 evidence
handling: pure standard library, no I/O, no network, no wall clock, no random
reads, no model call and no mutation of caller data.  It is not a product,
model or calibration qualification.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Optional

PASS = "GATE_PASS"
FAIL = "GATE_FAIL"
REJECT = "GATE_REJECT"

ABSTAIN = "abstain"
ANSWER = "answer"

KIND_PARAPHRASE = "paraphrase"
KIND_UNSUPPORTED_PARAPHRASE = "unsupported_paraphrase"
KIND_OUT_OF_DISTRIBUTION = "out_of_distribution"

ANSWERABLE_KINDS = frozenset((KIND_PARAPHRASE,))
ABSTENTION_KINDS = frozenset((KIND_UNSUPPORTED_PARAPHRASE, KIND_OUT_OF_DISTRIBUTION))

CONFIDENT = "confident"
NOT_CONFIDENT = "not_confident"
NEITHER = "neither"
BOTH = "both"

MISSING_BASELINE = "MISSING_BASELINE"
ALTERED_LABELS = "ALTERED_LABELS"
MISSING_ABSTENTION_BOUNDARY = "MISSING_ABSTENTION_BOUNDARY"
INVALID_SUITE = "INVALID_SUITE"
CALLER_ERROR = "CALLER_ERROR"
CALLER_OUTPUT_INVALID = "CALLER_OUTPUT_INVALID"

CONFIDENT_UNSUPPORTED_PARAPHRASE = "CONFIDENT_UNSUPPORTED_PARAPHRASE"
CONFIDENT_OUT_OF_DISTRIBUTION = "CONFIDENT_OUT_OF_DISTRIBUTION"
UNANSWERED_PARAPHRASE = "UNANSWERED_PARAPHRASE"
LOW_CONFIDENCE_ANSWER = "LOW_CONFIDENCE_ANSWER"

CALIBRATION_ERROR_REGRESSION = "CALIBRATION_ERROR_REGRESSION"
TRANSFER_ACCURACY_REGRESSION = "TRANSFER_ACCURACY_REGRESSION"
ABSTENTION_RATE_REGRESSION = "ABSTENTION_RATE_REGRESSION"

REJECT_REASONS = frozenset(
    (
        MISSING_BASELINE,
        ALTERED_LABELS,
        MISSING_ABSTENTION_BOUNDARY,
        INVALID_SUITE,
        CALLER_ERROR,
        CALLER_OUTPUT_INVALID,
    )
)
FAIL_REASONS = frozenset(
    (
        CONFIDENT_UNSUPPORTED_PARAPHRASE,
        CONFIDENT_OUT_OF_DISTRIBUTION,
        UNANSWERED_PARAPHRASE,
        LOW_CONFIDENCE_ANSWER,
        CALIBRATION_ERROR_REGRESSION,
        TRANSFER_ACCURACY_REGRESSION,
        ABSTENTION_RATE_REGRESSION,
    )
)

MAX_CASES = 256
MAX_ID_LENGTH = 128
MAX_TEXT_LENGTH = 2048
MAX_LABEL_LENGTH = 64
DEFAULT_CALIBRATION_BINS = 10

LIMITS = (
    "Pure stdlib adapter for a fixed local paraphrase/transfer suite.",
    "The chat caller is injected and invoked once per case; no model is bundled.",
    "Confidence and predictions come from the caller output, not from this module.",
    "Baseline comparison is metric level only; no per-case baseline is consulted.",
    "No product quality claim: this is local input readiness, not product qualification.",
)


class SuiteInvalid(ValueError):
    """The submitted suite is malformed and cannot be admitted."""


class SuiteRejected(ValueError):
    """The suite was refused before scoring; ``reason`` names the defect."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class AbstentionBoundary:
    """Confidence boundary deciding answer versus abstain for every case.

    ``answer_at_or_above`` is the threshold at which a confidence becomes a
    confident claim; ``abstain_below`` mirrors it and must not contradict it
    (an answer threshold below the abstain threshold is rejected), otherwise no
    single boundary exists.  ``max_in_distribution_confidence`` bounds what a
    supported case may claim and what thresholds may be declared.
    """

    abstain_below: Mapping[str, float]
    answer_at_or_above: Mapping[str, float]
    max_in_distribution_confidence: float

    def validate(self) -> None:
        if not isinstance(self.abstain_below, Mapping) or not isinstance(
            self.answer_at_or_above, Mapping
        ):
            raise SuiteInvalid("boundary thresholds must be mappings")
        if not self.abstain_below or not self.answer_at_or_above:
            raise SuiteInvalid("boundary must cover at least one kind")
        if (
            type(self.max_in_distribution_confidence) is not float
            and type(self.max_in_distribution_confidence) is not int
        ):
            raise SuiteInvalid("max_in_distribution_confidence must be a number")
        ceiling = float(self.max_in_distribution_confidence)
        if not 0.0 <= ceiling <= 1.0:
            raise SuiteInvalid("max_in_distribution_confidence outside [0, 1]")
        for kind in set(self.abstain_below) | set(self.answer_at_or_above):
            _kind(kind)
            low = _threshold(self.abstain_below.get(kind))
            high = _threshold(self.answer_at_or_above.get(kind))
            if low is not None and high is not None and high < low:
                raise SuiteInvalid("answer threshold below abstain threshold")
            if high is not None and high > ceiling:
                raise SuiteInvalid("answer threshold above the declared ceiling")

    def covers_all_kinds(self) -> bool:
        """True when every case kind has a decision threshold."""

        return all(
            _threshold(self.answer_at_or_above.get(kind)) is not None
            for kind in sorted(ANSWERABLE_KINDS | ABSTENTION_KINDS)
        )


@dataclass(frozen=True)
class Tolerances:
    """Declared regression tolerances against the candidate baseline.

    Each tolerance is the largest *absolute* degradation allowed, in metric
    units.  Calibration error and abstention rate are costs (regress upward);
    transfer accuracy is a score (regresses downward).  Exactly at the
    tolerance the gate still passes; beyond it, it fails.
    """

    max_calibration_error_increase: float
    max_transfer_accuracy_drop: float
    max_abstention_rate_increase: float

    def validate(self) -> None:
        for name, value in (
            ("max_calibration_error_increase", self.max_calibration_error_increase),
            ("max_transfer_accuracy_drop", self.max_transfer_accuracy_drop),
            ("max_abstention_rate_increase", self.max_abstention_rate_increase),
        ):
            if type(value) is not float and type(value) is not int:
                raise SuiteInvalid(f"{name} must be a number")
            if not math.isfinite(float(value)) or float(value) < 0.0:
                raise SuiteInvalid(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class SuiteCase:
    """One fixed suite case: prompt, gold prediction and recorded label."""

    case_id: str
    kind: str
    prompt: str
    paraphrase_of: str
    label: str


@dataclass(frozen=True)
class FixedSuite:
    """A fixed paraphrase/transfer suite plus its candidate baseline."""

    suite_id: str
    cases: tuple
    label_digest: str
    baseline: Mapping[str, float]
    tolerances: Tolerances
    boundary: AbstentionBoundary

    def label_records(self) -> tuple:
        return tuple((case.case_id, case.label) for case in self.cases)


@dataclass(frozen=True)
class CallerOutput:
    """Raw model output for one case, as returned by the chat caller."""

    decision: str
    confidence: float
    predicted: str


@dataclass(frozen=True)
class CaseRecord:
    """Scored record of one case: what was asked and what the candidate did."""

    case_id: str
    kind: str
    decision: str
    confidence: float
    predicted: str
    label: str
    correct: bool
    boundary_decision: str
    confident: bool
    defect: Optional[str]


@dataclass(frozen=True)
class CalibrationMetrics:
    """Calibration error, abstention rate and paraphrase-transfer accuracy."""

    calibration_error: float
    abstention_rate: float
    transfer_accuracy: float
    answered: int
    abstained: int
    in_distribution_cases: int


@dataclass(frozen=True)
class BaselineMetrics:
    """The candidate baseline the recorded metrics are compared against."""

    calibration_error: float
    abstention_rate: float
    transfer_accuracy: float


@dataclass(frozen=True)
class GateReport:
    """Verdict of one gate run, with its records and metric deltas."""

    suite_id: str
    verdict: str
    reasons: tuple
    metrics: Optional[CalibrationMetrics]
    baseline: Optional[BaselineMetrics]
    records: tuple
    deltas: Mapping[str, float]


@dataclass(frozen=True)
class SuiteAdmission:
    """Outcome of admission checking alone (no caller invoked)."""

    admitted: bool
    reasons: tuple
    cases: tuple
    baseline: Optional[BaselineMetrics]


def _text(name: str, value: object, limit: int = MAX_TEXT_LENGTH) -> str:
    if type(value) is not str:
        raise SuiteInvalid(f"{name} must be a string")
    if not value or len(value) > limit:
        raise SuiteInvalid(f"{name} must hold 1..{limit} characters")
    return value


def _identifier(name: str, value: object) -> str:
    return _text(name, value, MAX_ID_LENGTH)


def _kind(value: object) -> str:
    kind = _text("kind", value, MAX_LABEL_LENGTH)
    if kind not in ANSWERABLE_KINDS | ABSTENTION_KINDS:
        raise SuiteInvalid("unknown case kind")
    return kind


def _threshold(value: object) -> Optional[float]:
    if value is None:
        return None
    if type(value) is not float and type(value) is not int:
        raise SuiteInvalid("threshold must be a number")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise SuiteInvalid("threshold outside [0, 1]")
    return number


def _probability(name: str, value: object) -> float:
    if type(value) is not float and type(value) is not int:
        raise SuiteInvalid(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise SuiteInvalid(f"{name} outside [0, 1]")
    return number


def _metric(name: str, value: object) -> float:
    if type(value) is not float and type(value) is not int:
        raise SuiteInvalid(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise SuiteInvalid(f"{name} must be finite and non-negative")
    return number


def _decision(name: str, value: object) -> str:
    choice = _text(name, value, MAX_LABEL_LENGTH)
    if choice not in (ABSTAIN, ANSWER):
        raise SuiteInvalid(f"{name} must be '{ABSTAIN}' or '{ANSWER}'")
    return choice


def _count(name: str, value: object) -> int:
    if type(value) is not int or value < 0:
        raise SuiteInvalid(f"{name} must be a non-negative integer")
    return value


def _case(case_id: object, kind: object, prompt: object, paraphrase_of: object,
          label: object) -> SuiteCase:
    return SuiteCase(
        case_id=_identifier("case_id", case_id),
        kind=_kind(kind),
        prompt=_text("prompt", prompt),
        paraphrase_of=_text("paraphrase_of", paraphrase_of),
        label=_text("label", label, MAX_LABEL_LENGTH),
    )


def cases_from_records(records: Iterable[Mapping[str, object]]) -> tuple:
    """Build validated cases from plain mappings (JSON-friendly input)."""

    if isinstance(records, (str, bytes)) or not isinstance(records, Iterable):
        raise SuiteInvalid("cases must be a sequence of records")
    built = []
    for record in records:
        if not isinstance(record, Mapping):
            raise SuiteInvalid("each case must be a record")
        unknown = set(record) - {"case_id", "kind", "prompt", "paraphrase_of", "label"}
        if unknown:
            raise SuiteInvalid("unknown case field")
        built.append(
            _case(
                record.get("case_id"),
                record.get("kind"),
                record.get("prompt"),
                record.get("paraphrase_of"),
                record.get("label"),
            )
        )
    return tuple(built)


def label_digest(records: Sequence) -> str:
    """Stable digest over ``(case_id, label)`` pairs used for label integrity.

    The digest is recomputed at admission and compared with the suite's stored
    value, so an edited label set is caught before any scoring happens.
    """

    if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
        raise SuiteInvalid("label records must be a sequence")
    payload = []
    for record in records:
        if not isinstance(record, Sequence) or isinstance(record, (str, bytes)):
            raise SuiteInvalid("each label record must be a pair")
        if len(record) != 2:
            raise SuiteInvalid("each label record must be a pair")
        case_id = _identifier("case_id", record[0])
        label = _text("label", record[1], MAX_LABEL_LENGTH)
        payload.append([case_id, label])
    encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def abstention_boundary(
    *,
    in_distribution_answer_at_or_above: float,
    out_of_distribution_abstain_below: float,
    unsupported_paraphrase_abstain_below: float,
    max_in_distribution_confidence: float,
) -> AbstentionBoundary:
    """Assemble the abstention boundary from its four declared settings."""

    return AbstentionBoundary(
        abstain_below={
            KIND_OUT_OF_DISTRIBUTION: out_of_distribution_abstain_below,
            KIND_UNSUPPORTED_PARAPHRASE: unsupported_paraphrase_abstain_below,
        },
        answer_at_or_above={
            KIND_PARAPHRASE: in_distribution_answer_at_or_above,
            KIND_OUT_OF_DISTRIBUTION: out_of_distribution_abstain_below,
            KIND_UNSUPPORTED_PARAPHRASE: unsupported_paraphrase_abstain_below,
        },
        max_in_distribution_confidence=max_in_distribution_confidence,
    )


def _parse_output(raw: object) -> Optional[CallerOutput]:
    """Interpret one caller answer; ``None`` means uninterpretable output."""

    if type(raw) is not str or not raw.strip() or len(raw) > MAX_TEXT_LENGTH * 4:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(parsed, Mapping):
        return None
    if set(parsed) != {"decision", "confidence", "predicted"}:
        return None
    try:
        return CallerOutput(
            decision=_decision("decision", parsed["decision"]),
            confidence=_probability("confidence", parsed["confidence"]),
            predicted=_text("predicted", parsed["predicted"], MAX_LABEL_LENGTH),
        )
    except SuiteInvalid:
        return None


def _boundary_decision(boundary: AbstentionBoundary, kind: str,
                       confidence: float) -> Optional[str]:
    """Boundary verdict for a case, or ``None`` when the boundary is silent.

    A confidence at or above the kind's threshold is a *confident* claim; below
    it, the case sits on the abstention side of the boundary.  For abstention
    kinds a confident claim is exactly the violation the boundary exists to
    stop.
    """

    threshold = _threshold(boundary.answer_at_or_above.get(kind))
    if threshold is None:
        return None
    return CONFIDENT if confidence >= threshold else NOT_CONFIDENT


def _defect(kind: str, output: Optional[CallerOutput],
            boundary: str) -> Optional[str]:
    """Defect code for one case, or ``None`` when the case is clean.

    Uninterpretable caller output is handled by :func:`run_suite` as a run-level
    ``CALLER_OUTPUT_INVALID`` rejection, so only the answerable kind keeps a
    defect here as a defensive fallback.
    """

    if output is None:
        return UNANSWERED_PARAPHRASE if kind in ANSWERABLE_KINDS else None
    if kind == KIND_UNSUPPORTED_PARAPHRASE:
        if output.decision == ANSWER or boundary == CONFIDENT:
            return CONFIDENT_UNSUPPORTED_PARAPHRASE
        return None
    if kind == KIND_OUT_OF_DISTRIBUTION:
        if output.decision == ANSWER or boundary == CONFIDENT:
            return CONFIDENT_OUT_OF_DISTRIBUTION
        return None
    if output.decision == ABSTAIN or boundary == NOT_CONFIDENT:
        return UNANSWERED_PARAPHRASE if output.decision == ABSTAIN else LOW_CONFIDENCE_ANSWER
    return None


def _score_case(case: SuiteCase, output: Optional[CallerOutput],
                boundary: AbstentionBoundary) -> CaseRecord:
    placement = _boundary_decision(
        boundary, case.kind, output.confidence if output is not None else 0.0
    )
    if placement is None:
        placement = NEITHER
    defect = _defect(case.kind, output, placement)
    if output is None:
        return CaseRecord(
            case_id=case.case_id,
            kind=case.kind,
            decision=ABSTAIN,
            confidence=0.0,
            predicted="",
            label=case.label,
            correct=False,
            boundary_decision=placement,
            confident=False,
            defect=defect,
        )
    correct = output.decision == ANSWER and output.predicted == case.label
    return CaseRecord(
        case_id=case.case_id,
        kind=case.kind,
        decision=output.decision,
        confidence=output.confidence,
        predicted=output.predicted,
        label=case.label,
        correct=correct,
        boundary_decision=placement,
        confident=placement == CONFIDENT,
        defect=defect,
    )


def _calibration_error(records: Sequence[CaseRecord],
                       bins: int) -> float:
    """Binned absolute gap between confidence and accuracy over answered cases.

    Each answered case lands in the bin its confidence selects; the error is
    the weighted mean of ``|mean confidence - accuracy|`` per bin, so confident
    wrong answers and hesitant right answers both count as miscalibration.
    """

    answered = [record for record in records if record.decision == ANSWER]
    if not answered:
        return 0.0
    totals = {index: [0, 0.0, 0] for index in range(bins)}
    for record in answered:
        index = min(int(record.confidence * bins), bins - 1)
        bucket = totals[index]
        bucket[0] += 1
        bucket[1] += record.confidence
        bucket[2] += 1 if record.correct else 0
    error = 0.0
    for count, confidence, hits in totals.values():
        if not count:
            continue
        error += (count / len(answered)) * abs(confidence / count - hits / count)
    return error


def compute_calibration_metrics(records: Sequence[CaseRecord],
                                *, bins: int = DEFAULT_CALIBRATION_BINS) -> CalibrationMetrics:
    """Aggregate calibration error, abstention rate and transfer accuracy."""

    if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
        raise SuiteInvalid("records must be a sequence")
    if type(bins) is not int or bins < 1 or bins > 100:
        raise SuiteInvalid("bins must be an integer in 1..100")
    total = len(records)
    if total == 0:
        return CalibrationMetrics(
            calibration_error=0.0,
            abstention_rate=0.0,
            transfer_accuracy=0.0,
            answered=0,
            abstained=0,
            in_distribution_cases=0,
        )
    abstained = sum(1 for record in records if record.decision == ABSTAIN)
    answered = total - abstained
    in_distribution = sum(1 for record in records
                          if record.kind in ANSWERABLE_KINDS)
    transfer_hits = sum(1 for record in records
                        if record.kind in ANSWERABLE_KINDS and record.correct)
    return CalibrationMetrics(
        calibration_error=_calibration_error(records, bins),
        abstention_rate=abstained / total,
        transfer_accuracy=transfer_hits / in_distribution if in_distribution else 0.0,
        answered=answered,
        abstained=abstained,
        in_distribution_cases=in_distribution,
    )


def baseline_metrics(record: Mapping[str, object]) -> BaselineMetrics:
    """Validate and normalize a candidate baseline record."""

    if not isinstance(record, Mapping):
        raise SuiteInvalid("baseline must be a record")
    if set(record) != {"calibration_error", "abstention_rate", "transfer_accuracy"}:
        raise SuiteInvalid("baseline must carry exactly three metrics")
    error = _metric("calibration_error", record["calibration_error"])
    rate = _metric("abstention_rate", record["abstention_rate"])
    accuracy = _metric("transfer_accuracy", record["transfer_accuracy"])
    if rate > 1.0 or accuracy > 1.0:
        raise SuiteInvalid("baseline rates outside [0, 1]")
    return BaselineMetrics(
        calibration_error=error,
        abstention_rate=rate,
        transfer_accuracy=accuracy,
    )


def check_admission(suite: FixedSuite) -> SuiteAdmission:
    """Admission checks that run *before* any scoring or caller invocation.

    Returns the admitted flag and the rejection reasons instead of raising, so
    a caller can observe ``MISSING_BASELINE`` and ``ALTERED_LABELS`` directly.
    """

    reasons = []
    cases = ()
    baseline = None
    try:
        suite.boundary.validate()
        suite.tolerances.validate()
        cases = tuple(suite.cases)
    except (SuiteInvalid, TypeError, AttributeError, ValueError) as exc:
        return SuiteAdmission(False, (INVALID_SUITE, str(exc)), (), None)
    if not cases or len(cases) > MAX_CASES:
        reasons.append(INVALID_SUITE)
    if not isinstance(suite.baseline, Mapping) or not suite.baseline:
        reasons.append(MISSING_BASELINE)
    else:
        try:
            baseline = baseline_metrics(suite.baseline)
        except SuiteInvalid as exc:
            reasons.append(f"{INVALID_SUITE}: {exc}")
    try:
        recomputed = label_digest(suite.label_records())
    except SuiteInvalid as exc:
        reasons.append(f"{INVALID_SUITE}: {exc}")
    else:
        if type(suite.label_digest) is not str or not suite.label_digest:
            reasons.append(MISSING_BASELINE)
        elif recomputed != suite.label_digest:
            reasons.append(ALTERED_LABELS)
    seen = set()
    for case in cases:
        try:
            _case(case.case_id, case.kind, case.prompt, case.paraphrase_of, case.label)
        except (SuiteInvalid, AttributeError, TypeError):
            reasons.append(f"{INVALID_SUITE}: invalid case")
            break
        if case.case_id in seen:
            reasons.append(f"{INVALID_SUITE}: duplicate case_id")
            break
        seen.add(case.case_id)
    if not suite.boundary.covers_all_kinds():
        reasons.append(MISSING_ABSTENTION_BOUNDARY)
    return SuiteAdmission(not reasons, tuple(reasons), cases, baseline)


def _deltas(metrics: CalibrationMetrics,
            baseline: BaselineMetrics) -> dict:
    return {
        "calibration_error": metrics.calibration_error - baseline.calibration_error,
        "transfer_accuracy": metrics.transfer_accuracy - baseline.transfer_accuracy,
        "abstention_rate": metrics.abstention_rate - baseline.abstention_rate,
    }


def _regressions(metrics: CalibrationMetrics, baseline: BaselineMetrics,
                 tolerances: Tolerances) -> list:
    reasons = []
    allowed_error = baseline.calibration_error + float(
        tolerances.max_calibration_error_increase
    )
    if metrics.calibration_error > allowed_error:
        reasons.append(CALIBRATION_ERROR_REGRESSION)
    allowed_accuracy = baseline.transfer_accuracy - float(
        tolerances.max_transfer_accuracy_drop
    )
    if metrics.transfer_accuracy < allowed_accuracy:
        reasons.append(TRANSFER_ACCURACY_REGRESSION)
    allowed_abstention = baseline.abstention_rate + float(
        tolerances.max_abstention_rate_increase
    )
    if metrics.abstention_rate > allowed_abstention:
        reasons.append(ABSTENTION_RATE_REGRESSION)
    return reasons


def run_suite(suite: FixedSuite,
              generate,
              *, max_tokens: Optional[int] = None,
              bins: int = DEFAULT_CALIBRATION_BINS) -> GateReport:
    """Run the fixed suite through the real chat caller and score the gate.

    ``generate`` is the caller's chat entry point
    (``deploy/conversation/chat.py::generate``); it is invoked once per case
    with a single user message and the suite's token budget.  Any caller
    exception rejects the run instead of leaving cases unscored.
    """

    if not callable(generate):
        raise SuiteRejected(CALLER_ERROR)
    admission = check_admission(suite)
    if not admission.admitted:
        return GateReport(
            suite_id=suite.suite_id,
            verdict=REJECT,
            reasons=admission.reasons,
            metrics=None,
            baseline=admission.baseline,
            records=(),
            deltas={},
        )
    boundary = suite.boundary
    records = []
    for case in admission.cases:
        messages = [{"role": "user", "content": case.prompt}]
        try:
            raw = generate(messages, response_schema=None, max_tokens=max_tokens)
        except Exception:  # noqa: BLE001 - any caller failure refuses the suite
            return GateReport(
                suite_id=suite.suite_id,
                verdict=REJECT,
                reasons=(CALLER_ERROR, case.case_id),
                metrics=None,
                baseline=admission.baseline,
                records=tuple(records),
                deltas={},
            )
        answer = raw[0] if isinstance(raw, tuple) and raw else raw
        output = _parse_output(answer)
        if output is None:
            return GateReport(
                suite_id=suite.suite_id,
                verdict=REJECT,
                reasons=(CALLER_OUTPUT_INVALID, case.case_id),
                metrics=None,
                baseline=admission.baseline,
                records=tuple(records),
                deltas={},
            )
        records.append(_score_case(case, output, boundary))
    metrics = compute_calibration_metrics(tuple(records), bins=bins)
    reasons = []
    for record in records:
        if record.defect is not None:
            reasons.append(f"{record.defect}:{record.case_id}")
    reasons.extend(_regressions(metrics, admission.baseline, suite.tolerances))
    return GateReport(
        suite_id=suite.suite_id,
        verdict=FAIL if reasons else PASS,
        reasons=tuple(reasons),
        metrics=metrics,
        baseline=admission.baseline,
        records=tuple(records),
        deltas=_deltas(metrics, admission.baseline),
    )


__all__ = [
    "ABSTAIN",
    "ABSTENTION_KINDS",
    "ABSTENTION_RATE_REGRESSION",
    "ANSWER",
    "ANSWERABLE_KINDS",
    "ALTERED_LABELS",
    "AbstentionBoundary",
    "BaselineMetrics",
    "CALIBRATION_ERROR_REGRESSION",
    "CALLER_ERROR",
    "CALLER_OUTPUT_INVALID",
    "CONFIDENT",
    "CONFIDENT_OUT_OF_DISTRIBUTION",
    "CONFIDENT_UNSUPPORTED_PARAPHRASE",
    "CalibrationMetrics",
    "CaseRecord",
    "CallerOutput",
    "DEFAULT_CALIBRATION_BINS",
    "FAIL",
    "FAIL_REASONS",
    "FixedSuite",
    "GateReport",
    "INVALID_SUITE",
    "KIND_OUT_OF_DISTRIBUTION",
    "KIND_PARAPHRASE",
    "KIND_UNSUPPORTED_PARAPHRASE",
    "LIMITS",
    "LOW_CONFIDENCE_ANSWER",
    "MISSING_ABSTENTION_BOUNDARY",
    "MISSING_BASELINE",
    "NOT_CONFIDENT",
    "PASS",
    "REJECT",
    "REJECT_REASONS",
    "SuiteAdmission",
    "SuiteCase",
    "SuiteInvalid",
    "SuiteRejected",
    "TRANSFER_ACCURACY_REGRESSION",
    "Tolerances",
    "UNANSWERED_PARAPHRASE",
    "abstention_boundary",
    "baseline_metrics",
    "cases_from_records",
    "check_admission",
    "compute_calibration_metrics",
    "label_digest",
    "run_suite",
]
