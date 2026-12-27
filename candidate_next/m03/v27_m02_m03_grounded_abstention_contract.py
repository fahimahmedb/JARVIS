"""M02 grounding -> M03 abstention contract (PRODUCT:F03, DEV_CANDIDATE_ONLY).

One deterministic handoff so abstention can never be decided before, or
without, an admitted M02 grounding result -- the M02-to-M03 contract that the
current candidates (the adaptive rubric, the M01 health integrator and
``deploy/conversation/chat.py``) do not provide:

* **M02 grounding (REUSED, never rebuilt)** --
  ``candidate_next.m02.v28_w2_grounding_check.run_grounding_check`` produces
  the grounding result payload this contract admits, and ``result_digest``
  reproduces its integrity binding.
* **M03 abstention (REUSED, never rebuilt)** --
  ``candidate_next.m02.v27_adaptive_abstention_rubric.evaluate_candidate_answer``
  decides ``ANSWER`` / ``QUALIFIED_ANSWER`` / ``ABSTAIN`` and is invoked only
  after this contract has admitted the grounding payload.

Deterministic pipeline, every stage fail-closed, in this fixed order:

1. ``GROUNDING_PAYLOAD`` -- strict shape and required-field validation of the
   M02 result mapping (``GROUNDING_PAYLOAD_INVALID``);
2. ``SCHEMA`` -- the payload ``schema`` must equal the M02 result schema
   (``SCHEMA_MISMATCH``): a mismatched schema version fails closed;
3. ``DIGEST`` -- ``result_sha256`` must reproduce over the canonical payload
   (``GROUNDING_DIGEST_MISMATCH``);
4. ``CLOCK`` -- the explicit evaluation clock must parse
   (``EVAL_TIME_INVALID``), the payload's ``reference_time`` must exist
   (``MISSING_GROUNDING_TIME``), parse (``GROUNDING_TIME_INVALID``), not
   post-date the clock (``GROUNDING_FUTURE``) and not age past
   ``stale_after_s`` (``STALE_GROUNDING``; the bound is inclusive: age ==
   stale_after_s is admitted);
5. ``GROUNDING`` -- only a fully ``PASS`` grounding with no violations and
   only supported claims is admitted; ``FAIL`` (grounded on erased content) is
   ``GROUNDING_ERASED``, ``UNKNOWN`` is ``UNGROUNDED``, ``PARTIAL`` is
   ``GROUNDING_PARTIAL``;
6. ``ABSTENTION`` -- the reused rubric computes the verdict, and only then is
   the decision recorded with a deterministic ``decision_sha256``.

Every refusal raises :class:`GroundedAbstentionRefusal` (stable ``reason``,
bounded ``detail``) **before** the rubric is invoked and **before** any record
exists: an ungrounded or stale M02 payload never emits an abstention decision,
 and a refused call leaves the ledger byte-identical to its pre-call state
(no side effects).  Rejections are exceptions; only admitted journeys append a
record.

Scope and hard boundaries: pure stdlib-first Python; no network, no model call
(``model_invoked`` is always ``False``), no subprocess, no filesystem write, no
production mutation, no secrets, no wall clock (the evaluation clock is an
explicit argument).  A recorded decision is a local DEV candidate result, not
a product qualification claim.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v28_w2_grounding_check import (  # noqa: E402
    FAIL as M02_FAIL,
    PARTIAL as M02_PARTIAL,
    PASS as M02_PASS,
    RESULT_SCHEMA as M02_GROUNDING_RESULT_SCHEMA,
    SUPPORTED as M02_SUPPORTED,
    UNKNOWN as M02_UNKNOWN,
    GroundingRefusal,
    result_digest as grounding_result_digest,
    run_grounding_check,
)
from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    DEFAULT_THRESHOLDS,
    CandidateAnswer,
    RubricThresholds,
    evaluate_candidate_answer,
)

SCHEMA = "JARVIS-M03-M02-M03-GROUNDED-ABSTENTION/1"
SOURCE_REFS = ("PRODUCT:F03",)

DEFAULT_STALE_AFTER_S = 60.0
MAX_TIMESTAMP_LENGTH = 64

# Stable refusal reasons (fail-closed: no decision payload is emitted).
REASON_PAYLOAD_INVALID = "GROUNDING_PAYLOAD_INVALID"
REASON_SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
REASON_DIGEST_MISMATCH = "GROUNDING_DIGEST_MISMATCH"
REASON_EVAL_TIME_INVALID = "EVAL_TIME_INVALID"
REASON_MISSING_TIME = "MISSING_GROUNDING_TIME"
REASON_TIME_INVALID = "GROUNDING_TIME_INVALID"
REASON_FUTURE = "GROUNDING_FUTURE"
REASON_STALE = "STALE_GROUNDING"
REASON_ERASED = "GROUNDING_ERASED"
REASON_UNGROUNDED = "UNGROUNDED"
REASON_PARTIAL = "GROUNDING_PARTIAL"
REASON_INVALID_STALE_AFTER = "INVALID_STALE_AFTER_S"
REASON_CANDIDATE_INVALID = "CANDIDATE_INVALID"

# Minimum M02 grounding result contract consumed by this gate.
_REQUIRED_FIELDS = frozenset(
    {
        "schema",
        "decision",
        "project",
        "base_sha",
        "reference_time",
        "claims",
        "violations",
        "result_sha256",
    }
)


class GroundedAbstentionRefusal(ValueError):
    """Typed fail-closed refusal with a stable ``reason`` (no decision emitted)."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return f"{hashlib.sha256(data).hexdigest()}"


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _check_stale_after(value: Any) -> float:
    if not _is_finite_number(value) or float(value) < 0:
        raise GroundedAbstentionRefusal(
            REASON_INVALID_STALE_AFTER, "stale_after_s must be a finite non-negative number"
        )
    return float(value)


