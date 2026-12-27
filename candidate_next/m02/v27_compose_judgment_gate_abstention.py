"""End-to-end judgment gate composing abstention, correction and provenance.

This module wires the existing M02 gate components into one auditable path:

1. the adaptive abstention rubric (``v27_adaptive_abstention_rubric``) judges
   the candidate answer and yields ``ANSWER``, ``QUALIFIED_ANSWER`` or
   ``ABSTAIN``;
2. the external correction verifier (``v27_external_correction_verifier``)
   checks the writer's correction record against the attestation registry and
   yields ``RECORD_VERIFIED`` or ``RECORD_REJECTED``;
3. an optional claim provenance graph (``v28_w7_judgment_gate``) binds the
   claims to current source pins and is re-digested here, never trusted blindly.

Fail-closed composition rules, in fixed order:

* a missing correction input never yields an affirmative verdict
  (``CORRECTION_EVIDENCE_MISSING``);
* a verifier refusal (structural :class:`InvalidRecord`) is recorded as
  ``ADMISSION_REFUSED`` and blocks any affirmative verdict;
* a verified report over zero factual claims backs nothing
  (``CORRECTION_EVIDENCE_EMPTY``);
* verifier disagreement (rejection or refusal while the rubric proposed an
  affirmative verdict) forces ``ABSTAIN`` with ``VERIFIER_DISAGREEMENT``; the
  gate never silently selects a verdict;
* a provenance graph whose recomputed digest differs from its stated digest,
  whose ``truth_status`` overclaims beyond ``UNKNOWN``, whose decision is
  invalid or ``UNKNOWN``, or whose content cannot be canonicalized forces
  ``ABSTAIN``;
* a ``PARTIAL`` provenance graph downgrades ``ANSWER`` to ``QUALIFIED_ANSWER``
  and never upgrades anything.

The result is exactly one JSON-serializable verdict dict carrying a source
reference (module path, entrypoint and canonical SHA-256 digests) for every
gate input, plus a self-referential ``verdict_sha256``.  Pure stdlib: no I/O,
no network, no wall clock, no model call, no authority grant, no production
mutation.  A verdict is gate evidence, not a product qualification.
"""

from __future__ import annotations

import pathlib
import sys

try:  # repository-root import (package layout)
    from candidate_next.m02 import v27_adaptive_abstention_rubric as _rubric
    from candidate_next.m02 import v27_external_correction_verifier as _verifier
    from candidate_next.m02 import v28_w7_judgment_gate as _provenance
except ImportError:  # sibling layout (test discovery inserts this directory)
    _here = str(pathlib.Path(__file__).resolve().parent)
    _root = str(pathlib.Path(__file__).resolve().parents[2])
    for _entry in (_here, _root):
        if _entry not in sys.path:
            sys.path.insert(0, _entry)
    import v27_adaptive_abstention_rubric as _rubric
    import v27_external_correction_verifier as _verifier
    import v28_w7_judgment_gate as _provenance

ENVELOPE_SCHEMA = "JARVIS-M02-V27-COMPOSE-JUDGMENT-GATE-ABSTENTION/1"
VERDICT_SCHEMA = "JARVIS-M02-V27-COMPOSE-JUDGMENT-GATE-VERDICT/1"

ANSWER = _rubric.ANSWER
QUALIFIED_ANSWER = _rubric.QUALIFIED_ANSWER
ABSTAIN = _rubric.ABSTAIN
AFFIRMATIVE_VERDICTS = frozenset((ANSWER, QUALIFIED_ANSWER))

RUBRIC_MODULE = "candidate_next/m02/v27_adaptive_abstention_rubric.py"
RUBRIC_ENTRYPOINT = "evaluate_candidate_answer"
VERIFIER_MODULE = "candidate_next/m02/v27_external_correction_verifier.py"
VERIFIER_ENTRYPOINT = "verify"
PROVENANCE_MODULE = "candidate_next/m02/v28_w7_judgment_gate.py"
PROVENANCE_ENTRYPOINT = "build_claim_provenance_graph"

STATUS_ABSENT = "ABSENT"
STATUS_REFUSED = "ADMISSION_REFUSED"

PROVENANCE_ABSENT = "ABSENT"
PROVENANCE_OK = "OK"
PROVENANCE_PARTIAL = "PARTIAL"
PROVENANCE_UNKNOWN_DECISION = "DECISION_UNKNOWN"
PROVENANCE_MISMATCH = "DIGEST_MISMATCH"
PROVENANCE_UNDIGESTIBLE = "UNDIGESTIBLE"
PROVENANCE_TRUTH_OVERCLAIM = "TRUTH_OVERCLAIM"
PROVENANCE_DECISION_INVALID = "DECISION_INVALID"

