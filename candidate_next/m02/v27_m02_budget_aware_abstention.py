"""Budget-aware abstention and external-correction integration (V27-M02).

This pure decision adapter wires three existing local DEV candidates together:

* ``candidate_next.m01.v27_context_budget_frontier`` -- the caller-supplied
  frontier report produced by ``evaluate_frontier`` is consumed as the budget
  frontier state (status, admissible frontier points, context budget and
  canonical ``frontier_sha256`` integrity digest);
* ``candidate_next.m02.v27_adaptive_abstention_rubric`` -- the abstention
  decision for the candidate answer;
* ``candidate_next.m02.v27_external_correction_verifier`` -- optional
  independent verification of a writer-produced correction record.

Every component is consulted before a final decision is emitted, and the
decision is fail-closed:

* An exhausted budget frontier (``NO_ADMISSIBLE_POINT``, empty frontier, or no
  admissible point meeting ``required_context_tokens``) yields
  ``BUDGET_LIMITED`` and never an accepted decision.  The rubric is still
  evaluated and its abstention reasons remain traceable.
* A rubric that abstains (low confidence, insufficient support, conflicting
  evidence, ...) yields ``ABSTAINED`` and is never bypassed, even when the
  budget frontier has room and a correction record verifies.
* A supplied correction record that the verifier rejects (or refuses
  structurally) yields ``VERIFIER_BLOCKED``.  It is never silently downgraded
  to an accepted or corrected outcome; the structured defect codes are kept.
* Only when budget, rubric and optional verifier all pass is the outcome
  ``CORRECTED`` (verified correction supplied) or ``ACCEPTED`` (no correction
  supplied).

Pure standard library, no I/O, no network, no model call, no authority grant
and no production mutation.  Scope: isolated M02 DEV integration candidate for
PRODUCT:F03/F04; local decision metadata, not a product qualification.
"""

from __future__ import annotations

import hashlib
import json
import math
import re

try:  # repository-root import
    from candidate_next.m01.v27_context_budget_frontier import (
        SCHEMA as FRONTIER_SCHEMA,
        STATUS_ADMISSIBLE as FRONTIER_STATUS_ADMISSIBLE,
        STATUS_NO_ADMISSIBLE_POINT as FRONTIER_STATUS_NO_ADMISSIBLE_POINT,
    )
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        DEFAULT_THRESHOLDS,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        RubricThresholds,
        evaluate_candidate_answer,
    )
    from candidate_next.m02.v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
        InvalidRecord,
        verify as verify_correction_record,
    )
except ImportError:  # sibling imports during direct test discovery
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        DEFAULT_THRESHOLDS,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        RubricThresholds,
        evaluate_candidate_answer,
    )
    from v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
        InvalidRecord,
        verify as verify_correction_record,
    )

    FRONTIER_SCHEMA = "jarvis.m01.context_budget_frontier/1"
    FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"
    FRONTIER_STATUS_NO_ADMISSIBLE_POINT = "NO_ADMISSIBLE_POINT"

SCHEMA = "jarvis.m02.budget_aware_abstention/1"

OUTCOME_ACCEPTED = "ACCEPTED"
OUTCOME_CORRECTED = "CORRECTED"
OUTCOME_ABSTAINED = "ABSTAINED"
OUTCOME_BUDGET_LIMITED = "BUDGET_LIMITED"
OUTCOME_VERIFIER_BLOCKED = "VERIFIER_BLOCKED"

REASON_BUDGET_FRONTIER_EXHAUSTED = "BUDGET_FRONTIER_EXHAUSTED"
REASON_BUDGET_CONTEXT_INSUFFICIENT = "BUDGET_CONTEXT_INSUFFICIENT"
REASON_RUBRIC_ABSTAINED = "RUBRIC_ABSTAINED"
REASON_RUBRIC_ANSWERED = "RUBRIC_ANSWERED"
REASON_RUBRIC_QUALIFIED_ANSWER = "RUBRIC_QUALIFIED_ANSWER"
REASON_VERIFIER_VERIFIED = "VERIFIER_VERIFIED"
REASON_VERIFIER_DISAGREEMENT = "VERIFIER_DISAGREEMENT"
REASON_VERIFIER_NOT_SUPPLIED = "VERIFIER_NOT_SUPPLIED"

GATE_ORDER = ("FRONTIER", "RUBRIC", "VERIFIER")

ERROR_INVALID_FRONTIER = "INVALID_FRONTIER_STATE"
ERROR_FRONTIER_DIGEST_MISMATCH = "FRONTIER_DIGEST_MISMATCH"

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_CONFIG_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

