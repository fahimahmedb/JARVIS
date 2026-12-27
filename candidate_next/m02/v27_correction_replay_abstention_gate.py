"""Idempotent external-correction replay with abstention gating and judgment gate.

One delivery is one writer-produced external correction (the ``record`` and
attestation ``registry`` shapes of ``v27_external_correction_verifier``) plus a
candidate answer (the ``v27_adaptive_abstention_rubric`` shape).  The pipeline is
strictly ordered and fail-closed:

1. ADMIT      bounded structural admission of the envelope;
2. VERIFY     ``v27_external_correction_verifier.verify`` must return
              ``RECORD_VERIFIED``; any defect or structural refusal counts as
              unverified;
3. ABSTAIN    the abstention rubric decides first.  An unverified correction is
              forced to ``ABSTAIN`` with ``UNVERIFIED_EXTERNAL_CORRECTION``,
              whatever the candidate claims, and
4. JUDGMENT   the judgment gate records a final decision only when the
              correction is verified *and* the rubric answered.  Otherwise no
              final decision is recorded at all (``NOT_RECORDED``).

Replay semantics are the idempotent ones of ``v27_idempotent_schema_replay_guard``:
one commit per ``correction_id``, an identical replay returns the exact original
decision bytes with no state mutation and ``should_emit=False``, and the same
identifier with a different payload raises ``ReplayConflict`` and leaves the
committed record untouched.  ``assert_replay_idempotent`` fails loudly when any
duplicate replay would change state or the decision.

Pure standard library, no I/O, no network, no wall clock, no model call, no
authority grant and no production mutation.  Scope: isolated M02 DEV candidate
for PRODUCT:F02/F03; local decision metadata, not a product qualification.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Any, Optional

try:  # repository-root import
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        MAX_EVIDENCE_ITEMS,
        QUALIFIED_ANSWER,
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
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        ANSWER,
        MAX_EVIDENCE_ITEMS,
        QUALIFIED_ANSWER,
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

REQUEST_SCHEMA_VERSION = "jarvis.correction-replay-abstention-gate.v1"
DECISION_SCHEMA_VERSION = "jarvis.correction-replay-abstention-gate-decision.v1"

COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
NOT_EXECUTED = "NOT_EXECUTED"

ACCEPT_CORRECTION = "ACCEPT_CORRECTION"
NOT_RECORDED = "NOT_RECORDED"

UNVERIFIED = "UNVERIFIED_EXTERNAL_CORRECTION"
RUBRIC_BLOCKED = "ABSTENTION_RUBRIC_BLOCKED"

MAX_CORRECTION_ID_LENGTH = 128
MAX_REQUEST_BYTES = 262144
MAX_REPLAY_RECORDS = 10000

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

_ENVELOPE_KEYS = frozenset(
    {"schema_version", "correction_id", "record", "registry", "candidate"}
)
_CANDIDATE_KEYS = frozenset(
    {"text", "confidence", "evidence_coverage", "evidence"}
)
_EVIDENCE_KEYS = frozenset(
    {"source_id", "status", "critical", "contradicts", "supports_answer"}
)

GATE_ORDER = ("ADMIT", "VERIFY", "ABSTAIN", "JUDGMENT")

LIMITS = (
    "An unverified external correction is always abstained on before judgment.",
    "A final judgment decision is recorded only for a verified, answered correction.",
    "An identical replay returns the original decision bytes without state mutation.",
    "NOT_RECORDED means no final decision exists; it is not a negative verdict.",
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
    if _IDENTIFIER.fullmatch(value) is None:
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
        }
    codes = sorted({defect["code"] for defect in report["defects"]})
    return {
        "status": report["status"],
        "defect_codes": codes,
        "detail": "",
        "verified": report["status"] == VERIFIED,
    }


def _abstention(candidate: CandidateAnswer, verified: bool) -> dict:
    """Rubric verdict first: unverified corrections are force-abstained here."""

    decision = evaluate_candidate_answer(candidate)
    payload = decision.as_dict()
    if verified:
        payload["rubric_verdict"] = decision.verdict
        return payload
    reasons = [UNVERIFIED]
    reasons.extend(reason for reason in decision.reasons if reason != UNVERIFIED)
    return {
        "verdict": ABSTAIN,
        "confidence": float(candidate.confidence),
        "evidence_coverage": float(candidate.evidence_coverage),
        "reasons": reasons,
        "abstained": True,
        "rubric_verdict": decision.verdict,
    }


def evaluate_correction(envelope: Any) -> tuple[dict, str]:
    """Run ADMIT -> VERIFY -> ABSTAIN -> JUDGMENT statelessly.

    Returns ``(decision, request_digest)``.  ``decision`` is JSON-serializable and
    records judgment outcome ``NOT_RECORDED`` whenever abstention blocked, so an
    unverified correction can never reach an accepted final decision.
    """

    _request, digest, normalized = _prepare(envelope)
    candidate = normalized["candidate"]
    correction_id = normalized["correction_id"]
    verification = _verification(normalized["record"], normalized["registry"])
    abstention = _abstention(candidate, verification["verified"])
    answered = abstention["verdict"] in (ANSWER, QUALIFIED_ANSWER)

    reasons = []
    if not verification["verified"]:
        reasons.append(UNVERIFIED)
    elif not answered:
        reasons.append(RUBRIC_BLOCKED)

    if verification["verified"] and answered:
        outcome = ACCEPT_CORRECTION
        recorded = True
    else:
        outcome = NOT_RECORDED
        recorded = False

    body = {
        "schema_version": DECISION_SCHEMA_VERSION,
        "correction_id": correction_id,
        "input_digest": digest,
        "gate_order": list(GATE_ORDER),
        "verification": verification,
        "abstention": abstention,
        "judgment": {
            "recorded": recorded,
            "outcome": outcome,
            "reason_codes": reasons,
        },
        "execution_status": NOT_EXECUTED,
        "authority_granted": False,
        "limits": list(LIMITS),
    }
    decision = dict(body)
    decision["decision_sha256"] = provenance_digest(body)
    return decision, digest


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
    def verdict(self) -> str:
        return self.decision["abstention"]["verdict"]


class JudgmentGate:
    """Bounded recorder of final judgment decisions; replay never re-records."""

    def __init__(self) -> None:
        self._finals: dict = {}

    @property
    def finals(self) -> tuple:
        return tuple(self._finals[key] for key in sorted(self._finals))

    @property
    def final_count(self) -> int:
        return len(self._finals)

    def record(self, correction_id: str, decision_sha256: str) -> dict:
        """Record one final decision; an identical repeat is a no-op."""

        if type(correction_id) is not str or not correction_id:
            _reject("INVALID_TYPE", "correction_id", "Expected an identifier.")
        committed = self._finals.get(correction_id)
        if committed is not None:
            if committed["decision_sha256"] != decision_sha256:
                raise ReplayConflict(
                    correction_id, committed["decision_sha256"], decision_sha256
                )
            return committed
        record = {
            "correction_id": correction_id,
            "outcome": ACCEPT_CORRECTION,
            "decision_sha256": decision_sha256,
        }
        self._finals[correction_id] = record
        return record


class CorrectionReplayAbstentionGate:
    """Single-commit replay ledger in front of the abstention and judgment gates."""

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
                raise ReplayConflict(
                    correction_id, committed.request_digest, digest
                )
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
        if decision["judgment"]["recorded"]:
            self._recorder.record(correction_id, decision["decision_sha256"])
        record = GateRecord(
            sequence=len(self._records),
            correction_id=correction_id,
            request_digest=digest,
            decision_sha256=decision["decision_sha256"],
            decision_bytes=decision_bytes,
            verdict=decision["abstention"]["verdict"],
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


def assert_replay_idempotent(gate: CorrectionReplayAbstentionGate, envelope: Any) -> GateResult:
    """Prove that a duplicate replay changes neither state nor the decision.

    The first submission may commit; the duplicate must return the same decision
    bytes and leave the ledger snapshot untouched.  Any drift raises
    :class:`IdempotencyViolation`, so a non-idempotent replay cannot pass.
    """

    if not isinstance(gate, CorrectionReplayAbstentionGate):
        raise TypeError("gate must be a CorrectionReplayAbstentionGate")
    first = gate.submit(envelope)
    before = gate.snapshot()
    duplicate = gate.submit(envelope)
    after = gate.snapshot()
    if duplicate.decision_bytes != first.decision_bytes:
        raise IdempotencyViolation(
            "duplicate replay produced different decision bytes"
        )
    if after != before:
        raise IdempotencyViolation("duplicate replay mutated committed state")
    return duplicate


__all__ = [
    "ABSTAIN",
    "ACCEPT_CORRECTION",
    "COMMITTED",
    "CorrectionReplayAbstentionGate",
    "DECISION_SCHEMA_VERSION",
    "GATE_ORDER",
    "GateRecord",
    "GateResult",
    "IdempotencyViolation",
    "JudgmentGate",
    "LIMITS",
    "MAX_CORRECTION_ID_LENGTH",
    "MAX_REPLAY_RECORDS",
    "MAX_REQUEST_BYTES",
    "NOT_EXECUTED",
    "NOT_RECORDED",
    "REPLAYED",
    "REQUEST_SCHEMA_VERSION",
    "ReplayCapacityError",
    "ReplayConflict",
    "ReplayGuardError",
    "RUBRIC_BLOCKED",
    "SchemaError",
    "UNVERIFIED",
    "assert_replay_idempotent",
    "canonicalize_request",
    "evaluate_correction",
]