_BLOCKING_PROVENANCE_STATES = frozenset(
    (
        PROVENANCE_UNKNOWN_DECISION,
        PROVENANCE_MISMATCH,
        PROVENANCE_UNDIGESTIBLE,
        PROVENANCE_TRUTH_OVERCLAIM,
        PROVENANCE_DECISION_INVALID,
    )
)

_ENVELOPE_KEYS = frozenset(
    {"schema", "candidate", "thresholds", "correction", "provenance"}
)
_CORRECTION_KEYS = frozenset({"record", "registry"})

LIMITS = (
    "ABSTAIN is recorded whenever a gate input is absent, refuses, rejects or disagrees.",
    "Digests bind caller-declared inputs and reports; no source content is retrieved.",
    "A verdict is an auditable gate record, not a product or model qualification.",
)


class JudgmentCompositionRefusal(ValueError):
    """Contract-level envelope refusal with a machine-readable code/path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise JudgmentCompositionRefusal(code, path)


def _exact_keys(
    value: object, required: frozenset, code_prefix: str, path: str
) -> dict:
    _need(type(value) is dict, f"{code_prefix}_SHAPE_INVALID", path)
    keys = set(value)
    _need(required <= keys, f"{code_prefix}_FIELDS_MISSING", path)
    _need(keys == required, f"{code_prefix}_FIELDS_UNEXPECTED", path)
    return value


def _digest(value: object, code: str, path: str) -> str:
    """Canonical SHA-256 via the provenance gate's own strict JSON encoder."""

    try:
        return _provenance.provenance_digest(value)
    except (TypeError, ValueError) as exc:
        raise JudgmentCompositionRefusal(code, path) from exc


def _tagged(kind: str, **body: object) -> dict:
    return {"schema": ENVELOPE_SCHEMA, "kind": kind, **body}


def _candidate_body(candidate) -> dict:
    return {
        "text": candidate.text,
        "confidence": candidate.confidence,
        "evidence_coverage": candidate.evidence_coverage,
        "evidence": [
            {
                "source_id": item.source_id,
                "status": item.status,
                "critical": item.critical,
                "contradicts": item.contradicts,
                "supports_answer": item.supports_answer,
            }
            for item in candidate.evidence
        ],
    }


def _thresholds_body(thresholds) -> dict:
    return {
        "answer_confidence": thresholds.answer_confidence,
        "qualified_confidence": thresholds.qualified_confidence,
        "answer_coverage": thresholds.answer_coverage,
        "qualified_coverage": thresholds.qualified_coverage,
    }


def _parse_candidate(value: object) -> "_rubric.CandidateAnswer":
    _need(
        isinstance(value, _rubric.CandidateAnswer),
        "CANDIDATE_TYPE_INVALID",
        "envelope.candidate",
    )
    return value


def _parse_thresholds(value: object):
    if value is None:
        return _rubric.DEFAULT_THRESHOLDS
    _need(
        isinstance(value, _rubric.RubricThresholds),
        "THRESHOLDS_TYPE_INVALID",
        "envelope.thresholds",
    )
    return value


def _parse_correction(value: object):
    if value is None:
        return None
    return _exact_keys(value, _CORRECTION_KEYS, "CORRECTION", "envelope.correction")


def _parse_provenance(value: object):
    if value is None:
        return None
    _need(type(value) is dict, "PROVENANCE_SHAPE_INVALID", "envelope.provenance")
    return value


def _compose_rubric(candidate, thresholds, reasons):
    """Run the adaptive abstention rubric and bind its input and decision."""

    input_sha256 = _digest(
        _tagged(
            "rubric_input",
            candidate=_candidate_body(candidate),
            thresholds=_thresholds_body(thresholds),
        ),
        "RUBRIC_INPUT_NOT_CANONICAL",
        "envelope.candidate",
    )
    decision = _rubric.evaluate_candidate_answer(candidate, thresholds=thresholds)
    decision_body = decision.as_dict()
    for reason in decision.reasons:
        reasons.append(f"RUBRIC:{reason}")
    reference = {
        "module": RUBRIC_MODULE,
        "entrypoint": RUBRIC_ENTRYPOINT,
        "present": True,
        "input_sha256": input_sha256,
        "decision_sha256": _digest(
            _tagged("rubric_decision", decision=decision_body),
            "RUBRIC_DECISION_NOT_CANONICAL",
            "envelope.candidate",
        ),
    }
    return decision, decision_body, reference


