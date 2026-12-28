"""V27 M01<->M02 context-health / abstention bridge (DEV candidate, M01).

Connects the existing M01 context-budget and host-health candidates with the
M02 adaptive abstention rubric and the M05 executive-synthesis surface,
without importing or mutating any of them.  Like
:mod:`v27_m01_context_health_release_readiness`, this module mirrors the
status/verdict literals of its integration targets so it stays a pure,
read-only consumer of their payloads:

* :mod:`v27_context_budget_frontier`  -- report with ``status`` /
  ``frontier`` / ``frontier_sha256`` (:func:`health_verdict` gate 1),
* :mod:`v27_host_health_telemetry`    -- snapshot with ``status`` / ``tier`` /
  ``observed_at`` / ``snapshot_sha256`` / ``factors`` (gate 2),
* :mod:`candidate_next.m02.v27_adaptive_abstention_rubric` -- an
  ``AbstentionDecision`` (or its ``as_dict()`` mapping) rendered verbatim by
  :func:`render_executive_synthesis`,
* :mod:`v27_m01_context_health_release_readiness` -- a readiness report
  (``ready`` / ``blocking_gates``) consumed as optional negative evidence.

Acceptance mapping (SFD V27-AI-M01-M01-M02-CONTEXT-HEALTH-ABS):

* **"Release readiness consumes context budget and host health telemetry to
  emit one health verdict"** -- :func:`health_verdict` folds both feeds into a
  single verdict (``HEALTHY`` / ``DEGRADED`` / ``ABSTAIN``) with ``ready``
  true only for ``HEALTHY``.
* **"Executive synthesis view renders abstention rationale and context health
  without mutating source modules"** -- :func:`render_executive_synthesis`
  copies every consumed value (no aliasing, no input mutation) and renders the
  rubric reasons and the context-health gates as separate, always-present
  sections.
* **"Missing or stale telemetry must force abstention rather than a green
  readiness verdict"** -- a missing snapshot/frontier, an ``UNKNOWN`` status,
  an unreadable timestamp, a future-dated reading, or a reading older than
  ``max_age_s`` yields ``ABSTAIN`` (never ``HEALTHY``, never ``ready``).
  ``now`` is mandatory (like the M05 projector): staleness is judged against a
  declared instant, never guessed.
* **"Synthesis view must not hide a failed M02 rubric or downgrade a negative
  gate"** -- the rubric section always renders its verdict and every reason;
  a rubric abstention forbids a ``PASS`` overall; any negative readiness gate
  (including a self-contradictory report claiming ``ready=True`` with
  non-empty ``blocking_gates``) forces ``FAIL``; degraded telemetry forces
  ``FAIL`` and abstinent telemetry forbids ``PASS``.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, deterministic, no network,
no subprocess, no filesystem write, no production mutation, no secrets.
Output hashes bind canonical JSON (sorted keys, compact, no NaN) exactly like
the sibling M01 candidates.  This is a DEV candidate only: not product
qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.m01.m02.context_health_abstention_bridge/1"
SYNTHESIS_SCHEMA = "jarvis.m01.m02.context_health_abstention_synthesis/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F05")

# Single health verdict emitted by :func:`health_verdict`.
VERDICT_HEALTHY = "HEALTHY"
VERDICT_DEGRADED = "DEGRADED"
VERDICT_ABSTAIN = "ABSTAIN"
VERDICTS = (VERDICT_HEALTHY, VERDICT_DEGRADED, VERDICT_ABSTAIN)

# Overall verdict rendered by :func:`render_executive_synthesis`.
OVERALL_PASS = "PASS"
OVERALL_FAIL = "FAIL"
OVERALL_ABSTAIN = "ABSTAIN"

# Mirrored literals (NOT imported, so this module never mutates or pins the
# source modules; see the readiness composer for the same pattern).
FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"        # v27_context_budget_frontier
HEALTH_STATUS_OK = "OK"                          # v27_host_health_telemetry
TIER_NOMINAL = "NOMINAL"                         # v27_host_health_telemetry
TIER_ELEVATED = "ELEVATED"                       # v27_host_health_telemetry
TIER_CRITICAL = "CRITICAL"                       # v27_host_health_telemetry
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
RUBRIC_ANSWER = "ANSWER"                         # v27_adaptive_abstention_rubric
RUBRIC_QUALIFIED_ANSWER = "QUALIFIED_ANSWER"     # v27_adaptive_abstention_rubric
RUBRIC_ABSTAIN = "ABSTAIN"                       # v27_adaptive_abstention_rubric
RUBRIC_VERDICTS = (RUBRIC_ANSWER, RUBRIC_QUALIFIED_ANSWER, RUBRIC_ABSTAIN)

# The bridge judges telemetry freshness against its own explicit bound; the
# upstream snapshot may already be UNKNOWN, which fails closed independently.
DEFAULT_MAX_TELEMETRY_AGE_S = 300.0

# Stable abstention reasons (missing/stale/unreadable evidence).
REASON_MISSING_CONTEXT_BUDGET = "MISSING_CONTEXT_BUDGET"
REASON_MISSING_HEALTH_TELEMETRY = "MISSING_HEALTH_TELEMETRY"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_STALE_HEALTH_TELEMETRY = "STALE_HEALTH_TELEMETRY"
REASON_FUTURE_HEALTH_TELEMETRY = "FUTURE_HEALTH_TELEMETRY"
REASON_HEALTH_TIMESTAMP_UNREADABLE = "HEALTH_TIMESTAMP_UNREADABLE"

# Stable degradation reasons (honest negative telemetry).
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"

# Stable synthesis reasons.
REASON_MISSING_READINESS_REPORT = "MISSING_READINESS_REPORT"
REASON_READINESS_GATE_NEGATIVE = "READINESS_GATE_NEGATIVE"
REASON_READINESS_REPORT_CONTRADICTION = "READINESS_REPORT_CONTRADICTION"
REASON_HEALTH_DEGRADED = "HEALTH_DEGRADED"
REASON_HEALTH_ABSTAINED = "HEALTH_ABSTAINED"
REASON_RUBRIC_ABSTAINED = "RUBRIC_ABSTAINED"

# Structural-refusal reasons.
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_CLOCK = "INVALID_CLOCK"
ERROR_INVALID_DECISION = "INVALID_DECISION"
ERROR_INVALID_READINESS = "INVALID_READINESS"

GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"

STATE_OK = "ok"
STATE_FAILED = "failed"
STATE_ABSTAIN = "abstain"


class BridgeInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def _require_number(value: Any, reason: str, detail: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BridgeInputError(reason, f"{detail}, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number):
        raise BridgeInputError(reason, f"{detail} must be finite")
    return number


def _require_mapping_or_none(value: Any, reason: str, detail: str) -> Mapping | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise BridgeInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise BridgeInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _optional_sha(value: Any, reason: str, field: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise BridgeInputError(reason, f"{field} must be a string or None")
    return value


# ---------------------------------------------------------------------------
# Feed 1 -- context budget frontier gate.
# ---------------------------------------------------------------------------
def _frontier_gate(frontier_report: Any) -> tuple[dict, list[str]]:
    """Return ``(gate_record, abstain_or_degrade_reasons)`` for the frontier."""
    evidence = _require_mapping_or_none(
        frontier_report, ERROR_INVALID_FRONTIER, "frontier report must be a mapping or None"
    )
    if evidence is None:
        return (
            {
                "state": STATE_ABSTAIN,
                "reason": REASON_MISSING_CONTEXT_BUDGET,
                "detail": "no context budget frontier report supplied",
                "status": None,
                "frontier_size": None,
                "frontier_sha256": None,
            },
            [REASON_MISSING_CONTEXT_BUDGET],
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = evidence.get("frontier")
    if not isinstance(frontier, list):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier report must carry a list frontier")
    sha = _optional_sha(evidence.get("frontier_sha256"), ERROR_INVALID_FRONTIER, "frontier_sha256")
    base = {"status": status, "frontier_size": len(frontier), "frontier_sha256": sha}
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (
            {
                **base,
                "state": STATE_FAILED,
                "reason": REASON_FRONTIER_NOT_ADMISSIBLE,
                "detail": f"frontier status {status!r} has no admissible point",
            },
            [REASON_FRONTIER_NOT_ADMISSIBLE],
        )
    if not frontier:
        return (
            {
                **base,
                "state": STATE_FAILED,
                "reason": REASON_FRONTIER_EMPTY,
                "detail": "frontier is ADMISSIBLE but carries an empty frontier list",
            },
            [REASON_FRONTIER_EMPTY],
        )
    return (
        {
            **base,
            "state": STATE_OK,
            "reason": None,
            "detail": f"frontier carries {len(frontier)} admissible point(s)",
        },
        [],
    )


# ---------------------------------------------------------------------------
# Feed 2 -- host health telemetry gate (freshness judged against ``now``).
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if not isinstance(factors, list):
        return breaches
    for factor in factors:
        if not isinstance(factor, Mapping) or factor.get("tier") not in BREACH_TIERS:
            continue
        breaches.append({
            "dimension": factor.get("dimension"),
            "value": factor.get("value"),
            "tier": factor.get("tier"),
            "elevated_at": factor.get("elevated_at"),
            "critical_at": factor.get("critical_at"),
        })
    breaches.sort(key=lambda item: str(item.get("dimension")))
    return breaches


def _health_gate(snapshot: Any, now: float, max_age_s: float) -> tuple[dict, list[str]]:
    """Return ``(gate_record, reasons)``; missing/stale telemetry abstains."""
    evidence = _require_mapping_or_none(
        snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping or None"
    )
    if evidence is None:
        return (
            {
                "state": STATE_ABSTAIN,
                "reason": REASON_MISSING_HEALTH_TELEMETRY,
                "detail": "no host health telemetry snapshot supplied",
                "status": None,
                "tier": None,
                "observed_at": None,
                "age_s": None,
                "snapshot_sha256": None,
                "breaches": [],
            },
            [REASON_MISSING_HEALTH_TELEMETRY],
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    sha = _optional_sha(evidence.get("snapshot_sha256"), ERROR_INVALID_HEALTH, "snapshot_sha256")
    observed_at = evidence.get("observed_at")
    breaches = _health_breaches(evidence)

    def record(state: str, reason: str | None, detail: str, age_s: float | None) -> dict:
        return {
            "state": state,
            "reason": reason,
            "detail": detail,
            "status": status,
            "tier": tier,
            "observed_at": observed_at if isinstance(observed_at, (int, float)) and not isinstance(observed_at, bool) else None,
            "age_s": age_s,
            "snapshot_sha256": sha,
            "breaches": breaches,
        }

    # Freshness first: an unreadable or out-of-window timestamp can never be
    # traded for a green verdict, whatever the rest of the snapshot claims.
    if isinstance(observed_at, bool) or not isinstance(observed_at, (int, float)):
        return record(STATE_ABSTAIN, REASON_HEALTH_TIMESTAMP_UNREADABLE,
                      "health observed_at is not a readable numeric instant", None), \
            [REASON_HEALTH_TIMESTAMP_UNREADABLE]
    age_s = now - float(observed_at)
    if age_s < 0:
        return record(STATE_ABSTAIN, REASON_FUTURE_HEALTH_TELEMETRY,
                      f"health telemetry dated {abs(age_s)} s after the evaluation clock", age_s), \
            [REASON_FUTURE_HEALTH_TELEMETRY]
    if age_s > max_age_s:
        return record(STATE_ABSTAIN, REASON_STALE_HEALTH_TELEMETRY,
                      f"health telemetry age {age_s} s exceeds bound {max_age_s} s", age_s), \
            [REASON_STALE_HEALTH_TELEMETRY]

    if status != HEALTH_STATUS_OK:
        return record(STATE_ABSTAIN, REASON_HEALTH_UNKNOWN,
                      f"health telemetry status {status!r}: no honest heartbeat", age_s), \
            [REASON_HEALTH_UNKNOWN]
    if tier is None:
        return record(STATE_ABSTAIN, REASON_HEALTH_UNKNOWN,
                      "OK snapshot carries no tier: pressure is undemonstrated", age_s), \
            [REASON_HEALTH_UNKNOWN]
    if tier in BREACH_TIERS:
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or tier
        return record(STATE_FAILED, REASON_HEALTH_THRESHOLD_BREACH,
                      f"health tier {tier} breaches the frozen threshold(s): {dimensions}", age_s), \
            [REASON_HEALTH_THRESHOLD_BREACH]
    if tier != TIER_NOMINAL:
        return record(STATE_ABSTAIN, REASON_HEALTH_UNKNOWN,
                      f"health tier {tier!r} does not demonstrate a NOMINAL heartbeat", age_s), \
            [REASON_HEALTH_UNKNOWN]
    return record(STATE_OK, None, "host health is OK at NOMINAL pressure within the age bound", age_s), []


# ---------------------------------------------------------------------------
# Entry point 1 -- one health verdict from both M01 feeds.
# ---------------------------------------------------------------------------
def health_verdict(
    frontier_report: Any,
    health_snapshot: Any,
    *,
    now: Any,
    max_age_s: Any = DEFAULT_MAX_TELEMETRY_AGE_S,
) -> dict:
    """Fold context-budget + host-health evidence into one fail-closed verdict.

    ``frontier_report`` is a ``v27_context_budget_frontier`` report and
    ``health_snapshot`` a ``v27_host_health_telemetry`` snapshot; either may be
    ``None`` (missing evidence abstains, never passes).  ``now`` is the
    mandatory evaluation instant for the freshness bound ``max_age_s`` —
    staleness is never judged against a guessed clock.

    ``ABSTAIN``: missing / UNKNOWN / future / stale / unreadable evidence.
    ``DEGRADED``: honest telemetry proving degradation (tier breach, no
    admissible frontier point).  ``HEALTHY`` (the only ``ready`` verdict):
    both feeds pass.  ``reasons`` lists every stable reason in effect.
    """
    clock = _require_number(now, ERROR_INVALID_CLOCK, "now must be a finite number")
    age_bound = _require_number(max_age_s, ERROR_INVALID_CLOCK, "max_age_s must be a finite number")
    if age_bound < 0:
        raise BridgeInputError(ERROR_INVALID_CLOCK, "max_age_s must be non-negative")

    context_budget, budget_reasons = _frontier_gate(frontier_report)
    host_health, health_reasons = _health_gate(health_snapshot, clock, age_bound)

    reasons = sorted(set(budget_reasons) | set(health_reasons))
    if REASON_MISSING_CONTEXT_BUDGET in reasons or REASON_MISSING_HEALTH_TELEMETRY in reasons \
            or REASON_HEALTH_UNKNOWN in reasons or REASON_STALE_HEALTH_TELEMETRY in reasons \
            or REASON_FUTURE_HEALTH_TELEMETRY in reasons or REASON_HEALTH_TIMESTAMP_UNREADABLE in reasons:
        verdict = VERDICT_ABSTAIN
    elif reasons:
        verdict = VERDICT_DEGRADED
    else:
        verdict = VERDICT_HEALTHY

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "verdict": verdict,
        "ready": verdict == VERDICT_HEALTHY,
        "now": clock,
        "max_age_s": age_bound,
        "reasons": reasons,
        "gates": {
            GATE_CONTEXT_BUDGET: context_budget,
            GATE_HOST_HEALTH: host_health,
        },
    }
    report["verdict_sha256"] = verdict_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def verdict_hash(report: Mapping) -> str:
    """Exact deterministic hash over a verdict report (its own hash excluded)."""
    payload = {k: v for k, v in report.items() if k != "verdict_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_healthy(report: Mapping) -> bool:
    """True only for an explicit HEALTHY verdict report."""
    return report.get("verdict") == VERDICT_HEALTHY


# ---------------------------------------------------------------------------
# Entry point 2 -- executive synthesis view (M02 rubric + M01 health).
# ---------------------------------------------------------------------------
def _read_decision(decision: Any) -> dict:
    """Read an ``AbstentionDecision`` or its ``as_dict()`` copy, read-only."""
    if isinstance(decision, Mapping):
        source = decision
        getter = lambda key: source.get(key)  # noqa: E731
    elif all(hasattr(decision, name) for name in ("verdict", "reasons", "confidence", "evidence_coverage")):
        getter = lambda name: getattr(decision, name)  # noqa: E731
    else:
        raise BridgeInputError(
            ERROR_INVALID_DECISION,
            "decision must be an AbstentionDecision or its as_dict() mapping, "
            f"got {type(decision).__name__}",
        )
    verdict = _require_str(getter("verdict"), ERROR_INVALID_DECISION, "rubric verdict must be a string")
    if verdict not in RUBRIC_VERDICTS:
        raise BridgeInputError(ERROR_INVALID_DECISION, f"unknown rubric verdict {verdict!r}")
    reasons = getter("reasons")
    if reasons is None:
        reasons = ()
    if isinstance(reasons, (str, bytes)) or not isinstance(reasons, (list, tuple)) \
            or any(not isinstance(item, str) for item in reasons):
        raise BridgeInputError(ERROR_INVALID_DECISION, "rubric reasons must be a list of strings")
    confidence = _require_number(
        getter("confidence"), ERROR_INVALID_DECISION, "rubric confidence must be a finite number"
    )
    coverage = _require_number(
        getter("evidence_coverage"), ERROR_INVALID_DECISION, "rubric evidence_coverage must be a finite number"
    )
    # The verdict literal is authoritative: an inconsistent ``abstained`` flag
    # can never make an abstention look answered (never downgrade).
    return {
        "verdict": verdict,
        "abstained": verdict == RUBRIC_ABSTAIN,
        "reasons": list(reasons),
        "confidence": confidence,
        "evidence_coverage": coverage,
    }


def _read_health(health: Any) -> dict:
    """Read a :func:`health_verdict` report without aliasing any of its lists."""
    if not isinstance(health, Mapping):
        raise BridgeInputError(ERROR_INVALID_HEALTH, f"health verdict must be a mapping, got {type(health).__name__}")
    verdict = health.get("verdict")
    if verdict not in VERDICTS:
        raise BridgeInputError(ERROR_INVALID_HEALTH, f"health verdict must be one of {VERDICTS}, got {verdict!r}")
    ready = health.get("ready")
    if not isinstance(ready, bool):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health ready must be a boolean")
    reasons = health.get("reasons", [])
    if isinstance(reasons, (str, bytes)) or not isinstance(reasons, (list, tuple)) \
            or any(not isinstance(item, str) for item in reasons):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health reasons must be a list of strings")
    gates = health.get("gates")
    if gates is not None and not isinstance(gates, Mapping):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health gates must be a mapping")
    gates = gates or {}
    budget = gates.get(GATE_CONTEXT_BUDGET) or {}
    telemetry = gates.get(GATE_HOST_HEALTH) or {}
    breaches = telemetry.get("breaches") if isinstance(telemetry, Mapping) else None
    if breaches is None:
        breaches = []
    if not isinstance(breaches, list):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health breaches must be a list")
    return {
        "verdict": verdict,
        "ready": ready,
        "reasons": list(reasons),
        "frontier": {
            "status": budget.get("status") if isinstance(budget, Mapping) else None,
            "frontier_size": budget.get("frontier_size") if isinstance(budget, Mapping) else None,
            "frontier_sha256": budget.get("frontier_sha256") if isinstance(budget, Mapping) else None,
        },
        "telemetry": {
            "status": telemetry.get("status") if isinstance(telemetry, Mapping) else None,
            "tier": telemetry.get("tier") if isinstance(telemetry, Mapping) else None,
            "age_s": telemetry.get("age_s") if isinstance(telemetry, Mapping) else None,
            "snapshot_sha256": telemetry.get("snapshot_sha256") if isinstance(telemetry, Mapping) else None,
            "breaches": [dict(b) for b in breaches if isinstance(b, Mapping)],
        },
    }


def _read_readiness(readiness_report: Any) -> dict | None:
    """Read an optional M01 readiness report; contradictions fail closed."""
    if readiness_report is None:
        return None
    if not isinstance(readiness_report, Mapping):
        raise BridgeInputError(
            ERROR_INVALID_READINESS,
            f"readiness report must be a mapping or None, got {type(readiness_report).__name__}",
        )
    ready = readiness_report.get("ready")
    if not isinstance(ready, bool):
        raise BridgeInputError(ERROR_INVALID_READINESS, "readiness ready must be a boolean")
    blocking = readiness_report.get("blocking_gates", [])
    if isinstance(blocking, (str, bytes)) or not isinstance(blocking, (list, tuple)) \
            or any(not isinstance(item, str) for item in blocking):
        raise BridgeInputError(ERROR_INVALID_READINESS, "readiness blocking_gates must be a list of strings")
    blocking = list(blocking)
    contradiction = ready and bool(blocking)
    # A report claiming ready=True while naming blocking gates is negative
    # evidence: never downgraded, the gates win.
    return {
        "ready_declared": ready,
        "ready_effective": ready and not blocking,
        "blocking_gates": blocking,
        "contradiction": contradiction,
    }


def _fmt(value: Any) -> str:
    return "absent" if value is None else str(value)


def render_executive_synthesis(
    rubric_decision: Any,
    health: Any,
    *,
    readiness_report: Any = None,
) -> dict:
    """Render the executive synthesis view over the M02 rubric and M01 health.

    ``rubric_decision`` is an M02 ``AbstentionDecision`` (or its
    ``as_dict()``), ``health`` a :func:`health_verdict` report and
    ``readiness_report`` the optional M01 readiness report.  Nothing is
    mutated: every consumed value is copied into the returned view.

    Rendering rules (fail-closed, never hidden, never downgraded):

    * the rubric section always carries its verdict and every reason;
    * ``overall`` is ``FAIL`` when any readiness gate is negative (declared
      ``ready=False``, named blocking gates, or a contradictory report) or
      when telemetry is ``DEGRADED``;
    * otherwise ``ABSTAIN`` when the rubric abstained, telemetry abstained,
      or no readiness report was supplied at all;
    * ``PASS`` only when every supplied feed is honestly positive.
    """
    decision = _read_decision(rubric_decision)
    context_health = _read_health(health)
    readiness = _read_readiness(readiness_report)

    overall_reasons: list[str] = []
    negative = False
    if readiness is not None:
        if not readiness["ready_effective"]:
            negative = True
            overall_reasons.append(REASON_READINESS_GATE_NEGATIVE)
        if readiness["contradiction"]:
            overall_reasons.append(REASON_READINESS_REPORT_CONTRADICTION)
    if context_health["verdict"] == VERDICT_DEGRADED:
        negative = True
        overall_reasons.append(REASON_HEALTH_DEGRADED)

    if negative:
        overall = OVERALL_FAIL
    elif context_health["verdict"] == VERDICT_ABSTAIN:
        overall = OVERALL_ABSTAIN
        overall_reasons.append(REASON_HEALTH_ABSTAINED)
    elif decision["abstained"]:
        overall = OVERALL_ABSTAIN
        overall_reasons.append(REASON_RUBRIC_ABSTAINED)
    elif readiness is None:
        # Absence of the readiness feed is not evidence of readiness.
        overall = OVERALL_ABSTAIN
        overall_reasons.append(REASON_MISSING_READINESS_REPORT)
    else:
        overall = OVERALL_PASS

    lines = [f"Synthèse exécutive M01·M02 · verdict global {overall}"]
    if overall_reasons:
        lines.append("Motifs du verdict global · " + ", ".join(sorted(set(overall_reasons))))
    lines.append("Santé du contexte (M01)")
    lines.append(
        f"  verdict {context_health['verdict']} · prêt "
        + ("oui" if context_health["ready"] else "non")
        + (" · raisons " + ", ".join(context_health["reasons"]) if context_health["reasons"] else "")
    )
    lines.append(
        "  Frontière budget · statut " + _fmt(context_health["frontier"]["status"])
        + " · taille " + _fmt(context_health["frontier"]["frontier_size"])
        + " · SHA " + _fmt(context_health["frontier"]["frontier_sha256"])
    )
    telemetry = context_health["telemetry"]
    lines.append(
        "  Télémétrie hôte · statut " + _fmt(telemetry["status"])
        + " · tier " + _fmt(telemetry["tier"])
        + " · âge " + _fmt(telemetry["age_s"]) + " s"
        + " · SHA " + _fmt(telemetry["snapshot_sha256"])
    )
    for breach in telemetry["breaches"]:
        lines.append(
            "    dépassement · " + _fmt(breach.get("dimension"))
            + " valeur " + _fmt(breach.get("value")) + " tier " + _fmt(breach.get("tier"))
        )
    lines.append("Rubrique M02 (abstention)")
    rubric_line = f"  verdict {decision['verdict']} · confiance {decision['confidence']}" \
                  f" · couverture {decision['evidence_coverage']}"
    if decision["reasons"]:
        rubric_line += " · raisons " + ", ".join(decision["reasons"])
    lines.append(rubric_line)
    lines.append("Readiness M01")
    if readiness is None:
        lines.append("  rapport non fourni · jamais présumée prête")
    else:
        lines.append(
            "  déclarée " + ("prête" if readiness["ready_declared"] else "non prête")
            + " · effective " + ("prête" if readiness["ready_effective"] else "non prête")
            + (" · portes bloquantes " + ", ".join(readiness["blocking_gates"])
               if readiness["blocking_gates"] else " · aucune porte bloquante nommée")
        )

    view = {
        "schema": SYNTHESIS_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "overall": overall,
        "overall_reasons": sorted(set(overall_reasons)),
        "sections": {
            "context_health": context_health,
            "rubric": decision,
            "readiness": readiness,
        },
        "text": "\n".join(lines),
    }
    view["synthesis_sha256"] = synthesis_hash(view)
    canonical(view)  # fail closed on any unrepresentable value
    return view


def synthesis_hash(view: Mapping) -> str:
    """Exact deterministic hash over a synthesis view (its own hash excluded)."""
    payload = {k: v for k, v in view.items() if k != "synthesis_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def export_json(view_or_report: Mapping) -> str:
    """Canonical, reproducible JSON export of a verdict report or view."""
    return canonical(view_or_report)


__all__ = [
    "SCHEMA",
    "SYNTHESIS_SCHEMA",
    "SOURCE_REFS",
    "VERDICT_HEALTHY",
    "VERDICT_DEGRADED",
    "VERDICT_ABSTAIN",
    "VERDICTS",
    "OVERALL_PASS",
    "OVERALL_FAIL",
    "OVERALL_ABSTAIN",
    "RUBRIC_ANSWER",
    "RUBRIC_QUALIFIED_ANSWER",
    "RUBRIC_ABSTAIN",
    "RUBRIC_VERDICTS",
    "DEFAULT_MAX_TELEMETRY_AGE_S",
    "REASON_MISSING_CONTEXT_BUDGET",
    "REASON_MISSING_HEALTH_TELEMETRY",
    "REASON_HEALTH_UNKNOWN",
    "REASON_STALE_HEALTH_TELEMETRY",
    "REASON_FUTURE_HEALTH_TELEMETRY",
    "REASON_HEALTH_TIMESTAMP_UNREADABLE",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_MISSING_READINESS_REPORT",
    "REASON_READINESS_GATE_NEGATIVE",
    "REASON_READINESS_REPORT_CONTRADICTION",
    "REASON_HEALTH_DEGRADED",
    "REASON_HEALTH_ABSTAINED",
    "REASON_RUBRIC_ABSTAINED",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_CLOCK",
    "ERROR_INVALID_DECISION",
    "ERROR_INVALID_READINESS",
    "BridgeInputError",
    "health_verdict",
    "verdict_hash",
    "is_healthy",
    "render_executive_synthesis",
    "synthesis_hash",
    "export_json",
    "canonical",
    "digest",
]
