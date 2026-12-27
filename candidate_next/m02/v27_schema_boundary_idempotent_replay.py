"""Bounded schema boundary checks and idempotent replay for structured intents.

This module layers two guarantees on the repository's existing strict intent
validator (``structured_intent_schema.validate_structured_intent``):

* explicit length and cardinality boundaries for the replay path, so min and
  max inputs and enum edges are accepted or refused deterministically with
  stable error codes instead of silently growing an in-memory ledger;
* one-shot idempotent replay: an intent payload is committed under one
  idempotency key, an identical replay returns the exact original outcome and
  appends no second effect, and a mutated payload under the same key raises
  ``ReplayConflictError`` while the original record stays untouched.

Validation is fail-closed and runs entirely before any ledger mutation: a
malformed nested schema, an unknown field, or a non-canonical value leaves no
partial state.  Payload identity is canonical sorted-key UTF-8 JSON, so object
key insertion order never changes the digest while array order always does.
The single dictionary assignment that commits a record is the crash boundary;
effects are appended only after that assignment, so a replay can never
duplicate one.

Nothing here retrieves evidence, calls a model, or executes an intent.  Every
committed outcome records ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted == False``.  This is a local M02 candidate, not a product
or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Tuple

try:  # repository-root import
    from candidate_next.m02.structured_intent_schema import (
        SCHEMA_VERSION,
        ValidationResult,
        validate_structured_intent,
    )
except ImportError:  # sibling import during direct test discovery
    from structured_intent_schema import (
        SCHEMA_VERSION,
        ValidationResult,
        validate_structured_intent,
    )

REPLAY_SCHEMA_VERSION = "jarvis.intent-replay.v1"
COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
NOT_EXECUTED = "NOT_EXECUTED"

MIN_IDEMPOTENCY_KEY_LENGTH = 1
MAX_IDEMPOTENCY_KEY_LENGTH = 128
MAX_INTENT_ID_LENGTH = 64
MAX_TOKEN_LENGTH = 128
MAX_EVIDENCE_NEED_LENGTH = 64
MIN_INTENTS = 1
MAX_INTENTS = 16
MAX_EVIDENCE_NEEDS = 8
MAX_REQUEST_BYTES = 262144
MAX_REPLAY_RECORDS = 10000

_IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

# Fixed traversal order keeps boundary refusals deterministic for identical
# content regardless of dict insertion order.
_INTENT_FIELD_LIMITS: Tuple[Tuple[str, int], ...] = (
    ("intent_id", MAX_INTENT_ID_LENGTH),
    ("intent", MAX_TOKEN_LENGTH),
    ("source", MAX_TOKEN_LENGTH),
    ("revision", MAX_TOKEN_LENGTH),
    ("right", MAX_TOKEN_LENGTH),
    ("actual_effect", MAX_TOKEN_LENGTH),
)


class BoundaryReplayError(ValueError):
    """Base deterministic refusal with a stable code and schema path."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class SchemaBoundaryError(BoundaryReplayError):
    """The intent payload or key fails the bounded strict schema."""


class ReplayConflictError(BoundaryReplayError):
    """A committed idempotency key was reused for a different payload."""

    def __init__(
        self, idempotency_key: str, expected_digest: str, actual_digest: str
    ) -> None:
        super().__init__(
            "REPLAY_CONFLICT",
            "idempotency_key",
            "Idempotency key is already committed to a different intent payload.",
        )
        self.idempotency_key = idempotency_key
        self.expected_digest = expected_digest
        self.actual_digest = actual_digest


class ReplayCapacityError(BoundaryReplayError):
    """A new record would exceed the bounded in-memory ledger."""