_FRONTIER_KEYS = (
    "schema",
    "status",
    "ceilings",
    "counts",
    "evaluated",
    "frontier",
    "frontier_sha256",
)
_FRONTIER_ENTRY_KEYS = frozenset(
    {
        "rank",
        "config_id",
        "context_tokens",
        "quality_score",
        "peak_ram_mib",
        "latency_ms",
        "memory_headroom_mib",
    }
)


class BudgetFrontierError(ValueError):
    """Typed refusal for a structurally invalid M01 frontier report."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical_json(value) -> str:
    """Canonical JSON (sorted keys, compact, no NaN)."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def decision_digest(decision: dict) -> str:
    """SHA-256 over the canonical JSON of a decision body."""

    return hashlib.sha256(canonical_json(decision).encode("utf-8")).hexdigest()


def _finite_non_negative(value, field: str, reason: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BudgetFrontierError(reason, f"{field} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise BudgetFrontierError(reason, f"{field} must be finite and non-negative")
    return number


def _validate_frontier_entry(entry, index: int) -> dict:
    if type(entry) is not dict:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, f"frontier[{index}] must be an object"
        )
    if set(entry) != _FRONTIER_ENTRY_KEYS:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER,
            f"frontier[{index}] keys must be exactly {sorted(_FRONTIER_ENTRY_KEYS)}",
        )
    rank = entry["rank"]
    if isinstance(rank, bool) or not isinstance(rank, int) or rank <= 0:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, f"frontier[{index}].rank must be a positive integer"
        )
    config_id = entry["config_id"]
    if type(config_id) is not str or _CONFIG_ID_RE.fullmatch(config_id) is None:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, f"frontier[{index}].config_id is invalid"
        )
    context_tokens = entry["context_tokens"]
    if (
        isinstance(context_tokens, bool)
        or not isinstance(context_tokens, int)
        or context_tokens <= 0
    ):
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER,
            f"frontier[{index}].context_tokens must be a positive integer",
        )
    return {
        "rank": rank,
        "config_id": config_id,
        "context_tokens": context_tokens,
        "quality_score": _finite_non_negative(
            entry["quality_score"], f"frontier[{index}].quality_score", ERROR_INVALID_FRONTIER
        ),
        "peak_ram_mib": _finite_non_negative(
            entry["peak_ram_mib"], f"frontier[{index}].peak_ram_mib", ERROR_INVALID_FRONTIER
        ),
        "latency_ms": _finite_non_negative(
            entry["latency_ms"], f"frontier[{index}].latency_ms", ERROR_INVALID_FRONTIER
        ),
        "memory_headroom_mib": _finite_non_negative(
            entry["memory_headroom_mib"],
            f"frontier[{index}].memory_headroom_mib",
            ERROR_INVALID_FRONTIER,
        ),
    }


