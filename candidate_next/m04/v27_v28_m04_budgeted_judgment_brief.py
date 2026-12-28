"""Budgeted, judgment-gated multi-tool brief pipeline (DEV candidate, M04).

Composes four existing isolated DEV candidates into one deterministic,
fail-closed pipeline:

* :mod:`grounded_multitool_brief` (M04) -- cited, gap-explicit project brief
  built only from caller-supplied admitted evidence objects (REUSE),
* :mod:`v28_w7_judgment_gate` (M02) -- deterministic claim provenance graph that
  records the judgment gate decision (REUSE),
* :mod:`v27_context_budget_frontier` (M01) -- Pareto frontier over synthetic
  context/RAM/latency samples that decides whether a context budget point is
  available (REUSE),
* :mod:`v28_w1_tool_broker` (M04) -- URL/SSRF authority guard whose GRANT
  verdict is required before any granted tool call is reported as dispatchable
  (REUSE; the broker itself performs no call).

Pipeline order (acceptance mapping V27-AI-M04-V28-M04-BUDGETED-JUDGMENT):

1. **Source freshness is checked first and fails closed.** Every evidence source
   must carry explicit freshness metadata (``observed_at_epoch`` and
   ``valid_at_epoch``) under an explicit ``reference_time_epoch`` and
   ``max_age_seconds``. Missing, future-dated, too-old or expired metadata
   refuses the whole envelope *without emitting a brief*.
2. **The brief is compiled** with ``grounded_multitool_brief.compile_brief``.
3. **The judgment gate decision is recorded** with
   ``v28_w7_judgment_gate.build_claim_provenance_graph``. Only ``COMPLETE``
   proceeds; ``PARTIAL``, ``UNKNOWN`` or a gate refusal is recorded as
   ``ABSTAIN``.
4. **The context budget frontier is evaluated** with
   ``v27_context_budget_frontier.evaluate_frontier`` *before* any tool broker
   dispatch. An exhausted frontier (no admissible point, or no admissible point
   meeting the optional ``required_context_tokens``) blocks dispatch.
5. **Tool broker dispatch happens only when both gates pass** (judgment gate
   proceeded and budget frontier not exhausted). When either gate refuses,
   ``v28_w1_tool_broker.assess`` is never invoked and the dispatch record is
   ``REFUSE``.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, deterministic
function of its arguments, no network, no subprocess, no filesystem read/write,
no model call, no production mutation, no secrets. This is not a product
qualification nor an external effect.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

_HERE = Path(__file__).resolve().parent
for _sibling in ("m01", "m02"):
    _path = _HERE.parent / _sibling
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import grounded_multitool_brief as gmb  # noqa: E402
import v27_context_budget_frontier as m01_frontier  # noqa: E402
import v28_w1_tool_broker as m04_broker  # noqa: E402
import v28_w7_judgment_gate as m02_gate  # noqa: E402

SCHEMA = "jarvis.m04.budgeted_judgment_brief/1"
REQUEST_SCHEMA = "jarvis.m04.budgeted_judgment_brief.request/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F05")

# Stable statuses.
STATUS_EMITTED = "BRIEF_EMITTED"
STATUS_REFUSED = "REFUSED"

# Freshness refusal reasons.
REASON_FRESHNESS_MISSING = "SOURCE_FRESHNESS_MISSING"
REASON_FRESHNESS_STALE = "SOURCE_FRESHNESS_STALE"

# Pipeline refusal / dispatch rejection reasons.
REASON_INPUT_MALFORMED = "INPUT_MALFORMED"
REASON_BRIEF_REFUSED = "BRIEF_REFUSED"
REASON_JUDGMENT_ABSTAIN = "JUDGMENT_GATE_ABSTAIN"
REASON_BUDGET_EXHAUSTED = "BUDGET_FRONTIER_EXHAUSTED"
REASON_CONTEXT_TOKENS_INSUFFICIENT = "CONTEXT_BUDGET_INSUFFICIENT"

# Judgment outcomes.
JUDGMENT_PROCEED = "PROCEED"
JUDGMENT_ABSTAIN = "ABSTAIN"
GATE_DECISIONS_PROCEED = frozenset({m02_gate.COMPLETE})
GATE_DECISIONS_ABSTAIN = frozenset({m02_gate.PARTIAL, m02_gate.UNKNOWN, "ABSTAIN"})

# Dispatch outcomes.
DISPATCH_NOT_ATTEMPTED = "NOT_DISPATCHED"
DISPATCH_GRANTED = "GRANT"
DISPATCH_REFUSED = "REFUSE"
DISPATCH_UNKNOWN = "UNKNOWN"

MAX_AGE_SECONDS_LIMIT = 604800
MAX_EPOCH = 10 ** 12
MAX_REQUIRED_CONTEXT_TOKENS = 10 ** 12
MAX_ENVELOPE_BYTES = 262144

_OPTIONAL_KEYS = frozenset({"ceilings", "broker", "required_context_tokens"})
_REQUIRED_KEYS = frozenset({
    "schema", "brief_request", "evidence", "freshness", "judgment",
    "frontier_samples",
})

LIMITS = [
    "NO_EXTERNAL_EFFECT: nothing is fetched, resolved, launched or written; all inputs are caller-supplied in-memory objects.",
    "FAIL_CLOSED_FRESHNESS: missing or stale source freshness metadata refuses the envelope without emitting a brief.",
    "BUDGET_BEFORE_DISPATCH: the M01 budget frontier is evaluated before the M04 broker is invoked; an exhausted frontier never dispatches.",
    "JUDGMENT_GATE_RECORDED: the M02 provenance gate decision is always recorded; only COMPLETE proceeds, anything else abstains.",
    "NO_MODEL_GENERATION: briefs come verbatim from admitted evidence objects; this module emits deterministic dictionaries only.",
]


class BudgetedBriefInputError(ValueError):
    """Typed refusal for structurally invalid pipeline envelopes."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact separators, no NaN)."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def digest_value(value: Any) -> str:
    """SHA-256 of the canonical JSON representation."""
    return digest(canonical(value).encode("utf-8"))


