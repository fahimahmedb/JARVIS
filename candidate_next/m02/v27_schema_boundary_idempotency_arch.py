"""Atomic schema/freshness admission and idempotent intent-lineage commits.

This adapter reuses the existing structured-intent, argument-lineage and
source-freshness composition in ``v27_r08_schema_idempotency_intent``.  Its
specific boundary is the *intent identifier*, rather than a caller-chosen
idempotency key:

* one submission carries exactly one fully validated structured intent;
* the first accepted ``intent_id`` commits its proposal and argument lineage
  together, after schema, lineage and source-freshness checks have all passed;
* an identical replay returns the first committed lineage without reevaluation
  or another commit;
* any different payload under that identifier is a conflict.  In particular,
  changed argument lineage or lineage evidence can never overwrite the first
  accepted lineage;
* malformed input, stale evidence and rejected lineage create no committed
  intent record and do not consume the identifier.

Canonical SHA-256 fingerprints ignore JSON whitespace and object-key order but
preserve array order.  Returned state is detached from the ledger.  The ledger
is bounded, synchronizes its check/validate/commit sequence, freezes its
validation context at construction and performs no I/O, network access, model
call, wall-clock read or intent execution.  Every result remains
``NOT_EXECUTED`` with ``execution_admitted == False``.  This is a local M02 DEV
candidate (PRODUCT:F04/F05/F06/F07), not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import threading
from typing import Any, Dict, Mapping, Optional, Tuple

try:  # repository-root import
    from candidate_next.m02.source_freshness import SourceRef
    from candidate_next.m02.v27_r08_schema_idempotency_intent import (
        MAX_IDEMPOTENCY_KEY_LENGTH,
        NOT_EXECUTED,
        SUBMISSION_SCHEMA_VERSION,
        BoundaryViolation,
        SubmissionResult,
        evaluate_intent_submission as _evaluate_submission,
        parse_intent_payload,
    )
except ImportError:  # sibling import during direct unittest discovery
    from source_freshness import SourceRef
    from v27_r08_schema_idempotency_intent import (
        MAX_IDEMPOTENCY_KEY_LENGTH,
        NOT_EXECUTED,
        SUBMISSION_SCHEMA_VERSION,
        BoundaryViolation,
        SubmissionResult,
        evaluate_intent_submission as _evaluate_submission,
        parse_intent_payload,
    )


ARCH_SCHEMA_VERSION = "jarvis.intent-lineage-commit.v1"
MAX_INTENT_ID_LENGTH = MAX_IDEMPOTENCY_KEY_LENGTH
MAX_COMMITTED_INTENTS = 10000

ACCEPTED = "ACCEPTED"
COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
REJECTED = "REJECTED"
CONFLICT = "CONFLICT"

CODE_INVALID_ENCODING = "INVALID_ENCODING"
CODE_SINGLE_INTENT_REQUIRED = "SINGLE_INTENT_REQUIRED"
CODE_INTENT_REPLAY_CONFLICT = "INTENT_REPLAY_CONFLICT"
CODE_INTENT_LINEAGE_CONFLICT = "INTENT_LINEAGE_CONFLICT"
CODE_LEDGER_CAPACITY = "INTENT_LEDGER_CAPACITY"
CODE_MALFORMED_SOURCE_REFERENCE = "MALFORMED_SOURCE_REFERENCE"


@dataclass(frozen=True)
class IntentLineageResult:
    """One admission/replay verdict; rejected input is data, not an exception."""

    status: str
    accepted: bool
    committed: bool
    duplicate: bool
    intent_id: Optional[str]
    sequence: Optional[int]
    payload_digest: Optional[str]
    violations: Tuple[BoundaryViolation, ...]
    intent_state: Optional[Dict[str, Any]] = None

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(violation.code for violation in self.violations)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "arch_schema": ARCH_SCHEMA_VERSION,
            "status": self.status,
            "accepted": self.accepted,
            "committed": self.committed,
            "duplicate": self.duplicate,
            "intent_id": self.intent_id,
            "sequence": self.sequence,
            "payload_digest": self.payload_digest,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "violations": [violation.as_dict() for violation in self.violations],
            "intent_state": deepcopy(self.intent_state),
        }


@dataclass(frozen=True)
class _CommittedLineage:
    sequence: int
    intent_id: str
    payload_digest: str
    lineage_digest: str
    state: Dict[str, Any]


def _violation(code: str, path: str, message: str) -> BoundaryViolation:
    return BoundaryViolation(code, path, message)


def _canonical_digest(value: Any) -> Optional[str]:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        return None
    return hashlib.sha256(encoded).hexdigest()


def payload_fingerprint(raw: Any) -> Optional[str]:
    """Return the canonical payload SHA-256, or ``None`` for invalid JSON."""

    payload, violations = parse_intent_payload(raw)
    if payload is None or violations:
        return None
    return _canonical_digest(payload)


def _optimistic_intent_id(payload: Mapping[str, Any]) -> Optional[str]:
    """Extract an existing-ledger lookup key without trusting its validity."""

    proposal = payload.get("intent")
    if type(proposal) is not dict:
        return None
    intents = proposal.get("intents")
    if type(intents) is not list or len(intents) != 1 or type(intents[0]) is not dict:
        return None
    intent_id = intents[0].get("intent_id")
    if (
        type(intent_id) is not str
        or not intent_id
        or intent_id != intent_id.strip()
        or len(intent_id) > MAX_INTENT_ID_LENGTH
    ):
        return None
    return intent_id


def _lineage_digest(payload: Mapping[str, Any]) -> Optional[str]:
    return _canonical_digest(
        {"lineage": payload.get("lineage"), "evidence": payload.get("evidence")}
    )


def _validate(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> SubmissionResult:
    """Call the real composition and fail closed on malformed freshness input."""

    try:
        return _evaluate_submission(
            raw,
            envelope,
            source_refs=source_refs,
            current_versions=current_versions,
            current_acl=current_acl,
            reference_time=reference_time,
        )
    except (TypeError, ValueError):
        # ``SourceRef`` construction and the real freshness boundary use these
        # exception types for malformed caller-supplied registries.  No registry
        # details are echoed and no intent state is produced.
        return SubmissionResult(
            False,
            None,
            False,
            (
                _violation(
                    CODE_MALFORMED_SOURCE_REFERENCE,
                    "source_refs",
                    "Freshness references and registries must be well-typed and bounded.",
                ),
            ),
            None,
        )


def validate_intent_lineage(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> SubmissionResult:
    """Statelessly run the real schema/lineage/freshness admission pipeline."""

    return _validate(
        raw,
        envelope,
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )


def _rejected(
    violations: Tuple[BoundaryViolation, ...],
    *,
    intent_id: Optional[str] = None,
    payload_digest: Optional[str] = None,
    duplicate: bool = False,
    conflict: bool = False,
) -> IntentLineageResult:
    return IntentLineageResult(
        CONFLICT if conflict else REJECTED,
        False,
        False,
        duplicate,
        intent_id,
        None,
        payload_digest,
        tuple(violations),
        None,
    )


def _from_rejected_validation(
    validation: SubmissionResult,
    *,
    intent_id: Optional[str],
    payload_digest: Optional[str],
) -> IntentLineageResult:
    return _rejected(
        validation.violations,
        intent_id=intent_id,
        payload_digest=payload_digest,
    )


def _committed_state(
    payload: Mapping[str, Any], intent_id: str, sequence: int, digest: str
) -> Dict[str, Any]:
    """Bind the complete first proposal and lineage in one detached record."""

    return {
        "arch_schema": ARCH_SCHEMA_VERSION,
        "intent_id": intent_id,
        "sequence": sequence,
        "payload_digest": digest,
        "proposal": deepcopy(payload["intent"]),
        "lineage": deepcopy(payload["lineage"]),
        "lineage_evidence": deepcopy(payload["evidence"]),
        "lineage_status": "LINEAGE_ADMITTED",
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
    }


class IntentLineageLedger:
    """Bounded, atomic, in-memory ledger keyed by committed ``intent_id``."""

    def __init__(
        self,
        envelope: Any,
        *,
        source_refs: Mapping[str, SourceRef],
        current_versions: Mapping[str, str],
        current_acl: Mapping[str, bool],
        reference_time: Any,
    ) -> None:
        # Later caller mutation cannot silently change admission semantics.
        self._envelope = deepcopy(envelope)
        self._source_refs = deepcopy(source_refs)
        self._current_versions = deepcopy(current_versions)
        self._current_acl = deepcopy(current_acl)
        self._reference_time = deepcopy(reference_time)
        self._records: Dict[str, _CommittedLineage] = {}
        self._evaluations = 0
        self._lock = threading.Lock()

    @property
    def committed_count(self) -> int:
        return len(self._records)

    @property
    def accepted_count(self) -> int:
        return self.committed_count

    @property
    def evaluation_count(self) -> int:
        """Full downstream evaluations; parse failures and replays are excluded."""

        return self._evaluations

    @property
    def accepted_intent_ids(self) -> Tuple[str, ...]:
        return tuple(sorted(self._records))

    @property
    def state(self) -> Dict[str, Dict[str, Any]]:
        ordered = sorted(self._records.values(), key=lambda record: record.sequence)
        return {record.intent_id: deepcopy(record.state) for record in ordered}

    @property
    def records(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(
            deepcopy(record.state)
            for record in sorted(
                self._records.values(), key=lambda record: record.sequence
            )
        )

    def record_for(self, intent_id: str) -> Optional[Dict[str, Any]]:
        record = self._records.get(intent_id)
        return None if record is None else deepcopy(record.state)

    def _recorded_result(
        self, record: _CommittedLineage, status: str, committed: bool, duplicate: bool
    ) -> IntentLineageResult:
        return IntentLineageResult(
            status,
            True,
            committed,
            duplicate,
            record.intent_id,
            record.sequence,
            record.payload_digest,
            (),
            deepcopy(record.state),
        )

    def _conflict(
        self,
        record: _CommittedLineage,
        payload: Mapping[str, Any],
        digest: str,
    ) -> IntentLineageResult:
        lineage_changed = _lineage_digest(payload) != record.lineage_digest
        code = (
            CODE_INTENT_LINEAGE_CONFLICT
            if lineage_changed
            else CODE_INTENT_REPLAY_CONFLICT
        )
        subject = "argument lineage/evidence" if lineage_changed else "payload"
        return _rejected(
            (
                _violation(
                    code,
                    "intent_id",
                    f"This intent identifier is committed to a different {subject}; "
                    "the first accepted lineage was kept unchanged.",
                ),
            ),
            intent_id=record.intent_id,
            payload_digest=digest,
            duplicate=True,
            conflict=True,
        )

    def submit(self, raw: Any) -> IntentLineageResult:
        """Validate and commit once, replay exactly, or reject without overwrite."""

        with self._lock:
            payload, parse_violations = parse_intent_payload(raw)
            if payload is None:
                return _rejected(parse_violations)

            digest = _canonical_digest(payload)
            if digest is None:
                return _rejected(
                    (
                        _violation(
                            CODE_INVALID_ENCODING,
                            "$",
                            "Payload must be canonical UTF-8 JSON data.",
                        ),
                    )
                )

            # Only a syntactically extractable id can address an existing record.
            # Full validation still decides whether a new submission is admissible.
            intent_id = _optimistic_intent_id(payload)
            if intent_id is not None:
                recorded = self._records.get(intent_id)
                if recorded is not None:
                    if digest == recorded.payload_digest:
                        return self._recorded_result(
                            recorded, REPLAYED, committed=False, duplicate=True
                        )
                    return self._conflict(recorded, payload, digest)

            validation = _validate(
                raw,
                self._envelope,
                source_refs=self._source_refs,
                current_versions=self._current_versions,
                current_acl=self._current_acl,
                reference_time=self._reference_time,
            )
            self._evaluations += 1
            if not validation.accepted:
                return _from_rejected_validation(
                    validation, intent_id=intent_id, payload_digest=digest
                )

            # The shared pipeline accepts batches; this lineage-commit boundary is
            # deliberately one intent per atomic record.
            intents = payload["intent"]["intents"]
            if len(intents) != 1:
                return _rejected(
                    (
                        _violation(
                            CODE_SINGLE_INTENT_REQUIRED,
                            "$.intent.intents",
                            "Exactly one intent is required per lineage commit.",
                        ),
                    ),
                    payload_digest=digest,
                )
            intent_id = intents[0]["intent_id"]

            if len(self._records) >= MAX_COMMITTED_INTENTS:
                return _rejected(
                    (
                        _violation(
                            CODE_LEDGER_CAPACITY,
                            "intent_id",
                            f"At most {MAX_COMMITTED_INTENTS} intents can be committed.",
                        ),
                    ),
                    intent_id=intent_id,
                    payload_digest=digest,
                )

            sequence = len(self._records)
            record = _CommittedLineage(
                sequence,
                intent_id,
                digest,
                _lineage_digest(payload),
                _committed_state(payload, intent_id, sequence, digest),
            )
            # Sole commit boundary: every admission layer has already passed.
            self._records[intent_id] = record
            return self._recorded_result(
                record, COMMITTED, committed=True, duplicate=False
            )


# Descriptive alias for consumers that name the boundary rather than its state.
SchemaBoundaryIdempotencyLedger = IntentLineageLedger


__all__ = [
    "ACCEPTED",
    "ARCH_SCHEMA_VERSION",
    "CODE_INTENT_LINEAGE_CONFLICT",
    "CODE_INTENT_REPLAY_CONFLICT",
    "CODE_INVALID_ENCODING",
    "CODE_LEDGER_CAPACITY",
    "CODE_MALFORMED_SOURCE_REFERENCE",
    "CODE_SINGLE_INTENT_REQUIRED",
    "COMMITTED",
    "CONFLICT",
    "IntentLineageLedger",
    "IntentLineageResult",
    "MAX_COMMITTED_INTENTS",
    "MAX_INTENT_ID_LENGTH",
    "NOT_EXECUTED",
    "REJECTED",
    "REPLAYED",
    "SUBMISSION_SCHEMA_VERSION",
    "SchemaBoundaryIdempotencyLedger",
    "SourceRef",
    "payload_fingerprint",
    "validate_intent_lineage",
]
