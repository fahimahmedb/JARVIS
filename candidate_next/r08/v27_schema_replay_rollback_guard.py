"""Rollback-safety auditing bound to schema-replay idempotency (V27 R08).

This candidate binds the replay-idempotency semantics already admitted in
``candidate_next/m02/v27_idempotent_schema_replay_guard.py`` (single-commit
ledger, canonical-bytes identity, ``COMMITTED``/``REPLAYED`` statuses) and in
``candidate_next/m02/v27_r08_schema_idempotency_intent.py`` (one idempotency
key bound to one canonical payload fingerprint) to an explicit rollback
safety audit.  It is the R08 contribution toward PRODUCT:F04 and PRODUCT:F05.

The guard consumes one bounded, strictly typed schema-replay operation per
submission: a strict JSON object carrying the operation ``schema_version``,
an ``intent_id``, the schema ``boundary`` it targets, the ``base_digest`` the
submitter expects the boundary to be at, and the new ``schema`` object.
Submission order of decisions is fixed and fail-closed:

1. structural validation -- a malformed or non-conforming operation raises
   ``SchemaError`` before any ledger, state or audit access; nothing is
   recorded and nothing changes;
2. duplicate-intent detection -- an identical payload replayed under an
   already-committed ``(boundary, intent_id)`` is a duplicate: the guard
   emits one rollback-safe ``REPLAY`` audit record (state unchanged, no new
   snapshot, the record points at the original snapshot) and returns the
   recorded identity with ``status == REPLAYED``; no state mutation occurs;
3. non-idempotent replay -- the same ``(boundary, intent_id)`` carrying any
   different payload raises ``ReplayConflictError``; the committed record,
   state and audit log are all left untouched and no audit record is added;
4. schema mismatch -- a new intent whose ``base_digest`` does not equal the
   boundary's current state digest raises ``SchemaMismatchError``; because
   the operation never applied, no rollback audit record exists for it and
   no state changed;
5. commit -- only a first, valid, compare-and-swap-matching operation
   advances the boundary state, pushes an immutable LIFO rollback snapshot
   and emits a rollback-safe ``COMMIT`` audit record.

``rollback()`` restores the most recent snapshot, removes the corresponding
intent record so the operation may legitimately be re-applied, and emits a
``ROLLED_BACK`` audit record bound to the original commit record.
``verify_audit_chain()`` deterministically reconstructs the per-boundary
state from the audit trail alone and refuses any divergence, so the audit
log is an independently checkable rollback ledger rather than a narrative.

No I/O, no network, no model, no wall clock, no secrets, no production
state.  Every result and record keeps the execution boundary explicit:
``execution_status == "NOT_EXECUTED"`` and ``authority_granted is False``.
Scope: local DEV candidate component for R08/M02 integration; not a product
or model qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
from typing import Any, Dict, Optional, Tuple

REPLAY_SCHEMA_VERSION = "jarvis.schema-replay-rollback.v1"
AUDIT_SCHEMA_VERSION = "jarvis.schema-replay-rollback-audit.v1"
COMMIT = "COMMIT"
REPLAY = "REPLAY"
ROLLBACK = "ROLLBACK"
NOT_EXECUTED = "NOT_EXECUTED"
INITIAL_STATE_DIGEST = hashlib.sha256(
    b"jarvis.schema-replay-rollback.initial"
).hexdigest()

MAX_ID_LENGTH = 128
MAX_SCHEMA_DEPTH = 8
MAX_CONTAINER_ITEMS = 64
MAX_STRING_LENGTH = 8192
MAX_NUMBER_DIGITS = 32
MAX_REQUEST_BYTES = 65536
MAX_COMMITTED_OPS = 512
MAX_AUDIT_RECORDS = 512

_OPERATION_KEYS = frozenset(
    ("schema_version", "intent_id", "boundary", "base_digest", "schema")
)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class RollbackGuardError(ValueError):
    """Base deterministic refusal with a stable code and schema path."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class SchemaError(RollbackGuardError):
    """The operation does not conform to the bounded replay schema."""