def _is_int(value: Any) -> bool:
    return type(value) is int


def _need_int(value: Any, low: int, high: int, code: str) -> int:
    if not _is_int(value) or not (low <= value <= high):
        raise BudgetedBriefInputError(code, f"expected int in [{low}, {high}]")
    return value


def _parse_envelope_shape(envelope: Any) -> dict:
    if type(envelope) is not dict:
        raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "envelope must be a dict")
    keys = set(envelope)
    if not _REQUIRED_KEYS <= keys:
        raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "required envelope keys missing")
    if not keys <= (_REQUIRED_KEYS | _OPTIONAL_KEYS):
        raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "unexpected envelope keys")
    if envelope["schema"] != REQUEST_SCHEMA:
        raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "schema mismatch")
    return envelope


def _evidence_source_names(evidence: Any) -> list[str]:
    if type(evidence) is not list:
        raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "evidence must be a list")
    names = []
    for obj in evidence:
        if type(obj) is not dict or type(obj.get("source")) is not str:
            raise BudgetedBriefInputError(REASON_INPUT_MALFORMED, "evidence source name invalid")
        names.append(obj["source"])
    return names


def check_source_freshness(freshness: Any, sources: list[str]) -> dict:
    """Fail-closed freshness check over explicit caller-supplied metadata.

    Every evidence source must appear in ``freshness["sources"]`` with integer
    ``observed_at_epoch`` and ``valid_at_epoch``. ``observed_at_epoch`` must
    not be in the future, must be within ``max_age_seconds`` of the reference
    time, and ``valid_at_epoch`` (inclusive validity cutoff) must not have
    passed. Any missing, malformed or stale metadata yields ``ok=False`` with a
    stable reason; it never becomes fresh evidence.
    """
    if type(freshness) is not dict:
        return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                "detail": "no source freshness metadata supplied", "sources": []}
    expected = {"reference_time_epoch", "max_age_seconds", "sources"}
    if set(freshness) != expected:
        return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                "detail": "freshness metadata keys invalid", "sources": []}
    reference = freshness["reference_time_epoch"]
    max_age = freshness["max_age_seconds"]
    table = freshness["sources"]
    if (not _is_int(reference) or not (0 <= reference <= MAX_EPOCH)
            or not _is_int(max_age) or not (1 <= max_age <= MAX_AGE_SECONDS_LIMIT)
            or type(table) is not dict):
        return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                "detail": "reference time, max age or source table invalid", "sources": []}
    if any(type(name) is not str for name in sources):
        return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                "detail": "evidence source name invalid", "sources": []}
    report_sources = []
    for name in sorted(set(sources)):
        entry = table.get(name)
        if type(entry) is not dict or set(entry) != {"observed_at_epoch", "valid_at_epoch"}:
            return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                    "detail": f"freshness metadata missing for source {name!r}",
                    "sources": []}
        observed = entry["observed_at_epoch"]
        valid_at = entry["valid_at_epoch"]
        if (not _is_int(observed) or not (0 <= observed <= MAX_EPOCH)
                or not _is_int(valid_at) or not (0 <= valid_at <= MAX_EPOCH)):
            return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                    "detail": f"freshness timestamps invalid for source {name!r}",
                    "sources": []}
        reason = None
        if observed > reference:
            reason = "FUTURE_OBSERVATION"
        elif reference - observed > max_age:
            reason = "OBSERVATION_TOO_OLD"
        elif valid_at < reference:
            reason = "VALIDITY_CUTOFF_PASSED"
        if reason is not None:
            return {"ok": False, "reason": REASON_FRESHNESS_STALE,
                    "detail": f"{reason} for source {name!r}", "sources": []}
        report_sources.append({
            "source": name,
            "observed_at_epoch": observed,
            "valid_at_epoch": valid_at,
        })
    unknown = sorted(set(table) - set(sources))
    if unknown:
        return {"ok": False, "reason": REASON_FRESHNESS_MISSING,
                "detail": f"freshness metadata for undeclared source(s): {unknown}",
                "sources": []}
    return {
        "ok": True,
        "reason": None,
        "detail": None,
        "reference_time_epoch": reference,
        "max_age_seconds": max_age,
        "sources": report_sources,
    }


