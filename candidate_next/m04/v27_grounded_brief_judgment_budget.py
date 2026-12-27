"""Grounded brief integrating judgment gate verdict and context budget frontier (DEV).

This module connects three existing DEV candidates without duplicating them:

* ``grounded_multitool_brief`` (M04) compiles cited claims and explicit gaps.
* ``v28_w7_judgment_gate`` (M02) attests claim provenance against pinned
  source SHA-256 values and returns a canonical, digested verdict.
* ``v27_context_budget_frontier`` (M01) selects an admissible context budget
  from caller-provided synthetic frontier samples.

Safety rules enforced here:

* A supplied judgment gate verdict is mandatory. Missing, malformed, tampered,
  mismatched or denying verdicts fail closed with no brief output.
* No tool-backed claim is emitted before the verdict has been validated and
  accepted for the exact brief claims.
* A budget frontier is evaluated deterministically. The selected token budget
  truncates claims in deterministic order (prefix). Truncated claims are never
  silently dropped: each one remains listed with its full citation lineage
  (source, tool, receipt SHA-256, path, line, quote SHA-256) and an explicit
  overflow reason. Coverage, gaps and sufficiency are recomputed on retained
  claims only.

Pure stdlib, deterministic, no network, no tool call, no model call, no file
write and no production mutation. Scope: isolated DEV candidate (candidate_next
/m04). This is not a product qualification.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import re
import sys

SCHEMA_IN = "JARVIS-M04-V27-GROUNDED-BRIEF-JUDGMENT-BUDGET-REQUEST/1"
SCHEMA_OUT = "JARVIS-M04-V27-GROUNDED-BRIEF-BUDGET-RESULT/1"
MAX_ENVELOPE = 524288
HEX64 = re.compile(r"[0-9a-f]{64}")

BUDGET_GAP_REASON = "CONTEXT_BUDGET_TRUNCATED"
BUDGET_GAP_ACTION = "REDUCE_SCOPE_OR_RAISE_CONTEXT_BUDGET"
OMISSION_REASON = "CONTEXT_BUDGET_OVERFLOW"

EXTRA_LIMITS = [
    "JUDGMENT_GATE_REQUIRED: no tool-backed claim is emitted unless a valid judgment gate verdict for the exact brief claims is supplied and accepted.",
    "BUDGET_OVERFLOW_IS_EXPLICIT: truncated cited evidence remains listed with full citation lineage and an explicit overflow reason; nothing is silently dropped.",
    "BUDGET_TRUNCATION_IS_DETERMINISTIC: claims are retained as a prefix in brief order and coverage/gaps/sufficiency reflect retained claims only.",
]


class Refusal(Exception):
    """Fail closed: no brief output is emitted for refused input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def need(truth, code="INTEGRATION_REFUSED"):
    if not truth:
        raise Refusal(code)
    return True


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _load_sibling(name, relative_path):
    path = pathlib.Path(__file__).resolve().parent.parent / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load reference module: {relative_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


_GMB = _load_sibling("_jarvis_m04_grounded_brief_ref", "m04/grounded_multitool_brief.py")
_M02 = _load_sibling("_jarvis_m02_judgment_gate_ref", "m02/v28_w7_judgment_gate.py")
_M01 = _load_sibling("_jarvis_m01_budget_frontier_ref", "m01/v27_context_budget_frontier.py")


def claim_token_cost(claim):
    """Deterministic token cost of one cited brief claim (ceil UTF-8 bytes / 4)."""
    need(type(claim) is dict, "CLAIM_MALFORMED")
    raw = canonical(claim).encode("utf-8")
    return max(1, (len(raw) + 3) // 4)


def gate_envelope_from_brief(brief, project, base_sha):
    """Build the M02 judgment gate envelope for the exact claims of a brief."""
    need(type(brief) is dict and type(brief.get("claims")) is list
         and type(brief.get("sources")) is list, "BRIEF_MALFORMED")
    pins = []
    for source in brief["sources"]:
        need(type(source) is dict, "BRIEF_MALFORMED")
        pins.append({
            "source": source["source"],
            "project": project,
            "base_sha": base_sha,
            "sha256": source["receipt_sha256"],
        })
    claims = []
    for index, claim in enumerate(brief["claims"]):
        citation = claim["citation"]
        claims.append({
            "id": f"c{index:04d}",
            "text": claim["statement"],
            "evidence": [{
                "source": citation["source"],
                "locator": f"{citation['path']}:{citation['line']}",
                "sha256": citation["receipt_sha256"],
            }],
        })
    return {
        "schema": _M02.INPUT_SCHEMA,
        "project": project,
        "base_sha": base_sha,
        "claims": claims,
        "pins": pins,
    }


def _evaluate_gate_for_brief(brief, project, base_sha):
    envelope = gate_envelope_from_brief(brief, project, base_sha)
    try:
        return _M02.build_claim_provenance_graph(envelope)
    except _M02.ProvenanceRefusal as exc:
        raise Refusal("GATE_ENVELOPE_INVALID") from exc


def build_judgment_gate_verdict(request, evidence, *, project, base_sha):
    """Compile the full brief and return the M02 judgment gate verdict."""
    try:
        brief = _GMB.compile_brief(request, evidence)
    except _GMB.Refusal as exc:
        raise Refusal("BRIEF_INPUT_REFUSED") from exc
    return _evaluate_gate_for_brief(brief, project, base_sha)


def validate_verdict_structure(verdict):
    """Validate a judgment gate verdict shape, digest and non-authority fields."""
    if verdict is None:
        raise Refusal("GATE_VERDICT_MISSING")
    if type(verdict) is not dict:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if verdict.get("schema") != _M02.GRAPH_SCHEMA:
        raise Refusal("GATE_VERDICT_MALFORMED")
    graph_sha = verdict.get("graph_sha256")
    if type(graph_sha) is not str or HEX64.fullmatch(graph_sha) is None:
        raise Refusal("GATE_VERDICT_MALFORMED")
    try:
        recomputed = _M02.graph_digest(verdict)
    except (TypeError, ValueError, KeyError, RecursionError) as exc:
        raise Refusal("GATE_VERDICT_MALFORMED") from exc
    if recomputed != graph_sha:
        raise Refusal("GATE_VERDICT_DIGEST_MISMATCH")
    if verdict.get("decision") not in {_M02.COMPLETE, _M02.PARTIAL, _M02.UNKNOWN}:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if verdict.get("truth_status") != _M02.UNKNOWN:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if verdict.get("authority_granted") is not False:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if verdict.get("external_effects") != "NONE":
        raise Refusal("GATE_VERDICT_MALFORMED")
    if type(verdict.get("claims")) is not list or type(verdict.get("edges")) is not list:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if type(verdict.get("unknowns")) is not list or type(verdict.get("sources")) is not list:
        raise Refusal("GATE_VERDICT_MALFORMED")
    if type(verdict.get("project")) is not str or type(verdict.get("base_sha")) is not str:
        raise Refusal("GATE_VERDICT_MALFORMED")
    return verdict


def enforce_gate_allow(verdict):
    """Honor gate denial before any tool-backed claim can be emitted."""
    decision = verdict["decision"]
    if decision == _M02.COMPLETE:
        need(bool(verdict["claims"]), "GATE_VERDICT_MALFORMED")
        return True
    if decision == _M02.UNKNOWN and not verdict["claims"]:
        # No tool-backed claims: the empty brief carries gaps only.
        reasons = {row.get("reason") for row in verdict["unknowns"] if type(row) is dict}
        need(reasons == {"CLAIMS_EMPTY"}, "GATE_DENIED")
        return True
    raise Refusal("GATE_DENIED")


def select_context_budget(budget_samples, ceilings=None):
    """Evaluate the M01 frontier and select rank-1 admissible budget."""
    try:
        report = _M01.evaluate_frontier(budget_samples, ceilings)
    except _M01.FrontierInputError as exc:
        raise Refusal("BUDGET_INPUT_INVALID") from exc
    except (TypeError, ValueError) as exc:
        raise Refusal("BUDGET_INPUT_INVALID") from exc
    if report["status"] != _M01.STATUS_ADMISSIBLE or not report["frontier"]:
        raise Refusal("BUDGET_UNAVAILABLE")
    selected = report["frontier"][0]
    need(type(selected["context_tokens"]) is int and selected["context_tokens"] > 0,
         "BUDGET_INPUT_INVALID")
    return {
        "frontier_status": report["status"],
        "frontier_sha256": report["frontier_sha256"],
        "ceilings": report["ceilings"],
        "counts": report["counts"],
        "selected": selected,
    }


def apply_context_budget(brief, token_budget, request):
    """Truncate brief claims deterministically while preserving citation lineage."""
    need(type(token_budget) is int and not isinstance(token_budget, bool) and token_budget > 0,
         "BUDGET_TOKEN_INVALID")
    need(type(brief) is dict and type(brief.get("claims")) is list, "BRIEF_MALFORMED")
    try:
        topics, threshold = _GMB.parse_request(request)
    except _GMB.Refusal as exc:
        raise Refusal("BRIEF_INPUT_REFUSED") from exc

    kept, omitted, used = [], [], 0
    truncated = False
    for claim in brief["claims"]:
        cost = claim_token_cost(claim)
        if not truncated and used + cost <= token_budget:
            kept.append(claim)
            used += cost
        else:
            truncated = True
            entry = dict(claim)
            entry["reason"] = OMISSION_REASON
            entry["token_cost"] = cost
            omitted.append(entry)

    omitted_topics = {row["topic"] for row in omitted}
    claims_by_topic = {name: [] for name, _, _ in topics}
    for claim in kept:
        if claim.get("topic") in claims_by_topic:
            claims_by_topic[claim["topic"]].append(claim)

    old_gaps = {gap["topic"]: gap for gap in brief["gaps"]}
    coverage, gaps = [], []
    minimum = threshold["min_explicit_sources_per_topic"]
    for name, question, critical in topics:
        rows = claims_by_topic[name]
        explicit = {row["citation"]["receipt_sha256"] for row in rows
                    if row["basis"] == "EXPLICIT"}
        inferred = sum(1 for row in rows if row["basis"] == "INFERRED")
        if len(explicit) >= minimum:
            state = _GMB.COVERED
        elif rows:
            state = _GMB.PARTIAL
        else:
            state = _GMB.ABSENT
        coverage.append({"topic": name, "state": state,
                         "explicit_sources": len(explicit), "inferred_claims": inferred,
                         "accepted_claims": len(rows)})
        if state != _GMB.COVERED:
            old = old_gaps.get(name)
            reasons = list(old["reasons"]) if old else []
            if name in omitted_topics and BUDGET_GAP_REASON not in reasons:
                reasons.append(BUDGET_GAP_REASON)
            if not reasons:
                reasons = [BUDGET_GAP_REASON] if name in omitted_topics else ["NO_EVIDENCE"]
            known = [reason for reason in reasons if reason in _GMB.GAP_ACTIONS]
            action = _GMB.select_action(known) if known else BUDGET_GAP_ACTION
            gaps.append({"topic": name, "question": question, "decision_critical": critical,
                         "priority": "HIGH" if critical else "NORMAL",
                         "reasons": sorted(reasons), "action": action,
                         "options": list(_GMB.OPTIONS)})
    gaps.sort(key=lambda gap: (0 if gap["decision_critical"] else 1, gap["topic"]))

    sources = []
    for source in brief["sources"]:
        sources.append({
            "source": source["source"],
            "tool": source["tool"],
            "receipt_sha256": source["receipt_sha256"],
            "status": source["status"],
            "claims_used": sum(
                1 for claim in kept
                if claim["citation"]["source"] == source["source"]
                and claim["citation"]["receipt_sha256"] == source["receipt_sha256"]
            ),
        })

    critical_ok = all(row["state"] == _GMB.COVERED
                      for row, spec in zip(coverage, topics) if spec[2])
    all_ok = all(row["state"] == _GMB.COVERED for row in coverage)
    met = critical_ok and (all_ok if threshold["all_topics_required"] else True)

    budget_body = {
        "token_budget": token_budget,
        "tokens_used": used,
        "tokens_omitted": sum(row["token_cost"] for row in omitted),
        "truncated": truncated,
        "selection": "DETERMINISTIC_PREFIX",
        "retained_claim_count": len(kept),
        "omitted_claim_count": len(omitted),
        "omitted_claims": omitted,
    }
    updated = {
        "schema": brief["schema"],
        "mission": brief["mission"],
        "sources": sources,
        "claims": kept,
        "coverage": coverage,
        "gaps": gaps,
        "refusals": list(brief["refusals"]),
        "sufficiency": {
            "threshold": {"min_explicit_sources_per_topic": minimum,
                          "all_topics_required": threshold["all_topics_required"]},
            "critical_topics_covered": critical_ok,
            "met": met,
            "decision": "BRIEF_USABLE" if met else "QUESTIONS_REQUIRED_BEFORE_DECISION",
        },
        "limits": list(brief["limits"]) + list(EXTRA_LIMITS),
        "budget": budget_body,
    }
    return updated


def compile_grounded_brief(request, evidence, budget_samples, verdict=None, *,
                           project, base_sha, ceilings=None):
    """Consume gate verdict, enforce budget frontier, return a cited brief or refuse."""
    # 1. Gate verdict must exist and be well-formed before any claim is emitted.
    validate_verdict_structure(verdict)
    enforce_gate_allow(verdict)
    # 2. Compile the reference brief and recompute the exact expected verdict.
    try:
        full_brief = _GMB.compile_brief(request, evidence)
    except _GMB.Refusal as exc:
        raise Refusal("BRIEF_INPUT_REFUSED") from exc
    expected = _evaluate_gate_for_brief(full_brief, project, base_sha)
    validate_verdict_structure(expected)
    enforce_gate_allow(expected)
    if canonical(verdict) != canonical(expected):
        raise Refusal("GATE_VERDICT_MISMATCH")
    # 3. Select deterministic admissible context budget from M01 frontier.
    budget_choice = select_context_budget(budget_samples, ceilings)
    selected = budget_choice["selected"]
    # 4. Truncate deterministically with explicit omitted citation lineage.
    result = apply_context_budget(full_brief, selected["context_tokens"], request)
    result["schema"] = SCHEMA_OUT
    result["judgment_gate"] = {
        "schema": expected["schema"],
        "decision": expected["decision"],
        "graph_sha256": expected["graph_sha256"],
        "project": expected["project"],
        "base_sha": expected["base_sha"],
        "claims_attested": sum(1 for claim in expected["claims"]
                               if claim["provenance_status"] == _M02.ATTESTED),
        "edge_count": len(expected["edges"]),
    }
    result["budget"].update({
        "selected_config_id": selected["config_id"],
        "selected_rank": selected["rank"],
        "frontier_sha256": budget_choice["frontier_sha256"],
        "frontier_status": budget_choice["frontier_status"],
        "ceilings": budget_choice["ceilings"],
        "frontier_counts": budget_choice["counts"],
    })
    result.pop("brief_sha256", None)
    result["brief_sha256"] = digest(canonical(result).encode("utf-8"))
    # Fail closed if an unrepresentable value slipped into the result.
    canonical(result)
    return result


def compile_grounded_brief_with_gate(request, evidence, budget_samples, *,
                                     project, base_sha, ceilings=None):
    """Convenience pipeline: compute the M02 verdict then compile the brief."""
    verdict = build_judgment_gate_verdict(request, evidence, project=project, base_sha=base_sha)
    return compile_grounded_brief(request, evidence, budget_samples, verdict,
                                  project=project, base_sha=base_sha, ceilings=ceilings)


def main(argv=None, *, source=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        need(type(raw) is bytes and 0 < len(raw) <= MAX_ENVELOPE, "ENVELOPE_INVALID")
        envelope = json.loads(raw.decode("utf-8"))
        need(type(envelope) is dict, "ENVELOPE_INVALID")
        required = {"request", "evidence", "budget_samples", "project", "base_sha"}
        optional = {"verdict", "ceilings"}
        keys = set(envelope)
        need(required <= keys and keys <= required | optional, "ENVELOPE_INVALID")
        result = compile_grounded_brief(
            envelope["request"], envelope["evidence"], envelope["budget_samples"],
            envelope.get("verdict"), project=envelope["project"],
            base_sha=envelope["base_sha"], ceilings=envelope.get("ceilings"),
        )
    except (Refusal, ValueError, UnicodeError, TypeError, KeyError,
            RecursionError, OSError) as exc:
        code = exc.code if isinstance(exc, Refusal) else "ENVELOPE_INVALID"
        print(f"Grounded brief refused ({code}): no result emitted.", file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
