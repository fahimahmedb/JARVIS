"""Deterministic routing of correction candidates through judgment and abstention.

This pipeline connects three existing M02 components in one fixed, fail-closed
decision trace per candidate:

  1. ``correction_verification``  -> ``v27_external_correction_verifier.verify``
     checks every factual claim of a writer correction against the attestation
     registry and flags defects (stale revisions, fabricated digests, missing
     citations, circular self-review).
  2. ``provenance_judgment_gate`` -> ``v28_w7_judgment_gate.build_claim_provenance_graph``
     binds declared evidence to current source pins; a stale pin is an active
     refusal, not a silent pass.
  3. ``abstention_rubric``        -> ``v27_adaptive_abstention_rubric.evaluate_candidate_answer``
     decides answer / qualified answer / abstain from caller-declared support.

Every candidate declares all four inputs explicitly (``correction``,
``registry``, ``provenance``, ``answer``); an unavailable stage is written as
an explicit ``null`` and yields an explicit abstention reason, never a silent
pass.  Stage statuses are ``PASS``, ``ABSTAIN`` or ``REJECT`` and the final
per-candidate outcome is exactly one of ``accept``, ``abstain`` or ``reject``
under the rule: any ``REJECT`` stage yields ``reject``; otherwise any
``ABSTAIN`` stage yields ``abstain``; otherwise ``accept``.  Stale or
defective correction evidence therefore always blocks acceptance, while a
missing verifier or rubric input produces an explicit abstention.

Each result carries the ordered decision trace, the gathered source
references (verified citations, pinned provenance sources and rubric evidence
source ids) and a SHA-256 digest over the canonical body, so the trace is
reproducible independent of input ordering.  Pure standard library, no I/O,
network, model call, wall clock, randomness or authority grant.  An ``accept``
outcome records consistent declared metadata only; it is not a factual truth
verdict and not a product or model qualification.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import sys

_MODULE_DIR = str(pathlib.Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

try:  # canonical package import from the repository root
    from candidate_next.m02 import (
        v27_adaptive_abstention_rubric as _rubric,
        v27_external_correction_verifier as _verifier,
        v28_w7_judgment_gate as _gate,
    )
except ImportError:  # flat scratch checkout without the repository root
    import v27_adaptive_abstention_rubric as _rubric
    import v27_external_correction_verifier as _verifier
    import v28_w7_judgment_gate as _gate

BATCH_SCHEMA = "JARVIS-M02-V27-JUDGMENT-CORRECTION-ABSTENTION-PIPELINE/1"
REPORT_SCHEMA = "JARVIS-M02-V27-JUDGMENT-CORRECTION-ABSTENTION-PIPELINE-REPORT/1"

MAX_CANDIDATES = 32

STAGE_VERIFIER = "correction_verification"
STAGE_GATE = "provenance_judgment_gate"
STAGE_RUBRIC = "abstention_rubric"
STAGE_ORDER = (STAGE_VERIFIER, STAGE_GATE, STAGE_RUBRIC)

STATUS_PASS = "PASS"
STATUS_ABSTAIN = "ABSTAIN"
STATUS_REJECT = "REJECT"

OUTCOME_ACCEPT = "accept"
OUTCOME_ABSTAIN = "abstain"
OUTCOME_REJECT = "reject"
OUTCOMES = (OUTCOME_ACCEPT, OUTCOME_ABSTAIN, OUTCOME_REJECT)

RULE_ACCEPT = "ACCEPT_ALL_STAGES: verifier, judgment gate and rubric all passed"
RULE_ABSTAIN = "ABSTAIN_DOMINATES: no stage rejected and at least one lacked admissible evidence"
RULE_REJECT = "REJECT_DOMINATES: at least one stage refused the candidate evidence"

RUBRIC_ANSWER = _rubric.ANSWER
RUBRIC_QUALIFIED_ANSWER = _rubric.QUALIFIED_ANSWER
RUBRIC_ABSTAIN = _rubric.ABSTAIN
EVIDENCE_CURRENT = _rubric.CURRENT
EVIDENCE_STALE = _rubric.STALE
EVIDENCE_CONFLICTING = _rubric.CONFLICTING
EVIDENCE_INACCESSIBLE = _rubric.INACCESSIBLE
EVIDENCE_EXPIRED = _rubric.EXPIRED
EVIDENCE_MISSING = _rubric.MISSING
GATE_INPUT_SCHEMA = _gate.INPUT_SCHEMA
GATE_COMPLETE = _gate.COMPLETE
GATE_PARTIAL = _gate.PARTIAL
GATE_UNKNOWN = _gate.UNKNOWN

CRITICAL_CONTRADICTION = "CRITICAL_SOURCE_CONTRADICTION"

# Gate refusals that actively contradict the current source registry (stale
# pins) block acceptance as a reject; every other gate refusal means the
# provenance simply cannot be admitted and degrades to an explicit abstention.
_STALE_GATE_CODES = frozenset({"STALE_BASE_SHA_PIN", "STALE_SOURCE_SHA_PIN"})

_LIMITS = (
    "accept binds a candidate to passed metadata from the three components; it "
    "does not establish factual truth and is not a product qualification.",
    "No I/O, network, model call, wall clock or randomness; only caller-declared "
    "records, digests and thresholds are routed.",
    "abstain records absent or insufficient evidence and reject records defective "
    "evidence; neither grants authority or triggers any external effect.",
)

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")

_BATCH_KEYS = frozenset({"schema", "candidates"})
_CANDIDATE_KEYS = frozenset({"candidate_id", "correction", "registry", "provenance", "answer"})
_ANSWER_REQUIRED_KEYS = frozenset({"text", "confidence", "evidence_coverage"})
_ANSWER_KEYS = _ANSWER_REQUIRED_KEYS | frozenset({"evidence"})
_EVIDENCE_KEYS = frozenset(
    {"source_id", "status", "critical", "contradicts", "supports_answer"}
)


class PipelineRefusal(ValueError):
    """Fail-closed batch admission error with a machine-readable code/path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise PipelineRefusal(code, path)