def _evaluate_judgment(judgment: Any) -> dict:
    """Record the M02 judgment gate decision; abstain on any non-COMPLETE."""
    try:
        graph = m02_gate.build_claim_provenance_graph(judgment)
    except m02_gate.ProvenanceRefusal as refusal:
        return {
            "decision": JUDGMENT_ABSTAIN,
            "outcome": JUDGMENT_ABSTAIN,
            "abstain": True,
            "reason": refusal.code,
            "error": str(refusal),
            "graph_sha256": None,
            "project": None,
            "base_sha": None,
            "attested_claims": None,
            "total_claims": None,
        }
    decision = graph["decision"]
    if decision in GATE_DECISIONS_PROCEED:
        outcome = JUDGMENT_PROCEED
    else:
        outcome = JUDGMENT_ABSTAIN
    return {
        "decision": decision,
        "outcome": outcome,
        "abstain": outcome == JUDGMENT_ABSTAIN,
        "reason": None if outcome == JUDGMENT_PROCEED else REASON_JUDGMENT_ABSTAIN,
        "error": None,
        "graph_sha256": graph["graph_sha256"],
        "project": graph["project"],
        "base_sha": graph["base_sha"],
        "attested_claims": sum(
            1 for claim in graph["claims"]
            if claim["provenance_status"] == m02_gate.ATTESTED
        ),
        "total_claims": len(graph["claims"]),
    }


def _select_frontier_point(frontier: list, required_context_tokens: int | None) -> dict | None:
    if not frontier:
        return None
    if required_context_tokens is None:
        return frontier[0]
    for point in frontier:
        tokens = point.get("context_tokens")
        if _is_int(tokens) and tokens >= required_context_tokens:
            return point
    return None


def _evaluate_budget(samples: Any, ceilings: Any,
                     required_context_tokens: int | None) -> dict:
    """Evaluate the M01 context budget frontier before any broker dispatch."""
    try:
        report = m01_frontier.evaluate_frontier(samples, ceilings)
    except (m01_frontier.FrontierInputError, TypeError, ValueError) as error:
        return {
            "status": "ERROR",
            "exhausted": True,
            "reason": REASON_BUDGET_EXHAUSTED,
            "detail": str(error),
            "frontier_size": 0,
            "selected_config_id": None,
            "selected_context_tokens": None,
            "required_context_tokens": required_context_tokens,
            "frontier_sha256": None,
        }
    frontier = report["frontier"]
    selected = _select_frontier_point(frontier, required_context_tokens)
    exhausted = report["status"] != m01_frontier.STATUS_ADMISSIBLE or selected is None
    reason = None
    if exhausted:
        reason = (REASON_CONTEXT_TOKENS_INSUFFICIENT
                  if report["frontier"] else REASON_BUDGET_EXHAUSTED)
    return {
        "status": report["status"],
        "exhausted": exhausted,
        "reason": reason,
        "detail": None,
        "frontier_size": len(frontier),
        "selected_config_id": selected["config_id"] if selected else None,
        "selected_context_tokens": selected["context_tokens"] if selected else None,
        "required_context_tokens": required_context_tokens,
        "frontier_sha256": report["frontier_sha256"],
    }