def inspect_frontier_state(frontier_report, *, required_context_tokens=None) -> dict:
    """Validate an M01 frontier report and derive the budget gate state.

    Structural defects raise :class:`BudgetFrontierError`; a well-formed but
    exhausted/inadequate frontier is returned with ``exhausted=True`` and a
    stable reason code so the caller can emit ``BUDGET_LIMITED``.
    """

    if required_context_tokens is not None:
        if (
            isinstance(required_context_tokens, bool)
            or not isinstance(required_context_tokens, int)
            or required_context_tokens <= 0
        ):
            raise ValueError("required_context_tokens must be a positive integer or None")

    if not isinstance(frontier_report, dict):
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "frontier report must be an object"
        )
    missing = [key for key in _FRONTIER_KEYS if key not in frontier_report]
    if missing:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, f"frontier report missing keys: {missing}"
        )
    if frontier_report["schema"] != FRONTIER_SCHEMA:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "frontier report schema is not the M01 schema"
        )
    status = frontier_report["status"]
    if status not in (
        FRONTIER_STATUS_ADMISSIBLE,
        FRONTIER_STATUS_NO_ADMISSIBLE_POINT,
    ):
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "unknown frontier status")
    if not isinstance(frontier_report["ceilings"], dict):
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "ceilings must be an object")
    counts = frontier_report["counts"]
    if not isinstance(counts, dict) or set(counts) != {
        "evaluated",
        "admissible",
        "disqualified",
        "frontier",
    }:
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "counts shape is invalid")
    for key, value in counts.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise BudgetFrontierError(
                ERROR_INVALID_FRONTIER, f"counts.{key} must be a non-negative integer"
            )
    if counts["evaluated"] != counts["admissible"] + counts["disqualified"]:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "counts.evaluated must equal admissible + disqualified"
        )
    if counts["admissible"] > 0 and counts["frontier"] <= 0:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "admissible points require a non-empty frontier"
        )
    if status == FRONTIER_STATUS_ADMISSIBLE and counts["admissible"] <= 0:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "ADMISSIBLE status requires admissible points"
        )
    if status == FRONTIER_STATUS_NO_ADMISSIBLE_POINT and counts["admissible"] != 0:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER,
            "NO_ADMISSIBLE_POINT status forbids admissible points",
        )
    if not isinstance(frontier_report["evaluated"], list):
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "evaluated must be a list")

    raw_frontier = frontier_report["frontier"]
    if not isinstance(raw_frontier, list):
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "frontier must be a list")
    if len(raw_frontier) != counts["frontier"]:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "counts.frontier must match frontier length"
        )
    frontier = [
        _validate_frontier_entry(entry, index)
        for index, entry in enumerate(raw_frontier)
    ]
    ranks = [entry["rank"] for entry in frontier]
    if len(set(ranks)) != len(ranks):
        raise BudgetFrontierError(ERROR_INVALID_FRONTIER, "frontier ranks must be unique")
    if frontier:
        if sorted(ranks) != list(range(1, len(frontier) + 1)):
            raise BudgetFrontierError(
                ERROR_INVALID_FRONTIER, "frontier ranks must be contiguous from 1"
            )
        ids = [entry["config_id"] for entry in frontier]
        if len(set(ids)) != len(ids):
            raise BudgetFrontierError(
                ERROR_INVALID_FRONTIER, "frontier config_id values must be unique"
            )

    expected_digest = hashlib.sha256(
        canonical_json(
            {
                "schema": FRONTIER_SCHEMA,
                "ceilings": frontier_report["ceilings"],
                "frontier": raw_frontier,
            }
        ).encode("utf-8")
    ).hexdigest()
    claimed_digest = frontier_report["frontier_sha256"]
    if type(claimed_digest) is not str or _SHA256_RE.fullmatch(claimed_digest) is None:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "frontier_sha256 must be lowercase sha256 hex"
        )
    if claimed_digest != expected_digest:
        raise BudgetFrontierError(
            ERROR_FRONTIER_DIGEST_MISMATCH,
            "frontier_sha256 does not match the canonical frontier payload",
        )
    if status == FRONTIER_STATUS_ADMISSIBLE and not frontier:
        raise BudgetFrontierError(
            ERROR_INVALID_FRONTIER, "ADMISSIBLE status requires a non-empty frontier"
        )

    base = {
        "schema": FRONTIER_SCHEMA,
        "status": status,
        "frontier_sha256": claimed_digest,
        "frontier_count": len(frontier),
        "admissible_count": counts["admissible"],
        "disqualified_count": counts["disqualified"],
        "required_context_tokens": required_context_tokens,
        "selected": None,
        "exhausted": False,
        "reason": None,
    }

    if status == FRONTIER_STATUS_NO_ADMISSIBLE_POINT or not frontier:
        base["exhausted"] = True
        base["reason"] = REASON_BUDGET_FRONTIER_EXHAUSTED
        return base

    eligible = [
        entry
        for entry in frontier
        if required_context_tokens is None
        or entry["context_tokens"] >= required_context_tokens
    ]
    if not eligible:
        base["exhausted"] = True
        base["reason"] = REASON_BUDGET_CONTEXT_INSUFFICIENT
        return base

    selected = min(eligible, key=lambda entry: (entry["rank"], entry["config_id"]))
    base["selected"] = dict(selected)
    return base


def _run_verifier(correction_record, correction_registry) -> dict:
    if correction_record is None and correction_registry is None:
        return {
            "status": "NOT_SUPPLIED",
            "verified": None,
            "defect_codes": [],
            "invalid_reason": None,
            "detail": "",
        }
    if correction_record is None or correction_registry is None:
        raise ValueError(
            "correction_record and correction_registry must be supplied together"
        )
    try:
        report = verify_correction_record(correction_record, correction_registry)
    except InvalidRecord as exc:
        return {
            "status": REJECTED,
            "verified": False,
            "defect_codes": ["INVALID_RECORD"],
            "invalid_reason": exc.reason,
            "detail": exc.detail,
        }
    defect_codes = sorted({defect["code"] for defect in report["defects"]})
    return {
        "status": report["status"],
        "verified": report["status"] == VERIFIED,
        "defect_codes": defect_codes,
        "invalid_reason": None,
        "detail": "",
    }


