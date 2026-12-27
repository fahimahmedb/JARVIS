"""Composed judgment gate: provenance + abstention rubric + correction verifier.

This pure adapter wires four existing V27/V28 components into one deterministic
decision path for F03/F04:

* ``v28_w7_judgment_gate`` builds the claim provenance graph from declared
  claims, evidence references and current source pins;
* ``v27_adaptive_abstention_rubric`` turns candidate answer support features
  into ``ANSWER`` / ``QUALIFIED_ANSWER`` / fail-closed ``ABSTAIN``;
* ``v27_external_correction_verifier`` checks a caller-supplied external
  correction record against an attestation registry;
* ``v27_schema_boundary_idempotency_f12`` supplies strict JSON transport and
  size/depth boundary checks.

Gate rules are fail-closed and order independent:

* Transport, schema, size/depth or provenance-admission failures produce an
  explicit ``FAIL_CLOSED`` result with machine-readable violations.  Such a
  schema boundary violation is never recorded by the replay gate, so replay is
  blocked and a resubmission is re-evaluated to the same fail-closed result.
* The abstention rubric verdict is combined with the provenance decision: an
  ``ABSTAIN`` or ``UNKNOWN`` provenance can never become an answer; an
  ``ANSWER`` needs both rubric ``ANSWER`` and provenance ``COMPLETE``; any other
  combination is at most ``QUALIFIED_ANSWER``.
* An external correction is consumed only when the verifier reports
  ``RECORD_VERIFIED`` with zero defects.  An unverified, rejected or
  structurally invalid correction never changes or overrides the base decision;
  when the request requires a verified correction, any non-verified correction
  (including absence) downgrades the final decision to ``ABSTAIN``.
* A recorded replay returns the first recorded result unchanged with
  ``duplicate=True`` and without re-evaluation.  The same inputs always yield
  the same decision and decision digest.

No I/O, network, model call, wall clock, randomness, secret, authority grant,
execution or production mutation.  This is a local DEV candidate component for
M02, not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Dict, Optional, Tuple

try:  # repository-root layout
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        CURRENT,
        DEFAULT_THRESHOLDS,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        EvidenceItem,
        RubricThresholds,
        evaluate_candidate_answer,
    )
    from candidate_next.m02.v27_external_correction_verifier import (
        VERIFIED as CORRECTION_VERIFIED,
        InvalidRecord,
        verify as verify_external_correction,
    )
    from candidate_next.m02.v27_schema_boundary_idempotency_f12 import (
        MAX_REPLAY_ID_LENGTH,
        BoundaryViolation,
        check_schema_boundaries,
        parse_intent_payload,
    )
    from candidate_next.m02.v28_w7_judgment_gate import (
        COMPLETE as PROVENANCE_COMPLETE,
        PARTIAL as PROVENANCE_PARTIAL,
        ProvenanceRefusal,
        UNKNOWN as PROVENANCE_UNKNOWN,
        build_claim_provenance_graph,
        canonical_json,
        provenance_digest,
    )
except ImportError:  # sibling layout (test discovery inserts this directory)
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        CURRENT,
        DEFAULT_THRESHOLDS,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        EvidenceItem,
        RubricThresholds,
        evaluate_candidate_answer,
    )
    from v27_external_correction_verifier import (
        VERIFIED as CORRECTION_VERIFIED,
        InvalidRecord,
        verify as verify_external_correction,
    )
    from v27_schema_boundary_idempotency_f12 import (
        MAX_REPLAY_ID_LENGTH,
        BoundaryViolation,
        check_schema_boundaries,
        parse_intent_payload,
    )
    from v28_w7_judgment_gate import (
        COMPLETE as PROVENANCE_COMPLETE,
        PARTIAL as PROVENANCE_PARTIAL,
        ProvenanceRefusal,
        UNKNOWN as PROVENANCE_UNKNOWN,
        build_claim_provenance_graph,
        canonical_json,
        provenance_digest,
    )

REQUEST_SCHEMA = "JARVIS-M02-V27-JUDGMENT-ABSTENTION-REQUEST/1"
RESULT_SCHEMA = "JARVIS-M02-V27-JUDGMENT-ABSTENTION-RESULT/1"

FAIL_CLOSED = "FAIL_CLOSED"
NOT_EXECUTED = "NOT_EXECUTED"

_THRESHOLD_KEYS = frozenset(
    {"answer_confidence", "qualified_confidence", "answer_coverage", "qualified_coverage"}
)
_EVIDENCE_KEYS = frozenset(
    {"source_id", "status", "critical", "contradicts", "supports_answer"}
)
_EVIDENCE_REQUIRED = frozenset({"source_id"})
_CANDIDATE_KEYS = frozenset({"text", "confidence", "evidence_coverage", "evidence"})
_CANDIDATE_REQUIRED = frozenset({"text", "confidence", "evidence_coverage"})
_CORRECTION_KEYS = frozenset({"record", "registry"})
_REQUEST_REQUIRED = frozenset({"schema", "provenance", "candidate"})
_REQUEST_OPTIONAL = frozenset({"correction", "thresholds", "require_verified_correction"})
_REPLAY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


def _violation(code: str, path: str, message: str) -> Dict[str, str]:
    return {"code": code, "path": path, "message": message}


def _from_boundary(item: BoundaryViolation) -> Dict[str, str]:
    return {"code": item.code, "path": item.path, "message": item.message}


def _decision_digest(body: Dict[str, Any]) -> str:
    relevant = {
        "decision": body["decision"],
        "fail_closed": body["fail_closed"],
        "schema_boundary_valid": body["schema_boundary_valid"],
        "violations": body["violations"],
        "abstain_verdict": body["abstain_verdict"],
        "abstain_reasons": body["abstain_reasons"],
        "provenance_decision": body["provenance_decision"],
        "provenance_graph_sha256": body["provenance_graph_sha256"],
        "correction": body["correction"],
        "correction_effect": body["correction_effect"],
        "correction_requirement": body["correction_requirement"],
        "reasons": body["reasons"],
        "inputs_sha256": body["inputs_sha256"],
    }
    return provenance_digest(relevant)


def encode_request(request: Dict[str, Any]) -> str:
    """Encode a pipeline request as deterministic strict JSON."""

    return canonical_json(request)


def _fail_closed_result(
    violations: Tuple[Dict[str, str], ...],
    *,
    replay_id: Optional[str],
    duplicate: bool = False,
    replay_blocked: bool = True,
    replay_recorded: bool = False,
    inputs_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "schema": RESULT_SCHEMA,
        "replay_id": replay_id,
        "duplicate": duplicate,
        "replay_blocked": replay_blocked,
        "replay_recorded": replay_recorded,
        "decision": FAIL_CLOSED,
        "fail_closed": True,
        "schema_boundary_valid": False,
        "violations": list(violations),
        "abstain_verdict": None,
        "abstain_reasons": [],
        "provenance_decision": None,
        "provenance_graph_sha256": None,
        "correction": {
            "status": "NOT_EVALUATED",
            "verified": False,
            "record": None,
            "reason": None,
            "defect_codes": [],
        },
        "correction_effect": "NOT_EVALUATED",
        "correction_requirement": "NOT_EVALUATED",
        "reasons": [item["code"] for item in violations],
        "inputs_sha256": inputs_sha256,
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
        "authority_granted": False,
        "external_effects": "NONE",
    }
    body["decision_sha256"] = _decision_digest(body)
    return body


def _validate_request_schema(payload: Dict[str, Any]) -> Tuple[list[Dict[str, str]], Optional[Dict[str, Any]]]:
    violations: list[Dict[str, str]] = []
    keys = set(payload)
    missing = sorted(_REQUEST_REQUIRED - keys)
    unexpected = sorted(keys - _REQUEST_REQUIRED - _REQUEST_OPTIONAL)
    if missing:
        violations.append(
            _violation("REQUEST_FIELDS_MISSING", "$", f"missing fields: {', '.join(missing)}")
        )
    if unexpected:
        violations.append(
            _violation(
                "REQUEST_FIELDS_UNEXPECTED",
                "$",
                f"unexpected fields: {', '.join(unexpected)}",
            )
        )
    if violations:
        return violations, None
    if payload["schema"] != REQUEST_SCHEMA:
        violations.append(
            _violation("SCHEMA_MISMATCH", "$.schema", f"schema must be {REQUEST_SCHEMA}")
        )

    require = payload.get("require_verified_correction", False)
    if type(require) is not bool:
        violations.append(
            _violation(
                "REQUIRE_VERIFIED_CORRECTION_INVALID",
                "$.require_verified_correction",
                "require_verified_correction must be a boolean",
            )
        )

    thresholds = payload.get("thresholds")
    threshold_kwargs: Dict[str, float] = {}
    if thresholds is not None:
        if type(thresholds) is not dict:
            violations.append(
                _violation("THRESHOLDS_INVALID", "$.thresholds", "thresholds must be an object")
            )
        else:
            unknown = sorted(set(thresholds) - _THRESHOLD_KEYS)
            if unknown:
                violations.append(
                    _violation(
                        "THRESHOLDS_FIELDS_UNEXPECTED",
                        "$.thresholds",
                        f"unexpected threshold fields: {', '.join(unknown)}",
                    )
                )
            for name, value in thresholds.items():
                if name not in _THRESHOLD_KEYS:
                    continue
                if type(value) not in (int, float):
                    violations.append(
                        _violation(
                            "THRESHOLDS_INVALID",
                            f"$.thresholds.{name}",
                            f"{name} must be a numeric probability",
                        )
                    )
                else:
                    threshold_kwargs[name] = value

    candidate = payload["candidate"]
    candidate_data: Optional[Dict[str, Any]] = None
    if type(candidate) is not dict:
        violations.append(
            _violation("CANDIDATE_INVALID", "$.candidate", "candidate must be an object")
        )
    else:
        ckeys = set(candidate)
        cmissing = sorted(_CANDIDATE_REQUIRED - ckeys)
        cunexpected = sorted(ckeys - _CANDIDATE_KEYS)
        if cmissing:
            violations.append(
                _violation(
                    "CANDIDATE_FIELDS_MISSING",
                    "$.candidate",
                    f"missing fields: {', '.join(cmissing)}",
                )
            )
        if cunexpected:
            violations.append(
                _violation(
                    "CANDIDATE_FIELDS_UNEXPECTED",
                    "$.candidate",
                    f"unexpected fields: {', '.join(cunexpected)}",
                )
            )
        if not cmissing and not cunexpected:
            raw_evidence = candidate.get("evidence", [])
            if type(raw_evidence) is not list:
                violations.append(
                    _violation(
                        "CANDIDATE_EVIDENCE_INVALID",
                        "$.candidate.evidence",
                        "evidence must be an array",
                    )
                )
            else:
                for index, item in enumerate(raw_evidence):
                    item_path = f"$.candidate.evidence[{index}]"
                    if type(item) is not dict:
                        violations.append(
                            _violation(
                                "CANDIDATE_EVIDENCE_INVALID",
                                item_path,
                                "evidence item must be an object",
                            )
                        )
                        continue
                    ikeys = set(item)
                    imissing = sorted(_EVIDENCE_REQUIRED - ikeys)
                    iunexpected = sorted(ikeys - _EVIDENCE_KEYS)
                    if imissing or iunexpected:
                        violations.append(
                            _violation(
                                "CANDIDATE_EVIDENCE_INVALID",
                                item_path,
                                "evidence item keys are invalid",
                            )
                        )
            candidate_data = candidate

    correction = payload.get("correction")
    if correction is not None:
        if type(correction) is not dict or set(correction) != _CORRECTION_KEYS:
            violations.append(
                _violation(
                    "CORRECTION_ENVELOPE_INVALID",
                    "$.correction",
                    "correction must be an object with exactly record and registry",
                )
            )

    if violations:
        return violations, None
    try:
        thresholds_obj = RubricThresholds(**threshold_kwargs) if threshold_kwargs else DEFAULT_THRESHOLDS
    except (TypeError, ValueError) as exc:
        return [
            _violation("THRESHOLDS_INVALID", "$.thresholds", str(exc))
        ], None
    return [], {
        "candidate": candidate_data,
        "provenance": payload["provenance"],
        "correction": correction,
        "thresholds": thresholds_obj,
        "require_verified_correction": require,
    }


def _build_candidate(raw: Dict[str, Any]) -> CandidateAnswer:
    items = []
    for index, item in enumerate(raw.get("evidence", [])):
        try:
            items.append(
                EvidenceItem(
                    source_id=item["source_id"],
                    status=item.get("status", CURRENT),
                    critical=item.get("critical", False),
                    contradicts=item.get("contradicts", False),
                    supports_answer=item.get("supports_answer", True),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"candidate.evidence[{index}]: {exc}") from exc
    try:
        return CandidateAnswer(
            text=raw["text"],
            confidence=raw["confidence"],
            evidence_coverage=raw["evidence_coverage"],
            evidence=tuple(items),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"candidate: {exc}") from exc


def _combine_abstention_and_provenance(
    rubric_verdict: str, provenance_decision: str
) -> Tuple[str, list[str]]:
    reasons: list[str] = []
    if rubric_verdict == ABSTAIN:
        decision = ABSTAIN
    elif provenance_decision == PROVENANCE_UNKNOWN:
        decision = ABSTAIN
        reasons.append("PROVENANCE_UNKNOWN")
    elif rubric_verdict == ANSWER and provenance_decision == PROVENANCE_COMPLETE:
        decision = ANSWER
    else:
        decision = QUALIFIED_ANSWER
        if rubric_verdict == QUALIFIED_ANSWER:
            reasons.append("RUBRIC_QUALIFIED_ANSWER")
        if provenance_decision == PROVENANCE_PARTIAL:
            reasons.append("PROVENANCE_PARTIAL")
    return decision, list(dict.fromkeys(reasons))


def _evaluate_correction(correction: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if correction is None:
        return {
            "status": "NOT_SUPPLIED",
            "verified": False,
            "record": None,
            "reason": None,
            "defect_codes": [],
            "report": None,
        }
    try:
        report = verify_external_correction(correction["record"], correction["registry"])
    except InvalidRecord as exc:
        return {
            "status": "RECORD_INVALID",
            "verified": False,
            "record": None,
            "reason": exc.reason,
            "defect_codes": [],
            "report": None,
        }
    defect_codes = sorted({defect["code"] for defect in report["defects"]})
    verified = (
        report["status"] == CORRECTION_VERIFIED
        and not report["defects"]
        and bool(report["verified_citations"])
    )
    return {
        "status": "RECORD_VERIFIED" if verified else "RECORD_REJECTED",
        "verified": verified,
        "record": report["record"],
        "reason": None,
        "defect_codes": defect_codes,
        "report": {
            "status": report["status"],
            "record": report["record"],
            "writer_family": report["writer_family"],
            "factual_claims": report["factual_claims"],
            "cited_factual_claims": report["cited_factual_claims"],
            "coverage_complete": report["coverage_complete"],
            "defects": report["defects"],
            "verified_citations": list(report["verified_citations"]),
            "authority_granted": report["authority_granted"],
        },
    }


def evaluate_pipeline_input(raw_payload: Any) -> Dict[str, Any]:
    """Evaluate one raw JSON request end to end without replay recording."""

    payload, transport_violations = parse_intent_payload(raw_payload)
    if payload is None:
        violations = tuple(_from_boundary(item) for item in transport_violations)
        return _fail_closed_result(violations, replay_id=None)

    boundary = check_schema_boundaries(payload, {"schema": REQUEST_SCHEMA})
    if boundary:
        violations = tuple(_from_boundary(item) for item in boundary)
        return _fail_closed_result(violations, replay_id=None)

    violations, parsed = _validate_request_schema(payload)
    if parsed is None:
        return _fail_closed_result(tuple(violations), replay_id=None)

    try:
        candidate = _build_candidate(parsed["candidate"])
    except ValueError as exc:
        return _fail_closed_result(
            (_violation("CANDIDATE_INVALID", "$.candidate", str(exc)),), replay_id=None
        )

    try:
        graph = build_claim_provenance_graph(parsed["provenance"])
    except ProvenanceRefusal as exc:
        return _fail_closed_result(
            (
                _violation(
                    exc.code,
                    f"$.provenance.{exc.path}" if exc.path != "envelope" else "$.provenance",
                    "provenance admission refused",
                ),
            ),
            replay_id=None,
        )

    inputs_sha256 = provenance_digest(payload)
    rubric_decision = evaluate_candidate_answer(candidate, thresholds=parsed["thresholds"])
    decision, reasons = _combine_abstention_and_provenance(
        rubric_decision.verdict, graph["decision"]
    )

    correction = _evaluate_correction(parsed["correction"])
    if parsed["require_verified_correction"]:
        if correction["verified"]:
            correction_requirement = "SATISFIED"
        else:
            correction_requirement = "NOT_VERIFIED"
            decision = ABSTAIN
            reasons.append("CORRECTION_NOT_VERIFIED")
    else:
        correction_requirement = "NOT_REQUIRED"

    if correction["status"] == "NOT_SUPPLIED":
        correction_effect = "NOT_SUPPLIED"
    elif correction["verified"]:
        correction_effect = "VERIFIED_CONSUMED"
    else:
        correction_effect = "REJECTED_IGNORED"

    reasons = list(dict.fromkeys(reasons))
    body: Dict[str, Any] = {
        "schema": RESULT_SCHEMA,
        "replay_id": None,
        "duplicate": False,
        "replay_blocked": False,
        "replay_recorded": False,
        "decision": decision,
        "fail_closed": False,
        "schema_boundary_valid": True,
        "violations": [],
        "abstain_verdict": rubric_decision.verdict,
        "abstain_reasons": list(rubric_decision.reasons),
        "provenance_decision": graph["decision"],
        "provenance_graph_sha256": graph["graph_sha256"],
        "correction": correction,
        "correction_effect": correction_effect,
        "correction_requirement": correction_requirement,
        "reasons": reasons,
        "inputs_sha256": inputs_sha256,
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
        "authority_granted": False,
        "external_effects": "NONE",
    }
    body["decision_sha256"] = _decision_digest(body)
    return body


def _replay_id_violation(replay_id: Any) -> Optional[Dict[str, str]]:
    if type(replay_id) is not str or _REPLAY_ID.fullmatch(replay_id) is None:
        return _violation(
            "INVALID_REPLAY_ID",
            "replay_id",
            f"replay_id must be a trimmed identifier of at most {MAX_REPLAY_ID_LENGTH} characters",
        )
    return None


class JudgmentAbstentionPipelineGate:
    """Single-decision replay ledger over the composed judgment gate.

    A structurally valid evaluation that does not fail closed is recorded under
    its replay identifier.  A later submission with the same identifier returns
    the recorded result with ``duplicate=True`` and no re-evaluation.  Boundary,
    schema, candidate or provenance admission failures return an explicit
    ``FAIL_CLOSED`` result with ``replay_blocked=True`` and are never recorded,
    so they cannot be replayed as a decision.
    """

    def __init__(self) -> None:
        self._recorded: Dict[str, Dict[str, Any]] = {}
        self._evaluations = 0

    @property
    def evaluation_count(self) -> int:
        return self._evaluations

    @property
    def recorded_count(self) -> int:
        return len(self._recorded)

    @property
    def recorded_replay_ids(self) -> Tuple[str, ...]:
        return tuple(sorted(self._recorded))

    def submit(self, replay_id: Any, raw_payload: Any) -> Dict[str, Any]:
        issue = _replay_id_violation(replay_id)
        if issue is not None:
            return _fail_closed_result(
                (issue,), replay_id=replay_id if type(replay_id) is str else None
            )

        recorded = self._recorded.get(replay_id)
        if recorded is not None:
            replayed = deepcopy(recorded)
            replayed["replay_id"] = replay_id
            replayed["duplicate"] = True
            replayed["replay_recorded"] = True
            return replayed

        self._evaluations += 1
        result = evaluate_pipeline_input(raw_payload)
        result["replay_id"] = replay_id
        if result["fail_closed"]:
            result["replay_blocked"] = True
            result["replay_recorded"] = False
            return result

        result["replay_recorded"] = True
        self._recorded[replay_id] = deepcopy(result)
        return deepcopy(result)


__all__ = [
    "FAIL_CLOSED",
    "JudgmentAbstentionPipelineGate",
    "NOT_EXECUTED",
    "REQUEST_SCHEMA",
    "RESULT_SCHEMA",
    "encode_request",
    "evaluate_pipeline_input",
]
