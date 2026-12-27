"""V27-M01/M02 context-budget health + source-freshness executive synthesis.

Composes two existing candidates into one deterministic, fail-closed executive
synthesis view (PRODUCT:F01 + PRODUCT:F02):

* :mod:`v27_context_budget_frontier` (M01) -- the caller-supplied frontier
  report over context/RAM/latency configurations (context budget health),
* :mod:`source_freshness` (M02) -- the source-freshness judgment over
  provenance references (stale/missing evidence is never fresh evidence).

Acceptance mapping (SFD V27-AI-M01-M01-M02-CONTEXT-FRESHNESS):

* **"Context budget frontier output is consumed by source freshness gate and
  executive synthesis view in one end-to-end run"** --
  :func:`run_context_freshness_pipeline` runs ``evaluate_frontier`` and
  ``judge_source_freshness`` and feeds both results, unchanged, into
  :func:`compose_context_freshness_report`; the synthesis view binds the
  top-ranked frontier configuration to the sorted accepted evidence set.
* **"Release readiness report records both context health and freshness
  decisions with deterministic ordering"** -- the report records a
  ``context_health`` gate and a ``source_freshness`` gate; ``blocking_gates``
  follows the frozen ``GATES`` order, evidence identities and rejection
  diagnostics are sorted, and ``synthesis_sha256`` binds the whole canonical
  report so identical decisions always hash identically.
* **"Stale or missing source freshness evidence blocks synthesis instead of
  silently passing"** -- the freshness gate passes only when the judgment
  carries an explicit reference time, at least one accepted current reference
  and *zero* rejections.  A stale, conflicting or inaccessible reference blocks
  synthesis with a recorded reason; ``None`` evidence fails closed.
* **"Context budget overflow cannot be masked by synthesis fallback"** -- when
  the frontier has no admissible point (``NO_ADMISSIBLE_POINT``, e.g. every
  configuration exceeds the RAM ceiling), or is absent, the context-health
  gate fails and the composed ``synthesis`` is structurally ``None``: there is
  no fallback content path at all, whatever the freshness evidence says.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python: a deterministic function of its arguments; no
  network, no subprocess, no filesystem write, no production mutation, no
  secrets.  Importing the sibling/adjacent candidates is the only side effect
  (``sys.path`` insertion of the repo's own ``m01``/``m02`` directories).
* Structurally invalid evidence raises the typed :class:`SynthesisInputError`
  with a stable ``reason``; absent (``None``) evidence fails a gate closed.
* Canonical JSON semantics are reused from ``v27_context_budget_frontier``.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
for _sibling in (str(_HERE), str(_HERE.parent / "m02")):
    if _sibling not in sys.path:
        sys.path.insert(0, _sibling)

import source_freshness as sf  # noqa: E402  (candidate_next/m02)
import v27_context_budget_frontier as cbf  # noqa: E402  (candidate_next/m01)

SCHEMA = "jarvis.m01.m02.context_freshness_synthesis/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

canonical = cbf.canonical
digest = cbf.digest

# ---------------------------------------------------------------------------
# Gates, statuses and stable literals (mirrored from the integration targets
# so this composer stays a pure consumer of their payloads).
# ---------------------------------------------------------------------------
GATE_CONTEXT_HEALTH = "context_health"
GATE_SOURCE_FRESHNESS = "source_freshness"
GATES = (GATE_CONTEXT_HEALTH, GATE_SOURCE_FRESHNESS)

STATUS_SYNTHESIZED = "SYNTHESIZED"
STATUS_BLOCKED = "BLOCKED"

FRONTIER_STATUS_ADMISSIBLE = cbf.STATUS_ADMISSIBLE  # "ADMISSIBLE"

# Stable gate-failure reasons.
REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_REFERENCE_TIME_MISSING = "REFERENCE_TIME_MISSING"
REASON_NO_CURRENT_EVIDENCE = "NO_CURRENT_EVIDENCE"
REASON_FRESHNESS_REJECTIONS_PRESENT = "FRESHNESS_REJECTIONS_PRESENT"

# Stable structural-refusal reasons.
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_FRESHNESS = "INVALID_FRESHNESS"


class SynthesisInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Gate 1 -- context budget health (consumes the frontier report as produced).
# ---------------------------------------------------------------------------
def _validate_frontier_top(point: Any) -> dict:
    if not isinstance(point, Mapping):
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier points must be mappings")
    projection: dict[str, Any] = {}
    for key in ("rank", "config_id", "context_tokens", "quality_score",
                "peak_ram_mib", "latency_ms", "memory_headroom_mib"):
        projection[key] = point.get(key)
    if not isinstance(projection["config_id"], str) or not projection["config_id"]:
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier point config_id must be a non-empty string")
    if isinstance(projection["rank"], bool) or not isinstance(projection["rank"], int):
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier point rank must be an integer")
    return projection


def evaluate_context_health(frontier_report: Any) -> tuple[dict, dict]:
    """Evaluate the context-budget gate; returns ``(gate_record, gate_specific)``."""
    if frontier_report is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no context budget frontier report supplied"),
            {"status": None, "frontier_size": None, "frontier_sha256": None, "top_config": None},
        )
    if not isinstance(frontier_report, Mapping):
        raise SynthesisInputError(
            ERROR_INVALID_FRONTIER, f"frontier report must be a mapping, got {type(frontier_report).__name__}"
        )
    status = frontier_report.get("status")
    if not isinstance(status, str):
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = frontier_report.get("frontier")
    if not isinstance(frontier, list):
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier report must carry a list frontier")
    sha = frontier_report.get("frontier_sha256")
    if sha is not None and not isinstance(sha, str):
        raise SynthesisInputError(ERROR_INVALID_FRONTIER, "frontier_sha256 must be a string")
    top = _validate_frontier_top(frontier[0]) if frontier else None
    specific = {"status": status, "frontier_size": len(frontier), "frontier_sha256": sha, "top_config": top}
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (_failed(
            REASON_FRONTIER_NOT_ADMISSIBLE,
            f"frontier status {status!r}: no admissible context configuration within the budget ceilings",
        ), specific)
    if not frontier:
        return (_failed(
            REASON_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier",
        ), specific)
    return (_passed(f"frontier carries {len(frontier)} admissible point(s)"), specific)


# ---------------------------------------------------------------------------
# Gate 2 -- source freshness (consumes a FreshnessJudgment or its payload).
# ---------------------------------------------------------------------------
def _normalize_freshness(judgment: Any) -> dict:
    """Return a validated plain payload from a judgment, mapping or ``None``."""
    if judgment is None:
        return {"reference_time": None, "references": [], "rejections": []}
    if isinstance(judgment, Mapping):
        payload = judgment
    elif all(hasattr(judgment, name) for name in ("reference_time", "references", "rejections")):
        payload = {
            "reference_time": judgment.reference_time,
            "references": list(judgment.references),
            "rejections": list(judgment.rejections),
        }
    else:
        raise SynthesisInputError(
            ERROR_INVALID_FRESHNESS, f"freshness evidence must be a judgment or mapping, got {type(judgment).__name__}"
        )

    reference_time = payload.get("reference_time")
    if reference_time is not None and (not isinstance(reference_time, str) or not reference_time):
        raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "reference_time must be a non-empty string or None")

    raw_refs = payload.get("references")
    if raw_refs is None or not isinstance(raw_refs, (list, tuple)):
        raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "references must be a list")
    references: list[dict] = []
    for ref in raw_refs:
        if isinstance(ref, Mapping):
            fields = {key: ref.get(key) for key in ("identity", "version", "valid_at", "observed_at")}
        elif all(hasattr(ref, key) for key in ("identity", "version", "valid_at", "observed_at")):
            fields = {key: getattr(ref, key) for key in ("identity", "version", "valid_at", "observed_at")}
        else:
            raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "each accepted reference must expose identity/version/valid_at/observed_at")
        for key, value in fields.items():
            if not isinstance(value, str) or not value:
                raise SynthesisInputError(ERROR_INVALID_FRESHNESS, f"reference {key} must be a non-empty string")
        references.append(fields)

    raw_rejections = payload.get("rejections")
    if raw_rejections is None or not isinstance(raw_rejections, (list, tuple)):
        raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "rejections must be a list")
    rejections: list[dict] = []
    for item in raw_rejections:
        if isinstance(item, Mapping):
            status = item.get("status")
            reason = item.get("reason")
            count = item.get("count")
        elif all(hasattr(item, name) for name in ("status", "reason", "count")):
            status, reason, count = item.status, item.reason, item.count
        else:
            raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "each rejection must expose status/reason/count")
        if not isinstance(status, str) or not status:
            raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "rejection status must be a non-empty string")
        if not isinstance(reason, str) or not reason:
            raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "rejection reason must be a non-empty string")
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise SynthesisInputError(ERROR_INVALID_FRESHNESS, "rejection count must be a positive integer")
        rejections.append({"status": status, "reason": reason, "count": count})

    return {"reference_time": reference_time, "references": references, "rejections": rejections}


def evaluate_source_freshness(judgment: Any) -> tuple[dict, dict]:
    """Evaluate the freshness gate; stale or missing evidence never passes."""
    if judgment is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no source freshness judgment supplied"),
            {"reference_time": None, "accepted_count": 0, "accepted_identities": [],
             "rejection_counts": {}, "rejected_total": 0},
        )
    payload = _normalize_freshness(judgment)
    identities = sorted({ref["identity"] for ref in payload["references"]})
    counts: dict[str, int] = {}
    for item in payload["rejections"]:
        key = f"{item['status']}:{item['reason']}"
        counts[key] = counts.get(key, 0) + item["count"]
    specific = {
        "reference_time": payload["reference_time"],
        "accepted_count": len(payload["references"]),
        "accepted_identities": identities,
        "rejection_counts": dict(sorted(counts.items())),
        "rejected_total": sum(item["count"] for item in payload["rejections"]),
    }
    if payload["reference_time"] is None:
        return (_failed(
            REASON_REFERENCE_TIME_MISSING,
            "freshness judgment carries no explicit reference time; freshness cannot be asserted",
        ), specific)
    if payload["rejections"]:
        diagnostics = ", ".join(f"{key}={count}" for key, count in specific["rejection_counts"].items())
        return (_failed(
            REASON_FRESHNESS_REJECTIONS_PRESENT,
            f"source freshness evidence is not clean: {diagnostics}",
        ), specific)
    if not payload["references"]:
        return (_failed(
            REASON_NO_CURRENT_EVIDENCE,
            "no current, authorized source reference survived the freshness judgment",
        ), specific)
    return (_passed(f"{len(payload['references'])} current reference(s) over {len(identities)} identity/identities"), specific)


# ---------------------------------------------------------------------------
# Executive synthesis view (only ever built from passing gates).
# ---------------------------------------------------------------------------
def _executive_lines(ready: bool, context_specific: dict, freshness_specific: dict) -> list[str]:
    lines: list[str] = []
    context_gate = context_specific["gate"]
    freshness_gate = freshness_specific["gate"]
    if context_gate["passed"]:
        top = context_specific["top_config"]
        lines.append(
            f"CONTEXT_HEALTH OK: frontier={context_specific['frontier_size']} top={top['config_id']} "
            f"quality={top['quality_score']} peak_ram_mib={top['peak_ram_mib']} "
            f"headroom_mib={top['memory_headroom_mib']}"
        )
    else:
        lines.append(f"CONTEXT_HEALTH BLOCKED: {context_gate['reason']}")
    if freshness_gate["passed"]:
        lines.append(
            f"SOURCE_FRESHNESS OK: reference_time={freshness_specific['reference_time']} "
            f"evidence={','.join(freshness_specific['accepted_identities'])}"
        )
    else:
        lines.append(f"SOURCE_FRESHNESS BLOCKED: {freshness_gate['reason']}")
    if ready:
        top = context_specific["top_config"]
        lines.append(
            f"SYNTHESIS: context configuration {top['config_id']} (rank {top['rank']}) is supported by "
            f"{len(freshness_specific['accepted_identities'])} current source(s) "
            f"[{','.join(freshness_specific['accepted_identities'])}]"
        )
    else:
        blockers = ", ".join(context_specific["blocking_gates_preview"])
        lines.append(f"SYNTHESIS BLOCKED: no executive synthesis is produced (blocking gates: {blockers})")
    return lines


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def compose_context_freshness_report(
    frontier_report: Any = None,
    freshness_judgment: Any = None,
) -> dict:
    """Compose context-budget health + source freshness into one verdict.

    ``frontier_report`` is a ``v27_context_budget_frontier.evaluate_frontier``
    report; ``freshness_judgment`` is a ``source_freshness.FreshnessJudgment``
    (or an equivalent payload mapping).  Both may be ``None``: missing evidence
    fails its gate closed, never open.

    Returns a report with ``status``, ``ready``, ``blocking_gates`` (frozen
    gate order), per-gate records, the ``synthesis`` block (structurally
    ``None`` whenever blocked -- there is no fallback content path), a
    deterministic ``executive_view`` and an exact ``synthesis_sha256``.
    """
    context_gate, context_specific = evaluate_context_health(frontier_report)
    freshness_gate, freshness_specific = evaluate_source_freshness(freshness_judgment)

    gates = {
        GATE_CONTEXT_HEALTH: {**context_gate, **context_specific},
        GATE_SOURCE_FRESHNESS: {**freshness_gate, **freshness_specific},
    }
    blocking = [name for name in GATES if not gates[name]["passed"]]
    ready = not blocking

    if ready:
        top = dict(context_specific["top_config"])
        synthesis = {
            "head_line": (
                f"Context configuration {top['config_id']} (quality {top['quality_score']}, "
                f"peak RAM {top['peak_ram_mib']} MiB, headroom {top['memory_headroom_mib']} MiB) "
                f"is supported by {len(freshness_specific['accepted_identities'])} current source(s)."
            ),
        }
        synthesis["context_config"] = top
        synthesis["evidence_identities"] = list(freshness_specific["accepted_identities"])
        synthesis["frontier_sha256"] = context_specific["frontier_sha256"]
        synthesis["freshness_reference_time"] = freshness_specific["reference_time"]
    else:
        # Fail closed: blocked composition carries no synthesis content at all.
        synthesis = None

    context_specific_with_gate = {**context_specific, "gate": context_gate, "blocking_gates_preview": blocking}
    freshness_specific_with_gate = {**freshness_specific, "gate": freshness_gate}
    executive_view = _executive_lines(ready, context_specific_with_gate, freshness_specific_with_gate)

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": STATUS_SYNTHESIZED if ready else STATUS_BLOCKED,
        "ready": ready,
        "blocking_gates": blocking,
        "gates": gates,
        "synthesis": synthesis,
        "executive_view": executive_view,
    }
    report["synthesis_sha256"] = synthesis_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def synthesis_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``synthesis_sha256`` excluded)."""
    payload = {key: value for key, value in report.items() if key != "synthesis_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_synthesis_current(report: Mapping) -> bool:
    """True only when both gates passed; ``False`` for any degraded report."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a synthesis report."""
    return canonical(report)


# ---------------------------------------------------------------------------
# One end-to-end run: frontier -> freshness -> executive synthesis.
# ---------------------------------------------------------------------------
def run_context_freshness_pipeline(
    samples: Any,
    ceilings: Any = None,
    sources: Any = (),
    *,
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> dict:
    """Run frontier evaluation, freshness judgment and synthesis in one pass.

    The frontier report and the freshness judgment produced by the existing
    candidates are consumed unchanged by the composition; nothing is rebuilt.
    """
    frontier_report = cbf.evaluate_frontier(samples, ceilings)
    judgment = sf.judge_source_freshness(
        sources,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    report = compose_context_freshness_report(frontier_report, judgment)
    return {
        "frontier_report": frontier_report,
        "freshness_judgment": judgment,
        "report": report,
    }


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_CONTEXT_HEALTH",
    "GATE_SOURCE_FRESHNESS",
    "GATES",
    "STATUS_SYNTHESIZED",
    "STATUS_BLOCKED",
    "REASON_MISSING_EVIDENCE",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_REFERENCE_TIME_MISSING",
    "REASON_NO_CURRENT_EVIDENCE",
    "REASON_FRESHNESS_REJECTIONS_PRESENT",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_FRESHNESS",
    "SynthesisInputError",
    "evaluate_context_health",
    "evaluate_source_freshness",
    "compose_context_freshness_report",
    "synthesis_hash",
    "is_synthesis_current",
    "export_json",
    "run_context_freshness_pipeline",
    "canonical",
    "digest",
]
