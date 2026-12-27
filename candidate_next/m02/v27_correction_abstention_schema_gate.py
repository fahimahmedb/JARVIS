"""Composed correction verification, abstention rubric, schema boundary and judgment gate.

This pure M02 DEV module composes four existing candidates behind one
fail-closed boundary:

1. Strict request transport (optional JSON text/bytes with duplicate-key and
   non-finite constant rejection) and an exact request schema.
2. Normalization of the external correction verifier output through a strict
   schema boundary *before* any judgment gate evaluation.  Malformed or
   authority-claiming verifier output is refused without touching gate state.
3. The V28 wave 7 provenance judgment gate (``v28_w7_judgment_gate``), which
   must be COMPLETE before any answer can pass.
4. The adaptive abstention rubric (``v27_adaptive_abstention_rubric``), which
   is always evaluated on the normalized candidate.  An unverified correction
   or an incomplete judgment graph forces ``ABSTAIN`` even if the rubric alone
   would answer.

``CorrectionAbstentionGate`` records the first valid verdict per replay
identifier: duplicate replays return the recorded verdict with
``duplicate=True`` and ``applied=False`` and never re-evaluate or duplicate
application.  Refused (malformed) submissions never enter the ledger, so a
malformed input cannot leave partial state behind.

Pure standard library, no I/O, no network, no model, no wall clock, no
secrets.  Every decision carries ``authority_granted=False`` and
``side_effects="NONE"``.  Scope: isolated M02 DEV candidate component for
PRODUCT:F03/F04; not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import json
import math
import re
from typing import Any, Dict, Optional, Tuple

try:  # repository-root import (package layout)
    from candidate_next.m02.source_freshness import (
        CONFLICTING,
        CURRENT,
        INACCESSIBLE,
        STALE,
    )
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        EXPIRED,
        MAX_ANSWER_LENGTH,
        MAX_EVIDENCE_ITEMS,
        MISSING,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )
    from candidate_next.m02.v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
    )
    from candidate_next.m02.v28_w7_judgment_gate import (
        COMPLETE,
        ProvenanceRefusal,
        build_claim_provenance_graph,
        provenance_digest,
    )
except ImportError:  # sibling layout (test discovery inserts this directory)
    from source_freshness import (
        CONFLICTING,
        CURRENT,
        INACCESSIBLE,
        STALE,
    )
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        EXPIRED,
        MAX_ANSWER_LENGTH,
        MAX_EVIDENCE_ITEMS,
        MISSING,
        QUALIFIED_ANSWER,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )
    from v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
    )
    from v28_w7_judgment_gate import (
        COMPLETE,
        ProvenanceRefusal,
        build_claim_provenance_graph,
        provenance_digest,
    )

REQUEST_SCHEMA = "jarvis.correction-abstention-gate-request.v1"
GATE_SCHEMA_VERSION = "jarvis.correction-abstention-gate.v1"

ANSWER_GATE = "ANSWER"
QUALIFIED_GATE = "QUALIFIED_ANSWER"
ABSTAIN_GATE = "ABSTAIN"
REFUSED = "REFUSED"

NONE_EFFECTS = "NONE"

MAX_PAYLOAD_BYTES = 262144
MAX_REPLAY_ID_LENGTH = 128
MAX_DEFECTS = 512
MAX_VERIFIED_CITATIONS = 256
MAX_SOURCE_ID_LENGTH = 128
MAX_DEFECT_DETAIL_LENGTH = 4096

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")

_REQUEST_KEYS = frozenset({"schema", "verification", "candidate", "judgment"})

_VERIFICATION_KEYS = frozenset(
    {
        "status",
        "record",
        "writer_family",
        "factual_claims",
        "cited_factual_claims",
        "coverage_complete",
        "defects",
        "verified_citations",
        "authority_granted",
    }
)
_DEFECT_KEYS = frozenset(
    {"code", "level", "claim", "citation", "source", "revision", "detail"}
)
_DEFECT_LEVELS = frozenset({"claim", "citation", "record"})

_CANDIDATE_KEYS = frozenset({"text", "confidence", "evidence_coverage", "evidence"})
_EVIDENCE_KEYS = frozenset(
    {"source_id", "status", "critical", "contradicts", "supports_answer"}
)
_ALLOWED_STATUSES = frozenset(
    (CURRENT, STALE, CONFLICTING, INACCESSIBLE, EXPIRED, MISSING)
)

UNVERIFIED_CORRECTION = "UNVERIFIED_CORRECTION"
JUDGMENT_GATE_NOT_COMPLETE = "JUDGMENT_GATE_NOT_COMPLETE"
SCHEMA_REFUSAL = "SCHEMA_REFUSAL"
INVALID_REPLAY_ID = "INVALID_REPLAY_ID"

REASON_PRIORITY = (UNVERIFIED_CORRECTION, JUDGMENT_GATE_NOT_COMPLETE)


class SchemaRefusal(ValueError):
    """Fail-closed schema/transport refusal with a deterministic code and path."""

    def __init__(self, code: str, path: str, message: str = "") -> None:
        text = f"{code} at {path}" + (f": {message}" if message else "")
        super().__init__(text)
        self.code = code
        self.path = path
        self.message = message


def _refuse(code: str, path: str, message: str = "") -> None:
    raise SchemaRefusal(code, path, message)


def _identifier(value: object) -> bool:
    return type(value) is str and _REF.fullmatch(value) is not None


def _exact_dict(value: object, keys: frozenset, code: str, path: str) -> Dict[str, Any]:
    if type(value) is not dict:
        _refuse(code, path, "value must be an object")
    if set(value) != keys:
        missing = sorted(keys - set(value))
        unexpected = sorted(set(value) - keys)
        _refuse(
            code,
            path,
            f"keys must be exact; missing={missing} unexpected={unexpected}",
        )
    return value


def _number(name: str, value: object, path: str) -> float:
    if type(value) not in (int, float):
        _refuse("MALFORMED_CANDIDATE", path, f"{name} must be an int or float")
    if type(value) is float and not math.isfinite(value):
        _refuse("MALFORMED_CANDIDATE", path, f"{name} must be finite")
    if value < 0 or value > 1:
        _refuse("MALFORMED_CANDIDATE", path, f"{name} must be between 0 and 1")
    return float(value)


def _count(name: str, value: object, path: str) -> int:
    if type(value) is not int or value < 0:
        _refuse("MALFORMED_VERIFICATION", path, f"{name} must be a non-negative int")
    return value


def _parse_transport(raw: object) -> Dict[str, Any]:
    """Decode str/bytes strictly or accept an already-decoded object."""

    if type(raw) is dict:
        return raw
    if type(raw) is bytes:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            _refuse("MALFORMED_JSON", "$", "payload bytes are not valid UTF-8")
    elif type(raw) is str:
        text = raw
    else:
        _refuse("MALFORMED_PAYLOAD", "$", "payload must be an object, str or bytes")

    if len(text) > MAX_PAYLOAD_BYTES:
        _refuse(
            "PAYLOAD_TOO_LARGE",
            "$",
            f"payload exceeds {MAX_PAYLOAD_BYTES} characters",
        )

    def _no_duplicates(pairs):
        seen = set()
        for key, _value in pairs:
            if key in seen:
                raise ValueError(f"duplicate key {key!r}")
            seen.add(key)
        return dict(pairs)

    def _reject_constant(value):
        raise ValueError(f"non-finite constant {value!r}")

    try:
        decoded = json.loads(
            text,
            object_pairs_hook=_no_duplicates,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        _refuse("MALFORMED_JSON", "$", "payload is not strict well-formed JSON")

    if type(decoded) is not dict:
        _refuse("MALFORMED_PAYLOAD", "$", "payload root must be an object")
    return decoded


def normalize_verification_report(report: object) -> Dict[str, Any]:
    """Validate and canonicalize one external verifier report.

    Unknown/missing keys, inconsistent verdict fields, malformed defects and
    authority claims are refused.  The input object is never mutated; the
    returned copy has deterministically sorted defects and verified citations.
    """

    path = "verification"
    raw = _exact_dict(report, _VERIFICATION_KEYS, "MALFORMED_VERIFICATION", path)

    status = raw["status"]
    if type(status) is not str or status not in (VERIFIED, REJECTED):
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.status",
            "status must be RECORD_VERIFIED or RECORD_REJECTED",
        )
    for field in ("record", "writer_family"):
        if not _identifier(raw[field]):
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{path}.{field}",
                f"{field} must be an identifier",
            )
    factual = _count(
        "factual_claims", raw["factual_claims"], f"{path}.factual_claims"
    )
    cited = _count(
        "cited_factual_claims",
        raw["cited_factual_claims"],
        f"{path}.cited_factual_claims",
    )
    if cited > factual:
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.cited_factual_claims",
            "cited_factual_claims cannot exceed factual_claims",
        )
    coverage_complete = raw["coverage_complete"]
    if type(coverage_complete) is not bool:
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.coverage_complete",
            "coverage_complete must be a bool",
        )
    if coverage_complete != (cited == factual):
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.coverage_complete",
            "coverage_complete contradicts the factual claim counts",
        )
    if raw["authority_granted"] is not False:
        _refuse(
            "UNEXPECTED_AUTHORITY_CLAIM",
            f"{path}.authority_granted",
            "a verification report may never grant authority",
        )

    raw_defects = raw["defects"]
    if type(raw_defects) is not list or len(raw_defects) > MAX_DEFECTS:
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.defects",
            f"defects must be a list of at most {MAX_DEFECTS} entries",
        )
    defects = []
    for index, item in enumerate(raw_defects):
        item_path = f"{path}.defects[{index}]"
        defect = _exact_dict(item, _DEFECT_KEYS, "MALFORMED_VERIFICATION", item_path)
        if not _identifier(defect["code"]):
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{item_path}.code",
                "defect code must be an identifier",
            )
        if type(defect["level"]) is not str or defect["level"] not in _DEFECT_LEVELS:
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{item_path}.level",
                "defect level must be claim, citation or record",
            )
        for field in ("claim", "citation", "source", "revision"):
            value = defect[field]
            if value is not None and not _identifier(value):
                _refuse(
                    "MALFORMED_VERIFICATION",
                    f"{item_path}.{field}",
                    f"defect {field} must be an identifier or null",
                )
        detail = defect["detail"]
        if type(detail) is not str or len(detail) > MAX_DEFECT_DETAIL_LENGTH:
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{item_path}.detail",
                "defect detail must be a bounded string",
            )
        defects.append(
            {
                "code": defect["code"],
                "level": defect["level"],
                "claim": defect["claim"],
                "citation": defect["citation"],
                "source": defect["source"],
                "revision": defect["revision"],
                "detail": detail,
            }
        )
    defects.sort(
        key=lambda d: (
            d["code"],
            d["claim"] or "",
            d["citation"] or "",
            d["detail"],
        )
    )

    raw_citations = raw["verified_citations"]
    if type(raw_citations) is not list or len(raw_citations) > MAX_VERIFIED_CITATIONS:
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.verified_citations",
            f"verified_citations must be a list of at most {MAX_VERIFIED_CITATIONS} entries",
        )
    citations = []
    seen_citations = set()
    for index, citation in enumerate(raw_citations):
        if not _identifier(citation):
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{path}.verified_citations[{index}]",
                "verified citation must be an identifier",
            )
        if citation in seen_citations:
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{path}.verified_citations[{index}]",
                "duplicate verified citation",
            )
        seen_citations.add(citation)
        citations.append(citation)
    citations.sort()

    if status == VERIFIED:
        if defects or not coverage_complete:
            _refuse(
                "MALFORMED_VERIFICATION",
                f"{path}.status",
                "RECORD_VERIFIED requires zero defects and complete coverage",
            )
    elif not defects:
        _refuse(
            "MALFORMED_VERIFICATION",
            f"{path}.status",
            "RECORD_REJECTED requires at least one defect",
        )

    return {
        "status": status,
        "record": raw["record"],
        "writer_family": raw["writer_family"],
        "factual_claims": factual,
        "cited_factual_claims": cited,
        "coverage_complete": coverage_complete,
        "defects": defects,
        "verified_citations": citations,
        "authority_granted": False,
    }


def _normalize_candidate(raw: object) -> Tuple[Dict[str, Any], CandidateAnswer]:
    path = "candidate"
    request = _exact_dict(raw, _CANDIDATE_KEYS, "MALFORMED_CANDIDATE", path)

    text = request["text"]
    if (
        type(text) is not str
        or not text
        or text != text.strip()
        or len(text) > MAX_ANSWER_LENGTH
    ):
        _refuse(
            "MALFORMED_CANDIDATE",
            f"{path}.text",
            "text must be non-empty, trimmed and bounded",
        )
    confidence = _number("confidence", request["confidence"], f"{path}.confidence")
    coverage = _number(
        "evidence_coverage",
        request["evidence_coverage"],
        f"{path}.evidence_coverage",
    )

    raw_items = request["evidence"]
    if type(raw_items) is not list or len(raw_items) > MAX_EVIDENCE_ITEMS:
        _refuse(
            "MALFORMED_CANDIDATE",
            f"{path}.evidence",
            f"evidence must be a list of at most {MAX_EVIDENCE_ITEMS} items",
        )
    normalized_items = []
    evidence_objects = []
    seen_sources = set()
    for index, item in enumerate(raw_items):
        item_path = f"{path}.evidence[{index}]"
        evidence = _exact_dict(item, _EVIDENCE_KEYS, "MALFORMED_CANDIDATE", item_path)
        source_id = evidence["source_id"]
        if (
            type(source_id) is not str
            or not source_id
            or source_id != source_id.strip()
            or len(source_id) > MAX_SOURCE_ID_LENGTH
        ):
            _refuse(
                "MALFORMED_CANDIDATE",
                f"{item_path}.source_id",
                "source_id must be non-empty, trimmed and bounded",
            )
        if source_id in seen_sources:
            _refuse(
                "MALFORMED_CANDIDATE",
                f"{item_path}.source_id",
                "source_id values must be unique",
            )
        seen_sources.add(source_id)
        status = evidence["status"]
        if type(status) is not str or status not in _ALLOWED_STATUSES:
            _refuse(
                "MALFORMED_CANDIDATE",
                f"{item_path}.status",
                "status is not a recognized evidence state",
            )
        for field in ("critical", "contradicts", "supports_answer"):
            if type(evidence[field]) is not bool:
                _refuse(
                    "MALFORMED_CANDIDATE",
                    f"{item_path}.{field}",
                    f"{field} must be a bool",
                )
        normalized = {
            "source_id": source_id,
            "status": status,
            "critical": evidence["critical"],
            "contradicts": evidence["contradicts"],
            "supports_answer": evidence["supports_answer"],
        }
        normalized_items.append(normalized)
        evidence_objects.append(
            EvidenceItem(
                source_id=source_id,
                status=status,
                critical=evidence["critical"],
                contradicts=evidence["contradicts"],
                supports_answer=evidence["supports_answer"],
            )
        )

    normalized_items.sort(key=lambda item: item["source_id"])
    evidence_objects.sort(key=lambda item: item.source_id)
    try:
        candidate = CandidateAnswer(
            text=text,
            confidence=confidence,
            evidence_coverage=coverage,
            evidence=tuple(evidence_objects),
        )
    except (TypeError, ValueError) as exc:
        _refuse("MALFORMED_CANDIDATE", path, str(exc))

    normalized_candidate = {
        "text": text,
        "confidence": confidence,
        "evidence_coverage": coverage,
        "evidence": normalized_items,
    }
    return normalized_candidate, candidate


def _evaluate_judgment(raw_judgment: object) -> Dict[str, Any]:
    try:
        return build_claim_provenance_graph(raw_judgment)
    except ProvenanceRefusal as exc:
        path = f"judgment.{exc.path}" if exc.path else "judgment"
        _refuse(f"JUDGMENT_{exc.code}", path, str(exc))
    except (TypeError, ValueError) as exc:  # defensive fail-closed boundary
        _refuse("JUDGMENT_MALFORMED", "judgment", str(exc))


@dataclass(frozen=True)
class GateDecision:
    """Immutable composed gate verdict; ``as_dict`` is JSON-serializable."""

    decision: str
    replay_id: Optional[str]
    duplicate: bool
    applied: bool
    gate_passed: bool
    abstained: bool
    refused: bool
    reasons: Tuple[str, ...]
    refusal: Optional[Dict[str, str]]
    verification_status: Optional[str]
    verification: Optional[Dict[str, Any]]
    judgment_decision: Optional[str]
    judgment_graph_sha256: Optional[str]
    rubric_verdict: Optional[str]
    rubric_reasons: Tuple[str, ...]
    confidence: Optional[float]
    evidence_coverage: Optional[float]
    input_sha256: Optional[str]
    schema_version: str = GATE_SCHEMA_VERSION
    authority_granted: bool = False
    side_effects: str = NONE_EFFECTS

    @property
    def answered(self) -> bool:
        return self.decision in (ANSWER_GATE, QUALIFIED_GATE)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema_version,
            "decision": self.decision,
            "replay_id": self.replay_id,
            "duplicate": self.duplicate,
            "applied": self.applied,
            "gate_passed": self.gate_passed,
            "abstained": self.abstained,
            "refused": self.refused,
            "reasons": list(self.reasons),
            "refusal": deepcopy(self.refusal),
            "verification_status": self.verification_status,
            "verification": deepcopy(self.verification),
            "judgment_decision": self.judgment_decision,
            "judgment_graph_sha256": self.judgment_graph_sha256,
            "rubric_verdict": self.rubric_verdict,
            "rubric_reasons": list(self.rubric_reasons),
            "confidence": self.confidence,
            "evidence_coverage": self.evidence_coverage,
            "input_sha256": self.input_sha256,
            "authority_granted": self.authority_granted,
            "side_effects": self.side_effects,
        }


def _refused_decision(exc: SchemaRefusal) -> GateDecision:
    return GateDecision(
        decision=REFUSED,
        replay_id=None,
        duplicate=False,
        applied=False,
        gate_passed=False,
        abstained=False,
        refused=True,
        reasons=(SCHEMA_REFUSAL,),
        refusal={"code": exc.code, "path": exc.path, "message": exc.message},
        verification_status=None,
        verification=None,
        judgment_decision=None,
        judgment_graph_sha256=None,
        rubric_verdict=None,
        rubric_reasons=(),
        confidence=None,
        evidence_coverage=None,
        input_sha256=None,
    )


def _clone(decision: GateDecision, **changes) -> GateDecision:
    return replace(
        decision,
        verification=deepcopy(decision.verification),
        refusal=deepcopy(decision.refusal),
        **changes,
    )


def _request_digest(
    normalized_verification: Dict[str, Any],
    normalized_candidate: Dict[str, Any],
    judgment_graph: Dict[str, Any],
    rubric_verdict: str,
    rubric_reasons: Tuple[str, ...],
    decision: str,
    reasons: Tuple[str, ...],
) -> str:
    body = {
        "schema": REQUEST_SCHEMA,
        "verification": normalized_verification,
        "candidate": normalized_candidate,
        "judgment_graph_sha256": judgment_graph["graph_sha256"],
        "judgment_decision": judgment_graph["decision"],
        "rubric_verdict": rubric_verdict,
        "rubric_reasons": list(rubric_reasons),
        "decision": decision,
        "reasons": list(reasons),
    }
    return provenance_digest(body)


def evaluate_correction_gate(raw: object) -> GateDecision:
    """Evaluate one correction gate request; malformed input returns REFUSED.

    Order is fixed: transport/schema -> verification normalization -> candidate
    validation -> judgment gate graph -> abstention rubric -> composed verdict.
    A malformed verification report is therefore refused before the judgment
    gate is ever invoked.  No external state is read or written.
    """

    try:
        request_raw = _parse_transport(raw)
        request = _exact_dict(request_raw, _REQUEST_KEYS, "MALFORMED_REQUEST", "$")
        if request["schema"] != REQUEST_SCHEMA:
            _refuse(
                "SCHEMA_MISMATCH",
                "$.schema",
                f"schema must equal {REQUEST_SCHEMA}",
            )

        verification = normalize_verification_report(request["verification"])
        normalized_candidate, candidate_answer = _normalize_candidate(
            request["candidate"]
        )
        judgment_graph = _evaluate_judgment(request["judgment"])
    except SchemaRefusal as exc:
        return _refused_decision(exc)

    rubric = evaluate_candidate_answer(candidate_answer)

    forced = []
    if verification["status"] != VERIFIED:
        forced.append(UNVERIFIED_CORRECTION)
    if judgment_graph["decision"] != COMPLETE:
        forced.append(JUDGMENT_GATE_NOT_COMPLETE)

    reasons_list = []
    for reason in list(forced) + list(rubric.reasons):
        if reason not in reasons_list:
            reasons_list.append(reason)
    reasons = tuple(reasons_list)

    if forced or rubric.verdict == ABSTAIN:
        decision = ABSTAIN_GATE
    else:
        decision = rubric.verdict

    gate_passed = decision in (ANSWER_GATE, QUALIFIED_GATE)
    digest = _request_digest(
        verification,
        normalized_candidate,
        judgment_graph,
        rubric.verdict,
        tuple(rubric.reasons),
        decision,
        reasons,
    )
    return GateDecision(
        decision=decision,
        replay_id=None,
        duplicate=False,
        applied=False,
        gate_passed=gate_passed,
        abstained=decision == ABSTAIN_GATE,
        refused=False,
        reasons=reasons,
        refusal=None,
        verification_status=verification["status"],
        verification=verification,
        judgment_decision=judgment_graph["decision"],
        judgment_graph_sha256=judgment_graph["graph_sha256"],
        rubric_verdict=rubric.verdict,
        rubric_reasons=tuple(rubric.reasons),
        confidence=float(candidate_answer.confidence),
        evidence_coverage=float(candidate_answer.evidence_coverage),
        input_sha256=digest,
    )


def _replay_id_violation(replay_id: object) -> Optional[SchemaRefusal]:
    if (
        type(replay_id) is not str
        or not replay_id
        or replay_id != replay_id.strip()
        or len(replay_id) > MAX_REPLAY_ID_LENGTH
    ):
        return SchemaRefusal(
            INVALID_REPLAY_ID,
            "replay_id",
            f"replay id must be a non-empty, trimmed string of at most "
            f"{MAX_REPLAY_ID_LENGTH} characters",
        )
    return None


class CorrectionAbstentionGate:
    """First-verdict-wins idempotent replay ledger for the composed gate.

    Only a valid, non-refused evaluation is recorded.  A duplicate replay id
    returns the exact recorded verdict with ``duplicate=True`` and
    ``applied=False`` without re-evaluating or incrementing the application
    count.  Refused submissions never mutate ledger state, so a later corrected
    submission under the same replay id can be evaluated cleanly.
    """

    def __init__(self) -> None:
        self._verdicts: Dict[str, GateDecision] = {}
        self._application_count = 0

    @property
    def recorded_replay_ids(self) -> Tuple[str, ...]:
        return tuple(sorted(self._verdicts))

    @property
    def application_count(self) -> int:
        return self._application_count

    def verdict_for(self, replay_id: object) -> Optional[GateDecision]:
        if type(replay_id) is not str:
            return None
        recorded = self._verdicts.get(replay_id)
        return None if recorded is None else _clone(recorded)

    def submit(self, replay_id: object, raw: object) -> GateDecision:
        issue = _replay_id_violation(replay_id)
        if issue is not None:
            return _refused_decision(issue)

        recorded = self._verdicts.get(replay_id)
        if recorded is not None:
            return _clone(recorded, duplicate=True, applied=False)

        result = evaluate_correction_gate(raw)
        if result.refused:
            return _clone(result, replay_id=replay_id)

        result = _clone(result, replay_id=replay_id, applied=True)
        self._verdicts[replay_id] = result
        self._application_count += 1
        return _clone(result)


CorrectionGate = CorrectionAbstentionGate
evaluate_gate = evaluate_correction_gate
normalize_verification = normalize_verification_report

__all__ = [
    "ABSTAIN_GATE",
    "ANSWER_GATE",
    "CorrectionAbstentionGate",
    "CorrectionGate",
    "GATE_SCHEMA_VERSION",
    "GateDecision",
    "INVALID_REPLAY_ID",
    "JUDGMENT_GATE_NOT_COMPLETE",
    "MAX_PAYLOAD_BYTES",
    "MAX_REPLAY_ID_LENGTH",
    "NONE_EFFECTS",
    "QUALIFIED_GATE",
    "REFUSED",
    "REQUEST_SCHEMA",
    "SCHEMA_REFUSAL",
    "SchemaRefusal",
    "UNVERIFIED_CORRECTION",
    "evaluate_correction_gate",
    "evaluate_gate",
    "normalize_verification",
    "normalize_verification_report",
]
