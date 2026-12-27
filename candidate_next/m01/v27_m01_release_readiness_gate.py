"""V27-M01 release readiness gate consuming the M02 judgment gate (DEV candidate).

Composes the three upstream verdicts that must agree before a release candidate
is declared ready (PRODUCT:F01, PRODUCT:F02):

* :mod:`v27_context_budget_frontier` (M01) -- the context budget frontier
  report: an admissible frontier point under the Oracle ARM ceilings,
* :mod:`v27_host_health_telemetry` (M01)  -- the host-health snapshot: an
  honest OK heartbeat at NOMINAL pressure,
* :mod:`candidate_next/m02/v28_w7_judgment_gate` (M02) -- the judgment gate
  graph: provenance ``decision == COMPLETE`` for the release claims.

Acceptance mapping (SFD V27-AI-M01-M01-RELEASE-READINESS-GATE):

* **"Readiness gate consumes context budget frontier, host health telemetry,
  and M02 judgment gate outputs to emit one pass/fail decision"** --
  :func:`evaluate_release_readiness` returns exactly one ``decision`` (
  ``PASS``/``FAIL``): ``PASS`` only when all three gates pass together, with
  each upstream digest (``frontier_sha256``, ``snapshot_sha256``,
  ``graph_sha256``) bound into the corresponding gate record.
* **"Cross-module smoke test exercises healthy, degraded, and budget-exhausted
  fixtures end to end with traceable reasons"** -- every failed gate records a
  stable machine-readable ``reason`` plus a human-readable ``detail``, and
  ``report["reasons"]`` lists them in gate order.
* **"Missing or stale telemetry must fail closed with an explicit reason
  rather than defaulting to healthy"** -- ``health_snapshot=None`` fails with
  :data:`REASON_TELEMETRY_MISSING`; an ``UNKNOWN`` snapshot whose
  ``unknown_reasons`` name ``STALE_PROBE`` fails with
  :data:`REASON_TELEMETRY_STALE` (other UNKNOWN causes fail with
  :data:`REASON_TELEMETRY_UNKNOWN`); an explicitly injected ``now`` re-checks
  snapshot age so even a fabricated OK snapshot ages out at the gate.
* **"Budget exhaustion must not be masked by healthy host telemetry or a
  permissive judgment gate result"** -- a frontier report with status
  ``NO_ADMISSIBLE_POINT`` fails with :data:`REASON_BUDGET_EXHAUSTED` and the
  overall decision stays ``FAIL`` even when health is OK/NOMINAL and the
  judgment graph is COMPLETE.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, deterministic function of its arguments: no network, no
  subprocess, no filesystem access, no production mutation, no secrets, no
  wall clock (freshness re-checks use only the injected ``now``).
* The upstream status/verdict literals are *mirrored* (not imported), so this
  gate stays a pure consumer of their emitted payloads, matching the sibling
  ``v27_m01_context_health_release_readiness`` convention. A structurally
  invalid input (non-mapping, non-string status where a payload was supplied)
  raises the typed :class:`ReadinessGateError` with a stable ``reason``; a
  genuinely absent payload (``None``) fails its gate closed, never open.
* Output is canonical-JSON representable and bound to ``gate_sha256`` over a
  canonical projection, with the same canonical/SHA-256 semantics as
  ``jarvis.core`` and the upstream modules.

References: PRODUCT:F01 (release gate composition), PRODUCT:F02. This is a
DEV candidate only: not product-qualified and NOT iPhone / native
qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.m01.release_readiness_gate/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

DECISION_PASS = "PASS"
DECISION_FAIL = "FAIL"

GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATE_JUDGMENT = "judgment"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH, GATE_JUDGMENT)

# Mirrored from v27_context_budget_frontier.
FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"          # STATUS_ADMISSIBLE
FRONTIER_STATUS_NO_ADMISSIBLE = "NO_ADMISSIBLE_POINT"  # STATUS_NO_ADMISSIBLE_POINT

# Mirrored from v27_host_health_telemetry.
HEALTH_STATUS_OK = "OK"                            # STATUS_OK
HEALTH_STATUS_UNKNOWN = "UNKNOWN"                  # STATUS_UNKNOWN
TIER_NOMINAL = "NOMINAL"                           # TIER_NOMINAL
TIER_ELEVATED = "ELEVATED"                         # TIER_ELEVATED
TIER_CRITICAL = "CRITICAL"                         # TIER_CRITICAL
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
REASON_STALE_PROBE = "STALE_PROBE"                 # REASON_STALE_PROBE
DEFAULT_STALE_AFTER_S = 60.0                       # DEFAULT_STALE_AFTER_S

# Mirrored from candidate_next/m02/v28_w7_judgment_gate.
JUDGMENT_DECISION_COMPLETE = "COMPLETE"            # COMPLETE
JUDGMENT_DECISION_PARTIAL = "PARTIAL"              # PARTIAL
JUDGMENT_DECISION_UNKNOWN = "UNKNOWN"              # UNKNOWN

# Stable gate-failure reasons (each names the prevented effect, never a
# silent default to healthy).
REASON_MISSING_FRONTIER = "MISSING_FRONTIER"
REASON_BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_TELEMETRY_MISSING = "TELEMETRY_MISSING"
REASON_TELEMETRY_STALE = "TELEMETRY_STALE"
REASON_TELEMETRY_UNKNOWN = "TELEMETRY_UNKNOWN"
REASON_TELEMETRY_DEGRADED = "TELEMETRY_DEGRADED"
REASON_TELEMETRY_NOT_NOMINAL = "TELEMETRY_NOT_NOMINAL"
REASON_TELEMETRY_FUTURE_TIMESTAMP = "TELEMETRY_FUTURE_TIMESTAMP"
REASON_JUDGMENT_MISSING = "JUDGMENT_MISSING"
REASON_JUDGMENT_UNKNOWN = "JUDGMENT_UNKNOWN"
REASON_JUDGMENT_PARTIAL = "JUDGMENT_PARTIAL"
REASON_JUDGMENT_INVALID_DECISION = "JUDGMENT_INVALID_DECISION"

# Stable structural-refusal reasons (typed error, fail closed).
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_JUDGMENT = "INVALID_JUDGMENT"
ERROR_INVALID_CRITERIA = "INVALID_CRITERIA"


class ReadinessGateError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping | None:
    """Return ``value`` when it is a mapping, ``None`` when absent, else raise."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ReadinessGateError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise ReadinessGateError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _optional_str(value: Any, reason: str, detail: str) -> str | None:
    if value is None:
        return None
    return _require_str(value, reason, detail)


