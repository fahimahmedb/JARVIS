"""V27 M05/M01 executive health and abstention bridge (DEV candidate).

Compose an already projected executive synthesis with the real payload shapes
produced by ``v27_host_health_telemetry``, ``v27_context_budget_frontier`` and
``v27_adaptive_abstention_rubric``.  The bridge is deliberately a pure consumer:
it collects no host data, evaluates no model and performs no I/O or mutation.

Fail-closed contract (PRODUCT:F05, PRODUCT:F01, PRODUCT:F02):

* an emitted view contains health status/tier/timestamps, context-budget status
  and the complete abstention outcome, including a human-readable rationale;
* missing, future-dated, stale or otherwise unknown health telemetry blocks the
  candidate synthesis.  Freshness is checked again at the caller-supplied
  ``now`` and includes per-probe timestamps, not merely the snapshot timestamp;
* ``ABSTAIN`` always sets ``executive_output`` and ``executive_synthesis`` to
  ``None``.  The rejected candidate is not even projected by this bridge;
* malformed evidence raises :class:`BridgeInputError` with a stable ``reason``.
  Missing evidence and abstention are ordinary blocked outcomes, not exceptions.

Pressure tiers and an inadmissible context frontier are surfaced honestly but do
not independently block an executive report: this is a view adapter, not the M01
release-readiness gate.  A local fixture pass is not product/native qualification.
"""
from __future__ import annotations

from collections.abc import Mapping
import copy
import hashlib
import json
import math
from typing import Any

SCHEMA = "jarvis.m05.executive_health_abstention_bridge/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F01", "PRODUCT:F02")

STATUS_EMITTED = "EMITTED"
STATUS_BLOCKED = "BLOCKED"

HEALTH_STATUS_OK = "OK"
HEALTH_TIERS = ("NOMINAL", "ELEVATED", "CRITICAL")
HEALTH_STALE_PROBE = "STALE_PROBE"
FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"
VERDICT_ANSWER = "ANSWER"
VERDICT_QUALIFIED_ANSWER = "QUALIFIED_ANSWER"
VERDICT_ABSTAIN = "ABSTAIN"
VERDICTS = (VERDICT_ANSWER, VERDICT_QUALIFIED_ANSWER, VERDICT_ABSTAIN)

REASON_MISSING_HEALTH = "MISSING_HEALTH_TELEMETRY"
REASON_STALE_HEALTH = "STALE_HEALTH_TELEMETRY"
REASON_FUTURE_HEALTH = "FUTURE_HEALTH_TELEMETRY"
REASON_UNKNOWN_HEALTH = "UNKNOWN_HEALTH_TELEMETRY"
REASON_MISSING_ABSTENTION = "MISSING_ABSTENTION_DECISION"
REASON_ABSTENTION_REQUIRED = "ABSTENTION_REQUIRED"

ERROR_INVALID_NOW = "INVALID_NOW"
ERROR_INVALID_FRESHNESS_BOUND = "INVALID_FRESHNESS_BOUND"
ERROR_INVALID_HEALTH = "INVALID_HEALTH_TELEMETRY"
ERROR_INVALID_FRONTIER = "INVALID_CONTEXT_BUDGET"
ERROR_INVALID_ABSTENTION = "INVALID_ABSTENTION_DECISION"
ERROR_INVALID_SYNTHESIS = "INVALID_EXECUTIVE_SYNTHESIS"
ERROR_INVALID_ENCODING = "INVALID_ENCODING"

DEFAULT_MAX_HEALTH_AGE_S = 60.0
MAX_REASONS = 64
MAX_REASON_LENGTH = 128
MAX_SYNTHESIS_TEXT = 100_000