def canonical_json(value: object) -> str:
    """Strict canonical JSON (sorted keys, compact separators, no NaN)."""

    return _gate.canonical_json(value)


def _sha256_of(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _body(value: dict, digest_key: str) -> dict:
    return {key: item for key, item in value.items() if key != digest_key}


def pipeline_digest(report: object) -> str:
    """Recompute a report digest, excluding only its self-reference field."""

    _need(type(report) is dict, "REPORT_SHAPE_INVALID", "report")
    return _sha256_of(_body(report, "report_sha256"))


def result_digest(result: object) -> str:
    """Recompute a per-candidate result digest for trace verification."""

    _need(type(result) is dict, "RESULT_SHAPE_INVALID", "result")
    return _sha256_of(_body(result, "result_sha256"))


def _stage(name: str, status: str, reasons: list[str], detail: dict) -> dict:
    return {"stage": name, "status": status, "reasons": list(reasons), "detail": detail}


def _run_verifier_stage(correction: object, registry: object) -> dict:
    if correction is None and registry is None:
        return _stage(STAGE_VERIFIER, STATUS_ABSTAIN, ["VERIFIER_EVIDENCE_ABSENT"],
                      _verifier_detail(0, 0, [], []))
    if correction is None or registry is None:
        return _stage(STAGE_VERIFIER, STATUS_ABSTAIN, ["VERIFIER_EVIDENCE_INCOMPLETE"],
                      _verifier_detail(0, 0, [], []))
    try:
        report = _verifier.verify(correction, registry)
    except _verifier.InvalidRecord as exc:
        return _stage(STAGE_VERIFIER, STATUS_REJECT,
                      [f"VERIFIER_STRUCTURAL_REFUSAL:{exc.reason}"],
                      _verifier_detail(0, 0, [], []))
    codes = sorted({defect["code"] for defect in report["defects"]})
    verified_ids = set(report["verified_citations"])
    references = sorted(
        {
            (citation["source"], citation["revision"])
            for citation in correction["citations"]
            if citation["id"] in verified_ids
        },
    )
    refs = [{"source": source, "revision": revision} for source, revision in references]
    detail = _verifier_detail(
        report["factual_claims"], report["cited_factual_claims"], codes, refs
    )
    if report["status"] == _verifier.VERIFIED:
        return _stage(STAGE_VERIFIER, STATUS_PASS, [], detail)
    return _stage(
        STAGE_VERIFIER,
        STATUS_REJECT,
        [f"VERIFIER_DEFECT:{code}" for code in codes],
        detail,
    )


def _verifier_detail(factual: int, cited: int, codes: list[str], refs: list[dict]) -> dict:
    return {
        "factual_claims": factual,
        "cited_factual_claims": cited,
        "defect_codes": list(codes),
        "refs": refs,
    }


def _run_gate_stage(provenance: object) -> dict:
    if provenance is None:
        return _stage(STAGE_GATE, STATUS_ABSTAIN, ["GATE_EVIDENCE_ABSENT"],
                      _gate_detail(None, None, []))
    try:
        graph = _gate.build_claim_provenance_graph(provenance)
    except _gate.ProvenanceRefusal as exc:
        if exc.code in _STALE_GATE_CODES:
            return _stage(STAGE_GATE, STATUS_REJECT, [f"GATE_STALE_PIN:{exc.code}"],
                          _gate_detail(None, None, []))
        return _stage(STAGE_GATE, STATUS_ABSTAIN, [f"GATE_REFUSED:{exc.code}"],
                      _gate_detail(None, None, []))
    references = sorted({(source["source"], source["sha256"]) for source in graph["sources"]})
    refs = [{"source": source, "sha256": sha} for source, sha in references]
    detail = _gate_detail(graph["decision"], graph["graph_sha256"], refs)
    if graph["decision"] == GATE_COMPLETE:
        return _stage(STAGE_GATE, STATUS_PASS, [], detail)
    if graph["decision"] == GATE_PARTIAL:
        return _stage(STAGE_GATE, STATUS_ABSTAIN, ["GATE_PARTIAL_ATTESTATION"], detail)
    return _stage(STAGE_GATE, STATUS_ABSTAIN, ["GATE_CLAIMS_UNATTESTED"], detail)


def _gate_detail(decision: object, graph_sha256: object, refs: list[dict]) -> dict:
    return {"decision": decision, "graph_sha256": graph_sha256, "refs": refs}


def _run_rubric_stage(answer: object) -> dict:
    if answer is None:
        return _stage(STAGE_RUBRIC, STATUS_ABSTAIN, ["RUBRIC_EVIDENCE_ABSENT"],
                      _rubric_detail(None, []))
    items: list = []
    try:
        if type(answer) is not dict:
            raise ValueError("answer must be an object")
        keys = set(answer)
        if not _ANSWER_REQUIRED_KEYS <= keys or not keys <= _ANSWER_KEYS:
            raise ValueError("answer keys must be text, confidence, evidence_coverage, evidence?")
        raw_items = answer["evidence"] if "evidence" in answer else ()
        if raw_items is None:
            raw_items = ()
        if type(raw_items) is not list:
            raise ValueError("evidence must be a list of objects")
        for raw in raw_items:
            if type(raw) is not dict or "source_id" not in raw or not set(raw) <= _EVIDENCE_KEYS:
                raise ValueError("evidence entry keys invalid")
            items.append(_rubric.EvidenceItem(**raw))
        candidate = _rubric.CandidateAnswer(
            text=answer["text"],
            confidence=answer["confidence"],
            evidence_coverage=answer["evidence_coverage"],
            evidence=tuple(items),
        )
        decision = _rubric.evaluate_candidate_answer(candidate)
    except (TypeError, ValueError) as exc:
        detail = _rubric_detail(None, [item.source_id for item in items])
        detail["error_type"] = type(exc).__name__
        return _stage(STAGE_RUBRIC, STATUS_REJECT, ["RUBRIC_INPUT_INVALID"], detail)
    reasons = list(decision.reasons)
    detail = _rubric_detail(
        decision.verdict, sorted(item.source_id for item in items)
    )
    detail["confidence"] = float(decision.confidence)
    detail["evidence_coverage"] = float(decision.evidence_coverage)
    if decision.verdict == RUBRIC_ABSTAIN:
        if CRITICAL_CONTRADICTION in reasons:
            return _stage(STAGE_RUBRIC, STATUS_REJECT,
                          ["RUBRIC_CRITICAL_CONTRADICTION"] + reasons, detail)
        return _stage(STAGE_RUBRIC, STATUS_ABSTAIN, reasons or ["RUBRIC_ABSTAINED"], detail)
    return _stage(STAGE_RUBRIC, STATUS_PASS, reasons, detail)


def _rubric_detail(verdict: object, refs: list[str]) -> dict:
    return {"verdict": verdict, "refs": refs}


def _route_candidate(candidate: dict) -> dict:
    trace = [
        _run_verifier_stage(candidate["correction"], candidate["registry"]),
        _run_gate_stage(candidate["provenance"]),
        _run_rubric_stage(candidate["answer"]),
    ]
    rejected = [entry["stage"] for entry in trace if entry["status"] == STATUS_REJECT]
    abstained = [entry["stage"] for entry in trace if entry["status"] == STATUS_ABSTAIN]
    if rejected:
        outcome, blocking, rule = OUTCOME_REJECT, rejected, RULE_REJECT
    elif abstained:
        outcome, blocking, rule = OUTCOME_ABSTAIN, abstained, RULE_ABSTAIN
    else:
        outcome, blocking, rule = OUTCOME_ACCEPT, [], RULE_ACCEPT

    result = {
        "schema": BATCH_SCHEMA,
        "candidate_id": candidate["candidate_id"],
        "outcome": outcome,
        "decision_rule": rule,
        "blocking_stages": blocking,
        "trace": trace,
        "source_references": {
            "correction_citations": trace[0]["detail"]["refs"],
            "provenance_sources": trace[1]["detail"]["refs"],
            "rubric_evidence": trace[2]["detail"]["refs"],
        },
        "authority_granted": False,
        "external_effects": "NONE",
    }
    result["result_sha256"] = _sha256_of(result)
    return result


def run_pipeline(batch: object) -> dict:
    """Route a batch of correction candidates, or refuse it fail-closed.

    The batch envelope carries exactly ``schema`` and ``candidates``.  Every
    candidate carries exactly ``candidate_id``, ``correction``, ``registry``,
    ``provenance`` and ``answer``; stages that the caller cannot supply must be
    explicit ``null`` values so that abstention is always deliberate.  Results
    are ordered by candidate id, so the report does not depend on input order.
    """

    _need(type(batch) is dict, "BATCH_SHAPE_INVALID", "batch")
    keys = set(batch)
    _need(_BATCH_KEYS <= keys, "BATCH_FIELDS_MISSING", "batch")
    _need(keys == _BATCH_KEYS, "BATCH_FIELDS_UNEXPECTED", "batch")
    _need(batch["schema"] == BATCH_SCHEMA, "BATCH_SCHEMA_MISMATCH", "batch.schema")
    candidates = batch["candidates"]
    _need(type(candidates) is list, "BATCH_CANDIDATES_INVALID", "batch.candidates")
    _need(len(candidates) <= MAX_CANDIDATES, "TOO_MANY_CANDIDATES", "batch.candidates")

    results = []
    seen: set[str] = set()
    for index, candidate in enumerate(candidates):
        path = f"batch.candidates[{index}]"
        _need(type(candidate) is dict, "CANDIDATE_SHAPE_INVALID", path)
        candidate_keys = set(candidate)
        _need(_CANDIDATE_KEYS <= candidate_keys, "CANDIDATE_FIELDS_MISSING", path)
        _need(candidate_keys == _CANDIDATE_KEYS, "CANDIDATE_FIELDS_UNEXPECTED", path)
        candidate_id = candidate["candidate_id"]
        _need(
            type(candidate_id) is str and _REF.fullmatch(candidate_id) is not None,
            "CANDIDATE_ID_INVALID",
            f"{path}.candidate_id",
        )
        _need(candidate_id not in seen, "DUPLICATE_CANDIDATE_ID", f"{path}.candidate_id")
        seen.add(candidate_id)
        results.append(_route_candidate(candidate))

    results.sort(key=lambda result: result["candidate_id"])
    summary = {outcome: 0 for outcome in OUTCOMES}
    for result in results:
        summary[result["outcome"]] += 1

    report = {
        "schema": REPORT_SCHEMA,
        "candidate_count": len(results),
        "summary": summary,
        "results": results,
        "limits": list(_LIMITS),
        "authority_granted": False,
        "external_effects": "NONE",
    }
    report["report_sha256"] = pipeline_digest(report)
    return report


# Concise integration aliases for the routing entry point.
run_correction_pipeline = run_pipeline
route_correction_candidates = run_pipeline

__all__ = [
    "BATCH_SCHEMA",
    "CRITICAL_CONTRADICTION",
    "EVIDENCE_CONFLICTING",
    "EVIDENCE_CURRENT",
    "EVIDENCE_EXPIRED",
    "EVIDENCE_INACCESSIBLE",
    "EVIDENCE_MISSING",
    "EVIDENCE_STALE",
    "GATE_COMPLETE",
    "GATE_INPUT_SCHEMA",
    "GATE_PARTIAL",
    "GATE_UNKNOWN",
    "MAX_CANDIDATES",
    "OUTCOME_ABSTAIN",
    "OUTCOME_ACCEPT",
    "OUTCOME_REJECT",
    "OUTCOMES",
    "PipelineRefusal",
    "REPORT_SCHEMA",
    "RUBRIC_ABSTAIN",
    "RUBRIC_ANSWER",
    "RUBRIC_QUALIFIED_ANSWER",
    "RULE_ABSTAIN",
    "RULE_ACCEPT",
    "RULE_REJECT",
    "STAGE_GATE",
    "STAGE_ORDER",
    "STAGE_RUBRIC",
    "STAGE_VERIFIER",
    "STATUS_ABSTAIN",
    "STATUS_PASS",
    "STATUS_REJECT",
    "canonical_json",
    "pipeline_digest",
    "result_digest",
    "route_correction_candidates",
    "run_correction_pipeline",
    "run_pipeline",
]