# ---------------------------------------------------------------------------
# Gate 1 -- context budget frontier (budget exhaustion never passes).
# ---------------------------------------------------------------------------
def _gate_context_budget(report: Any) -> tuple[dict, dict]:
    evidence = _require_mapping(report, ERROR_INVALID_FRONTIER, "frontier report must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_MISSING_FRONTIER, "no context budget frontier report supplied: budget state unknown, failing closed"),
            {"status": None, "frontier_size": None, "frontier_sha256": None},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = evidence.get("frontier")
    if status == FRONTIER_STATUS_ADMISSIBLE and not isinstance(frontier, list):
        raise ReadinessGateError(ERROR_INVALID_FRONTIER, "admissible frontier report must carry a list frontier")
    if frontier is not None and not isinstance(frontier, list):
        raise ReadinessGateError(ERROR_INVALID_FRONTIER, "frontier must be a list when present")
    sha = _optional_str(evidence.get("frontier_sha256"), ERROR_INVALID_FRONTIER, "frontier_sha256 must be a string or None")
    size = len(frontier) if isinstance(frontier, list) else None
    specific = {"status": status, "frontier_size": size, "frontier_sha256": sha}

    if status == FRONTIER_STATUS_NO_ADMISSIBLE:
        ceilings = evidence.get("ceilings")
        ceiling_text = ""
        if isinstance(ceilings, Mapping):
            ceiling_text = (f" under ceilings {canonical(dict(ceilings))}"
                            if ceilings else "")
        return (_failed(
            REASON_BUDGET_EXHAUSTED,
            f"context budget exhausted: no admissible point{ceiling_text}; healthy telemetry or a permissive "
            "judgment gate must not mask budget exhaustion",
        ), specific)
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (_failed(
            REASON_FRONTIER_NOT_ADMISSIBLE,
            f"frontier status {status!r} is not {FRONTIER_STATUS_ADMISSIBLE!r}: budget evidence does not demonstrate an admissible point",
        ), specific)
    if not frontier:
        return (_failed(
            REASON_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier",
        ), specific)
    return (_passed(f"context budget frontier carries {len(frontier)} admissible point(s)"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- host health telemetry (missing/stale fails closed, never healthy).
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if factors is None:
        return breaches
    if not isinstance(factors, list):
        raise ReadinessGateError(ERROR_INVALID_HEALTH, "health factors must be a list or None")
    for factor in factors:
        if not isinstance(factor, Mapping):
            continue
        if factor.get("tier") not in BREACH_TIERS:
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


def _unknown_breakdown(snapshot: Mapping) -> tuple[list[str], list[str]]:
    """Split ``unknown_reasons`` into (stale probes, other probe/reason tags)."""
    stale: list[str] = []
    other: list[str] = []
    raw = snapshot.get("unknown_reasons")
    if not isinstance(raw, list):
        return stale, other
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        probe = str(entry.get("probe"))
        reason = entry.get("reason")
        if reason == REASON_STALE_PROBE:
            stale.append(probe)
        else:
            other.append(f"{probe}:{reason}")
    stale.sort()
    other.sort()
    return stale, other


def _gate_host_health(snapshot: Any, *, now: float | None, stale_after_s: float) -> tuple[dict, dict]:
    evidence = _require_mapping(snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_TELEMETRY_MISSING, "no host health telemetry snapshot supplied: absence is never a healthy heartbeat, failing closed"),
            {"status": None, "tier": None, "snapshot_sha256": None, "observed_at": None, "breaches": [], "stale_probes": []},
        )
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise ReadinessGateError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    sha = _optional_str(evidence.get("snapshot_sha256"), ERROR_INVALID_HEALTH, "snapshot_sha256 must be a string or None")
    observed_at = evidence.get("observed_at")
    if observed_at is not None and (isinstance(observed_at, bool) or not isinstance(observed_at, (int, float))):
        raise ReadinessGateError(ERROR_INVALID_HEALTH, "observed_at must be a number or None")
    breaches = _health_breaches(evidence)
    stale_probes, other_unknowns = _unknown_breakdown(evidence)
    specific = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": sha,
        "observed_at": observed_at,
        "breaches": breaches,
        "stale_probes": stale_probes,
    }

    if status != HEALTH_STATUS_OK:
        if status == HEALTH_STATUS_UNKNOWN:
            if stale_probes:
                return (_failed(
                    REASON_TELEMETRY_STALE,
                    f"host health telemetry is UNKNOWN because probe(s) {', '.join(stale_probes)} are stale: failing closed, not defaulting to healthy",
                ), specific)
            causes = ", ".join(other_unknowns) if other_unknowns else "no probe breakdown recorded"
            return (_failed(
                REASON_TELEMETRY_UNKNOWN,
                f"host health telemetry is UNKNOWN ({causes}): no honest heartbeat, failing closed",
            ), specific)
        return (_failed(
            REASON_TELEMETRY_UNKNOWN,
            f"host health telemetry status {status!r} is not OK or UNKNOWN: unrecognised heartbeat state, failing closed",
        ), specific)

    if tier in BREACH_TIERS:
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or str(tier)
        return (_failed(
            REASON_TELEMETRY_DEGRADED,
            f"host health tier {tier} breaches the frozen threshold(s): {dimensions}",
        ), specific)
    if tier != TIER_NOMINAL:
        return (_failed(
            REASON_TELEMETRY_NOT_NOMINAL,
            f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat",
        ), specific)

    # Gate-level freshness re-check on the injected clock: even an upstream OK
    # snapshot must be fresh at the moment the release decision is taken.
    if now is not None:
        if observed_at is None:
            return (_failed(
                REASON_TELEMETRY_STALE,
                "host health snapshot carries no observed_at timestamp: age cannot be proven at the gate, failing closed",
            ), specific)
        age_s = now - float(observed_at)
        if age_s < 0:
            return (_failed(
                REASON_TELEMETRY_FUTURE_TIMESTAMP,
                f"host health observed_at {observed_at} is after the gate clock {now}: impossible reading, failing closed",
            ), specific)
        if age_s > stale_after_s:
            return (_failed(
                REASON_TELEMETRY_STALE,
                f"host health snapshot age {age_s}s exceeds the {stale_after_s}s freshness budget at gate time: failing closed",
            ), specific)
    return (_passed("host health is OK at NOMINAL pressure"), specific)


# ---------------------------------------------------------------------------
# Gate 3 -- M02 judgment gate (provenance decision must be COMPLETE).
# ---------------------------------------------------------------------------
def _gate_judgment(graph: Any) -> tuple[dict, dict]:
    evidence = _require_mapping(graph, ERROR_INVALID_JUDGMENT, "judgment graph must be a mapping")
    if evidence is None:
        return (
            _failed(REASON_JUDGMENT_MISSING, "no M02 judgment gate graph supplied: judgment state unknown, failing closed"),
            {"decision": None, "claim_count": None, "unknown_count": None, "graph_sha256": None},
        )
    decision = _require_str(evidence.get("decision"), ERROR_INVALID_JUDGMENT, "judgment decision must be a string")
    sha = _optional_str(evidence.get("graph_sha256"), ERROR_INVALID_JUDGMENT, "graph_sha256 must be a string or None")
    claims = evidence.get("claims")
    if claims is not None and not isinstance(claims, list):
        raise ReadinessGateError(ERROR_INVALID_JUDGMENT, "judgment claims must be a list when present")
    unknowns = evidence.get("unknowns")
    if unknowns is not None and not isinstance(unknowns, list):
        raise ReadinessGateError(ERROR_INVALID_JUDGMENT, "judgment unknowns must be a list when present")
    specific = {
        "decision": decision,
        "claim_count": len(claims) if isinstance(claims, list) else None,
        "unknown_count": len(unknowns) if isinstance(unknowns, list) else None,
        "graph_sha256": sha,
    }

    if decision == JUDGMENT_DECISION_COMPLETE:
        count = specific["claim_count"]
        count_text = f" for {count} claim(s)" if isinstance(count, int) else ""
        return (_passed(f"M02 judgment gate decision COMPLETE{count_text}"), specific)
    if decision == JUDGMENT_DECISION_PARTIAL:
        pending = specific["unknown_count"]
        pending_text = f" ({pending} claim(s) without attested evidence)" if isinstance(pending, int) else ""
        return (_failed(
            REASON_JUDGMENT_PARTIAL,
            f"M02 judgment gate decision is PARTIAL{pending_text}: not every release claim is attested",
        ), specific)
    if decision == JUDGMENT_DECISION_UNKNOWN:
        return (_failed(
            REASON_JUDGMENT_UNKNOWN,
            "M02 judgment gate decision is UNKNOWN: no attested claim backs the release",
        ), specific)
    return (_failed(
        REASON_JUDGMENT_INVALID_DECISION,
        f"M02 judgment gate decision {decision!r} is outside COMPLETE/PARTIAL/UNKNOWN: unrecognised verdict, failing closed",
    ), specific)


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def evaluate_release_readiness(
    frontier_report: Any = None,
    health_snapshot: Any = None,
    judgment_graph: Any = None,
    *,
    now: float | None = None,
    stale_after_s: float = DEFAULT_STALE_AFTER_S,
) -> dict:
    """Consume frontier + telemetry + M02 judgment outputs -> one decision.

    ``frontier_report`` is a ``v27_context_budget_frontier`` report,
    ``health_snapshot`` a ``v27_host_health_telemetry`` snapshot and
    ``judgment_graph`` a ``v28_w7_judgment_gate`` claim-provenance graph.
    Any of the three may be ``None``: missing evidence fails its gate closed,
    never open. ``now`` (optional injected clock) re-checks snapshot freshness
    at gate time against ``stale_after_s``.

    Returns a report with exactly one ``decision`` (``PASS``/``FAIL``), the
    ``blocking_gates`` in :data:`GATES` order, per-gate records binding each
    upstream digest, the flattened traceable ``reasons`` and an exact
    ``gate_sha256``.
    """
    if now is not None and (isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now)):
        raise ReadinessGateError(ERROR_INVALID_CRITERIA, "now must be None or a finite number")
    if (isinstance(stale_after_s, bool) or not isinstance(stale_after_s, (int, float))
            or not math.isfinite(stale_after_s) or stale_after_s < 0):
        raise ReadinessGateError(ERROR_INVALID_CRITERIA, "stale_after_s must be a finite non-negative number")

    budget, budget_specific = _gate_context_budget(frontier_report)
    health, health_specific = _gate_host_health(health_snapshot, now=now, stale_after_s=float(stale_after_s))
    judgment, judgment_specific = _gate_judgment(judgment_graph)

    gates = {
        GATE_CONTEXT_BUDGET: {**budget, **budget_specific},
        GATE_HOST_HEALTH: {**health, **health_specific},
        GATE_JUDGMENT: {**judgment, **judgment_specific},
    }
    blocking = [name for name in GATES if not gates[name]["passed"]]
    reasons = [
        {"gate": name, "reason": gates[name]["reason"], "detail": gates[name]["detail"]}
        for name in blocking
    ]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "decision": DECISION_FAIL if blocking else DECISION_PASS,
        "blocking_gates": blocking,
        "gates": gates,
        "reasons": reasons,
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def gate_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``gate_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_pass(report: Mapping) -> bool:
    """True only for an explicit PASS; any degraded or malformed report fails."""
    return report.get("decision") == DECISION_PASS


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness gate report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "DECISION_PASS",
    "DECISION_FAIL",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_JUDGMENT",
    "GATES",
    "FRONTIER_STATUS_ADMISSIBLE",
    "FRONTIER_STATUS_NO_ADMISSIBLE",
    "HEALTH_STATUS_OK",
    "HEALTH_STATUS_UNKNOWN",
    "TIER_NOMINAL",
    "TIER_ELEVATED",
    "TIER_CRITICAL",
    "BREACH_TIERS",
    "JUDGMENT_DECISION_COMPLETE",
    "JUDGMENT_DECISION_PARTIAL",
    "JUDGMENT_DECISION_UNKNOWN",
    "DEFAULT_STALE_AFTER_S",
    "REASON_MISSING_FRONTIER",
    "REASON_BUDGET_EXHAUSTED",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_TELEMETRY_MISSING",
    "REASON_TELEMETRY_STALE",
    "REASON_TELEMETRY_UNKNOWN",
    "REASON_TELEMETRY_DEGRADED",
    "REASON_TELEMETRY_NOT_NOMINAL",
    "REASON_TELEMETRY_FUTURE_TIMESTAMP",
    "REASON_JUDGMENT_MISSING",
    "REASON_JUDGMENT_UNKNOWN",
    "REASON_JUDGMENT_PARTIAL",
    "REASON_JUDGMENT_INVALID_DECISION",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_JUDGMENT",
    "ERROR_INVALID_CRITERIA",
    "ReadinessGateError",
    "evaluate_release_readiness",
    "gate_hash",
    "is_pass",
    "export_json",
    "canonical",
    "digest",
]