def _compose_verifier(correction, rubric_answered, reasons):
    """Run the external correction verifier; never raise past this boundary."""

    if correction is None:
        reasons.append("CORRECTION_EVIDENCE_MISSING")
        reference = {
            "module": VERIFIER_MODULE,
            "entrypoint": VERIFIER_ENTRYPOINT,
            "present": False,
            "record": None,
            "status": STATUS_ABSENT,
            "input_sha256": None,
            "report_sha256": None,
            "defect_codes": [],
            "verified_citations": [],
        }
        return False, {"status": STATUS_ABSENT}, reference

    record = correction["record"]
    registry = correction["registry"]
    record_id = record.get("record") if type(record) is dict else None
    if not isinstance(record_id, str):
        record_id = None
    input_sha256 = _digest(
        _tagged("correction_input", record=record, registry=registry),
        "CORRECTION_NOT_CANONICAL",
        "envelope.correction",
    )

    try:
        report = _verifier.verify(record, registry)
    except _verifier.InvalidRecord as exc:
        reasons.append(f"VERIFIER_REFUSED:{exc.reason}")
        if rubric_answered:
            reasons.append("VERIFIER_DISAGREEMENT")
        reference = {
            "module": VERIFIER_MODULE,
            "entrypoint": VERIFIER_ENTRYPOINT,
            "present": True,
            "record": record_id,
            "status": STATUS_REFUSED,
            "input_sha256": input_sha256,
            "report_sha256": _digest(
                _tagged(
                    "verifier_report",
                    report={"status": STATUS_REFUSED, "reason": exc.reason},
                ),
                "VERIFIER_REPORT_NOT_CANONICAL",
                "envelope.correction",
            ),
            "defect_codes": [],
            "verified_citations": [],
        }
        refused = {"status": STATUS_REFUSED, "reason": exc.reason}
        return False, refused, reference

    status = report["status"]
    defect_codes = sorted({defect["code"] for defect in report["defects"]})
    backs_verdict = status == _verifier.VERIFIED and report["factual_claims"] > 0
    if status == _verifier.VERIFIED and report["factual_claims"] == 0:
        reasons.append("CORRECTION_EVIDENCE_EMPTY")
    elif status == _verifier.REJECTED and rubric_answered:
        reasons.append("VERIFIER_DISAGREEMENT")
    for code in defect_codes:
        reasons.append(f"VERIFIER_DEFECT:{code}")

    reference = {
        "module": VERIFIER_MODULE,
        "entrypoint": VERIFIER_ENTRYPOINT,
        "present": True,
        "record": record_id,
        "status": status,
        "input_sha256": input_sha256,
        "report_sha256": _digest(
            _tagged("verifier_report", report=report),
            "VERIFIER_REPORT_NOT_CANONICAL",
            "envelope.correction",
        ),
        "defect_codes": defect_codes,
        "verified_citations": list(report["verified_citations"]),
    }
    return backs_verdict, report, reference


def _compose_provenance(graph, reasons):
    """Re-digest an optional provenance graph; tampering never passes silently."""

    if graph is None:
        reference = {
            "module": PROVENANCE_MODULE,
            "entrypoint": PROVENANCE_ENTRYPOINT,
            "present": False,
            "state": PROVENANCE_ABSENT,
            "stated_sha256": None,
            "recomputed_sha256": None,
            "decision": None,
        }
        return False, False, reference

    stated = graph.get("graph_sha256")
    if not isinstance(stated, str):
        stated = None
    try:
        recomputed = _provenance.graph_digest(graph)
    except (TypeError, ValueError, _provenance.ProvenanceRefusal):
        reasons.append("PROVENANCE_UNDIGESTIBLE")
        state = PROVENANCE_UNDIGESTIBLE
        recomputed = None
        decision = None
    else:
        decision = graph.get("decision")
        if stated != recomputed:
            reasons.append("PROVENANCE_DIGEST_MISMATCH")
            state = PROVENANCE_MISMATCH
        elif graph.get("truth_status") != _provenance.UNKNOWN:
            reasons.append("PROVENANCE_TRUTH_OVERCLAIM")
            state = PROVENANCE_TRUTH_OVERCLAIM
        elif decision not in (_provenance.COMPLETE, _provenance.PARTIAL, _provenance.UNKNOWN):
            reasons.append("PROVENANCE_DECISION_INVALID")
            state = PROVENANCE_DECISION_INVALID
        elif decision == _provenance.UNKNOWN:
            reasons.append("PROVENANCE_DECISION_UNKNOWN")
            state = PROVENANCE_UNKNOWN_DECISION
        elif decision == _provenance.PARTIAL:
            reasons.append("PROVENANCE_PARTIAL_EVIDENCE")
            state = PROVENANCE_PARTIAL
        else:
            state = PROVENANCE_OK

    blocking = state in _BLOCKING_PROVENANCE_STATES
    reference = {
        "module": PROVENANCE_MODULE,
        "entrypoint": PROVENANCE_ENTRYPOINT,
        "present": True,
        "state": state,
        "stated_sha256": stated,
        "recomputed_sha256": recomputed,
        "decision": decision if isinstance(decision, str) else None,
    }
    return blocking, state == PROVENANCE_PARTIAL, reference