def _not_attempted_dispatch(reasons: list[str]) -> dict:
    return {
        "attempted": False,
        "decision": DISPATCH_REFUSED,
        "broker_decision": None,
        "reasons": sorted(set(reasons)),
        "granted_calls": [],
        "refused_calls": [],
        "envelope_sha256": None,
        "broker": None,
    }


def _dispatch(broker_envelope: Any) -> dict:
    """Invoke the M04 tool broker; only GRANT calls are reported dispatchable."""
    try:
        decision = m04_broker.assess(broker_envelope)
    except Exception as error:  # noqa: BLE001 - fail closed on any broker defect
        return {
            "attempted": True,
            "decision": DISPATCH_REFUSED,
            "broker_decision": None,
            "reasons": [REASON_INPUT_MALFORMED],
            "granted_calls": [],
            "refused_calls": [],
            "envelope_sha256": None,
            "broker": None,
            "error": str(error),
        }
    calls = decision.get("calls", []) if type(decision) is dict else []
    granted = [call["id"] for call in calls
               if type(call) is dict and call.get("decision") == m04_broker.GRANT]
    if decision.get("decision") == m04_broker.GRANT:
        dispatch_decision = DISPATCH_GRANTED
        reasons = []
    elif decision.get("decision") == m04_broker.UNKNOWN:
        dispatch_decision = DISPATCH_UNKNOWN
        reasons = list(decision.get("reasons", []))
        for call in calls:
            reasons.extend(call.get("reasons", []))
    else:
        dispatch_decision = DISPATCH_REFUSED
        reasons = list(decision.get("reasons", []))
        for call in calls:
            reasons.extend(call.get("reasons", []))
    return {
        "attempted": True,
        "decision": dispatch_decision,
        "broker_decision": decision.get("decision"),
        "reasons": sorted(set(reasons)),
        "granted_calls": sorted(granted),
        "refused_calls": sorted(
            call["id"] for call in calls
            if type(call) is dict and call.get("decision") == m04_broker.REFUSE
        ),
        "envelope_sha256": decision.get("provenance", {}).get("envelope_sha256"),
        "broker": decision,
    }


def _refusal_document(reason: str, detail: str,
                      freshness: dict | None = None,
                      judgment: dict | None = None,
                      budget: dict | None = None) -> dict:
    document = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": STATUS_REFUSED,
        "refused_reason": reason,
        "refused_detail": detail,
        "brief": None,
        "brief_emitted": False,
        "freshness": freshness or {"ok": False, "reason": reason,
                                   "detail": detail, "sources": []},
        "judgment_gate": judgment or {
            "decision": None, "outcome": None, "abstain": None, "reason": None,
            "error": None, "graph_sha256": None, "project": None,
            "base_sha": None, "attested_claims": None, "total_claims": None,
        },
        "budget_frontier": budget or {
            "status": None, "exhausted": None, "reason": None, "detail": None,
            "frontier_size": None, "selected_config_id": None,
            "selected_context_tokens": None, "required_context_tokens": None,
            "frontier_sha256": None,
        },
        "dispatch": _not_attempted_dispatch([reason]),
        "limits": list(LIMITS),
    }
    document["result_sha256"] = result_digest(document)
    return document


def result_digest(document: Mapping) -> str:
    """Exact deterministic digest of a result document (self-hash excluded)."""
    payload = {key: value for key, value in document.items() if key != "result_sha256"}
    return digest_value(payload)


