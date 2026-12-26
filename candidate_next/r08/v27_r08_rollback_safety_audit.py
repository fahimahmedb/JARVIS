"""Fail-closed, deterministic artifact rollback with hash-linked audit records.

This DEV candidate covers the common rollback/audit boundary left between the
M02 skill-lineage rollback and M01's read-only fixture consumers.  It operates
only on immutable, caller-supplied in-memory snapshots: no filesystem, network,
process, clock, random identifier, production registry, or external mutation is
used.  A successful call returns a *new* state; the supplied state is unchanged.

Safety properties:

* current bytes and selected backup bytes must match their declared SHA-256;
* a missing, ambiguous, foreign-artifact, or corrupt backup is rejected before
  a candidate state is built;
* restoration is verified again from the candidate's exact bytes before a
  ``RESTORED`` receipt can be constructed;
* every real restoration appends one deterministic, hash-linked audit entry
  containing complete before/after artifact fingerprints;
* replaying the same restoration after success is an accepted no-op and never
  rewrites the restored bytes or appends a duplicate audit entry.

The audit digest commits to sequence, reason, artifact identity, backup digest,
before/after fingerprints, and parent digest.  Existing audit corruption or a
broken transition fails closed.  This is a local candidate, not a product or
native qualification claim.

References: PRODUCT:F15, PRODUCT:F16, PRODUCT:F17, PRODUCT:F18, PRODUCT:F19,
PRODUCT:F20.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from collections.abc import Iterable
from itertools import islice
from typing import Any, Optional

SCHEMA_VERSION = "jarvis.artifact-rollback-audit.v27"
SOURCE_REFS = (
    "PRODUCT:F15",
    "PRODUCT:F16",
    "PRODUCT:F17",
    "PRODUCT:F18",
    "PRODUCT:F19",
    "PRODUCT:F20",
)

RESTORED = "RESTORED"
ALREADY_RESTORED = "ALREADY_RESTORED"
REJECTED = "REJECTED"
NOT_EXECUTED = "NOT_EXECUTED"

MAX_IDENTIFIER_LENGTH = 128
MAX_REASON_LENGTH = 256
MAX_BACKUPS = 512
MAX_AUDIT_RECORDS = 1024
_ZERO_DIGEST = "0" * 64
_DIGEST_HEX = frozenset("0123456789abcdef")


def _require_identifier(name: str, value: object) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_IDENTIFIER_LENGTH
        or value != value.strip()
        or any(ord(character) < 32 for character in value)
    ):
        raise ValueError(
            f"{name} must be a non-empty trimmed string of at most "
            f"{MAX_IDENTIFIER_LENGTH} characters without control characters"
        )


def _is_digest(value: object) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and all(character in _DIGEST_HEX for character in value)
    )


def _require_digest(name: str, value: object) -> None:
    if not _is_digest(value):
        raise ValueError(f"{name} must be a lowercase SHA-256 hexadecimal digest")


def _optional_digest(name: str, value: object) -> None:
    if value is not None:
        _require_digest(name, value)


def _valid_reason(value: object) -> bool:
    return (
        type(value) is str
        and bool(value)
        and len(value) <= MAX_REASON_LENGTH
        and value == value.strip()
        and not any(ord(character) < 32 for character in value)
    )


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _hash_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def sha256_bytes(content: bytes) -> str:
    """Return the SHA-256 of exact bytes, rejecting implicit text conversion."""

    if type(content) is not bytes:
        raise TypeError("content must be bytes")
    return hashlib.sha256(content).hexdigest()


def _bounded_tuple(name: str, values: object, limit: int) -> tuple:
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(
        values, Iterable
    ):
        raise TypeError(f"{name} must be an iterable")
    result = tuple(islice(iter(values), limit + 1))
    if len(result) > limit:
        raise ValueError(f"{name} has too many entries")
    return result


@dataclass(frozen=True)
class ValidationIssue:
    """Stable machine-readable refusal; issues are sorted in every receipt."""

    code: str
    path: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class ArtifactVersion:
    """Exact artifact bytes and their caller-declared, independently checked SHA.

    Construction deliberately permits a checksum/content mismatch so corrupt
    current artifacts and backups can be represented and rejected by rollback.
    Structure and digest syntax are still validated immediately.
    """

    artifact_id: str
    content: bytes
    sha256: str

    def __post_init__(self) -> None:
        _require_identifier("artifact_id", self.artifact_id)
        if type(self.content) is not bytes:
            raise TypeError("content must be bytes")
        _require_digest("sha256", self.sha256)

    @property
    def content_sha256(self) -> str:
        return sha256_bytes(self.content)

    @property
    def intact(self) -> bool:
        return self.content_sha256 == self.sha256

    def fingerprint(self) -> "StateFingerprint":
        return StateFingerprint(
            artifact_id=self.artifact_id,
            declared_sha256=self.sha256,
            content_sha256=self.content_sha256,
            size_bytes=len(self.content),
        )


@dataclass(frozen=True)
class StateFingerprint:
    """Deterministic before/after state without embedding artifact contents."""

    artifact_id: str
    declared_sha256: str
    content_sha256: str
    size_bytes: int

    def __post_init__(self) -> None:
        _require_identifier("artifact_id", self.artifact_id)
        _require_digest("declared_sha256", self.declared_sha256)
        _require_digest("content_sha256", self.content_sha256)
        if type(self.size_bytes) is not int or self.size_bytes < 0:
            raise ValueError("size_bytes must be a non-negative integer")

    @property
    def intact(self) -> bool:
        return self.declared_sha256 == self.content_sha256

    def as_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "declared_sha256": self.declared_sha256,
            "content_sha256": self.content_sha256,
            "size_bytes": self.size_bytes,
            "intact": self.intact,
        }


@dataclass(frozen=True)
class AuditRecord:
    """One successful transition, committed by ``entry_sha256``.

    Use :meth:`create` rather than manually calculating ``entry_sha256``.
    Manual construction is supported for ingestion of untrusted snapshots;
    :func:`verify_audit_log` and rollback then detect any digest drift.
    """

    sequence: int
    operation: str
    artifact_id: str
    backup_sha256: str
    reason: str
    before: StateFingerprint
    after: StateFingerprint
    previous_sha256: Optional[str]
    entry_sha256: str

    def __post_init__(self) -> None:
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        if self.operation != "ROLLBACK":
            raise ValueError("operation must be ROLLBACK")
        _require_identifier("artifact_id", self.artifact_id)
        _require_digest("backup_sha256", self.backup_sha256)
        if not _valid_reason(self.reason):
            raise ValueError("reason must be non-empty, trimmed, and bounded")
        if not isinstance(self.before, StateFingerprint) or not isinstance(
            self.after, StateFingerprint
        ):
            raise TypeError("before and after must be StateFingerprint values")
        _optional_digest("previous_sha256", self.previous_sha256)
        _require_digest("entry_sha256", self.entry_sha256)

    def body(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "sequence": self.sequence,
            "operation": self.operation,
            "artifact_id": self.artifact_id,
            "backup_sha256": self.backup_sha256,
            "reason": self.reason,
            "before": self.before.as_dict(),
            "after": self.after.as_dict(),
            "previous_sha256": self.previous_sha256,
        }

    @property
    def computed_sha256(self) -> str:
        return _hash_json(self.body())

    @property
    def intact(self) -> bool:
        return self.entry_sha256 == self.computed_sha256

    def as_dict(self) -> dict[str, Any]:
        result = self.body()
        result["entry_sha256"] = self.entry_sha256
        return result

    @classmethod
    def create(
        cls,
        *,
        sequence: int,
        artifact_id: str,
        backup_sha256: str,
        reason: str,
        before: StateFingerprint,
        after: StateFingerprint,
        previous_sha256: Optional[str],
    ) -> "AuditRecord":
        # The all-zero placeholder is never committed: body() omits entry_sha256.
        provisional = cls(
            sequence=sequence,
            operation="ROLLBACK",
            artifact_id=artifact_id,
            backup_sha256=backup_sha256,
            reason=reason,
            before=before,
            after=after,
            previous_sha256=previous_sha256,
            entry_sha256=_ZERO_DIGEST,
        )
        return cls(
            sequence=sequence,
            operation="ROLLBACK",
            artifact_id=artifact_id,
            backup_sha256=backup_sha256,
            reason=reason,
            before=before,
            after=after,
            previous_sha256=previous_sha256,
            entry_sha256=provisional.computed_sha256,
        )


@dataclass(frozen=True)
class ArtifactRollbackState:
    """Immutable current artifact, retained backups, and canonical audit order."""

    current: Optional[ArtifactVersion]
    backups: tuple[ArtifactVersion, ...] = ()
    audit_log: tuple[AuditRecord, ...] = ()

    def __post_init__(self) -> None:
        if self.current is not None and not isinstance(self.current, ArtifactVersion):
            raise TypeError("current must be an ArtifactVersion or None")
        backups = _bounded_tuple("backups", self.backups, MAX_BACKUPS)
        if any(not isinstance(item, ArtifactVersion) for item in backups):
            raise TypeError("backups must contain ArtifactVersion values")
        backup_identities = set()
        for backup in backups:
            identity = (backup.artifact_id, backup.sha256)
            if identity in backup_identities:
                raise ValueError(
                    "duplicate backup identity; differing bytes cannot disambiguate it"
                )
            backup_identities.add(identity)
        ordered_backups = tuple(
            sorted(
                backups,
                key=lambda item: (item.artifact_id, item.sha256, item.content),
            )
        )

        records = _bounded_tuple("audit_log", self.audit_log, MAX_AUDIT_RECORDS)
        if any(not isinstance(item, AuditRecord) for item in records):
            raise TypeError("audit_log must contain AuditRecord values")
        entry_digests = [item.entry_sha256 for item in records]
        if len(entry_digests) != len(set(entry_digests)):
            raise ValueError("duplicate audit entries are not admissible")
        ordered_records = tuple(
            sorted(records, key=lambda item: (item.sequence, item.entry_sha256))
        )
        object.__setattr__(self, "backups", ordered_backups)
        object.__setattr__(self, "audit_log", ordered_records)

    def snapshot(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "current": self.current.fingerprint().as_dict() if self.current else None,
            "backups": [item.fingerprint().as_dict() for item in self.backups],
            "audit_log": [item.as_dict() for item in self.audit_log],
        }

    @property
    def state_sha256(self) -> str:
        return _hash_json(self.snapshot())

    @property
    def audit_head_sha256(self) -> Optional[str]:
        return self.audit_log[-1].entry_sha256 if self.audit_log else None


def _issue(code: str, path: str, message: str) -> ValidationIssue:
    return ValidationIssue(code=code, path=path, message=message)


def verify_audit_log(state: ArtifactRollbackState) -> tuple[ValidationIssue, ...]:
    """Return ordered integrity issues; an empty tuple means internally valid."""

    if not isinstance(state, ArtifactRollbackState):
        raise TypeError("state must be an ArtifactRollbackState")
    issues = []
    previous = None
    for index, entry in enumerate(state.audit_log):
        path = f"audit_log[{index}]"
        expected_parent = previous.entry_sha256 if previous is not None else None
        if entry.sequence != index or entry.previous_sha256 != expected_parent:
            issues.append(
                _issue(
                    "AUDIT_CHAIN_MISMATCH",
                    path,
                    "Sequence or parent audit digest is invalid.",
                )
            )
        if not entry.intact:
            issues.append(
                _issue(
                    "AUDIT_DIGEST_MISMATCH",
                    path,
                    "Audit content does not match its committed entry digest.",
                )
            )
        if (
            entry.before.artifact_id != entry.artifact_id
            or entry.after.artifact_id != entry.artifact_id
        ):
            issues.append(
                _issue(
                    "AUDIT_ARTIFACT_MISMATCH",
                    path,
                    "Before/after fingerprints must name the audited artifact.",
                )
            )
        if not entry.before.intact or not entry.after.intact:
            issues.append(
                _issue(
                    "AUDIT_STATE_NOT_VERIFIED",
                    path,
                    "A successful audit transition requires verified before/after bytes.",
                )
            )
        if (
            entry.after.content_sha256 != entry.backup_sha256
            or entry.after.declared_sha256 != entry.backup_sha256
        ):
            issues.append(
                _issue(
                    "AUDIT_RESTORED_STATE_MISMATCH",
                    path,
                    "The after fingerprint does not prove the selected backup bytes.",
                )
            )
        if entry.before.content_sha256 == entry.after.content_sha256:
            issues.append(
                _issue(
                    "AUDIT_NOOP_ENTRY",
                    path,
                    "Idempotent no-ops must not create audit entries.",
                )
            )
        if previous is not None and entry.before != previous.after:
            issues.append(
                _issue(
                    "AUDIT_TRANSITION_MISMATCH",
                    path,
                    "The before state must equal the prior entry's after state.",
                )
            )
        previous = entry

    if state.current is None:
        if state.audit_log:
            issues.append(
                _issue(
                    "AUDIT_WITHOUT_CURRENT_STATE",
                    "current",
                    "An audit log cannot terminate in a missing artifact.",
                )
            )
    else:
        current_fingerprint = state.current.fingerprint()
        for index, entry in enumerate(state.audit_log):
            if entry.artifact_id != state.current.artifact_id:
                issues.append(
                    _issue(
                        "AUDIT_ARTIFACT_MISMATCH",
                        f"audit_log[{index}]",
                        "The entry belongs to a different artifact snapshot.",
                    )
                )
        if state.audit_log and state.audit_log[-1].after != current_fingerprint:
            issues.append(
                _issue(
                    "AUDIT_HEAD_STATE_MISMATCH",
                    "current",
                    "The current artifact is not the final audited after state.",
                )
            )
    return tuple(sorted(issues, key=lambda item: (item.code, item.path)))


@dataclass(frozen=True)
class RollbackDecision:
    """Receipt plus original/result state; failure always retains the original."""

    status: str
    target_sha256: Optional[str]
    reason: str
    state: ArtifactRollbackState
    issues: tuple[ValidationIssue, ...] = ()
    audit_record: Optional[AuditRecord] = None

    def __post_init__(self) -> None:
        if self.status not in (RESTORED, ALREADY_RESTORED, REJECTED):
            raise ValueError("unsupported rollback status")
        if not isinstance(self.state, ArtifactRollbackState):
            raise TypeError("state must be an ArtifactRollbackState")
        if self.status == RESTORED and self.audit_record is None:
            raise ValueError("a real restoration requires one audit record")
        if self.status != RESTORED and self.audit_record is not None:
            raise ValueError("only a real restoration may carry an audit record")

    @property
    def accepted(self) -> bool:
        return self.status in (RESTORED, ALREADY_RESTORED) and not self.issues

    @property
    def mutated(self) -> bool:
        return self.status == RESTORED

    @property
    def production_mutated(self) -> bool:
        return False

    @property
    def activation_status(self) -> str:
        return NOT_EXECUTED

    @property
    def restored_state(self) -> Optional[ArtifactRollbackState]:
        return self.state if self.accepted else None

    @property
    def restored_sha256(self) -> Optional[str]:
        return self.target_sha256 if self.accepted else None

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "source_refs": list(SOURCE_REFS),
            "status": self.status,
            "accepted": self.accepted,
            "mutated": self.mutated,
            "production_mutated": False,
            "activation_status": self.activation_status,
            "target_sha256": self.target_sha256,
            "restored_sha256": self.restored_sha256,
            "reason": self.reason,
            "state_sha256": self.state.state_sha256,
            "audit_head_sha256": self.state.audit_head_sha256,
            "audit_record": (
                self.audit_record.as_dict() if self.audit_record is not None else None
            ),
            "issues": [issue.as_dict() for issue in self.issues],
        }

    @property
    def receipt_digest(self) -> str:
        return _hash_json(self.as_dict())


def _rejection(
    state: ArtifactRollbackState,
    target_sha256: object,
    reason: object,
    issues: list[ValidationIssue],
) -> RollbackDecision:
    return RollbackDecision(
        status=REJECTED,
        target_sha256=target_sha256 if type(target_sha256) is str else None,
        reason=reason if type(reason) is str else "",
        state=state,
        issues=tuple(sorted(issues, key=lambda item: (item.code, item.path))),
        audit_record=None,
    )


def deterministic_rollback(
    state: ArtifactRollbackState,
    backup_sha256: str,
    *,
    expected_current_sha256: Optional[str] = None,
    reason: str = "restore verified prior artifact",
) -> RollbackDecision:
    """Return a restored state, an idempotent state, or a fail-closed refusal.

    ``expected_current_sha256`` is an optional lost-update guard.  Every input
    state's existing audit chain is verified before considering a transition.
    Failures return the exact original state and no audit record.
    """

    if not isinstance(state, ArtifactRollbackState):
        raise TypeError("state must be an ArtifactRollbackState")
    if not _valid_reason(reason):
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "INVALID_ROLLBACK_REASON",
                    "reason",
                    "A non-empty trimmed bounded reason without controls is required.",
                )
            ],
        )
    if not _is_digest(backup_sha256):
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "INVALID_TARGET_CHECKSUM",
                    "backup_sha256",
                    "The requested backup checksum is missing or malformed.",
                )
            ],
        )
    if expected_current_sha256 is not None and not _is_digest(
        expected_current_sha256
    ):
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "INVALID_EXPECTED_CURRENT_CHECKSUM",
                    "expected_current_sha256",
                    "The optional current-state guard is malformed.",
                )
            ],
        )

    audit_issues = list(verify_audit_log(state))
    if audit_issues:
        return _rejection(state, backup_sha256, reason, audit_issues)
    if state.current is None:
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "ARTIFACT_MISSING",
                    "current",
                    "There is no current artifact to restore safely.",
                )
            ],
        )

    current = state.current
    if not current.intact:
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "CURRENT_CHECKSUM_MISMATCH",
                    "current",
                    "Current bytes do not match their declared checksum.",
                )
            ],
        )
    if (
        expected_current_sha256 is not None
        and current.content_sha256 != expected_current_sha256
    ):
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "CURRENT_STATE_MISMATCH",
                    "expected_current_sha256",
                    "The artifact changed after the rollback was authorized.",
                )
            ],
        )

    selected = [item for item in state.backups if item.sha256 == backup_sha256]
    if not selected:
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "BACKUP_MISSING",
                    "backup_sha256",
                    "No retained backup has the requested checksum.",
                )
            ],
        )
    if len(selected) != 1:  # Defensive: state construction already rejects this.
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "BACKUP_AMBIGUOUS",
                    "backups",
                    "The requested checksum does not identify exactly one backup.",
                )
            ],
        )
    backup = selected[0]
    if backup.artifact_id != current.artifact_id:
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "BACKUP_ARTIFACT_MISMATCH",
                    "backups",
                    "A backup from another artifact cannot be restored here.",
                )
            ],
        )
    if not backup.intact:
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "BACKUP_CHECKSUM_MISMATCH",
                    "backups",
                    "Backup bytes do not match the requested checksum; nothing changed.",
                )
            ],
        )

    # Idempotency is checked only after all integrity checks.  Returning the
    # identical state object makes accidental subsequent writes impossible here.
    if current.content_sha256 == backup.content_sha256:
        return RollbackDecision(
            status=ALREADY_RESTORED,
            target_sha256=backup_sha256,
            reason=reason,
            state=state,
            issues=(),
            audit_record=None,
        )

    before = current.fingerprint()
    restored = ArtifactVersion(
        artifact_id=current.artifact_id,
        content=backup.content,
        sha256=backup.sha256,
    )
    after = restored.fingerprint()
    # Independent postcondition: success is impossible from labels alone.
    if (
        not restored.intact
        or after.content_sha256 != backup_sha256
        or after.declared_sha256 != backup_sha256
        or restored.content != backup.content
    ):
        return _rejection(
            state,
            backup_sha256,
            reason,
            [
                _issue(
                    "RESTORED_STATE_VERIFICATION_FAILED",
                    "current",
                    "The candidate restored bytes failed checksum verification.",
                )
            ],
        )

    previous = state.audit_log[-1] if state.audit_log else None
    record = AuditRecord.create(
        sequence=len(state.audit_log),
        artifact_id=current.artifact_id,
        backup_sha256=backup_sha256,
        reason=reason,
        before=before,
        after=after,
        previous_sha256=previous.entry_sha256 if previous is not None else None,
    )
    candidate = ArtifactRollbackState(
        current=restored,
        backups=state.backups,
        audit_log=state.audit_log + (record,),
    )
    candidate_issues = verify_audit_log(candidate)
    if candidate_issues or candidate.current != restored:
        issues = list(candidate_issues) or [
            _issue(
                "RESTORED_STATE_VERIFICATION_FAILED",
                "current",
                "The final candidate state does not contain the verified restoration.",
            )
        ]
        return _rejection(state, backup_sha256, reason, issues)

    return RollbackDecision(
        status=RESTORED,
        target_sha256=backup_sha256,
        reason=reason,
        state=candidate,
        issues=(),
        audit_record=record,
    )


def canonical_audit_json(state: ArtifactRollbackState) -> str:
    """Stable audit readback, independent of constructor input ordering."""

    if not isinstance(state, ArtifactRollbackState):
        raise TypeError("state must be an ArtifactRollbackState")
    return _canonical_json([entry.as_dict() for entry in state.audit_log])


# Descriptive integration aliases, mirroring the M02 pure rollback surface.
rollback_artifact = deterministic_rollback
rollback_with_audit = deterministic_rollback
execute_rollback = deterministic_rollback
Artifact = ArtifactVersion
RollbackState = ArtifactRollbackState
AuditEntry = AuditRecord

__all__ = [
    "ALREADY_RESTORED",
    "Artifact",
    "ArtifactRollbackState",
    "ArtifactVersion",
    "AuditEntry",
    "AuditRecord",
    "MAX_AUDIT_RECORDS",
    "MAX_BACKUPS",
    "NOT_EXECUTED",
    "REJECTED",
    "RESTORED",
    "RollbackDecision",
    "RollbackState",
    "SCHEMA_VERSION",
    "SOURCE_REFS",
    "StateFingerprint",
    "ValidationIssue",
    "canonical_audit_json",
    "deterministic_rollback",
    "execute_rollback",
    "rollback_artifact",
    "rollback_with_audit",
    "sha256_bytes",
    "verify_audit_log",
]