def validate_idempotency_key(value: Any) -> str:
    """Return a valid idempotency key or raise a stable ``SchemaBoundaryError``."""

    if type(value) is not str:
        raise SchemaBoundaryError(
            "KEY_NOT_TEXT", "idempotency_key", "Idempotency key must be a string."
        )
    if len(value) < MIN_IDEMPOTENCY_KEY_LENGTH:
        raise SchemaBoundaryError(
            "KEY_EMPTY", "idempotency_key", "Idempotency key must not be empty."
        )
    if len(value) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise SchemaBoundaryError(
            "KEY_OVERSIZED",
            "idempotency_key",
            f"Idempotency key exceeds {MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    if _IDEMPOTENCY_KEY.fullmatch(value) is None:
        raise SchemaBoundaryError(
            "KEY_MALFORMED",
            "idempotency_key",
            "Idempotency key must match [A-Za-z0-9][A-Za-z0-9._:-]* with no whitespace.",
        )
    return value


def _check_boundaries(proposal: Any) -> None:
    """Apply replay-path length and cardinality bounds to an accepted proposal.

    Structural conformance is guaranteed because this runs only after
    ``validate_structured_intent`` returned an accepted result; the traversal
    here covers the bounds the base schema does not express.
    """

    intents = proposal["intents"]
    if len(intents) > MAX_INTENTS:
        raise SchemaBoundaryError(
            "LIST_OVERSIZED",
            "$.intents",
            f"Array exceeds {MAX_INTENTS} intents.",
        )
    for index, intent in enumerate(intents):
        path = f"$.intents[{index}]"
        for name, limit in _INTENT_FIELD_LIMITS:
            if len(intent[name]) > limit:
                raise SchemaBoundaryError(
                    "FIELD_OVERSIZED",
                    f"{path}.{name}",
                    f"String exceeds {limit} characters.",
                )
        needs = intent["evidence_needs"]
        if len(needs) > MAX_EVIDENCE_NEEDS:
            raise SchemaBoundaryError(
                "LIST_OVERSIZED",
                f"{path}.evidence_needs",
                f"Array exceeds {MAX_EVIDENCE_NEEDS} evidence needs.",
            )
        for need_index, need in enumerate(needs):
            if len(need) > MAX_EVIDENCE_NEED_LENGTH:
                raise SchemaBoundaryError(
                    "FIELD_OVERSIZED",
                    f"{path}.evidence_needs[{need_index}]",
                    f"String exceeds {MAX_EVIDENCE_NEED_LENGTH} characters.",
                )


def validate_intent_payload(proposal: Any, envelope: Any) -> ValidationResult:
    """Return the accepted validation result or raise a stable refusal.

    The first error of the base validator is authoritative, so the same
    content always produces the same code and path.  Boundary refusals run
    after schema and semantic conformance, keeping one deterministic order:
    shape first, grant and semantics second, replay bounds third.
    """

    result = validate_structured_intent(proposal, envelope)
    if not result.accepted:
        if result.errors:
            first = result.errors[0]
            raise SchemaBoundaryError(first.code, first.path, first.message)
        raise SchemaBoundaryError(
            "NOT_ACCEPTED", "$", "The intent payload was not accepted."
        )
    _check_boundaries(proposal)
    return result


def _canonical_bytes(value: Any, path: str) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise SchemaBoundaryError(
            "INVALID_CANONICAL_VALUE",
            path,
            "Value is not canonical finite UTF-8 JSON data.",
        ) from exc


def canonical_request_bytes(proposal: Any, envelope: Any) -> Tuple[bytes, str]:
    """Validate and return canonical payload bytes with their sha256 digest.

    This is the replay identity: content-equal payloads serialize identically
    regardless of object key insertion order; any content change differs.
    """

    validate_intent_payload(proposal, envelope)
    canonical = _canonical_bytes(
        {"proposal": proposal, "envelope": envelope}, "$"
    )
    if len(canonical) > MAX_REQUEST_BYTES:
        raise SchemaBoundaryError(
            "OVERSIZED_REQUEST",
            "$",
            f"Canonical payload exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return canonical, hashlib.sha256(canonical).hexdigest()


def _decision_bytes(intent_count: int, request_digest: str) -> bytes:
    return _canonical_bytes(
        {
            "schema_version": REPLAY_SCHEMA_VERSION,
            "decision": "ACCEPTED",
            "intent_count": intent_count,
            "request_digest": request_digest,
            "execution_status": NOT_EXECUTED,
            "execution_admitted": False,
        },
        "decision",
    )


def _prepare(
    proposal: Any, envelope: Any, idempotency_key: Any
) -> Tuple[str, bytes, str, int]:
    """Validate everything before any ledger state can be touched."""

    key = validate_idempotency_key(idempotency_key)
    result = validate_intent_payload(proposal, envelope)
    canonical = _canonical_bytes({"proposal": proposal, "envelope": envelope}, "$")
    if len(canonical) > MAX_REQUEST_BYTES:
        raise SchemaBoundaryError(
            "OVERSIZED_REQUEST",
            "$",
            f"Canonical payload exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return key, canonical, hashlib.sha256(canonical).hexdigest(), result.intent_count


@dataclass(frozen=True)
class ReplayRecord:
    """One committed delivery; request bytes are omitted from repr."""

    sequence: int
    idempotency_key: str
    request_digest: str
    decision_bytes: bytes
    intent_count: int
    effect_sequence: int
    request_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class ReplayOutcome:
    """A committed or replayed result; only a new commit requests emission."""

    status: str
    idempotency_key: str
    request_digest: str
    decision_bytes: bytes
    sequence: int
    effect_sequence: int
    intent_count: int

    @property
    def committed(self) -> bool:
        return self.status == COMMITTED

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAYED

    @property
    def should_emit(self) -> bool:
        return self.status == COMMITTED


class IntentReplayGuard:
    """Bounded fail-closed ledger with idempotent replay and conflict refusal."""

    def __init__(self, max_records: int = MAX_REPLAY_RECORDS) -> None:
        if type(max_records) is not int or not 1 <= max_records <= MAX_REPLAY_RECORDS:
            raise ValueError(
                f"max_records must be an integer between 1 and {MAX_REPLAY_RECORDS}."
            )
        self._max_records = max_records
        self._records: dict[str, ReplayRecord] = {}
        self._effects: list[dict[str, Any]] = []

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def effect_count(self) -> int:
        return len(self._effects)

    @property
    def records(self) -> Tuple[ReplayRecord, ...]:
        return tuple(sorted(self._records.values(), key=lambda r: r.sequence))

    @property
    def effects(self) -> Tuple[dict, ...]:
        """Detached copy of the append-only committed-effect log."""

        return tuple(deepcopy(effect) for effect in self._effects)

    def submit(
        self, proposal: Any, envelope: Any, idempotency_key: Any
    ) -> ReplayOutcome:
        """Commit once, replay identical bytes, or refuse a conflicting payload.

        Every validation and canonicalization step happens before the first
        state mutation, so refusals never leave partial state.  The single
        dictionary assignment below is the commit boundary: once it has run,
        any identical submission resolves to the stored outcome and appends no
        second effect.
        """

        key, request_bytes, digest, intent_count = _prepare(
            proposal, envelope, idempotency_key
        )
        recorded = self._records.get(key)
        if recorded is not None:
            if recorded.request_digest != digest:
                raise ReplayConflictError(key, recorded.request_digest, digest)
            return ReplayOutcome(
                REPLAYED,
                key,
                digest,
                recorded.decision_bytes,
                recorded.sequence,
                recorded.effect_sequence,
                recorded.intent_count,
            )

        if len(self._records) >= self._max_records:
            raise ReplayCapacityError(
                "REPLAY_CAPACITY",
                "idempotency_key",
                f"At most {self._max_records} committed records are accepted.",
            )

        decision_bytes = _decision_bytes(intent_count, digest)
        effect_sequence = len(self._effects)
        record = ReplayRecord(
            sequence=len(self._records),
            idempotency_key=key,
            request_digest=digest,
            decision_bytes=decision_bytes,
            intent_count=intent_count,
            effect_sequence=effect_sequence,
            request_bytes=request_bytes,
        )
        # Commit precedes any observable result: a replay after this point
        # returns the stored outcome and can never append a duplicate effect.
        self._records[key] = record
        self._effects.append(
            {
                "sequence": effect_sequence,
                "idempotency_key": key,
                "request_digest": digest,
                "intent_count": intent_count,
            }
        )
        return ReplayOutcome(
            COMMITTED, key, digest, decision_bytes, record.sequence,
            effect_sequence, intent_count,
        )


__all__ = [
    "COMMITTED",
    "BoundaryReplayError",
    "IntentReplayGuard",
    "MAX_EVIDENCE_NEEDS",
    "MAX_EVIDENCE_NEED_LENGTH",
    "MAX_IDEMPOTENCY_KEY_LENGTH",
    "MAX_INTENTS",
    "MAX_INTENT_ID_LENGTH",
    "MAX_REPLAY_RECORDS",
    "MAX_REQUEST_BYTES",
    "MAX_TOKEN_LENGTH",
    "MIN_IDEMPOTENCY_KEY_LENGTH",
    "MIN_INTENTS",
    "NOT_EXECUTED",
    "REPLAYED",
    "REPLAY_SCHEMA_VERSION",
    "ReplayCapacityError",
    "ReplayConflictError",
    "ReplayOutcome",
    "ReplayRecord",
    "SCHEMA_VERSION",
    "SchemaBoundaryError",
    "canonical_request_bytes",
    "validate_idempotency_key",
    "validate_intent_payload",
]