class BridgeInputError(ValueError):
    """Typed structural refusal; expected degraded evidence returns BLOCKED."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Compact deterministic JSON, rejecting NaN and infinity."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _finite_number(value: Any, reason: str, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BridgeInputError(reason, f"{field} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise BridgeInputError(reason, f"{field} must be finite")
    return number


def _optional_string(value: Any, reason: str, field: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise BridgeInputError(reason, f"{field} must be a string or None")
    return value


def _json_clone(value: Any, reason: str, field: str) -> Any:
    """Validate and detach caller-owned JSON data without mutating it."""
    try:
        encoded = canonical(value).encode("utf-8")
        return json.loads(encoded.decode("utf-8"))
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise BridgeInputError(reason, f"{field} must be canonical UTF-8 JSON") from exc


def _health_evidence(
    snapshot: Any,
    *,
    now: float,
    max_age_s: float,
) -> tuple[dict, str | None]:
    if snapshot is None:
        return (
            {
                "available": False,
                "usable": False,
                "status": None,
                "tier": None,
                "observed_at": None,
                "oldest_observed_at": None,
                "evaluated_at": now,
                "age_s": None,
                "freshness_limit_s": max_age_s,
                "stale": None,
                "future_dated": None,
                "snapshot_sha256": None,
                "source": None,
                "unknown_reasons": [],
                "factors": [],
                "gate_reason": REASON_MISSING_HEALTH,
                "rationale": "No host-health snapshot was supplied; synthesis is rejected.",
            },
            REASON_MISSING_HEALTH,
        )
    if not isinstance(snapshot, Mapping):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health snapshot must be a mapping or None")

    status = snapshot.get("status")
    if not isinstance(status, str):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health status must be a string")
    tier = _optional_string(snapshot.get("tier"), ERROR_INVALID_HEALTH, "health tier")
    observed_at = _finite_number(
        snapshot.get("observed_at"), ERROR_INVALID_HEALTH, "health observed_at"
    )
    sha = _optional_string(
        snapshot.get("snapshot_sha256"), ERROR_INVALID_HEALTH, "snapshot_sha256"
    )
    source = _optional_string(snapshot.get("source"), ERROR_INVALID_HEALTH, "health source")

    raw_unknown = snapshot.get("unknown_reasons", [])
    if not isinstance(raw_unknown, list):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "unknown_reasons must be a list")
    unknown = _json_clone(raw_unknown, ERROR_INVALID_HEALTH, "unknown_reasons")
    for entry in unknown:
        if not isinstance(entry, dict) or not isinstance(entry.get("reason"), str):
            raise BridgeInputError(
                ERROR_INVALID_HEALTH, "each unknown_reasons entry must carry a string reason"
            )

    raw_factors = snapshot.get("factors", [])
    if not isinstance(raw_factors, list):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health factors must be a list")
    factors = _json_clone(raw_factors, ERROR_INVALID_HEALTH, "health factors")

    timestamps = [observed_at]
    raw_metrics = snapshot.get("metrics", {})
    if not isinstance(raw_metrics, Mapping):
        raise BridgeInputError(ERROR_INVALID_HEALTH, "health metrics must be a mapping")
    for name, metric in raw_metrics.items():
        if not isinstance(name, str) or not isinstance(metric, Mapping):
            raise BridgeInputError(ERROR_INVALID_HEALTH, "each health metric must be a mapping")
        stamp = metric.get("observed_at")
        if stamp is not None:
            timestamps.append(
                _finite_number(stamp, ERROR_INVALID_HEALTH, f"metric {name} observed_at")
            )

    oldest = min(timestamps)
    age_s = now - oldest
    future_dated = any(stamp > now for stamp in timestamps)
    stale_flagged = any(
        entry.get("reason") == HEALTH_STALE_PROBE for entry in unknown
    )
    stale = stale_flagged or age_s > max_age_s

    gate_reason: str | None = None
    if future_dated:
        gate_reason = REASON_FUTURE_HEALTH
        rationale = "A health timestamp is later than the evaluation instant; synthesis is rejected."
    elif stale:
        gate_reason = REASON_STALE_HEALTH
        rationale = (
            f"Health telemetry exceeds the {max_age_s:g} s freshness bound or is marked stale; "
            "synthesis is rejected."
        )
    elif status != HEALTH_STATUS_OK or unknown or tier not in HEALTH_TIERS:
        gate_reason = REASON_UNKNOWN_HEALTH
        rationale = (
            "Health telemetry does not demonstrate an OK heartbeat with a known pressure tier; "
            "synthesis is rejected."
        )
    else:
        rationale = f"Health telemetry is fresh, OK and at {tier} pressure."

    summary = {
        "available": True,
        "usable": gate_reason is None,
        "status": status,
        "tier": tier,
        "observed_at": observed_at,
        "oldest_observed_at": oldest,
        "evaluated_at": now,
        "age_s": age_s,
        "freshness_limit_s": max_age_s,
        "stale": stale,
        "future_dated": future_dated,
        "snapshot_sha256": sha,
        "source": source,
        "unknown_reasons": unknown,
        "factors": factors,
        "gate_reason": gate_reason,
        "rationale": rationale,
    }
    return summary, gate_reason


def _context_budget_evidence(report: Any) -> dict:
    if report is None:
        return {
            "available": False,
            "status": None,
            "frontier_size": None,
            "frontier_sha256": None,
            "counts": None,
            "ceilings": None,
            "admissible": None,
        }
    if not isinstance(report, Mapping):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier report must be a mapping or None")
    status = report.get("status")
    if not isinstance(status, str):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = report.get("frontier")
    if not isinstance(frontier, list):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier must be a list")
    sha = _optional_string(
        report.get("frontier_sha256"), ERROR_INVALID_FRONTIER, "frontier_sha256"
    )
    counts = report.get("counts")
    if counts is not None and not isinstance(counts, Mapping):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier counts must be a mapping or None")
    ceilings = report.get("ceilings")
    if ceilings is not None and not isinstance(ceilings, Mapping):
        raise BridgeInputError(ERROR_INVALID_FRONTIER, "frontier ceilings must be a mapping or None")
    return {
        "available": True,
        "status": status,
        "frontier_size": len(frontier),
        "frontier_sha256": sha,
        "counts": _json_clone(counts, ERROR_INVALID_FRONTIER, "frontier counts"),
        "ceilings": _json_clone(ceilings, ERROR_INVALID_FRONTIER, "frontier ceilings"),
        "admissible": status == FRONTIER_STATUS_ADMISSIBLE and bool(frontier),
    }


def _probability_or_none(value: Any, field: str) -> float | None:
    if value is None:
        return None
    number = _finite_number(value, ERROR_INVALID_ABSTENTION, field)
    if not 0.0 <= number <= 1.0:
        raise BridgeInputError(ERROR_INVALID_ABSTENTION, f"{field} must be between 0 and 1")
    return number


def _abstention_evidence(decision: Any) -> tuple[dict, str | None]:
    if decision is None:
        return (
            {
                "available": False,
                "verdict": None,
                "abstained": None,
                "answered": None,
                "confidence": None,
                "evidence_coverage": None,
                "reasons": [],
                "rationale": "No abstention decision was supplied; executive output is blocked.",
            },
            REASON_MISSING_ABSTENTION,
        )
    if not isinstance(decision, Mapping) and not hasattr(decision, "verdict"):
        raise BridgeInputError(
            ERROR_INVALID_ABSTENTION, "decision must be an AbstentionDecision-shaped object or mapping"
        )

    get = decision.get if isinstance(decision, Mapping) else lambda key, default=None: getattr(decision, key, default)
    verdict = get("verdict")
    if verdict not in VERDICTS:
        raise BridgeInputError(ERROR_INVALID_ABSTENTION, "verdict must be ANSWER, QUALIFIED_ANSWER or ABSTAIN")
    abstained = verdict == VERDICT_ABSTAIN
    declared_abstained = get("abstained")
    if declared_abstained is not None:
        if not isinstance(declared_abstained, bool):
            raise BridgeInputError(ERROR_INVALID_ABSTENTION, "abstained must be a boolean")
        if declared_abstained != abstained:
            raise BridgeInputError(ERROR_INVALID_ABSTENTION, "abstained contradicts verdict")

    raw_reasons = get("reasons", ())
    if not isinstance(raw_reasons, (list, tuple)) or len(raw_reasons) > MAX_REASONS:
        raise BridgeInputError(ERROR_INVALID_ABSTENTION, "reasons must be a bounded list or tuple")
    reasons: list[str] = []
    for reason in raw_reasons:
        if (
            not isinstance(reason, str)
            or not reason
            or reason != reason.strip()
            or len(reason) > MAX_REASON_LENGTH
        ):
            raise BridgeInputError(ERROR_INVALID_ABSTENTION, "each rationale code must be trimmed text")
        reasons.append(reason)

    confidence = _probability_or_none(get("confidence"), "confidence")
    coverage = _probability_or_none(get("evidence_coverage"), "evidence_coverage")
    detail = ", ".join(reasons) if reasons else "no rationale codes supplied"
    if abstained:
        rationale = f"The rubric requires ABSTAIN; executive output is blocked ({detail})."
        gate_reason: str | None = REASON_ABSTENTION_REQUIRED
    elif verdict == VERDICT_QUALIFIED_ANSWER:
        rationale = f"The rubric permits QUALIFIED_ANSWER; qualifications: {detail}."
        gate_reason = None
    else:
        rationale = f"The rubric permits ANSWER; rubric notes: {detail}."
        gate_reason = None

    return (
        {
            "available": True,
            "verdict": verdict,
            "abstained": abstained,
            "answered": not abstained,
            "confidence": confidence,
            "evidence_coverage": coverage,
            "reasons": reasons,
            "rationale": rationale,
        },
        gate_reason,
    )


def _synthesis_projection(synthesis: Any) -> tuple[dict, str]:
    if isinstance(synthesis, str):
        projection: dict[str, Any] = {"text": synthesis}
    else:
        if isinstance(synthesis, Mapping):
            raw_projection = synthesis
        elif synthesis is not None and callable(getattr(synthesis, "to_dict", None)):
            raw_projection = synthesis.to_dict()
        else:
            raise BridgeInputError(
                ERROR_INVALID_SYNTHESIS,
                "synthesis must be text, a mapping, or a View with to_dict()",
            )
        if not isinstance(raw_projection, Mapping):
            raise BridgeInputError(ERROR_INVALID_SYNTHESIS, "projected synthesis must be a mapping")
        projection = _json_clone(raw_projection, ERROR_INVALID_SYNTHESIS, "synthesis")

    text = projection.get("text")
    if text is None and not isinstance(synthesis, (str, Mapping)):
        render = getattr(synthesis, "render", None)
        text = render() if callable(render) else None
    if text is None:
        text = canonical(projection)
    if not isinstance(text, str) or not text or len(text) > MAX_SYNTHESIS_TEXT:
        raise BridgeInputError(
            ERROR_INVALID_SYNTHESIS,
            f"synthesis text must be non-empty and at most {MAX_SYNTHESIS_TEXT} characters",
        )
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise BridgeInputError(ERROR_INVALID_ENCODING, "synthesis text must be valid UTF-8") from exc
    return projection, text


def _render_output(
    synthesis_text: str,
    health: Mapping,
    context: Mapping,
    abstention: Mapping,
) -> str:
    context_status = context["status"] if context["available"] else "UNAVAILABLE"
    return "\n".join(
        (
            "Executive synthesis · health and abstention checked",
            (
                f"Health telemetry · status {health['status']} · tier {health['tier']} · "
                f"age {health['age_s']:g} s / {health['freshness_limit_s']:g} s · "
                f"snapshot {health['snapshot_sha256'] or 'unavailable'}"
            ),
            (
                f"Context budget · status {context_status} · "
                f"frontier points {context['frontier_size'] if context['available'] else 'UNKNOWN'} · "
                f"frontier {context['frontier_sha256'] or 'unavailable'}"
            ),
            f"Abstention rubric · {abstention['verdict']} · {abstention['rationale']}",
            synthesis_text,
        )
    )


def integrate_executive_synthesis(
    synthesis: Any = None,
    *,
    health_snapshot: Any = None,
    frontier_report: Any = None,
    abstention_decision: Any = None,
    now: Any,
    max_health_age_s: Any = DEFAULT_MAX_HEALTH_AGE_S,
) -> dict:
    """Return an emitted executive view or a blocked, telemetry-only result.

    ``now`` is mandatory and uses the same epoch-seconds clock as the health
    collector.  ``frontier_report`` is the direct output of
    ``evaluate_frontier``; ``abstention_decision`` accepts either the rubric's
    dataclass or its ``as_dict()`` payload.  Expected missing/stale evidence and
    ABSTAIN never expose the candidate synthesis.
    """
    evaluation_now = _finite_number(now, ERROR_INVALID_NOW, "now")
    freshness_bound = _finite_number(
        max_health_age_s,
        ERROR_INVALID_FRESHNESS_BOUND,
        "max_health_age_s",
    )
    if freshness_bound < 0:
        raise BridgeInputError(ERROR_INVALID_FRESHNESS_BOUND, "max_health_age_s must be non-negative")

    health, health_block = _health_evidence(
        health_snapshot, now=evaluation_now, max_age_s=freshness_bound
    )
    context = _context_budget_evidence(frontier_report)
    abstention, abstention_block = _abstention_evidence(abstention_decision)
    blocking = [reason for reason in (health_block, abstention_block) if reason is not None]
    allowed = not blocking

    projection: dict | None = None
    output: str | None = None
    if allowed:
        projection, synthesis_text = _synthesis_projection(synthesis)
        output = _render_output(synthesis_text, health, context, abstention)
        rationale = "Executive output emitted: health is fresh and the rubric permits an answer."
        status = STATUS_EMITTED
    else:
        rationale = " ".join(
            (health["rationale"], abstention["rationale"])
        )
        status = STATUS_BLOCKED

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "output_allowed": allowed,
        "blocking_reasons": blocking,
        "rationale": rationale,
        "health_telemetry": health,
        "context_budget": context,
        "abstention": abstention,
        "executive_synthesis": projection,
        "executive_output": output,
    }
    try:
        report["bridge_sha256"] = bridge_hash(report)
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise BridgeInputError(ERROR_INVALID_ENCODING, "report is not canonical UTF-8 JSON") from exc
    return report


def bridge_payload(report: Mapping) -> dict:
    """Projection bound by ``bridge_sha256`` (the hash field is excluded)."""
    return {key: copy.deepcopy(value) for key, value in report.items() if key != "bridge_sha256"}


def bridge_hash(report: Mapping) -> str:
    return digest(canonical(bridge_payload(report)).encode("utf-8"))


def is_output_allowed(report: Mapping) -> bool:
    """Do not trust a lone caller-forged boolean when checking emission."""
    return (
        report.get("status") == STATUS_EMITTED
        and report.get("output_allowed") is True
        and not report.get("blocking_reasons")
        and isinstance(report.get("executive_output"), str)
    )


def export_json(report: Mapping) -> str:
    return canonical(report)


# Consumer-friendly alias; both names denote exactly the same pure adapter.
build_executive_view = integrate_executive_synthesis


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "STATUS_EMITTED",
    "STATUS_BLOCKED",
    "REASON_MISSING_HEALTH",
    "REASON_STALE_HEALTH",
    "REASON_FUTURE_HEALTH",
    "REASON_UNKNOWN_HEALTH",
    "REASON_MISSING_ABSTENTION",
    "REASON_ABSTENTION_REQUIRED",
    "ERROR_INVALID_NOW",
    "ERROR_INVALID_FRESHNESS_BOUND",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_ABSTENTION",
    "ERROR_INVALID_SYNTHESIS",
    "ERROR_INVALID_ENCODING",
    "DEFAULT_MAX_HEALTH_AGE_S",
    "BridgeInputError",
    "integrate_executive_synthesis",
    "build_executive_view",
    "bridge_payload",
    "bridge_hash",
    "is_output_allowed",
    "canonical",
    "digest",
    "export_json",
]