def _parse_time(value: Any, reason: str, detail: str) -> datetime:
    text = None
    if type(value) is str and 0 < len(value) <= MAX_TIMESTAMP_LENGTH:
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
    if text is not None:
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise GroundedAbstentionRefusal(reason, f"{detail} is not an ISO-8601 timestamp") from None
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise GroundedAbstentionRefusal(reason, f"{detail} must be an ISO-8601 string")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise GroundedAbstentionRefusal(reason, f"{detail} requires an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def decision_hash(report: Mapping[str, Any]) -> str:
    """Exact deterministic hash over the report (``decision_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "decision_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def export_json(report: Mapping[str, Any]) -> str:
    """Canonical, reproducible JSON export of a recorded decision."""
    return canonical(report)


class GroundedAbstentionContract:
    """Admit a fresh, fully grounded M02 payload, then decide the M03 abstention.

    The contract owns the only side effect in scope: the in-memory decision
    ledger.  A refused journey raises :class:`GroundedAbstentionRefusal` (or a
    propagated typed :class:`GroundingRefusal` from the real M02 check) and
    leaves the ledger unchanged; the abstention rubric is never invoked for a
    payload this gate refuses.
    """

    def __init__(self, *, stale_after_s: float = DEFAULT_STALE_AFTER_S, thresholds=None):
        if thresholds is None:
            thresholds = DEFAULT_THRESHOLDS
        if not isinstance(thresholds, RubricThresholds):
            raise TypeError("thresholds must be a RubricThresholds instance")
        self._stale_after_s = _check_stale_after(stale_after_s)
        self._thresholds = thresholds
        self._records: list[dict] = []

    # -- ledger ------------------------------------------------------------

    @property
    def stale_after_s(self) -> float:
        return self._stale_after_s

    @property
    def thresholds(self) -> RubricThresholds:
        return self._thresholds

    @property
    def ledger_size(self) -> int:
        return len(self._records)

    @property
    def records(self) -> tuple[dict, ...]:
        """Immutable snapshot of recorded decisions (copies, never aliases)."""
        return tuple(deepcopy(record) for record in self._records)

    def snapshot(self) -> tuple[dict, ...]:
        """Alias of :attr:`records` mirroring the ledger convention."""
        return self.records

    def last(self) -> dict | None:
        """The most recent recorded decision, or ``None`` on an empty ledger."""
        if not self._records:
            return None
        return deepcopy(self._records[-1])

    # -- admission ---------------------------------------------------------

    def _admit(self, grounding: Any, eval_time: Any) -> tuple[dict, datetime, datetime, float]:
        """Validate one M02 grounding result; raise before any side effect.

        Returns ``(payload, reference_dt, eval_dt, age_s)`` for the recorded
        decision.  Order: shape -> schema -> digest -> clock -> groundedness.
        """
        if not isinstance(grounding, Mapping):
            raise GroundedAbstentionRefusal(
                REASON_PAYLOAD_INVALID,
                f"grounding payload must be a mapping, got {type(grounding).__name__}",
            )
        try:
            payload = dict(grounding)
        except (TypeError, ValueError):
            raise GroundedAbstentionRefusal(
                REASON_PAYLOAD_INVALID, "grounding payload is not a plain mapping"
            ) from None
        keys = set(payload.keys())
        if any(type(key) is not str for key in keys):
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "grounding payload keys must be strings")
        missing = sorted(_REQUIRED_FIELDS - keys)
        if missing:
            raise GroundedAbstentionRefusal(
                REASON_PAYLOAD_INVALID, f"missing field(s): {', '.join(missing)}"
            )

        # 2. Schema version: a mismatched schema fails closed first of all.
        if payload.get("schema") != M02_GROUNDING_RESULT_SCHEMA:
            raise GroundedAbstentionRefusal(
                REASON_SCHEMA_MISMATCH, f"expected grounding schema {M02_GROUNDING_RESULT_SCHEMA!r}"
            )

        # 3. Integrity binding: the M02 digest must reproduce exactly.
        claimed = payload["result_sha256"]
        if not isinstance(claimed, str):
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "result_sha256 must be a string")
        try:
            recomputed = grounding_result_digest(payload)
        except (TypeError, ValueError) as err:
            raise GroundedAbstentionRefusal(
                REASON_PAYLOAD_INVALID, f"grounding payload is not canonical: {err}"
            ) from err
        if recomputed != claimed:
            raise GroundedAbstentionRefusal(
                REASON_DIGEST_MISMATCH, "result_sha256 does not match grounding payload content"
            )

        project = payload["project"]
        base_sha = payload["base_sha"]
        if not isinstance(project, str) or not isinstance(base_sha, str):
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "project and base_sha must be strings")

        # 4. Freshness against the explicit evaluation clock (inclusive bound).
        eval_dt = _parse_time(eval_time, REASON_EVAL_TIME_INVALID, "eval_time")
        ref_raw = payload["reference_time"]
        if ref_raw is None:
            raise GroundedAbstentionRefusal(REASON_MISSING_TIME, "grounding payload carries no reference_time")
        ref_dt = _parse_time(ref_raw, REASON_TIME_INVALID, "reference_time")
        age_s = (eval_dt - ref_dt).total_seconds()
        if age_s < 0:
            raise GroundedAbstentionRefusal(
                REASON_FUTURE, f"reference_time {_format_time(ref_dt)} post-dates eval_time {_format_time(eval_dt)}"
            )
        if age_s > self._stale_after_s:
            raise GroundedAbstentionRefusal(
                REASON_STALE, f"grounding age {age_s}s exceeds stale_after_s {self._stale_after_s}s"
            )

        # 5. Groundedness: only a fully supported, violation-free PASS admits.
        claims = payload["claims"]
        violations = payload["violations"]
        decision = payload["decision"]
        if not isinstance(claims, list) or not isinstance(violations, list):
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "claims and violations must be lists")
        if not isinstance(decision, str):
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "decision must be a string")
        if violations or decision == M02_FAIL:
            raise GroundedAbstentionRefusal(
                REASON_ERASED, "grounding result carries erased-content violations"
            )
        if decision == M02_UNKNOWN:
            raise GroundedAbstentionRefusal(REASON_UNGROUNDED, "grounding result carries no supported claims")
        if decision == M02_PARTIAL:
            raise GroundedAbstentionRefusal(REASON_PARTIAL, "grounding result is only partially supported")
        if decision != M02_PASS:
            raise GroundedAbstentionRefusal(REASON_PAYLOAD_INVALID, "unrecognized grounding decision")
        if not claims or any(
            not isinstance(claim, Mapping) or claim.get("status") != M02_SUPPORTED for claim in claims
        ):
            raise GroundedAbstentionRefusal(
                REASON_UNGROUNDED, "grounding payload has no fully supported claims"
            )

        return payload, ref_dt, eval_dt, age_s

    def decide(self, grounding: Any, candidate: Any, *, eval_time: Any) -> dict:
        """Admit the M02 grounding payload, run the rubric, record one decision.

        Raises :class:`GroundedAbstentionRefusal` before the rubric runs (and
        before any record exists) for a non-mapping payload, missing fields, a
        mismatched schema version, a digest mismatch, a missing, future or
        stale reference time, or an ungrounded / partial / erased grounding.
        """
        payload, ref_dt, eval_dt, age_s = self._admit(grounding, eval_time)

        # 6. The abstention rubric runs only after the grounding gate admitted.
        if not isinstance(candidate, CandidateAnswer):
            raise GroundedAbstentionRefusal(REASON_CANDIDATE_INVALID, "candidate must be a CandidateAnswer")
        try:
            base = evaluate_candidate_answer(candidate, thresholds=self._thresholds)
        except (TypeError, ValueError) as err:
            raise GroundedAbstentionRefusal(
                REASON_CANDIDATE_INVALID, "abstention input was rejected by the rubric"
            ) from err

        report = {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "verdict": base.verdict,
            "abstained": base.abstained,
            "answered": base.answered,
            "confidence": float(base.confidence),
            "evidence_coverage": float(base.evidence_coverage),
            "reasons": list(base.reasons),
            "grounding": {
                "result_sha256": payload["result_sha256"],
                "decision": payload["decision"],
                "project": payload["project"],
                "base_sha": payload["base_sha"],
                "reference_time": _format_time(ref_dt),
                "eval_time": _format_time(eval_dt),
                "age_s": age_s,
                "stale_after_s": self._stale_after_s,
                "claim_count": len(payload["claims"]),
            },
            "model_invoked": False,
            "external_effect": False,
            "executable": False,
        }
        report["decision_sha256"] = decision_hash(report)
        canonical(report)  # fail closed on any unrepresentable value
        self._records.append(deepcopy(report))
        return report

    def journey(self, envelope: Any, candidate: Any, *, eval_time: Any) -> dict:
        """One real caller journey: M02 grounding check, then this M03 gate.

        The real ``run_grounding_check`` validates the caller's envelope first;
        its typed :class:`GroundingRefusal` propagates unchanged and records
        nothing.  Only an admitted grounding result reaches :meth:`decide`.
        """
        grounding = run_grounding_check(envelope)
        return self.decide(grounding, candidate, eval_time=eval_time)

    run_journey = journey


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "M02_GROUNDING_RESULT_SCHEMA",
    "DEFAULT_STALE_AFTER_S",
    "REASON_PAYLOAD_INVALID",
    "REASON_SCHEMA_MISMATCH",
    "REASON_DIGEST_MISMATCH",
    "REASON_EVAL_TIME_INVALID",
    "REASON_MISSING_TIME",
    "REASON_TIME_INVALID",
    "REASON_FUTURE",
    "REASON_STALE",
    "REASON_ERASED",
    "REASON_UNGROUNDED",
    "REASON_PARTIAL",
    "REASON_INVALID_STALE_AFTER",
    "REASON_CANDIDATE_INVALID",
    "GroundedAbstentionRefusal",
    "GroundingRefusal",
    "GroundedAbstentionContract",
    "CandidateAnswer",
    "RubricThresholds",
    "DEFAULT_THRESHOLDS",
    "run_grounding_check",
    "evaluate_candidate_answer",
    "canonical",
    "digest",
    "decision_hash",
    "export_json",
]
