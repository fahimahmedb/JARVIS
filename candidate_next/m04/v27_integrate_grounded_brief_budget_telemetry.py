"""V27 M04 integration: grounded multitool brief + context budget + host health.

Composes three existing candidates into one deterministic, fail-closed brief
execution (PRODUCT:F03 grounded evidence, PRODUCT:F04 budget/telemetry
honesty):

* :mod:`grounded_multitool_brief`     -- cited gap-explicit brief compiler
  (REUSED, not rebuilt: claims from tool calls are admitted through its own
  :func:`parse_evidence` and compiled by its :func:`compile_brief`),
* :mod:`v27_context_budget_frontier`  -- the context budget frontier: the run
  budget is the ``context_tokens`` of the rank-1 frontier configuration,
* :mod:`v27_host_health_telemetry`    -- per-tool-call host-health snapshot,
  recorded before any tool output is trusted.

Acceptance mapping (SFD V27-AI-M04-INTEGRATE-GROUNDED-BRIEF-B):

* **"Brief generation respects context budget frontier and records host
  health telemetry per tool call"** -- :func:`run_brief` binds the budget to
  the frontier (``budget.frontier_sha256``) and appends one telemetry record
  (status, tier, ``snapshot_sha256``) for every executed tool call.
* **"End-to-end test verifies budget exhaustion yields bounded brief with
  telemetry evidence"** -- once the cumulative tool output would exceed the
  budget, later calls are refused with ``BUDGET_OVERRUN`` and the run still
  compiles a bounded brief (``status=BRIEF_BOUNDED``, ``success=False``) from
  the admitted claims, carrying the per-call telemetry evidence.
* **"Telemetry failure cannot be masked as successful brief completion"** --
  a :class:`TelemetryError` or a non-heartbeat (``UNKNOWN``) snapshot aborts
  the run: ``status=TELEMETRY_FAILURE``, ``brief=None``, ``success=False``.
  Absent or unknown host health is never traded for a brief.
* **"Budget overrun is rejected before emitting ungrounded tool output"** --
  the budget gate runs before the tool call's evidence is admitted and before
  its telemetry is even collected: an over-budget call's claims provably never
  enter the compiled brief.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, deterministic function of
caller-supplied fixtures and injected clocks; no network, no subprocess, no
host read, no filesystem write, no production mutation, no secrets. Output is
bound to ``result_sha256`` over a canonical JSON projection (same semantics as
``jarvis.core`` / the M01 candidates). This is a DEV candidate: not product
qualification.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
import sys
from typing import Any

import grounded_multitool_brief as gmb

_M01_DIR = Path(__file__).resolve().parent.parent / "m01"
if str(_M01_DIR) not in sys.path:  # cross-candidate import under unittest discovery
    sys.path.insert(0, str(_M01_DIR))

import v27_context_budget_frontier as context_frontier
import v27_host_health_telemetry as host_health

SCHEMA = "jarvis.m04.grounded_brief_budget_telemetry/1"
SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F04")

STATUS_COMPLETE = "BRIEF_COMPLETE"
STATUS_BOUNDED = "BRIEF_BOUNDED"
STATUS_TELEMETRY_FAILURE = "TELEMETRY_FAILURE"
STATUS_REFUSED = "BRIEF_REFUSED"

DISPOSITION_ACCEPTED = "ACCEPTED"
DISPOSITION_MALFORMED = "REFUSED_MALFORMED"
DISPOSITION_DUPLICATE = "REFUSED_DUPLICATE"
DISPOSITION_BUDGET = "REFUSED_BUDGET_OVERRUN"
DISPOSITION_TELEMETRY = "REFUSED_TELEMETRY_FAILURE"

REFUSAL_CALL_MALFORMED = "CALL_MALFORMED"
REFUSAL_DUPLICATE_CALL = "DUPLICATE_CALL_ID"
REFUSAL_DUPLICATE_SOURCE = "DUPLICATE_SOURCE"
REFUSAL_BUDGET_OVERRUN = "BUDGET_OVERRUN"

TELEMETRY_ERROR = "TELEMETRY_ERROR"
TELEMETRY_UNKNOWN = "TELEMETRY_UNKNOWN"

MAX_CALLS = 16
CALL_KEYS = frozenset({"call_id", "tool", "output_tokens", "evidence", "telemetry"})
TELEMETRY_KEYS = frozenset({"now", "readings", "source"})

LIMITS = [
    "DEV_CANDIDATE_ONLY: composition over caller-supplied fixtures; not product qualification.",
    "NO_HOST_IO: telemetry readings and clocks are caller-injected; nothing here reads /proc, the network or any tool runtime.",
    "NO_FAKE_HEARTBEAT: a telemetry error or an UNKNOWN snapshot aborts the run and no brief is emitted.",
    "BUDGET_BEFORE_OUTPUT: tool output beyond the selected frontier context budget is refused before its claims enter the brief.",
    "NO_INVENTION: brief statements and citations pass through grounded_multitool_brief unchanged.",
]


class IntegrationError(ValueError):
    """Typed structural refusal for an unusable run envelope."""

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


def select_budget(samples: Any, ceilings: Any = None) -> dict:
    """Pick the rank-1 frontier configuration as the context budget.

    Reuses :func:`v27_context_budget_frontier.evaluate_frontier` (REPAIR/BUILD
    would rebuild a frontier the M01 candidate already provides). An empty
    frontier fails closed: with no admissible configuration there is no honest
    budget to respect.
    """
    try:
        report = context_frontier.evaluate_frontier(samples, ceilings)
    except context_frontier.FrontierInputError as err:
        raise IntegrationError(err.reason, err.detail) from err
    if not report["frontier"]:
        raise IntegrationError(
            "NO_ADMISSIBLE_BUDGET",
            f"frontier status {report['status']}: no admissible context configuration",
        )
    top = report["frontier"][0]
    return {
        "config_id": top["config_id"],
        "context_tokens": top["context_tokens"],
        "quality_score": top["quality_score"],
        "peak_ram_mib": top["peak_ram_mib"],
        "latency_ms": top["latency_ms"],
        "memory_headroom_mib": top["memory_headroom_mib"],
        "frontier_sha256": report["frontier_sha256"],
    }


def _precheck_evidence(evidence: Any, names: set, receipts: set) -> str | None:
    """Return a stable refusal reason, or None when the source is admit-able."""
    try:
        parsed = gmb.parse_evidence([evidence])
    except (gmb.Refusal, ValueError, TypeError, KeyError, RecursionError):
        return REFUSAL_CALL_MALFORMED
    source = parsed[0]
    if source["source"] in names or source["receipt_sha256"] in receipts:
        return REFUSAL_DUPLICATE_SOURCE
    names.add(source["source"])
    receipts.add(source["receipt_sha256"])
    return None


def _telemetry_record(snapshot: Mapping[str, Any]) -> dict:
    return {
        "status": snapshot["status"],
        "tier": snapshot["tier"],
        "observed_at": snapshot["observed_at"],
        "snapshot_sha256": snapshot["snapshot_sha256"],
    }


def _failure_result(budget: dict, used: int, calls: list, execution: dict, failure: dict) -> dict:
    result = {
        "schema": SCHEMA,
        "refs": list(SOURCE_REFS),
        "status": STATUS_TELEMETRY_FAILURE,
        "success": False,
        "bounded": any(record["reason"] == REFUSAL_BUDGET_OVERRUN for record in calls),
        "budget": {**budget, "used_tokens": used,
                   "remaining_tokens": budget["context_tokens"] - used},
        "calls": calls,
        "execution": execution,
        "brief": None,
        "brief_usable": False,
        "telemetry_failures": [failure],
        "limits": list(LIMITS),
    }
    result["result_sha256"] = digest(canonical(result).encode("utf-8"))
    return result


def run_brief(request: Any, evidence: Any, tool_calls: Any, *,
              frontier_samples: Any, ceilings: Any = None) -> dict:
    """Execute grounded brief compilation under a frontier budget and per-call telemetry.

    ``request``/``evidence`` are the grounded_multitool_brief inputs (base
    admitted sources). Each tool call is a mapping
    ``{"call_id", "tool", "output_tokens", "evidence", "telemetry"}`` where
    ``evidence`` is one grounded evidence source object produced by that tool
    call and ``telemetry`` is ``{"now", "readings", "source"}`` for
    :func:`v27_host_health_telemetry.build_snapshot`. Calls are processed in
    order: envelope check -> budget gate -> telemetry gate -> claim admission.
    Structural envelope problems raise :class:`IntegrationError`; per-call
    problems become explicit refusals; a telemetry failure aborts the run.
    """
    if type(evidence) is not list:
        raise IntegrationError("INVALID_ENVELOPE", "evidence must be a list of grounded source objects")
    if type(tool_calls) is not list or len(tool_calls) > MAX_CALLS:
        raise IntegrationError("INVALID_ENVELOPE", f"tool_calls must be a list of at most {MAX_CALLS} calls")

    budget = select_budget(frontier_samples, ceilings)
    budget_tokens = budget["context_tokens"]

    names: set = set()
    receipts: set = set()
    for obj in evidence:
        if isinstance(obj, dict):
            if isinstance(obj.get("source"), str):
                names.add(obj["source"])
            if isinstance(obj.get("receipt_sha256"), str):
                receipts.add(obj["receipt_sha256"])

    used = 0
    accepted: list = []
    records: list = []
    seen_calls: set = set()
    budget_refusals = 0

    for index, call in enumerate(tool_calls):
        record = {"call_id": None, "tool": None, "output_tokens": None,
                  "disposition": None, "reason": None, "telemetry": None}
        records.append(record)
        execution = {"calls_total": len(tool_calls), "calls_processed": index + 1,
                     "calls_accepted": len(accepted), "calls_refused": len(records) - len(accepted)}

        if not isinstance(call, Mapping) or set(call.keys()) != set(CALL_KEYS):
            record["disposition"] = DISPOSITION_MALFORMED
            record["reason"] = REFUSAL_CALL_MALFORMED
            continue
        call_id, tool, tokens = call["call_id"], call["tool"], call["output_tokens"]
        record["call_id"], record["tool"], record["output_tokens"] = call_id, tool, tokens

        if not (isinstance(call_id, str) and gmb.SOURCE_ID.fullmatch(call_id)) \
                or tool not in gmb.TOOLS \
                or type(tokens) is not int or tokens < 1 \
                or not isinstance(call["telemetry"], Mapping) \
                or set(call["telemetry"].keys()) != set(TELEMETRY_KEYS) \
                or not isinstance(call["telemetry"]["readings"], Mapping):
            record["disposition"] = DISPOSITION_MALFORMED
            record["reason"] = REFUSAL_CALL_MALFORMED
            continue
        if call_id in seen_calls:
            record["disposition"] = DISPOSITION_DUPLICATE
            record["reason"] = REFUSAL_DUPLICATE_CALL
            continue
        duplicate = _precheck_evidence(call["evidence"], names, receipts)
        if duplicate is not None:
            record["disposition"] = DISPOSITION_DUPLICATE if duplicate == REFUSAL_DUPLICATE_SOURCE else DISPOSITION_MALFORMED
            record["reason"] = duplicate
            continue
        seen_calls.add(call_id)

        # Budget gate FIRST: over-budget output is refused before it is ever
        # executed, telemetered or admitted into the brief.
        if used + tokens > budget_tokens:
            budget_refusals += 1
            record["disposition"] = DISPOSITION_BUDGET
            record["reason"] = REFUSAL_BUDGET_OVERRUN
            continue

        telemetry = call["telemetry"]
        try:
            snapshot = host_health.build_snapshot(telemetry["readings"], now=telemetry["now"],
                                                 source=telemetry["source"])
        except host_health.TelemetryError as err:
            record["disposition"] = DISPOSITION_TELEMETRY
            record["reason"] = err.reason
            failure = {"call_id": call_id, "kind": TELEMETRY_ERROR, "reason": err.reason,
                       "detail": err.detail}
            return _failure_result(budget, used, records, execution, failure)
        if not host_health.is_heartbeat_ok(snapshot):
            record["disposition"] = DISPOSITION_TELEMETRY
            record["reason"] = "HEARTBEAT_NOT_OK"
            failure = {"call_id": call_id, "kind": TELEMETRY_UNKNOWN,
                       "unknown_reasons": snapshot["unknown_reasons"],
                       "snapshot_sha256": snapshot["snapshot_sha256"]}
            return _failure_result(budget, used, records, execution, failure)

        record["disposition"] = DISPOSITION_ACCEPTED
        record["telemetry"] = _telemetry_record(snapshot)
        used += tokens
        accepted.append(call["evidence"])

    execution = {"calls_total": len(tool_calls), "calls_processed": len(tool_calls),
                 "calls_accepted": len(accepted), "calls_refused": len(records) - len(accepted)}

    brief = None
    try:
        brief = gmb.compile_brief(request, list(evidence) + accepted)
    except (gmb.Refusal, ValueError, TypeError, KeyError, RecursionError, UnicodeError):
        status = STATUS_REFUSED

    if brief is not None:
        status = STATUS_BOUNDED if budget_refusals else STATUS_COMPLETE

    result = {
        "schema": SCHEMA,
        "refs": list(SOURCE_REFS),
        "status": status,
        "success": status == STATUS_COMPLETE,
        "bounded": bool(budget_refusals),
        "budget": {**budget, "used_tokens": used, "remaining_tokens": budget_tokens - used},
        "calls": records,
        "execution": execution,
        "brief": brief,
        "brief_usable": brief is not None and brief["sufficiency"]["met"],
        "telemetry_failures": [],
        "limits": list(LIMITS),
    }
    result["result_sha256"] = digest(canonical(result).encode("utf-8"))
    return result
