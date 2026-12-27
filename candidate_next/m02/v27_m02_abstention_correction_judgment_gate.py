"""Integrated abstention rubric + correction verifier + judgment gate (V27-M02).

One delivery is a writer-produced external correction (the ``record`` and
``registry`` shapes of ``v27_external_correction_verifier``), a candidate
answer (the ``v27_adaptive_abstention_rubric`` shape) and a caller-supplied
source-freshness list using the ``source_freshness`` status vocabulary.  The
pipeline is strictly ordered and fail-closed:

1. ADMIT      bounded structural admission of the envelope;
2. VERIFY     ``v27_external_correction_verifier.verify`` must return
              ``RECORD_VERIFIED``; any defect or structural refusal counts as
              unverified.  A deterministic verifier confidence is derived from
              the report: 1.0 for a verified record that actually attests at
              least one factual claim, a coverage-scaled value below the rubric
              qualified threshold for a rejected record, and 0.0 for a
              vacuously verified record with zero factual claims, which can
              never bypass the rubric on a self-reported candidate score;
3. FRESHNESS  every source cited by the correction must carry an explicit
              ``current`` freshness entry.  A stale, expired, conflicting or
              inaccessible cited source, and a cited source with no freshness
              entry at all, force abstention;
4. ABSTAIN    the rubric decides on the verifier-bounded candidate confidence
              ``min(candidate, verifier)``; a verifier confidence below the
              rubric threshold therefore yields ``ABSTAIN`` through the rubric
              itself.  Unverified corrections and non-fresh cited sources are
              additionally force-abstained, whatever the candidate claims;
5. JUDGMENT   the judgment gate records a deterministic final decision for
              every evaluated correction, verified or not: ``ACCEPT_CORRECTION``
              only when the correction is verified, freshly attested and the
              rubric answered; otherwise ``ABSTAIN_CORRECTION``.  An unverified
              or stale correction is therefore always recorded and always as an
              abstention — it can never reach an accepted decision.

Replay semantics follow ``v27_idempotent_schema_replay_guard``: one commit per
``correction_id``, an identical replay returns the exact original decision
bytes with no state mutation, and the same identifier with a different payload
raises ``ReplayConflict`` and leaves the committed record untouched.
``assert_replay_idempotent`` fails loudly on any replay drift.

Pure standard library, no I/O, no network, no wall clock, no model call, no
authority grant and no production mutation.  Scope: isolated M02 DEV candidate
for PRODUCT:F02/PRODUCT:F03; local decision metadata, not a product
qualification.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Any, Optional

try:  # repository-root import
    from candidate_next.m02.source_freshness import CURRENT
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        CONFLICTING,
        DEFAULT_THRESHOLDS,
        INACCESSIBLE,
        QUALIFIED_ANSWER,
        STALE,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )
    from candidate_next.m02.v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
        InvalidRecord,
        verify as verify_correction_record,
    )
    from candidate_next.m02.v27_idempotent_schema_replay_guard import (
        ReplayCapacityError,
        ReplayConflict,
        ReplayGuardError,
        SchemaError,
    )
    from candidate_next.m02.v28_w7_judgment_gate import (
        canonical_json,
        provenance_digest,
    )
except ImportError:  # sibling import during direct test discovery
    from source_freshness import CURRENT
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        CONFLICTING,
        DEFAULT_THRESHOLDS,
        INACCESSIBLE,
        QUALIFIED_ANSWER,
        STALE,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )
    from v27_external_correction_verifier import (
        REJECTED,
        VERIFIED,
        InvalidRecord,
        verify as verify_correction_record,
    )
    from v27_idempotent_schema_replay_guard import (
        ReplayCapacityError,
        ReplayConflict,
        ReplayGuardError,
        SchemaError,
    )
    from v28_w7_judgment_gate import canonical_json, provenance_digest

REQUEST_SCHEMA_VERSION = "jarvis.m02.abstention-correction-judgment.v1"
DECISION_SCHEMA_VERSION = "jarvis.m02.abstention-correction-judgment-decision.v1"

COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
NOT_EXECUTED = "NOT_EXECUTED"

ACCEPT_CORRECTION = "ACCEPT_CORRECTION"
ABSTAIN_CORRECTION = "ABSTAIN_CORRECTION"

UNVERIFIED = "UNVERIFIED_EXTERNAL_CORRECTION"
STALE_FRESHNESS = "STALE_SOURCE_FRESHNESS"
MISSING_FRESHNESS = "MISSING_SOURCE_FRESHNESS"
VERIFIER_LOW = "VERIFIER_CONFIDENCE_BELOW_RUBRIC_THRESHOLD"
RUBRIC_BLOCKED = "ABSTENTION_RUBRIC_BLOCKED"

MAX_CORRECTION_ID_LENGTH = 128
MAX_REQUEST_BYTES = 262144
MAX_REPLAY_RECORDS = 10000
MAX_FRESHNESS_ENTRIES = 128

# Rejected records carry at most this share of their citation coverage as
# verifier confidence, which keeps them under the default rubric qualified
# threshold.  A verified record attesting zero factual claims is vacuous and
# earns no confidence at all.
REJECTED_CONFIDENCE_WEIGHT = 0.4
VACUOUS_VERIFIED_CONFIDENCE = 0.0

_IDENTIFIERS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

_ENVELOPE_KEYS = frozenset(
    {"schema_version", "correction_id", "record", "registry", "candidate", "freshness"}
)
_CANDIDATE_KEYS = frozenset({"text", "confidence", "evidence_coverage", "evidence"})
_EVIDENCE_KEYS = frozenset(
    {"source_id", "status", "critical", "contradicts", "supports_answer"}
)
_FRESHNESS_KEYS = frozenset({"source_id", "status"})

# Wire vocabulary: the source_freshness statuses plus the two extra lowercase
# states a cited source can report.  Anything else (including the rubric's
# uppercase evidence statuses) is refused at admission.
FRESHNESS_EXPIRED = "expired"
FRESHNESS_MISSING = "missing"
_FRESHNESS_STATUSES = frozenset(
    (CURRENT, STALE, CONFLICTING, INACCESSIBLE, FRESHNESS_EXPIRED, FRESHNESS_MISSING)
)
_JUDGMENT_OUTCOMES = frozenset((ACCEPT_CORRECTION, ABSTAIN_CORRECTION))

GATE_ORDER = ("ADMIT", "VERIFY", "FRESHNESS", "ABSTAIN", "JUDGMENT")

LIMITS = (
    "An unverified external correction is always abstained on before judgment.",
    "A cited source without explicit current freshness is never accepted.",
    "A verifier confidence below the rubric threshold abstains through the rubric.",
    "The judgment gate records both accepted and abstained corrections; abstention is a recorded decision, never an accepted one.",
    "An identical replay returns the original decision bytes without state mutation.",
)


class IdempotencyViolation(ReplayGuardError):
    """A duplicate replay changed state or produced a different decision."""

    def __init__(self, detail: str) -> None:
        super().__init__("IDEMPOTENCY_VIOLATION", "replay", detail)


def _reject(code: str, path: str, message: str) -> None:
    raise SchemaError(code, path, message)


def _object(value: Any, path: str, required: frozenset) -> dict:
    if type(value) is not dict:
        _reject("INVALID_TYPE", path, "Expected an object.")
    if any(type(key) is not str for key in value):
        _reject("INVALID_TYPE", path, "Object keys must be strings.")
    keys = set(value)
    missing = sorted(required - keys)
    if missing:
        _reject("MISSING_FIELD", f"{path}.{missing[0]}", "Required field is absent.")
    unknown = sorted(keys - required)
    if unknown:
        _reject(
            "UNSUPPORTED_FIELD",
            f"{path}.{unknown[0]}",
            "Field is not part of this schema.",
        )
    return value


def _identifier(value: Any, path: str) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string.")
    if len(value) > MAX_CORRECTION_ID_LENGTH:
        _reject(
            "OVERSIZED_FIELD",
            path,
            f"String exceeds {MAX_CORRECTION_ID_LENGTH} characters.",
        )
    if _IDENTIFIERS.fullmatch(value) is None:
        _reject("INVALID_FIELD_VALUE", path, "String is not a valid identifier.")
    return value


def _candidate_from_wire(value: Any) -> CandidateAnswer:
    raw = _object(value, "candidate", _CANDIDATE_KEYS)
    evidence = raw["evidence"]
    if type(evidence) is not list:
        _reject("INVALID_TYPE", "candidate.evidence", "Expected an array.")
    for index, item in enumerate(evidence):
        _object(item, f"candidate.evidence[{index}]", _EVIDENCE_KEYS)
    try:
        return CandidateAnswer(
            text=raw["text"],
            confidence=raw["confidence"],
            evidence_coverage=raw["evidence_coverage"],
            evidence=tuple(
                EvidenceItem(
                    source_id=item["source_id"],
                    status=item["status"],
                    critical=item["critical"],
                    contradicts=item["contradicts"],
                    supports_answer=item["supports_answer"],
                )
                for item in evidence
            ),
        )
    except (TypeError, ValueError) as exc:
        _reject("MALFORMED_CANDIDATE", "candidate", str(exc))


def _freshness_from_wire(value: Any) -> list[dict]:
    if type(value) is not list:
        _reject("INVALID_TYPE", "freshness", "Expected an array.")
    if len(value) > MAX_FRESHNESS_ENTRIES:
        _reject(
            "OVERSIZED_FIELD",
            "freshness",
            f"At most {MAX_FRESHNESS_ENTRIES} freshness entries are accepted.",
        )
    entries: list[dict] = []
    seen: set = set()
    for index, raw in enumerate(value):
        path = f"freshness[{index}]"
        item = _object(raw, path, _FRESHNESS_KEYS)
        source_id = _identifier(item["source_id"], f"{path}.source_id")
        status = item["status"]
        if type(status) is not str:
            _reject("INVALID_TYPE", f"{path}.status", "Expected a string.")
        if status not in _FRESHNESS_STATUSES:
            _reject(
                "INVALID_FIELD_VALUE",
                f"{path}.status",
                "Freshness status is not a recognized source state.",
            )
        if source_id in seen:
            _reject(
                "DUPLICATE_IDENTITY",
                f"{path}.source_id",
                "Each source may carry at most one freshness entry.",
            )
        seen.add(source_id)
        entries.append({"source_id": source_id, "status": status})
    entries.sort(key=lambda entry: entry["source_id"])
    return entries


def _validate_envelope(envelope: Any) -> dict:
    raw = _object(envelope, "envelope", _ENVELOPE_KEYS)
    if raw["schema_version"] != REQUEST_SCHEMA_VERSION:
        _reject(
            "INVALID_FIELD_VALUE",
            "envelope.schema_version",
            "Schema version is not this gate's request schema.",
        )
    correction_id = _identifier(raw["correction_id"], "envelope.correction_id")
    if type(raw["record"]) is not dict:
        _reject("INVALID_TYPE", "envelope.record", "Expected a correction record object.")
    if type(raw["registry"]) is not dict:
        _reject("INVALID_TYPE", "envelope.registry", "Expected a registry object.")
    return {
        "schema_version": REQUEST_SCHEMA_VERSION,
        "correction_id": correction_id,
        "record": raw["record"],
        "registry": raw["registry"],
        "candidate": _candidate_from_wire(raw["candidate"]),
        "candidate_wire": raw["candidate"],
        "freshness": _freshness_from_wire(raw["freshness"]),
    }


def _request_bytes(value: Any, path: str) -> bytes:
    try:
        return canonical_json(value).encode("utf-8")
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        _reject("INVALID_ENCODING", path, "Value is not canonical UTF-8 JSON data.")


def _prepare(envelope: Any) -> tuple[bytes, str, dict]:
    normalized = _validate_envelope(envelope)
    request_bytes = _request_bytes(
        {
            "schema_version": normalized["schema_version"],
            "correction_id": normalized["correction_id"],
            "record": normalized["record"],
            "registry": normalized["registry"],
            "candidate": normalized["candidate_wire"],
            "freshness": normalized["freshness"],
        },
        "$",
    )
    if len(request_bytes) > MAX_REQUEST_BYTES:
        _reject(
            "OVERSIZED_FIELD",
            "$",
            f"Canonical request exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return request_bytes, hashlib.sha256(request_bytes).hexdigest(), normalized


def canonicalize_request(envelope: Any) -> bytes:
    """Validate an envelope and return the canonical bytes used for replay identity."""

    return _prepare(envelope)[0]


def _verification(record: dict, registry: dict) -> dict:
    """Run the independent verifier; a structural refusal counts as unverified."""

    try:
        report = verify_correction_record(record, registry)
    except InvalidRecord as exc:
        return {
            "status": REJECTED,
            "defect_codes": ["MALFORMED_CORRECTION"],
            "detail": exc.reason,
            "verified": False,
            "confidence": 0.0,
        }
    codes = sorted({defect["code"] for defect in report["defects"]})
    total = report["factual_claims"]
    cited = report["cited_factual_claims"]
    verified = report["status"] == VERIFIED
    if verified:
        # A record attesting no factual claim is vacuously verified and earns
        # no verifier confidence; it cannot bypass the rubric threshold.
        confidence = 1.0 if total else VACUOUS_VERIFIED_CONFIDENCE
    elif total:
        confidence = (cited / total) * REJECTED_CONFIDENCE_WEIGHT
    else:
        confidence = 0.0
    return {
        "status": report["status"],
        "defect_codes": codes,
        "detail": "",
        "verified": verified,
        "confidence": float(confidence),
    }


def _cited_sources(record: dict) -> set:
    """Best-effort citation source set; malformed record shapes verify as unverified anyway."""

    sources: set = set()
    citations = record.get("citations")
    if type(citations) is list:
        for item in citations:
            if type(item) is dict:
                source = item.get("source")
                if type(source) is str and source:
                    sources.add(source)
    return sources


def _freshness_judgment(record: dict, entries: list[dict]) -> dict:
    """Every cited source must carry an explicit current freshness entry."""

    statuses = {entry["source_id"]: entry["status"] for entry in entries}
    cited = sorted(_cited_sources(record))
    stale = sorted(
        source
        for source in cited
        if source in statuses and statuses[source] != CURRENT
    )
    absent = sorted(source for source in cited if source not in statuses)
    return {
        "entries": entries,
        "cited_sources": cited,
        "stale_sources": stale,
        "missing_sources": absent,
        "fresh": not stale and not absent,
    }


def _rubric_block(candidate: CandidateAnswer, verifier_confidence: float) -> dict:
    """Rubric decision on the verifier-bounded candidate confidence.

    ``rubric_verdict`` and ``confidence`` report the rubric on the candidate's
    self-reported score, so a decision shows that even a candidate the rubric
    alone would answer can be pulled to ``verdict`` ``ABSTAIN`` by the
    verifier-bounded ``effective_confidence``.
    """

    self_reported = float(candidate.confidence)
    effective = min(self_reported, float(verifier_confidence))
    blended = CandidateAnswer(
        text=candidate.text,
        confidence=effective,
        evidence_coverage=candidate.evidence_coverage,
        evidence=candidate.evidence,
    )
    decision = evaluate_candidate_answer(blended)
    payload = decision.as_dict()
    payload["confidence"] = self_reported
    payload["effective_confidence"] = effective
    payload["rubric_verdict"] = evaluate_candidate_answer(candidate).verdict
    return payload


def evaluate_correction(envelope: Any) -> tuple[dict, str]:
    """Run ADMIT -> VERIFY -> FRESHNESS -> ABSTAIN -> JUDGMENT statelessly.

    Returns ``(decision, request_digest)``.  The judgment section is always
    recorded: ``ACCEPT_CORRECTION`` only for a verified, freshly attested and
    rubric-answered correction, ``ABSTAIN_CORRECTION`` otherwise, so neither an
    unverified correction nor a stale cited source can escape as accepted.
    """

    _request, digest, normalized = _prepare(envelope)
    candidate = normalized["candidate"]
    correction_id = normalized["correction_id"]

    verification = _verification(normalized["record"], normalized["registry"])
    freshness = _freshness_judgment(normalized["record"], normalized["freshness"])
    abstention = _rubric_block(candidate, verification["confidence"])
    answered = abstention["verdict"] in (ANSWER, QUALIFIED_ANSWER)

    forced: list[str] = []
    if not verification["verified"]:
        forced.append(UNVERIFIED)
    if freshness["stale_sources"]:
        forced.append(STALE_FRESHNESS)
    if freshness["missing_sources"]:
        forced.append(MISSING_FRESHNESS)
    if verification["confidence"] < DEFAULT_THRESHOLDS.qualified_confidence:
        forced.append(VERIFIER_LOW)

    if forced:
        reasons = list(dict.fromkeys(forced + list(abstention["reasons"])))
        abstention["verdict"] = ABSTAIN
        abstention["abstained"] = True
        abstention["reasons"] = reasons
        answered = False

    judgment_reasons: list[str] = []
    if not verification["verified"]:
        judgment_reasons.append(UNVERIFIED)
    if freshness["stale_sources"]:
        judgment_reasons.append(STALE_FRESHNESS)
    if freshness["missing_sources"]:
        judgment_reasons.append(MISSING_FRESHNESS)
    if verification["confidence"] < DEFAULT_THRESHOLDS.qualified_confidence:
        judgment_reasons.append(VERIFIER_LOW)
    if not judgment_reasons and not answered:
        judgment_reasons.append(RUBRIC_BLOCKED)

    if verification["verified"] and freshness["fresh"] and answered:
        outcome = ACCEPT_CORRECTION
    else:
        outcome = ABSTAIN_CORRECTION

    body = {
        "schema_version": DECISION_SCHEMA_VERSION,
        "correction_id": correction_id,
        "input_digest": digest,
        "gate_order": list(GATE_ORDER),
        "verification": verification,
        "freshness": freshness,
        "abstention": abstention,
        "judgment": {
            "recorded": True,
            "outcome": outcome,
            "reason_codes": judgment_reasons,
        },
        "execution_status": NOT_EXECUTED,
        "authority_granted": False,
        "limits": list(LIMITS),
    }
    decision = dict(body)
    decision["decision_sha256"] = provenance_digest(body)
    return decision, digest


judge_correction = evaluate_correction


def _decision_bytes(decision: dict) -> bytes:
    return _request_bytes(decision, "decision")


@dataclass(frozen=True)
class GateRecord:
    """One immutable committed correction; the decision bytes are canonical JSON."""

    sequence: int
    correction_id: str
    request_digest: str
    decision_sha256: str
    decision_bytes: bytes
    verdict: str
    outcome: str
    judgment_recorded: bool


@dataclass(frozen=True)
class GateResult:
    """A committed or replayed result; only a new commit requests emission."""

    status: str
    correction_id: str
    request_digest: str
    decision: dict
    decision_bytes: bytes
    sequence: int
    state_mutated: bool

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAYED

    @property
    def committed(self) -> bool:
        return self.status == COMMITTED

    @property
    def should_emit(self) -> bool:
        return self.status == COMMITTED

    @property
    def judgment_recorded(self) -> bool:
        return bool(self.decision["judgment"]["recorded"])

    @property
    def outcome(self) -> str:
        return self.decision["judgment"]["outcome"]

    @property
    def verdict(self) -> str:
        return self.decision["abstention"]["verdict"]


class JudgmentGate:
    """Bounded deterministic recorder of final judgments, accept or abstain."""

    def __init__(self) -> None:
        self._finals: dict = {}

    @property
    def finals(self) -> tuple:
        return tuple(self._finals[key] for key in sorted(self._finals))

    @property
    def final_count(self) -> int:
        return len(self._finals)

    def record(self, correction_id: str, outcome: str, decision_sha256: str) -> dict:
        """Record one final decision; an identical repeat is a deterministic no-op."""

        _identifier(correction_id, "correction_id")
        if outcome not in _JUDGMENT_OUTCOMES:
            _reject("INVALID_FIELD_VALUE", "outcome", "Unknown judgment outcome.")
        committed = self._finals.get(correction_id)
        if committed is not None:
            if (
                committed["decision_sha256"] != decision_sha256
                or committed["outcome"] != outcome
            ):
                raise ReplayConflict(
                    correction_id, committed["decision_sha256"], decision_sha256
                )
            return committed
        record = {
            "correction_id": correction_id,
            "outcome": outcome,
            "decision_sha256": decision_sha256,
        }
        self._finals[correction_id] = record
        return record


class AbstentionCorrectionJudgmentGate:
    """Single-commit replay ledger wiring verifier, freshness, rubric and judgment."""

    def __init__(self, recorder: Optional[JudgmentGate] = None) -> None:
        self._records: dict = {}
        self._mutation_count = 0
        self._recorder = recorder if recorder is not None else JudgmentGate()

    @property
    def records(self) -> tuple:
        return tuple(
            sorted(self._records.values(), key=lambda record: record.sequence)
        )

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def mutation_count(self) -> int:
        """Number of committed state mutations; replays must never increase it."""

        return self._mutation_count

    @property
    def judgment(self) -> JudgmentGate:
        return self._recorder

    def snapshot(self) -> tuple:
        """Comparable state identity used by the idempotency check."""

        return (
            self.record_count,
            self._mutation_count,
            self._recorder.final_count,
            self.state_digest,
        )

    @property
    def state_digest(self) -> str:
        body = [
            {
                "correction_id": record.correction_id,
                "request_digest": record.request_digest,
                "decision_sha256": record.decision_sha256,
                "sequence": record.sequence,
                "verdict": record.verdict,
                "outcome": record.outcome,
                "judgment_recorded": record.judgment_recorded,
            }
            for record in self.records
        ]
        return provenance_digest(body)

    def submit(self, envelope: Any) -> GateResult:
        """Commit once, replay identical bytes, or refuse a conflicting payload."""

        _request, digest, normalized = _prepare(envelope)
        correction_id = normalized["correction_id"]
        committed = self._records.get(correction_id)
        if committed is not None:
            if committed.request_digest != digest:
                raise ReplayConflict(correction_id, committed.request_digest, digest)
            decision, _ = evaluate_correction(envelope)
            replay_bytes = _decision_bytes(decision)
            if replay_bytes != committed.decision_bytes:
                raise IdempotencyViolation(
                    "duplicate replay produced different decision bytes"
                )
            return GateResult(
                REPLAYED,
                correction_id,
                digest,
                decision,
                committed.decision_bytes,
                committed.sequence,
                False,
            )

        if len(self._records) >= MAX_REPLAY_RECORDS:
            raise ReplayCapacityError(
                "REPLAY_CAPACITY",
                "correction_id",
                f"At most {MAX_REPLAY_RECORDS} committed records are accepted.",
            )
        decision, digest = evaluate_correction(envelope)
        decision_bytes = _decision_bytes(decision)
        self._recorder.record(
            correction_id,
            decision["judgment"]["outcome"],
            decision["decision_sha256"],
        )
        record = GateRecord(
            sequence=len(self._records),
            correction_id=correction_id,
            request_digest=digest,
            decision_sha256=decision["decision_sha256"],
            decision_bytes=decision_bytes,
            verdict=decision["abstention"]["verdict"],
            outcome=decision["judgment"]["outcome"],
            judgment_recorded=decision["judgment"]["recorded"],
        )
        # Commit precedes returning a result: a crash after this point is replay-safe.
        self._records[correction_id] = record
        self._mutation_count += 1
        return GateResult(
            COMMITTED,
            correction_id,
            digest,
            decision,
            decision_bytes,
            record.sequence,
            True,
        )

    replay = submit
    deliver = submit


def assert_replay_idempotent(
    gate: AbstentionCorrectionJudgmentGate, envelope: Any
) -> GateResult:
    """Prove that a duplicate replay changes neither state nor the decision.

    The first submission may commit; the duplicate must return the same decision
    bytes and leave the ledger snapshot untouched.  Any drift raises
    :class:`IdempotencyViolation`, so a non-idempotent replay cannot pass.
    """

    if not isinstance(gate, AbstentionCorrectionJudgmentGate):
        raise TypeError("gate must be an AbstentionCorrectionJudgmentGate")
    first = gate.submit(envelope)
    before = gate.snapshot()
    duplicate = gate.submit(envelope)
    after = gate.snapshot()
    if duplicate.decision_bytes != first.decision_bytes:
        raise IdempotencyViolation("duplicate replay produced different decision bytes")
    if after != before:
        raise IdempotencyViolation("duplicate replay mutated committed state")
    return duplicate


__all__ = [
    "ABSTAIN",
    "ABSTAIN_CORRECTION",
    "ACCEPT_CORRECTION",
    "AbstentionCorrectionJudgmentGate",
    "COMMITTED",
    "DECISION_SCHEMA_VERSION",
    "GATE_ORDER",
    "GateRecord",
    "GateResult",
    "IdempotencyViolation",
    "JudgmentGate",
    "LIMITS",
    "MAX_CORRECTION_ID_LENGTH",
    "MAX_FRESHNESS_ENTRIES",
    "MAX_REPLAY_RECORDS",
    "MAX_REQUEST_BYTES",
    "MISSING_FRESHNESS",
    "NOT_EXECUTED",
    "REJECTED_CONFIDENCE_WEIGHT",
    "REPLAYED",
    "REQUEST_SCHEMA_VERSION",
    "RUBRIC_BLOCKED",
    "ReplayCapacityError",
    "ReplayConflict",
    "ReplayGuardError",
    "STALE_FRESHNESS",
    "SchemaError",
    "UNVERIFIED",
    "VACUOUS_VERIFIED_CONFIDENCE",
    "VERIFIER_LOW",
    "assert_replay_idempotent",
    "canonicalize_request",
    "evaluate_correction",
    "judge_correction",
]