def assess_budgeted_judgment_brief(envelope: Any) -> dict:
    """Run the freshness -> brief -> judgment -> budget -> dispatch pipeline.

    Never raises for malformed input: every refusal returns a structured
    document with ``status == "REFUSED"`` and ``brief is None`` (fail closed).
    """
    try:
        request = _parse_envelope_shape(envelope)
        evidence = request["evidence"]
        source_names = _evidence_source_names(evidence)
    except BudgetedBriefInputError as error:
        return _refusal_document(error.reason, error.detail)

    # 1. Freshness gate: missing or stale metadata never emits a brief.
    freshness = check_source_freshness(request["freshness"], source_names)
    if not freshness["ok"]:
        return _refusal_document(freshness["reason"], freshness["detail"],
                                 freshness=freshness)

    # 2. Compile the brief (REUSE grounded_multitool_brief).
    try:
        brief = gmb.compile_brief(request["brief_request"], evidence)
    except (gmb.Refusal, TypeError, ValueError, KeyError) as error:
        return _refusal_document(REASON_BRIEF_REFUSED, str(error),
                                 freshness=freshness)

    # 3. Record the M02 judgment gate decision.
    judgment = _evaluate_judgment(request["judgment"])

    # 4. Enforce the M01 context budget frontier BEFORE broker dispatch.
    required = request.get("required_context_tokens")
    if required is not None and (
            not _is_int(required)
            or not (1 <= required <= MAX_REQUIRED_CONTEXT_TOKENS)):
        return _refusal_document(REASON_INPUT_MALFORMED,
                                 "required_context_tokens must be a positive int",
                                 freshness=freshness, judgment=judgment)
    budget = _evaluate_budget(request["frontier_samples"],
                              request.get("ceilings"), required)

    # 5. Tool broker dispatch only when judgment proceeds and budget is not exhausted.
    dispatch_reasons = []
    if judgment["abstain"]:
        dispatch_reasons.append(REASON_JUDGMENT_ABSTAIN)
    if budget["exhausted"]:
        dispatch_reasons.append(budget["reason"] or REASON_BUDGET_EXHAUSTED)
    if dispatch_reasons:
        dispatch = _not_attempted_dispatch(dispatch_reasons)
    elif "broker" not in request or request["broker"] is None:
        dispatch = {
            "attempted": False,
            "decision": DISPATCH_NOT_ATTEMPTED,
            "broker_decision": None,
            "reasons": [],
            "granted_calls": [],
            "refused_calls": [],
            "envelope_sha256": None,
            "broker": None,
        }
    else:
        dispatch = _dispatch(request["broker"])

    document = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": STATUS_EMITTED,
        "refused_reason": None,
        "refused_detail": None,
        "brief": brief,
        "brief_emitted": True,
        "freshness": freshness,
        "judgment_gate": judgment,
        "budget_frontier": budget,
        "dispatch": dispatch,
        "limits": list(LIMITS),
    }
    try:
        canonical(document)
    except (TypeError, ValueError, RecursionError) as error:
        return _refusal_document(REASON_INPUT_MALFORMED,
                                 f"result not serializable: {error}",
                                 freshness=freshness, judgment=judgment,
                                 budget=budget)
    document["result_sha256"] = result_digest(document)
    return document


# Integration aliases: same fail-closed pipeline and deterministic output.
assess = assess_budgeted_judgment_brief
run_budgeted_judgment_brief = assess_budgeted_judgment_brief
compile_budgeted_judgment_brief = assess_budgeted_judgment_brief


def export_json(document: Mapping) -> str:
    """Canonical, reproducible JSON export of a pipeline result."""
    return canonical(document)


__all__ = [
    "SCHEMA",
    "REQUEST_SCHEMA",
    "SOURCE_REFS",
    "STATUS_EMITTED",
    "STATUS_REFUSED",
    "REASON_FRESHNESS_MISSING",
    "REASON_FRESHNESS_STALE",
    "REASON_INPUT_MALFORMED",
    "REASON_BRIEF_REFUSED",
    "REASON_JUDGMENT_ABSTAIN",
    "REASON_BUDGET_EXHAUSTED",
    "REASON_CONTEXT_TOKENS_INSUFFICIENT",
    "JUDGMENT_PROCEED",
    "JUDGMENT_ABSTAIN",
    "DISPATCH_NOT_ATTEMPTED",
    "DISPATCH_GRANTED",
    "DISPATCH_REFUSED",
    "DISPATCH_UNKNOWN",
    "BudgetedBriefInputError",
    "canonical",
    "digest",
    "digest_value",
    "check_source_freshness",
    "result_digest",
    "assess_budgeted_judgment_brief",
    "assess",
    "run_budgeted_judgment_brief",
    "compile_budgeted_judgment_brief",
    "export_json",
]