class SchemaMismatchError(RollbackGuardError):
    """The submitted base_digest is not the boundary's current state digest.

    The operation never applied, so it produced no state change and no
    rollback audit record.
    """

    def __init__(self, boundary: str, expected_digest: str, actual_digest: str) -> None:
        super().__init__(
            "SCHEMA_MISMATCH",
            "base_digest",
            "base_digest does not match the boundary's current state digest.",
        )
        self.boundary = boundary
        self.expected_digest = expected_digest
        self.actual_digest = actual_digest


class ReplayConflictError(RollbackGuardError):
    """A committed (boundary, intent_id) was reused for a different payload."""

    def __init__(
        self,
        boundary: str,
        intent_id: str,
        expected_fingerprint: str,
        actual_fingerprint: str,
    ) -> None:
        super().__init__(
            "REPLAY_PAYLOAD_MISMATCH",
            "intent_id",
            "Intent id is already committed to a different payload.",
        )
        self.boundary = boundary
        self.intent_id = intent_id
        self.expected_fingerprint = expected_fingerprint
        self.actual_fingerprint = actual_fingerprint


class GuardCapacityError(RollbackGuardError):
    """Recording another op or audit entry would exceed a bounded ledger."""


class RollbackUnavailableError(RollbackGuardError):
    """No committed snapshot remains to roll back."""


class AuditChainError(RollbackGuardError):
    """The audit trail does not reconstruct to the guard's live state."""


def _reject(code: str, path: str, message: str) -> None:
    raise SchemaError(code, path, message)


def _text(value: Any, path: str, limit: int, *, identifier: bool = False) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string.")
    if not value:
        _reject("EMPTY_FIELD", path, "String must not be empty.")
    if identifier:
        # The identifier pattern already bounds length and the character set,
        # so an over-long identifier is refused as invalid, not as oversized.
        if _IDENTIFIER.fullmatch(value) is None:
            _reject(
                "INVALID_FIELD_VALUE", path, "String is not a valid identifier."
            )
    elif len(value) > limit:
        _reject("OVERSIZED_FIELD", path, f"String exceeds {limit} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _reject("INVALID_ENCODING", path, "String must contain Unicode scalar values.")
    if value != value.strip():
        _reject("INVALID_FIELD_VALUE", path, "String must be trimmed.")
    return value


def _canonical_bytes(value: Any, path: str) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        raise SchemaError(
            "INVALID_ENCODING", path, "Value is not canonical UTF-8 JSON data."
        ) from exc


def _normalize_schema(value: Any, path: str, depth: int) -> Any:
    if depth > MAX_SCHEMA_DEPTH:
        _reject(
            "OVERSIZED_FIELD", path, f"Schema nests deeper than {MAX_SCHEMA_DEPTH}."
        )
    kind = type(value)
    if kind is dict:
        if any(type(key) is not str for key in value):
            _reject("INVALID_TYPE", path, "Schema object keys must be strings.")
        if not value:
            _reject("EMPTY_FIELD", path, "Schema object must not be empty.")
        if len(value) > MAX_CONTAINER_ITEMS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Schema object exceeds {MAX_CONTAINER_ITEMS} entries.",
            )
        return {
            key: _normalize_schema(item, f"{path}.{key}", depth + 1)
            for key, item in value.items()
        }
    if kind is list:
        if not value:
            _reject("EMPTY_FIELD", path, "Schema array must not be empty.")
        if len(value) > MAX_CONTAINER_ITEMS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Schema array exceeds {MAX_CONTAINER_ITEMS} entries.",
            )
        return [
            _normalize_schema(item, f"{path}[{index}]", depth + 1)
            for index, item in enumerate(value)
        ]
    if kind is str:
        return _text(value, path, MAX_STRING_LENGTH)
    if kind is bool:
        return value
    if kind is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
            )
        return value
    if kind is float:
        if not math.isfinite(value):
            _reject("INVALID_FIELD_VALUE", path, "Number must be finite.")
        return value
    if value is None:
        return None
    _reject("INVALID_TYPE", path, "Expected a finite JSON-compatible value.")


