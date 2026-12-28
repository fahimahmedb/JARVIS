"""M01 integration: context health telemetry feeding adaptive abstention.

Bridges three existing DEV candidates into one deterministic, fail-closed
decision adapter (PRODUCT:F01, PRODUCT:F02):

* :mod:`v27_context_budget_frontier` -- context/RAM/latency frontier report,
* :mod:`v27_host_health_telemetry`   -- honest host-health telemetry snapshot,
* :mod:`candidate_next.m02.v27_adaptive_abstention_rubric` -- selective
  answering rubric (REUSED, never rebuilt).

Policy (frozen and deterministic):

* **Healthy** (fresh health snapshot ``OK`` + ``NOMINAL`` and frontier
  ``ADMISSIBLE`` with a non-empty frontier): the rubric verdict is returned
  unchanged.
* **Degraded** (``ELEVATED``): a direct ``ANSWER`` is capped at
  ``QUALIFIED_ANSWER``; existing ``QUALIFIED_ANSWER`` / ``ABSTAIN`` verdicts
  stand. Reason ``HOST_HEALTH_ELEVATED`` is recorded.
* **Critical** (``CRITICAL``): the verdict is forced to ``ABSTAIN`` with reason
  ``HOST_HEALTH_CRITICAL``.
* **Budget exhausted** (frontier ``NO_ADMISSIBLE_POINT``): the verdict is
  forced to ``ABSTAIN`` with reason ``CONTEXT_BUDGET_EXHAUSTED``.

Hard fail-closed guarantees (negative acceptance):

* **No abstention decision without fresh context health evidence** -- missing
  snapshot/frontier, an ``UNKNOWN`` snapshot, an invalid/tampered payload, a
  future-dated or stale snapshot all raise :class:`ContextHealthRefusal` with a
  stable ``reason``. No decision payload is emitted in those cases.
* **No silent fallback when telemetry is missing or stale** -- the base rubric
  is never returned on its own when health evidence is absent or expired.

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python, deterministic function of its arguments and an
  explicitly injected evaluation clock. No network, no model call, no
  subprocess, no filesystem write, no production mutation, no secrets.
* Outputs are bound to a canonical ``decision_sha256`` (same canonical/SHA-256
  semantics as ``jarvis.core``). This is a local DEV candidate, not product
  qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import v27_context_budget_frontier as fb  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    ABSTAIN,
    ANSWER,
    QUALIFIED_ANSWER,
    DEFAULT_THRESHOLDS,
    AbstentionDecision,
    CandidateAnswer,
    RubricThresholds,
    evaluate_candidate_answer,
)

SCHEMA = "jarvis.m01.context_health_abstention_integration/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

# Context states (deterministic precedence documented below).
STATE_HEALTHY = "HEALTHY"
STATE_DEGRADED = "DEGRADED"
STATE_CRITICAL = "CRITICAL"
STATE_BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"

# Policy reason codes appended after the rubric's own reasons.
REASON_HEALTH_ELEVATED = "HOST_HEALTH_ELEVATED"
REASON_HEALTH_CRITICAL = "HOST_HEALTH_CRITICAL"
REASON_BUDGET_EXHAUSTED = "CONTEXT_BUDGET_EXHAUSTED"

# Typed refusal reasons (fail-closed, no decision emitted).
REASON_MISSING_EVIDENCE = "MISSING_CONTEXT_HEALTH_EVIDENCE"
REASON_UNKNOWN_TELEMETRY = "UNKNOWN_CONTEXT_HEALTH_TELEMETRY"
REASON_STALE_TELEMETRY = "STALE_CONTEXT_HEALTH_TELEMETRY"
REASON_FUTURE_TELEMETRY = "FUTURE_CONTEXT_HEALTH_TIMESTAMP"
REASON_INVALID_TELEMETRY = "INVALID_CONTEXT_HEALTH_TELEMETRY"
REASON_INVALID_FRONTIER = "INVALID_CONTEXT_BUDGET_FRONTIER"

DEFAULT_STALE_AFTER_S = hh.DEFAULT_STALE_AFTER_S


class ContextHealthRefusal(ValueError):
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
        raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, "stale_after_s must be a finite non-negative number")
    return float(value)


# ---------------------------------------------------------------------------
# Evidence builders (REUSE the two M01 candidates, no reimplementation).
# ---------------------------------------------------------------------------
def build_context_evidence(
    samples: Any,
    readings: Mapping[str, Any],
    *,
    now: float,
    source: str,
    ceilings: Any = None,
    observed_at: Any = None,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = 0.0,
) -> dict:
    """Build a frontier report + host-health snapshot from caller-supplied data.

    Syntactic sugar over ``fb.evaluate_frontier`` and ``hh.build_snapshot`` so a
    consumer can feed raw synthetic samples/readings into the integrator. Any
    typed refusal from the underlying candidates propagates unchanged.
    """
    frontier_report = fb.evaluate_frontier(samples, ceilings)
    health_snapshot = hh.build_snapshot(
        readings,
        now=now,
        source=source,
        observed_at=observed_at,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )
    return {
        "frontier_report": frontier_report,
        "health_snapshot": health_snapshot,
    }


# ---------------------------------------------------------------------------
# Evidence validation.
# ---------------------------------------------------------------------------
def _validate_health_snapshot(
    snapshot: Any,
    *,
    now: float | None,
    stale_after_s: float,
) -> dict:
    if snapshot is None:
        raise ContextHealthRefusal(REASON_MISSING_EVIDENCE, "no host health telemetry snapshot supplied")
    if not isinstance(snapshot, Mapping):
        raise ContextHealthRefusal(
            REASON_INVALID_TELEMETRY,
            f"health snapshot must be a mapping, got {type(snapshot).__name__}",
        )

    status = snapshot.get("status")
    if status == hh.STATUS_UNKNOWN:
        raises = snapshot.get("unknown_reasons") or []
        detail = "health snapshot status UNKNOWN"
        if raises:
            detail += f" ({len(raises)} failing probe(s))"
        raise ContextHealthRefusal(REASON_UNKNOWN_TELEMETRY, detail)
    if status != hh.STATUS_OK:
        raise ContextHealthRefusal(
            REASON_INVALID_TELEMETRY,
            f"health snapshot status must be {hh.STATUS_OK!r}, got {status!r}",
        )

    tier = snapshot.get("tier")
    if tier not in hh.TIERS:
        raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, f"health snapshot tier {tier!r} is not recognized")

    # Optional integrity binding: when present the hash must reproduce.
    claimed_sha = snapshot.get("snapshot_sha256")
    if claimed_sha is not None:
        if not isinstance(claimed_sha, str):
            raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, "snapshot_sha256 must be a string")
        try:
            recomputed = hh.snapshot_hash(snapshot)
        except (TypeError, ValueError) as err:
            raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, f"snapshot is not canonical: {err}") from err
        if recomputed != claimed_sha:
            raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, "snapshot_sha256 does not match snapshot content")

    observed_at = snapshot.get("observed_at")
    if not _is_finite_number(observed_at):
        raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, "health snapshot observed_at must be a finite number")
    observed_at = float(observed_at)

    # Evaluation clock: explicit ``now`` wins, else the snapshot's own clock.
    if now is None:
        clock = snapshot.get("now")
    else:
        clock = now
    if not _is_finite_number(clock):
        raise ContextHealthRefusal(REASON_INVALID_TELEMETRY, "evaluation clock must be a finite number")
    clock = float(clock)

    age_s = clock - observed_at
    if age_s < 0:
        raise ContextHealthRefusal(
            REASON_FUTURE_TELEMETRY,
            f"health snapshot observed_at {observed_at} is after evaluation clock {clock}",
        )
    if age_s > stale_after_s:
        raise ContextHealthRefusal(
            REASON_STALE_TELEMETRY,
            f"health snapshot age {age_s}s exceeds stale_after_s {stale_after_s}s",
        )

    return {
        "status": status,
        "tier": tier,
        "observed_at": observed_at,
        "evaluated_at": clock,
        "age_s": age_s,
        "snapshot_sha256": claimed_sha,
    }


def _validate_frontier_report(report: Any) -> dict:
    if report is None:
        raise ContextHealthRefusal(REASON_MISSING_EVIDENCE, "no context budget frontier report supplied")
    if not isinstance(report, Mapping):
        raise ContextHealthRefusal(
            REASON_INVALID_FRONTIER,
            f"frontier report must be a mapping, got {type(report).__name__}",
        )

    status = report.get("status")
    if not isinstance(status, str) or status not in (
        fb.STATUS_ADMISSIBLE,
        fb.STATUS_NO_ADMISSIBLE_POINT,
    ):
        raise ContextHealthRefusal(
            REASON_INVALID_FRONTIER,
            f"frontier status {status!r} is not recognized",
        )

    frontier = report.get("frontier")
    if not isinstance(frontier, list):
        raise ContextHealthRefusal(REASON_INVALID_FRONTIER, "frontier report must carry a list frontier")

    # Integrity binding: when a claimed hash is present it must reproduce.
    claimed_sha = report.get("frontier_sha256")
    if claimed_sha is not None:
        if not isinstance(claimed_sha, str):
            raise ContextHealthRefusal(REASON_INVALID_FRONTIER, "frontier_sha256 must be a string")
        ceilings = report.get("ceilings")
        if not isinstance(ceilings, Mapping):
            raise ContextHealthRefusal(
                REASON_INVALID_FRONTIER,
                "frontier report with frontier_sha256 must carry a ceilings mapping",
            )
        try:
            payload = {"schema": fb.SCHEMA, "ceilings": dict(ceilings), "frontier": frontier}
            recomputed = digest(canonical(payload).encode("utf-8"))
        except (TypeError, ValueError) as err:
            raise ContextHealthRefusal(REASON_INVALID_FRONTIER, f"frontier report is not canonical: {err}") from err
        if recomputed != claimed_sha:
            raise ContextHealthRefusal(REASON_INVALID_FRONTIER, "frontier_sha256 does not match frontier content")

    if status == fb.STATUS_ADMISSIBLE and not frontier:
        raise ContextHealthRefusal(
            REASON_INVALID_FRONTIER,
            "frontier report is admissible-status but carries an empty frontier",
        )

    best_config_id = None
    if frontier:
        top = frontier[0]
        if not isinstance(top, Mapping):
            raise ContextHealthRefusal(REASON_INVALID_FRONTIER, "frontier entries must be mappings")
        best_config_id = top.get("config_id")
        if not isinstance(best_config_id, str):
            raise ContextHealthRefusal(REASON_INVALID_FRONTIER, "frontier entry config_id must be a string")

    return {
        "status": status,
        "frontier_size": len(frontier),
        "best_config_id": best_config_id,
        "frontier_sha256": claimed_sha,
        "budget_exhausted": status == fb.STATUS_NO_ADMISSIBLE_POINT,
    }


# ---------------------------------------------------------------------------
# Integration entry point.
# ---------------------------------------------------------------------------
def decision_hash(report: Mapping[str, Any]) -> str:
    """Exact deterministic hash over the report (``decision_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "decision_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def evaluate_context_health_abstention(
    candidate: CandidateAnswer,
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    now: float | None = None,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
) -> dict:
    """Apply the adaptive abstention rubric gated by fresh context health.

    Raises :class:`ContextHealthRefusal` when health telemetry or frontier
    evidence is missing, stale, future-dated, UNKNOWN or structurally invalid.
    No decision payload is emitted in those cases. With fresh evidence the
    rubric decision is computed by the reused M02 adapter and then capped by
    the documented host-health / context-budget policy.
    """
    if not isinstance(candidate, CandidateAnswer):
        raise TypeError("candidate must be a CandidateAnswer")
    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    stale_after = _check_stale_after(stale_after_s)

    health = _validate_health_snapshot(health_snapshot, now=now, stale_after_s=stale_after)
    budget = _validate_frontier_report(frontier_report)

    base: AbstentionDecision = evaluate_candidate_answer(candidate, thresholds=thresholds)

    tier = health["tier"]
    budget_exhausted = budget["budget_exhausted"]

    reasons: list[str] = list(base.reasons)
    if tier == hh.TIER_ELEVATED:
        reasons.append(REASON_HEALTH_ELEVATED)
    elif tier == hh.TIER_CRITICAL:
        reasons.append(REASON_HEALTH_CRITICAL)
    if budget_exhausted:
        reasons.append(REASON_BUDGET_EXHAUSTED)

    # Deterministic verdict policy.
    if budget_exhausted or tier == hh.TIER_CRITICAL:
        verdict = ABSTAIN
    elif tier == hh.TIER_ELEVATED and base.verdict == ANSWER:
        verdict = QUALIFIED_ANSWER
    else:
        verdict = base.verdict

    # Deterministic context-state precedence:
    # BUDGET_EXHAUSTED > CRITICAL > DEGRADED > HEALTHY.
    if budget_exhausted:
        state = STATE_BUDGET_EXHAUSTED
    elif tier == hh.TIER_CRITICAL:
        state = STATE_CRITICAL
    elif tier == hh.TIER_ELEVATED:
        state = STATE_DEGRADED
    else:
        state = STATE_HEALTHY

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "verdict": verdict,
        "base_verdict": base.verdict,
        "abstained": verdict == ABSTAIN,
        "answered": verdict in (ANSWER, QUALIFIED_ANSWER),
        "confidence": float(base.confidence),
        "evidence_coverage": float(base.evidence_coverage),
        "reasons": reasons,
        "context_state": state,
        "healthy": state == STATE_HEALTHY,
        "degraded": state in (STATE_DEGRADED, STATE_CRITICAL, STATE_BUDGET_EXHAUSTED),
        "health": dict(health),
        "budget": dict(budget),
    }
    report["decision_sha256"] = decision_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def export_json(report: Mapping[str, Any]) -> str:
    """Canonical, reproducible JSON export of an integration decision report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "STATE_HEALTHY",
    "STATE_DEGRADED",
    "STATE_CRITICAL",
    "STATE_BUDGET_EXHAUSTED",
    "REASON_HEALTH_ELEVATED",
    "REASON_HEALTH_CRITICAL",
    "REASON_BUDGET_EXHAUSTED",
    "REASON_MISSING_EVIDENCE",
    "REASON_UNKNOWN_TELEMETRY",
    "REASON_STALE_TELEMETRY",
    "REASON_FUTURE_TELEMETRY",
    "REASON_INVALID_TELEMETRY",
    "REASON_INVALID_FRONTIER",
    "DEFAULT_STALE_AFTER_S",
    "ContextHealthRefusal",
    "canonical",
    "digest",
    "build_context_evidence",
    "decision_hash",
    "evaluate_context_health_abstention",
    "export_json",
]