def _unique(reasons: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            ordered.append(reason)
    return tuple(ordered)


def finalize_budget_aware_decision(
    candidate,
    frontier_report,
    *,
    thresholds=DEFAULT_THRESHOLDS,
    correction_record=None,
    correction_registry=None,
    required_context_tokens=None,
) -> dict:
    """Consume frontier, rubric and verifier state before finalizing a decision.

    Returns a deterministic JSON-serializable decision dict.  Every gate is
    evaluated and recorded; final outcome precedence is fail-closed:
    ``BUDGET_LIMITED`` > ``ABSTAINED`` > ``VERIFIER_BLOCKED`` > ``CORRECTED``
    > ``ACCEPTED``.
    """

    if not isinstance(candidate, CandidateAnswer):
        raise TypeError("candidate must be a CandidateAnswer")
    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    if (correction_record is None) != (correction_registry is None):
        raise ValueError(
            "correction_record and correction_registry must be supplied together"
        )

    budget = inspect_frontier_state(
        frontier_report, required_context_tokens=required_context_tokens
    )
    rubric_decision = evaluate_candidate_answer(candidate, thresholds=thresholds)
    verification = _run_verifier(correction_record, correction_registry)

    reasons: list[str] = []
    if budget["exhausted"]:
        reasons.append(budget["reason"])

    if rubric_decision.verdict == ANSWER:
        reasons.append(REASON_RUBRIC_ANSWERED)
    elif rubric_decision.verdict == QUALIFIED_ANSWER:
        reasons.append(REASON_RUBRIC_QUALIFIED_ANSWER)
    else:
        reasons.append(REASON_RUBRIC_ABSTAINED)
    reasons.extend(rubric_decision.reasons)

    if verification["status"] == "NOT_SUPPLIED":
        reasons.append(REASON_VERIFIER_NOT_SUPPLIED)
    elif verification["verified"]:
        reasons.append(REASON_VERIFIER_VERIFIED)
    else:
        reasons.append(REASON_VERIFIER_DISAGREEMENT)
        if verification["invalid_reason"]:
            reasons.append(verification["invalid_reason"])
        reasons.extend(verification["defect_codes"])

    if budget["exhausted"]:
        outcome = OUTCOME_BUDGET_LIMITED
    elif rubric_decision.verdict == ABSTAIN:
        outcome = OUTCOME_ABSTAINED
    elif verification["verified"] is False:
        outcome = OUTCOME_VERIFIER_BLOCKED
    elif verification["verified"] is True:
        outcome = OUTCOME_CORRECTED
    else:
        outcome = OUTCOME_ACCEPTED

    accepted = outcome in (OUTCOME_ACCEPTED, OUTCOME_CORRECTED)
    verdict = (
        rubric_decision.verdict
        if accepted
        else ABSTAIN
    )
    if outcome == OUTCOME_BUDGET_LIMITED and rubric_decision.verdict == ABSTAIN:
        verdict = ABSTAIN

    body = {
        "schema": SCHEMA,
        "gate_order": list(GATE_ORDER),
        "outcome": outcome,
        "accepted": accepted,
        "blocked": not accepted,
        "verdict": verdict,
        "correction_applied": outcome == OUTCOME_CORRECTED,
        "reasons": list(_unique(reasons)),
        "budget_frontier": budget,
        "rubric": rubric_decision.as_dict(),
        "verification": {
            "status": verification["status"],
            "verified": verification["verified"],
            "defect_codes": list(verification["defect_codes"]),
            "invalid_reason": verification["invalid_reason"],
            "detail": verification["detail"],
        },
        "authority_granted": False,
    }
    decision = dict(body)
    decision["decision_sha256"] = decision_digest(body)
    return decision


evaluate_budget_aware_decision = finalize_budget_aware_decision


__all__ = [
    "ABSTAIN",
    "ANSWER",
    "BudgetFrontierError",
    "ERROR_FRONTIER_DIGEST_MISMATCH",
    "ERROR_INVALID_FRONTIER",
    "GATE_ORDER",
    "OUTCOME_ABSTAINED",
    "OUTCOME_ACCEPTED",
    "OUTCOME_BUDGET_LIMITED",
    "OUTCOME_CORRECTED",
    "OUTCOME_VERIFIER_BLOCKED",
    "QUALIFIED_ANSWER",
    "REASON_BUDGET_CONTEXT_INSUFFICIENT",
    "REASON_BUDGET_FRONTIER_EXHAUSTED",
    "REASON_RUBRIC_ABSTAINED",
    "REASON_RUBRIC_ANSWERED",
    "REASON_RUBRIC_QUALIFIED_ANSWER",
    "REASON_VERIFIER_DISAGREEMENT",
    "REASON_VERIFIER_NOT_SUPPLIED",
    "REASON_VERIFIER_VERIFIED",
    "SCHEMA",
    "canonical_json",
    "decision_digest",
    "evaluate_budget_aware_decision",
    "finalize_budget_aware_decision",
    "inspect_frontier_state",
]