def validate_operation(operation: Any) -> Dict[str, Any]:
    """Return a detached normalized operation or raise ``SchemaError``.

    Nothing is recorded and no guard state is consulted; a rejected
    operation can never leave an audit trace.
    """

    if type(operation) is not dict:
        _reject("INVALID_TYPE", "$", "Expected an operation object.")
    if any(type(key) is not str for key in operation):
        _reject("INVALID_TYPE", "$", "Operation keys must be strings.")
    keys = set(operation)
    missing = sorted(_OPERATION_KEYS - keys)
    if missing:
        _reject("MISSING_FIELD", f"$.{missing[0]}", "Required field is absent.")
    unknown = sorted(keys - _OPERATION_KEYS)
    if unknown:
        _reject(
            "UNSUPPORTED_FIELD",
            f"$.{unknown[0]}",
            "Field is not part of this schema.",
        )
    schema_version = operation["schema_version"]
    if type(schema_version) is not str or schema_version != REPLAY_SCHEMA_VERSION:
        _reject(
            "UNSUPPORTED_SCHEMA_VERSION",
            "$.schema_version",
            f"Expected {REPLAY_SCHEMA_VERSION}.",
        )
    intent_id = _text(
        operation["intent_id"], "$.intent_id", MAX_ID_LENGTH, identifier=True
    )
    boundary = _text(
        operation["boundary"], "$.boundary", MAX_ID_LENGTH, identifier=True
    )
    base_digest = operation["base_digest"]
    if type(base_digest) is not str or _SHA256.fullmatch(base_digest) is None:
        _reject(
            "INVALID_FIELD_VALUE",
            "$.base_digest",
            "base_digest must be lowercase sha256 hex.",
        )
    if type(operation["schema"]) is not dict:
        _reject("INVALID_TYPE", "$.schema", "Expected a schema object.")
    schema = _normalize_schema(operation["schema"], "$.schema", 1)
    normalized = {
        "schema_version": REPLAY_SCHEMA_VERSION,
        "intent_id": intent_id,
        "boundary": boundary,
        "base_digest": base_digest,
        "schema": schema,
    }
    canonical = _canonical_bytes(normalized, "$")
    if len(canonical) > MAX_REQUEST_BYTES:
        _reject(
            "OVERSIZED_FIELD",
            "$",
            f"Canonical operation exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return normalized


def operation_fingerprint(normalized: Dict[str, Any]) -> str:
    """Canonical SHA-256 fingerprint binding an intent to one exact payload.

    Key order and whitespace are not payload content: two operations with
    equal normalized content share one fingerprint.
    """

    return hashlib.sha256(_canonical_bytes(normalized, "$")).hexdigest()


def _boundary_state_digest(
    prior_digest: str, boundary: str, intent_id: str, schema: Any
) -> str:
    material = _canonical_bytes(
        {
            "boundary": boundary,
            "intent_id": intent_id,
            "prior": prior_digest,
            "schema": schema,
        },
        "$.state",
    )
    return hashlib.sha256(b"state\0" + material).hexdigest()


@dataclass(frozen=True)
class AuditRecord:
    """One immutable rollback-audit entry; identity fields are canonical."""

    sequence: int
    kind: str
    boundary: str
    intent_id: str
    fingerprint: str
    state_digest_before: str
    state_digest_after: str
    state_changed: bool
    snapshot_id: int
    rollback_of: Optional[int]
    rollback_safe: bool
    execution_status: str
    authority_granted: bool

    def as_dict(self) -> Dict[str, Any]:
        return {
            "audit_schema": AUDIT_SCHEMA_VERSION,
            "sequence": self.sequence,
            "kind": self.kind,
            "boundary": self.boundary,
            "intent_id": self.intent_id,
            "fingerprint": self.fingerprint,
            "state_digest_before": self.state_digest_before,
            "state_digest_after": self.state_digest_after,
            "state_changed": self.state_changed,
            "snapshot_id": self.snapshot_id,
            "rollback_of": self.rollback_of,
            "rollback_safe": self.rollback_safe,
            "execution_status": self.execution_status,
            "authority_granted": self.authority_granted,
        }


@dataclass(frozen=True)
class ReplayResult:
    """Committed or replayed outcome; only a new commit applies state."""

    status: str
    boundary: str
    intent_id: str
    fingerprint: str
    sequence: int
    snapshot_id: int
    state_digest: str

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAY

    @property
    def committed(self) -> bool:
        return self.status == COMMIT

    @property
    def should_apply(self) -> bool:
        return self.status == COMMIT


@dataclass(frozen=True)
class RollbackResult:
    """Outcome of one successful LIFO rollback."""

    boundary: str
    intent_id: str
    restored_digest: str
    sequence: int
    snapshot_id: int
    rolled_back_of: int


@dataclass(frozen=True)
class _Commit:
    intent_id: str = field(repr=False)
    fingerprint: str
    state_digest: str
    snapshot_id: int
    audit_sequence: int


@dataclass(frozen=True)
class _Snapshot:
    snapshot_id: int
    boundary: str
    intent_id: str
    fingerprint: str
    prior_digest: str
    existed_before: bool
    commit_audit_sequence: int
    state_digest_after: str


class SchemaRollbackGuard:
    """Bounded replay ledger whose every accepted transition is rollback-audited.

    The single state mutation of a commit happens only after validation,
    duplicate detection, conflict rejection and the compare-and-swap on the
    boundary digest; every refusal path is checked to leave ledger, state,
    snapshots and audit log exactly as found.
    """

    def __init__(self) -> None:
        self._digests: Dict[str, str] = {}
        self._committed: Dict[Tuple[str, str], _Commit] = {}
        self._snapshots: list[_Snapshot] = []
        self._audit: list[AuditRecord] = []

    @property
    def audit_records(self) -> Tuple[AuditRecord, ...]:
        return tuple(self._audit)

    @property
    def audit_count(self) -> int:
        return len(self._audit)

    @property
    def committed_count(self) -> int:
        return len(self._committed)

    @property
    def snapshot_count(self) -> int:
        return len(self._snapshots)

    def state_digests(self) -> Dict[str, str]:
        """Detached copy of the live per-boundary state digests."""

        return dict(self._digests)

    def boundary_digest(self, boundary: str) -> str:
        return self._digests.get(boundary, INITIAL_STATE_DIGEST)

    def committed_keys(self) -> Tuple[Tuple[str, str], ...]:
        return tuple(sorted(self._committed))

    def submit(self, operation: Any) -> ReplayResult:
        """Commit once, replay identically, or refuse without side effects."""

        normalized = validate_operation(operation)
        fingerprint = operation_fingerprint(normalized)
        boundary = normalized["boundary"]
        intent_id = normalized["intent_id"]
        key = (boundary, intent_id)
        current_digest = self.boundary_digest(boundary)
        recorded = self._committed.get(key)

        if recorded is not None:
            if recorded.fingerprint != fingerprint:
                raise ReplayConflictError(
                    boundary, intent_id, recorded.fingerprint, fingerprint
                )
            # Duplicate detected before any mutation: emit the rollback-safe
            # audit record and return the recorded identity unchanged.
            if len(self._audit) >= MAX_AUDIT_RECORDS:
                raise GuardCapacityError(
                    "CAPACITY_EXCEEDED",
                    "$",
                    f"At most {MAX_AUDIT_RECORDS} audit records are accepted.",
                )
            self._audit.append(
                AuditRecord(
                    sequence=len(self._audit),
                    kind=REPLAY,
                    boundary=boundary,
                    intent_id=intent_id,
                    fingerprint=fingerprint,
                    state_digest_before=current_digest,
                    state_digest_after=current_digest,
                    state_changed=False,
                    snapshot_id=recorded.snapshot_id,
                    rollback_of=None,
                    rollback_safe=True,
                    execution_status=NOT_EXECUTED,
                    authority_granted=False,
                )
            )
            return ReplayResult(
                status=REPLAY,
                boundary=boundary,
                intent_id=intent_id,
                fingerprint=fingerprint,
                sequence=recorded.audit_sequence,
                snapshot_id=recorded.snapshot_id,
                state_digest=current_digest,
            )

        expected_base = current_digest
        if normalized["base_digest"] != expected_base:
            raise SchemaMismatchError(boundary, expected_base, normalized["base_digest"])

        if len(self._committed) >= MAX_COMMITTED_OPS:
            raise GuardCapacityError(
                "CAPACITY_EXCEEDED",
                "intent_id",
                f"At most {MAX_COMMITTED_OPS} committed ops are accepted.",
            )
        if len(self._audit) >= MAX_AUDIT_RECORDS:
            raise GuardCapacityError(
                "CAPACITY_EXCEEDED",
                "$",
                f"At most {MAX_AUDIT_RECORDS} audit records are accepted.",
            )

        state_digest = _boundary_state_digest(
            current_digest, boundary, intent_id, normalized["schema"]
        )
        snapshot_id = len(self._snapshots)
        audit_sequence = len(self._audit)
        self._snapshots.append(
            _Snapshot(
                snapshot_id=snapshot_id,
                boundary=boundary,
                intent_id=intent_id,
                fingerprint=fingerprint,
                prior_digest=current_digest,
                existed_before=boundary in self._digests,
                commit_audit_sequence=audit_sequence,
                state_digest_after=state_digest,
            )
        )
        # The single state mutation happens here, after every refusal path.
        self._digests[boundary] = state_digest
        self._committed[key] = _Commit(
            intent_id=intent_id,
            fingerprint=fingerprint,
            state_digest=state_digest,
            snapshot_id=snapshot_id,
            audit_sequence=audit_sequence,
        )
        self._audit.append(
            AuditRecord(
                sequence=audit_sequence,
                kind=COMMIT,
                boundary=boundary,
                intent_id=intent_id,
                fingerprint=fingerprint,
                state_digest_before=current_digest,
                state_digest_after=state_digest,
                state_changed=True,
                snapshot_id=snapshot_id,
                rollback_of=None,
                rollback_safe=True,
                execution_status=NOT_EXECUTED,
                authority_granted=False,
            )
        )
        return ReplayResult(
            status=COMMIT,
            boundary=boundary,
            intent_id=intent_id,
            fingerprint=fingerprint,
            sequence=audit_sequence,
            snapshot_id=snapshot_id,
            state_digest=state_digest,
        )

    replay = submit

    def rollback(self) -> RollbackResult:
        """Undo the most recent commit; refuse when no snapshot remains."""

        if not self._snapshots:
            raise RollbackUnavailableError(
                "ROLLBACK_UNAVAILABLE",
                "snapshots",
                "No committed snapshot remains to roll back.",
            )
        if len(self._audit) >= MAX_AUDIT_RECORDS:
            raise GuardCapacityError(
                "CAPACITY_EXCEEDED",
                "$",
                f"At most {MAX_AUDIT_RECORDS} audit records are accepted.",
            )
        snapshot = self._snapshots[-1]
        key = (snapshot.boundary, snapshot.intent_id)
        restored = snapshot.prior_digest if snapshot.existed_before else INITIAL_STATE_DIGEST
        audit_sequence = len(self._audit)
        self._snapshots.pop()
        if snapshot.existed_before:
            self._digests[snapshot.boundary] = snapshot.prior_digest
        else:
            del self._digests[snapshot.boundary]
        self._committed.pop(key, None)
        self._audit.append(
            AuditRecord(
                sequence=audit_sequence,
                kind=ROLLBACK,
                boundary=snapshot.boundary,
                intent_id=snapshot.intent_id,
                fingerprint=snapshot.fingerprint,
                state_digest_before=snapshot.state_digest_after,
                state_digest_after=restored,
                state_changed=True,
                snapshot_id=snapshot.snapshot_id,
                rollback_of=snapshot.commit_audit_sequence,
                rollback_safe=True,
                execution_status=NOT_EXECUTED,
                authority_granted=False,
            )
        )
        return RollbackResult(
            boundary=snapshot.boundary,
            intent_id=snapshot.intent_id,
            restored_digest=restored,
            sequence=audit_sequence,
            snapshot_id=snapshot.snapshot_id,
            rolled_back_of=snapshot.commit_audit_sequence,
        )

    def verify_audit_chain(self) -> int:
        """Reconstruct the live state from the audit trail alone.

        Returns the number of verified records; raises ``AuditChainError``
        on any contiguity, transition or final-state divergence, so the
        audit log is a checkable rollback ledger rather than a narrative.
        """

        reconstructed: Dict[str, str] = {}
        commit_sequences = set()
        for expected_sequence, record in enumerate(self._audit):
            if record.sequence != expected_sequence:
                raise AuditChainError(
                    "AUDIT_CHAIN_INVALID",
                    f"audit[{expected_sequence}].sequence",
                    "Audit sequences are not contiguous.",
                )
            if record.execution_status != NOT_EXECUTED or record.authority_granted:
                raise AuditChainError(
                    "AUDIT_CHAIN_INVALID",
                    f"audit[{expected_sequence}].execution_status",
                    "Audit records must preserve the execution boundary.",
                )
            if record.kind == REPLAY:
                if record.state_changed or record.state_digest_before != record.state_digest_after:
                    raise AuditChainError(
                        "AUDIT_CHAIN_INVALID",
                        f"audit[{expected_sequence}]",
                        "A replay record must not claim a state change.",
                    )
                continue
            if record.kind == COMMIT:
                if not record.state_changed:
                    raise AuditChainError(
                        "AUDIT_CHAIN_INVALID",
                        f"audit[{expected_sequence}]",
                        "A commit record must claim a state change.",
                    )
                commit_sequences.add(record.sequence)
                reconstructed[record.boundary] = record.state_digest_after
            elif record.kind == ROLLBACK:
                if record.rollback_of not in commit_sequences:
                    raise AuditChainError(
                        "AUDIT_CHAIN_INVALID",
                        f"audit[{expected_sequence}].rollback_of",
                        "Rollback must reference an earlier commit record.",
                    )
                if record.state_digest_after == INITIAL_STATE_DIGEST:
                    reconstructed.pop(record.boundary, None)
                else:
                    reconstructed[record.boundary] = record.state_digest_after
            else:
                raise AuditChainError(
                    "AUDIT_CHAIN_INVALID",
                    f"audit[{expected_sequence}].kind",
                    "Unknown audit record kind.",
                )
        if reconstructed != self._digests:
            raise AuditChainError(
                "AUDIT_CHAIN_INVALID",
                "audit",
                "Audit trail does not reconstruct to the live state.",
            )
        return len(self._audit)


__all__ = [
    "AUDIT_SCHEMA_VERSION",
    "AuditChainError",
    "AuditRecord",
    "COMMIT",
    "GuardCapacityError",
    "INITIAL_STATE_DIGEST",
    "MAX_AUDIT_RECORDS",
    "MAX_COMMITTED_OPS",
    "MAX_CONTAINER_ITEMS",
    "MAX_ID_LENGTH",
    "MAX_NUMBER_DIGITS",
    "MAX_REQUEST_BYTES",
    "MAX_SCHEMA_DEPTH",
    "MAX_STRING_LENGTH",
    "NOT_EXECUTED",
    "REPLAY",
    "REPLAY_SCHEMA_VERSION",
    "ReplayConflictError",
    "ReplayResult",
    "RollbackGuardError",
    "RollbackResult",
    "RollbackUnavailableError",
    "ROLLBACK",
    "SchemaError",
    "SchemaMismatchError",
    "SchemaRollbackGuard",
    "operation_fingerprint",
    "validate_operation",
]