def compose_judgment(envelope: object) -> dict:
    """Return one auditable verdict dict, or raise :class:`JudgmentCompositionRefusal`.

    Required envelope keys are ``schema``, ``candidate``, ``thresholds``,
    ``correction`` and ``provenance``.  ``thresholds`` and ``provenance`` accept
    ``None``; ``correction`` accepts ``None`` only to record, fail-closed, that
    no correction evidence exists.  Malformed envelope shapes raise; every
    content-level absence, refusal, rejection or disagreement is instead
    recorded inside an explicit ``ABSTAIN`` verdict so that no gate input is
    ever silently dropped.  Inputs are never mutated.
    """

    request = _exact_keys(envelope, _ENVELOPE_KEYS, "ENVELOPE", "envelope")
    _need(request["schema"] == ENVELOPE_SCHEMA, "SCHEMA_MISMATCH", "envelope.schema")
    candidate = _parse_candidate(request["candidate"])
    thresholds = _parse_thresholds(request["thresholds"])
    correction = _parse_correction(request["correction"])
    provenance_graph = _parse_provenance(request["provenance"])

    reasons: list = []
    decision, decision_body, rubric_ref = _compose_rubric(
        candidate, thresholds, reasons
    )
    correction_ok, report, verifier_ref = _compose_verifier(
        correction, decision.answered, reasons
    )
    provenance_blocks, provenance_partial, provenance_ref = _compose_provenance(
        provenance_graph, reasons
    )

    if decision.abstained or not correction_ok or provenance_blocks:
        verdict = ABSTAIN
    else:
        verdict = decision.verdict
        if verdict == ANSWER and provenance_partial:
            verdict = QUALIFIED_ANSWER

    result = {
        "schema": VERDICT_SCHEMA,
        "verdict": verdict,
        "affirmative": verdict in AFFIRMATIVE_VERDICTS,
        "reasons": reasons,
        "source_references": {
            "adaptive_abstention_rubric": rubric_ref,
            "external_correction_verifier": verifier_ref,
            "claim_provenance_gate": provenance_ref,
        },
        "rubric_decision": decision_body,
        "verifier_report": report,
        "limits": list(LIMITS),
        "authority_granted": False,
        "external_effects": "NONE",
    }
    result["verdict_sha256"] = _digest(
        {key: value for key, value in result.items() if key != "verdict_sha256"},
        "VERDICT_NOT_CANONICAL",
        "verdict",
    )
    return result


def verdict_digest(verdict: object) -> str:
    """Recompute a verdict digest, excluding only its top-level self-reference."""

    _need(type(verdict) is dict, "VERDICT_SHAPE_INVALID", "verdict")
    body = {key: value for key, value in verdict.items() if key != "verdict_sha256"}
    return _digest(body, "VERDICT_NOT_CANONICAL", "verdict")


def encode_verdict(verdict: object) -> str:
    """Encode an already composed verdict as deterministic strict JSON."""

    try:
        return _provenance.canonical_json(verdict)
    except (TypeError, ValueError) as exc:
        raise JudgmentCompositionRefusal("VERDICT_NOT_CANONICAL", "verdict") from exc


# Short integration aliases; all use the same strict composition and form.
compose_gate_verdict = compose_judgment
compose_verdict = compose_judgment

__all__ = [
    "ABSTAIN",
    "AFFIRMATIVE_VERDICTS",
    "ANSWER",
    "ENVELOPE_SCHEMA",
    "JudgmentCompositionRefusal",
    "LIMITS",
    "PROVENANCE_ENTRYPOINT",
    "PROVENANCE_MODULE",
    "QUALIFIED_ANSWER",
    "RUBRIC_ENTRYPOINT",
    "RUBRIC_MODULE",
    "STATUS_ABSENT",
    "STATUS_REFUSED",
    "VERIFIER_ENTRYPOINT",
    "VERIFIER_MODULE",
    "VERDICT_SCHEMA",
    "compose_gate_verdict",
    "compose_judgment",
    "compose_verdict",
    "encode_verdict",
    "verdict_digest",
]
