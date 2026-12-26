"""Calibration reliability baseline with abstention thresholds.

A deterministic, stdlib-only harness over fixed fixtures.  It reports the
confidence reliability bins, the expected calibration error (ECE), and an
abstention-threshold sensitivity sweep, and it records the model, prompt and
dataset hashes of the baseline run so a report can be tied back to the exact
inputs that produced it.

The run is fail-closed with stable reason codes wrapped in
``CalibrationBaselineError``:

* ``MISSING_FIXTURE_MANIFEST`` -- no fixture manifest was supplied.
* ``MISSING_FIXED_SEED`` -- no fixed seed was supplied for the run.
* ``MISSING_THRESHOLD_SWEEP`` -- the abstention-threshold sweep was omitted.
* ``MISSING_CONFIDENCE_LABEL`` -- a fixture case carries no confidence label.
* ``MISSING_RUN_PROVENANCE`` -- model, prompt and dataset provenance missing.

Reused contracts: the reliability bins, ECE and the abstention-threshold
sweep come from :mod:`candidate_next.m02.v27_calibration_baseline_audit`,
which itself reuses the frozen decision rubric
:mod:`candidate_next.m02.v27_adaptive_abstention_rubric`.  This baseline
therefore shares one decision definition with the held-out audit instead of
re-deriving calibration arithmetic.

Determinism: no wall clock, no randomness, no I/O and no network are read;
the run identifier is a SHA-256 digest of the canonical run inputs, so two
runs with the same manifest, seed, grid and provenance are byte-identical.

Limits: fixtures are synthetic or already labeled inputs supplied by the
caller; truth is never established here.  This is a local M02 DEV candidate
for PRODUCT F02 evidence handling, not a product, model or calibration
qualification.
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import sys
from dataclasses import dataclass
from itertools import islice
from typing import Optional

# Keep ``candidate_next.m02`` imports independent of the caller's working
# directory so the sibling modules are only ever loaded under one identity.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    CandidateAnswer,
    EvidenceItem,
)
from candidate_next.m02.v27_calibration_baseline_audit import (  # noqa: E402
    DEFAULT_THRESHOLD_GRID,
    RELIABILITY_BINS,
    CaseRecord,
    ReliabilityMetrics,
    ThresholdTrial,
    compute_reliability_metrics,
    compute_threshold_trials,
)

# Re-exported for harness reporting: bins, ECE and the sweep grid are the
# very definitions the reused audit already uses.
DEFAULT_SWEEP_GRID = DEFAULT_THRESHOLD_GRID

MAX_CASES = 10000
MAX_GRID_POINTS = 101
MAX_ID_LENGTH = 128
MAX_LABEL_LENGTH = 128
MAX_TEXT_LENGTH = 8192
MAX_SEED = 2**32

MISSING_FIXTURE_MANIFEST = "MISSING_FIXTURE_MANIFEST"
MISSING_FIXED_SEED = "MISSING_FIXED_SEED"
MISSING_THRESHOLD_SWEEP = "MISSING_THRESHOLD_SWEEP"
MISSING_CONFIDENCE_LABEL = "MISSING_CONFIDENCE_LABEL"
MISSING_RUN_PROVENANCE = "MISSING_RUN_PROVENANCE"

MISSING_REASONS = (
    MISSING_FIXTURE_MANIFEST,
    MISSING_FIXED_SEED,
    MISSING_THRESHOLD_SWEEP,
    MISSING_CONFIDENCE_LABEL,
    MISSING_RUN_PROVENANCE,
)

LIMITS = (
    "Fixtures are caller-supplied synthetic or already labeled cases; this "
    "module never establishes truth.",
    "No wall clock, randomness, I/O, network or model call is read; the run "
    "identifier is a digest of the canonical run inputs.",
    "Reliability and abstention numbers reuse the frozen M02 audit and rubric "
    "decision definitions.",
    "This is a local M02 DEV candidate, not a product or model qualification.",
)


class CalibrationBaselineError(ValueError):
    """Fail-closed refusal carrying stable, machine-readable reason codes."""

    def __init__(self, reasons):
        self.reasons = tuple(reasons)
        if not self.reasons:
            raise ValueError("a refusal must carry at least one reason")
        unknown = [r for r in self.reasons if r not in MISSING_REASONS]
        if unknown:
            raise ValueError(f"unknown refusal reason: {', '.join(unknown)}")
        super().__init__("baseline refused: " + ", ".join(self.reasons))


def _probability(name: str, value: object) -> None:
    """Require a finite int/float probability; bool and text are invalid."""

    if type(value) not in (int, float):
        raise TypeError(f"{name} must be an int or float probability")
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < 0 or value > 1:
        raise ValueError(f"{name} must be between 0 and 1 inclusive")


def _optional_probability(name: str, value: object) -> None:
    if value is not None:
        _probability(name, value)


def _text(name: str, value: object, limit: int) -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or len(value) > limit or value != value.strip():
        raise ValueError(
            f"{name} must be non-empty, trimmed, and at most {limit} characters"
        )


def _count(name: str, value: object) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int count")
    if value < 0:
        raise ValueError(f"{name} must be zero or positive")


def _sequence(name: str, values: object, limit: int) -> tuple:
    """Materialize a bounded non-string iterable exactly once."""

    if isinstance(values, (str, bytes, dict)):
        raise TypeError(f"{name} must be an iterable")
    try:
        items = tuple(islice(iter(values), limit + 1))
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable") from exc
    if len(items) > limit:
        raise ValueError(f"at most {limit} entries are accepted in {name}")
    return items


def _grid(name: str, values: object) -> tuple[float, ...]:
    """Validate an abstention-threshold grid; an empty grid stays empty."""

    items = _sequence(name, values, MAX_GRID_POINTS)
    for item in items:
        _probability(f"{name} entry", item)
    points = tuple(float(item) for item in items)
    if len(set(points)) != len(points):
        raise ValueError(f"{name} values must be unique")
    return points


def _seed_value(name: str, value: object) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int")
    if value < 0 or value >= MAX_SEED:
        raise ValueError(f"{name} must be between 0 and {MAX_SEED - 1} inclusive")
    return value


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_payload(payload: object) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class FixtureCase:
    """One fixed fixture case: an identity, a confidence label, a label.

    ``confidence_label`` is the model-reported confidence for this case.  It is
    optional only so that an omitted label can be represented and refused by
    the run instead of crashing at construction time; a run carrying any
    unlabeled case is rejected with ``MISSING_CONFIDENCE_LABEL``.  ``correct``
    is the independent held-out correctness label; this module never derives
    it.
    """

    case_id: str
    confidence_label: Optional[float]
    correct: bool

    def __post_init__(self) -> None:
        _text("case_id", self.case_id, MAX_ID_LENGTH)
        _optional_probability("confidence_label", self.confidence_label)
        if type(self.correct) is not bool:
            raise TypeError("correct must be a bool")

    @property
    def missing_label(self) -> bool:
        return self.confidence_label is None

    def as_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "confidence_label": self.confidence_label,
            "correct": self.correct,
        }


@dataclass(frozen=True)
class FixtureManifest:
    """The fixed fixture set of a baseline run, with a content digest.

    The digest covers the name and every case exactly as supplied, so any
    relabeling, reordering, addition or removal of a fixture changes the
    manifest hash recorded by the run.
    """

    name: str
    cases: tuple[FixtureCase, ...]

    def __post_init__(self) -> None:
        _text("name", self.name, MAX_LABEL_LENGTH)
        items = _sequence("cases", self.cases, MAX_CASES)
        if not items:
            raise ValueError("at least one fixture case is required")
        if any(not isinstance(item, FixtureCase) for item in items):
            raise TypeError("cases must contain only FixtureCase instances")
        seen: set[str] = set()
        for item in items:
            if item.case_id in seen:
                raise ValueError(f"duplicate fixture case_id: {item.case_id}")
            seen.add(item.case_id)
        object.__setattr__(self, "cases", items)

    @property
    def case_ids(self) -> tuple[str, ...]:
        return tuple(case.case_id for case in self.cases)

    @property
    def sha256(self) -> str:
        """SHA-256 digest of the canonical fixture payload."""

        return _sha256_payload(
            {
                "name": self.name,
                "cases": [case.as_dict() for case in self.cases],
            }
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "case_count": len(self.cases),
            "sha256": self.sha256,
            "cases": [case.as_dict() for case in self.cases],
        }


@dataclass(frozen=True)
class RunProvenance:
    """Model, prompt and dataset identities recorded as SHA-256 hashes."""

    model: str
    prompt: str
    dataset: str

    def __post_init__(self) -> None:
        _text("model", self.model, MAX_LABEL_LENGTH)
        _text("prompt", self.prompt, MAX_TEXT_LENGTH)
        _text("dataset", self.dataset, MAX_LABEL_LENGTH)

    @property
    def hashes(self) -> dict[str, str]:
        return {
            "model_sha256": _sha256_text(self.model),
            "prompt_sha256": _sha256_text(self.prompt),
            "dataset_sha256": _sha256_text(self.dataset),
        }

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": self.model,
            "dataset": self.dataset,
        }
        payload.update(self.hashes)
        return payload


@dataclass(frozen=True)
class CalibrationBaselineRun:
    """One deterministic baseline report: reliability, ECE and sweep.

    ``reliability`` carries the fixed-width confidence bins and the expected
    calibration error; ``sensitivity`` carries one trial per abstention
    threshold of the grid so threshold behaviour can be compared point by
    point.  ``selected_threshold`` is the grid point maximizing the rubric's
    abstention F1 on the fixtures, ties broken toward the higher (more
    conservative) threshold.
    """

    seed: int
    manifest: FixtureManifest
    provenance: RunProvenance
    grid: tuple[float, ...]
    reliability: ReliabilityMetrics
    sensitivity: tuple[ThresholdTrial, ...]
    run_id: str

    def __post_init__(self) -> None:
        _seed_value("seed", self.seed)
        if not isinstance(self.manifest, FixtureManifest):
            raise TypeError("manifest must be a FixtureManifest")
        if not isinstance(self.provenance, RunProvenance):
            raise TypeError("provenance must be a RunProvenance")
        points = _grid("grid", self.grid)
        if not points:
            raise ValueError("grid must contain at least one threshold")
        object.__setattr__(self, "grid", points)
        if not isinstance(self.reliability, ReliabilityMetrics):
            raise TypeError("reliability must be a ReliabilityMetrics instance")
        trials = _sequence("sensitivity", self.sensitivity, MAX_GRID_POINTS)
        if any(not isinstance(item, ThresholdTrial) for item in trials):
            raise TypeError("sensitivity must contain only ThresholdTrial instances")
        if len(trials) != len(points):
            raise ValueError("sensitivity must document every grid point exactly once")
        for point, trial in zip(points, trials):
            if float(trial.threshold) != point:
                raise ValueError("sensitivity thresholds must match the grid in order")
        object.__setattr__(self, "sensitivity", trials)
        _text("run_id", self.run_id, 64)

    @property
    def expected_calibration_error(self) -> float:
        return self.reliability.expected_calibration_error

    @property
    def fixture_manifest_sha256(self) -> str:
        return self.manifest.sha256

    @property
    def model_sha256(self) -> str:
        return self.provenance.hashes["model_sha256"]

    @property
    def prompt_sha256(self) -> str:
        return self.provenance.hashes["prompt_sha256"]

    @property
    def dataset_sha256(self) -> str:
        return self.provenance.hashes["dataset_sha256"]

    @property
    def best_trial(self) -> ThresholdTrial:
        return max(self.sensitivity, key=lambda t: (t.objective_value, t.threshold))

    @property
    def selected_threshold(self) -> float:
        return self.best_trial.threshold

    def as_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "seed": self.seed,
            "fixture": self.manifest.as_dict(),
            "provenance": self.provenance.as_dict(),
            "grid": list(self.grid),
            "selected_threshold": self.selected_threshold,
            "reliability": self.reliability.as_dict(),
            "expected_calibration_error": self.expected_calibration_error,
            "sensitivity": [trial.as_dict() for trial in self.sensitivity],
        }


def fixture_records(cases: object) -> tuple[CaseRecord, ...]:
    """Map labeled fixture cases onto the reused audit record type.

    Refuses any case whose confidence label was omitted
    (``MISSING_CONFIDENCE_LABEL``); malformed identities, labels or
    correctness values raise their own ``TypeError``/``ValueError``.
    """

    items = _sequence("cases", cases, MAX_CASES)
    if not items:
        raise ValueError("at least one fixture case is required")
    if any(not isinstance(item, FixtureCase) for item in items):
        raise TypeError("cases must contain only FixtureCase instances")
    missing = tuple(case.case_id for case in items if case.missing_label)
    if missing:
        raise CalibrationBaselineError((MISSING_CONFIDENCE_LABEL,))
    seen: set[str] = set()
    for item in items:
        if item.case_id in seen:
            raise ValueError(f"duplicate fixture case_id: {item.case_id}")
        seen.add(item.case_id)
    records: list[CaseRecord] = []
    for case in items:
        candidate = CandidateAnswer(
            text=f"fixture {case.case_id}",
            confidence=float(case.confidence_label),
            evidence_coverage=1.0,
            evidence=(EvidenceItem("fixture-baseline"),),
        )
        records.append(CaseRecord(case.case_id, candidate, case.correct))
    return tuple(records)


def compute_fixture_reliability(cases: object) -> ReliabilityMetrics:
    """Fixed-bin reliability (bins, ECE, MCE) over labeled fixture cases."""

    return compute_reliability_metrics(fixture_records(cases))


def compute_fixture_sensitivity(
    cases: object, *, grid: object = DEFAULT_SWEEP_GRID
) -> tuple[ThresholdTrial, ...]:
    """Abstention-threshold sensitivity sweep over labeled fixture cases.

    An omitted sweep (``grid=None`` or an empty grid) is refused with
    ``MISSING_THRESHOLD_SWEEP``; a run that does not carry one is never
    reported as calibrated.
    """

    if grid is None:
        raise CalibrationBaselineError((MISSING_THRESHOLD_SWEEP,))
    points = _grid("grid", grid)
    if not points:
        raise CalibrationBaselineError((MISSING_THRESHOLD_SWEEP,))
    return compute_threshold_trials(fixture_records(cases), grid=points)


def run_calibration_baseline(
    manifest: object,
    *,
    seed: object = None,
    grid: object = DEFAULT_SWEEP_GRID,
    provenance: object = None,
) -> CalibrationBaselineRun:
    """Run the deterministic calibration reliability baseline on fixtures.

    Every missing ingredient of a trustworthy run is refused before any
    metric is computed: a fixture manifest, a fixed seed, an abstention-
    threshold sweep, confidence labels for every fixture case, and the
    model/prompt/dataset provenance whose hashes the report records.  All
    missing ingredients are reported together in one refusal; malformed
    inputs keep their own ``TypeError``/``ValueError``.
    """

    reasons: list[str] = []

    if manifest is None or not isinstance(manifest, FixtureManifest):
        if manifest is None:
            reasons.append(MISSING_FIXTURE_MANIFEST)
        else:
            raise TypeError("manifest must be a FixtureManifest or None")
    if seed is None:
        reasons.append(MISSING_FIXED_SEED)

    if grid is None:
        reasons.append(MISSING_THRESHOLD_SWEEP)
        points: tuple[float, ...] = ()
    else:
        points = _grid("grid", grid)
        if not points:
            reasons.append(MISSING_THRESHOLD_SWEEP)

    if provenance is None:
        reasons.append(MISSING_RUN_PROVENANCE)
    elif not isinstance(provenance, RunProvenance):
        raise TypeError("provenance must be a RunProvenance or None")

    if manifest is not None and any(case.missing_label for case in manifest.cases):
        reasons.append(MISSING_CONFIDENCE_LABEL)

    if reasons:
        raise CalibrationBaselineError(reasons)

    fixed_seed = _seed_value("seed", seed)

    records = fixture_records(manifest.cases)
    reliability = compute_reliability_metrics(records)
    sensitivity = compute_threshold_trials(records, grid=points)
    digest = _sha256_payload(
        {
            "seed": fixed_seed,
            "fixture_manifest_sha256": manifest.sha256,
            "grid": list(points),
            **provenance.hashes,
        }
    )
    return CalibrationBaselineRun(
        seed=fixed_seed,
        manifest=manifest,
        provenance=provenance,
        grid=points,
        reliability=reliability,
        sensitivity=sensitivity,
        run_id=digest,
    )


__all__ = [
    "CalibrationBaselineError",
    "CalibrationBaselineRun",
    "DEFAULT_SWEEP_GRID",
    "FixtureCase",
    "FixtureManifest",
    "LIMITS",
    "MAX_CASES",
    "MAX_SEED",
    "MISSING_CONFIDENCE_LABEL",
    "MISSING_FIXED_SEED",
    "MISSING_FIXTURE_MANIFEST",
    "MISSING_REASONS",
    "MISSING_RUN_PROVENANCE",
    "MISSING_THRESHOLD_SWEEP",
    "RELIABILITY_BINS",
    "ReliabilityMetrics",
    "RunProvenance",
    "ThresholdTrial",
    "compute_fixture_reliability",
    "compute_fixture_sensitivity",
    "fixture_records",
    "run_calibration_baseline",
]
