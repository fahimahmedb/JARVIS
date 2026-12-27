"""Idempotent recovery ledger for adversarial negative-path evidence.

The ledger records *negative* outcomes observed on the bounded reading,
navigation and crawl paths (F07/F08/F09) during recovery: refused fetches,
SSRF refusals, refused browser actions, injection markers, crawl limits and
schema rejections.  It never performs the underlying operation, retrieves no
evidence and grants no authority.  Every committed record keeps the decision
boundary explicit (``NOT_EXECUTED``, no authority, no production mutation) and
retains its source reference (source id, revision, digest, sanitized uri).

Durability model, reusing the admitted M02 replay-guard shape:

* one ``recovery_id`` maps to exactly one durable record; a redelivery with the
  identical canonical payload returns the original evidence bytes as
  ``REPLAYED`` and only increments a delivery counter — no second row, no
  re-run of any effect;
* the same id with any different validated payload raises ``LedgerConflict``
  and leaves the committed record byte-for-byte untouched, so negative
  evidence can never be overwritten by a payload swap;
* ``dump_lines`` emits one canonical JSON line per committed record and
  ``recover`` rebuilds a ledger from those lines, deterministically
  re-validating and re-committing every entry; a tampered, reordered,
  duplicate-inconsistent or shrunken line fails closed instead of being
  silently dropped;
* negative evidence cannot be waived, discarded or retracted: ``waive`` and
  ``discard`` exist solely to refuse, and a refusal mutates nothing.

All inputs are bounded, strictly typed JSON-like objects; validation is
fail-closed, canonical JSON uses sorted keys, and untrusted recovery lines are
parsed with duplicate-key and non-finite-constant rejection.  The module is
pure Python stdlib, performs no I/O, and this is a local R08 candidate, not a
product or model qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any, Iterable

ATTEMPT_SCHEMA_VERSION = "jarvis.negative-recovery-attempt.v1"
RECORD_SCHEMA_VERSION = "jarvis.negative-recovery-record.v1"

COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
NOT_EXECUTED = "NOT_EXECUTED"

FAILURE_KINDS = frozenset(
    (
        "TOOL_FAILURE",
        "SCHEMA_REJECTION",
        "SOURCE_FETCH_REFUSED",
        "SSRF_REFUSAL",
        "UNTRUSTED_SOURCE",
        "BROWSER_ACTION_REFUSED",
        "PROMPT_INJECTION_DETECTED",
        "CRAWL_LIMIT_EXCEEDED",
    )
)
FAILURE_STAGES = frozenset(("EXTRACT", "NAVIGATE", "CRAWL", "RECOVER"))

MAX_RECOVERY_ID_LENGTH = 128
MAX_SOURCE_TEXT_LENGTH = 256
MAX_URI_LENGTH = 2048
MAX_DETAIL_LENGTH = 4096
MAX_LEDGER_RECORDS = 10000
MAX_DELIVERY_COUNT = 1000000
MAX_RECOVERY_LINE_LENGTH = 262144

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_CREDENTIAL_URI = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/?#]*@")

_ATTEMPT_KEYS = frozenset(
    ("schema_version", "recovery_id", "failure", "source_reference", "decision_boundary")
)
_FAILURE_KEYS = frozenset(("kind", "stage", "adversarial", "detail"))
_SOURCE_KEYS = frozenset(("source_id", "revision", "digest", "uri"))
_BOUNDARY_KEYS = frozenset(
    ("execution_status", "authority_granted", "production_mutation")
)
_RECORD_KEYS = frozenset(
    (
        "schema_version",
        "sequence",
        "recovery_id",
        "attempt_digest",
        "delivery_count",
        "attempt",
    )
)


class NegativeLedgerError(ValueError):
    """Base deterministic refusal with a stable code and schema path."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class SchemaError(NegativeLedgerError):
    """The attempt or recovery line does not conform to the bounded schema."""


class LedgerConflict(NegativeLedgerError):
    """A committed recovery id was reused for a different payload."""

    def __init__(self, recovery_id: str, expected_digest: str, actual_digest: str) -> None:
        super().__init__(
            "LEDGER_CONFLICT",
            "recovery_id",
            "Recovery id is already committed to different negative evidence.",
        )
        self.recovery_id = recovery_id
        self.expected_digest = expected_digest
        self.actual_digest = actual_digest


class LedgerCapacityError(NegativeLedgerError):
    """A new record would exceed the bounded ledger."""


class RecoveryError(NegativeLedgerError):
    """Committed recovery lines are inconsistent, tampered or non-deterministic."""


class WaiverRefused(NegativeLedgerError):
    """Negative evidence cannot be waived, discarded or retracted."""


def _reject(code: str, path: str, message: str) -> None:
    raise SchemaError(code, path, message)


def _object(
    value: Any,
    path: str,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    if type(value) is not dict:
        _reject("INVALID_TYPE", path, "Expected an object.")
    if any(type(key) is not str for key in value):
        _reject("INVALID_TYPE", path, "Object keys must be strings.")
    keys = set(value)
    missing = sorted(required - keys)
    if missing:
        _reject("MISSING_FIELD", f"{path}.{missing[0]}", "Required field is absent.")
    unknown = sorted(keys - required - optional)
    if unknown:
        _reject(
            "UNSUPPORTED_FIELD",
            f"{path}.{unknown[0]}",
            "Field is not part of this schema.",
        )
    return value


def _text(
    value: Any,
    path: str,
    limit: int,
    *,
    identifier: bool = False,
    allow_control: bool = True,
) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string.")
    if not value:
        _reject("EMPTY_FIELD", path, "String must not be empty.")
    if len(value) > limit:
        _reject("OVERSIZED_FIELD", path, f"String exceeds {limit} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _reject("INVALID_ENCODING", path, "String must contain Unicode scalar values.")
    if value != value.strip():
        _reject("INVALID_FIELD_VALUE", path, "String must be trimmed.")
    if not allow_control and any(
        ord(character) < 0x20 or ord(character) == 0x7F for character in value
    ):
        _reject(
            "INVALID_FIELD_VALUE",
            path,
            "String must not contain ASCII control characters.",
        )
    if identifier and _IDENTIFIER.fullmatch(value) is None:
        _reject("INVALID_FIELD_VALUE", path, "String is not a valid identifier.")
    return value


def _boolean(value: Any, path: str) -> bool:
    if type(value) is not bool:
        _reject("INVALID_TYPE", path, "Expected a boolean.")
    return value


def _false(value: Any, path: str) -> bool:
    # Any deviation from the literal ``False``, including wrong types such as
    # ``1`` or ``"true"``, is a decision-boundary violation, not a type error.
    if value is not False:
        _reject(
            "INVALID_FIELD_VALUE",
            path,
            "This ledger grants no authority and mutates no production state.",
        )
    return False


def _enum(value: Any, path: str, allowed: frozenset[str]) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string enum value.")
    if value not in allowed:
        _reject("INVALID_FIELD_VALUE", path, "Value is outside the allowed enum.")
    return value


def _digest(value: Any, path: str) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a sha256 hex string.")
    if _SHA256.fullmatch(value) is None:
        _reject(
            "INVALID_FIELD_VALUE", path, "Digest must be lowercase sha256 hex."
        )
    return value


def _counter(value: Any, path: str, limit: int) -> int:
    if type(value) is not int or value < 1 or value > limit:
        _reject(
            "INVALID_FIELD_VALUE",
            path,
            f"Counter must be an integer between 1 and {limit}.",
        )
    return value


def _validate_failure(raw: Any) -> dict[str, Any]:
    failure = _object(raw, "failure", _FAILURE_KEYS)
    return {
        "kind": _enum(failure["kind"], "failure.kind", FAILURE_KINDS),
        "stage": _enum(failure["stage"], "failure.stage", FAILURE_STAGES),
        "adversarial": _boolean(failure["adversarial"], "failure.adversarial"),
        "detail": _text(
            failure["detail"],
            "failure.detail",
            MAX_DETAIL_LENGTH,
            allow_control=False,
        ),
    }


def _validate_source_reference(raw: Any) -> dict[str, Any]:
    source = _object(raw, "source_reference", _SOURCE_KEYS)
    uri = _text(source["uri"], "source_reference.uri", MAX_URI_LENGTH)
    if _CREDENTIAL_URI.search(uri) is not None:
        _reject(
            "INVALID_FIELD_VALUE",
            "source_reference.uri",
            "URI must not embed credentials.",
        )
    return {
        "source_id": _text(
            source["source_id"],
            "source_reference.source_id",
            MAX_SOURCE_TEXT_LENGTH,
            identifier=True,
        ),
        "revision": _text(
            source["revision"],
            "source_reference.revision",
            MAX_SOURCE_TEXT_LENGTH,
            identifier=True,
        ),
        "digest": _digest(source["digest"], "source_reference.digest"),
        "uri": uri,
    }


def _validate_boundary(raw: Any) -> dict[str, Any]:
    boundary = _object(raw, "decision_boundary", _BOUNDARY_KEYS)
    status = boundary["execution_status"]
    if status != NOT_EXECUTED:
        _reject(
            "INVALID_FIELD_VALUE",
            "decision_boundary.execution_status",
            f"Only {NOT_EXECUTED} records are admissible.",
        )
    return {
        "execution_status": NOT_EXECUTED,
        "authority_granted": _false(boundary["authority_granted"], "decision_boundary.authority_granted"),
        "production_mutation": _false(
            boundary["production_mutation"], "decision_boundary.production_mutation"
        ),
    }


def validate_attempt(envelope: Any) -> dict[str, Any]:
    """Return a detached normalized attempt or raise ``SchemaError``.

    Required fields are explicit: wire defaults are never introduced, and any
    claim of execution, authority or production mutation is refused so the
    decision boundary of the ledger stays intact.
    """

    attempt = _object(envelope, "$", _ATTEMPT_KEYS)
    schema_version = _text(attempt["schema_version"], "schema_version", 128)
    if schema_version != ATTEMPT_SCHEMA_VERSION:
        _reject(
            "INVALID_FIELD_VALUE",
            "schema_version",
            f"Expected {ATTEMPT_SCHEMA_VERSION}.",
        )
    return {
        "schema_version": schema_version,
        "recovery_id": _text(
            attempt["recovery_id"],
            "recovery_id",
            MAX_RECOVERY_ID_LENGTH,
            identifier=True,
        ),
        "failure": _validate_failure(attempt["failure"]),
        "source_reference": _validate_source_reference(attempt["source_reference"]),
        "decision_boundary": _validate_boundary(attempt["decision_boundary"]),
    }


def _canonical_json(value: Any, path: str) -> bytes:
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


def _prepare(envelope: Any) -> tuple[bytes, str, dict[str, Any]]:
    normalized = validate_attempt(envelope)
    attempt_bytes = _canonical_json(normalized, "$")
    return attempt_bytes, hashlib.sha256(attempt_bytes).hexdigest(), normalized


def canonicalize_attempt(envelope: Any) -> bytes:
    """Validate and return the canonical attempt bytes used for replay identity."""

    return _prepare(envelope)[0]


@dataclass(frozen=True)
class RecoveryRecord:
    """One immutable durable negative-path entry; payloads are omitted from repr."""

    sequence: int
    recovery_id: str
    attempt_digest: str
    failure_kind: str
    failure_stage: str
    evidence_bytes: bytes = field(repr=False)
    attempt_bytes: bytes = field(repr=False)

    def evidence(self) -> dict[str, Any]:
        """Return the detached normalized attempt this durable record attests."""

        return json.loads(self.attempt_bytes.decode("utf-8"))


@dataclass(frozen=True)
class RecoveryResult:
    """A committed or replayed delivery; only a new commit records an effect."""

    status: str
    recovery_id: str
    attempt_digest: str
    sequence: int
    delivery_count: int

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAYED

    @property
    def committed(self) -> bool:
        return self.status == COMMITTED

    @property
    def should_record_effect(self) -> bool:
        return self.status == COMMITTED


class RecoveryLedger:
    """Bounded single-row ledger with conflict detection and line recovery."""

    def __init__(self) -> None:
        self._records: dict[str, RecoveryRecord] = {}
        self._deliveries: dict[str, int] = {}

    @property
    def records(self) -> tuple[RecoveryRecord, ...]:
        return tuple(
            sorted(self._records.values(), key=lambda record: record.sequence)
        )

    @property
    def record_count(self) -> int:
        return len(self._records)

    def delivery_count(self, recovery_id: str) -> int:
        """Total deliveries recorded for one committed recovery id."""

        return self._deliveries[recovery_id]

    @property
    def delivery_total(self) -> int:
        return sum(self._deliveries.values())

    def submit(self, envelope: Any) -> RecoveryResult:
        """Commit once, replay identical evidence, or reject a payload swap."""

        attempt_bytes, digest, normalized = _prepare(envelope)
        recovery_id = normalized["recovery_id"]
        recorded = self._records.get(recovery_id)
        if recorded is not None:
            if recorded.attempt_digest != digest:
                raise LedgerConflict(recovery_id, recorded.attempt_digest, digest)
            count = self._deliveries[recovery_id] + 1
            self._deliveries[recovery_id] = count
            return RecoveryResult(
                REPLAYED, recovery_id, digest, recorded.sequence, count
            )

        if len(self._records) >= MAX_LEDGER_RECORDS:
            raise LedgerCapacityError(
                "LEDGER_CAPACITY",
                "recovery_id",
                f"At most {MAX_LEDGER_RECORDS} durable records are accepted.",
            )
        record = RecoveryRecord(
            sequence=len(self._records),
            recovery_id=recovery_id,
            attempt_digest=digest,
            failure_kind=normalized["failure"]["kind"],
            failure_stage=normalized["failure"]["stage"],
            evidence_bytes=attempt_bytes,
            attempt_bytes=attempt_bytes,
        )
        # Commit precedes counting and returning a result: a crash after the
        # record assignment is replay-safe, never a lost negative observation.
        self._records[recovery_id] = record
        self._deliveries[recovery_id] = 1
        return RecoveryResult(COMMITTED, recovery_id, digest, record.sequence, 1)

    deliver = submit
    recover_attempt = submit

    def dump_lines(self) -> list[str]:
        """Emit one canonical JSON line per durable record, in sequence order."""

        lines: list[str] = []
        for record in self.records:
            payload = {
                "schema_version": RECORD_SCHEMA_VERSION,
                "sequence": record.sequence,
                "recovery_id": record.recovery_id,
                "attempt_digest": record.attempt_digest,
                "delivery_count": self._deliveries[record.recovery_id],
                "attempt": record.evidence(),
            }
            lines.append(_canonical_json(payload, "records").decode("utf-8"))
        return lines

    @classmethod
    def recover(cls, lines: Iterable[str]) -> "RecoveryLedger":
        """Rebuild and verify a ledger from durable lines after a restart.

        Recovery is intentionally from committed lines rather than from an
        acknowledgement: an acknowledgement may have been lost.  Every attempt
        is re-validated and re-committed, and every attested field must match
        exactly; nothing is silently skipped or downgraded.
        """

        if type(lines) not in (list, tuple):
            raise TypeError("lines must be a list or tuple of canonical JSON strings")
        if len(lines) > MAX_DELIVERY_COUNT:
            raise RecoveryError(
                "RECOVERY_FAILED", "lines", "Too many committed lines."
            )
        ledger = cls()
        for index, raw in enumerate(lines):
            ledger._verify_line(raw, index)
        return ledger

    def _verify_line(self, raw: Any, index: int) -> None:
        path = f"lines[{index}]"
        if type(raw) is not str:
            raise RecoveryError(
                "RECOVERY_FAILED", path, "Committed line must be a string."
            )
        if len(raw) > MAX_RECOVERY_LINE_LENGTH:
            raise RecoveryError("RECOVERY_FAILED", path, "Committed line is oversized.")
        try:
            line = json.loads(
                raw,
                object_pairs_hook=_object_without_duplicate_keys,
                parse_constant=_reject_json_constant,
            )
            entry = _object(line, path, _RECORD_KEYS)
            schema_version = _text(entry["schema_version"], f"{path}.schema_version", 128)
            if schema_version != RECORD_SCHEMA_VERSION:
                _reject(
                    "INVALID_FIELD_VALUE",
                    f"{path}.schema_version",
                    f"Expected {RECORD_SCHEMA_VERSION}.",
                )
            sequence = entry["sequence"]
            if type(sequence) is not int or sequence < 0:
                _reject(
                    "INVALID_FIELD_VALUE",
                    f"{path}.sequence",
                    "Sequence must be a non-negative integer.",
                )
            recovery_id = _text(
                entry["recovery_id"],
                f"{path}.recovery_id",
                MAX_RECOVERY_ID_LENGTH,
                identifier=True,
            )
            attempt_digest = _digest(entry["attempt_digest"], f"{path}.attempt_digest")
            delivery_count = _counter(
                entry["delivery_count"], f"{path}.delivery_count", MAX_DELIVERY_COUNT
            )
            if recovery_id in self._records:
                raise RecoveryError(
                    "RECOVERY_FAILED",
                    f"{path}.recovery_id",
                    "Recovery id is attested by more than one durable record "
                    "line; the durable log is duplicated.",
                )
            result = self.submit(entry["attempt"])
        except LedgerConflict as exc:
            raise RecoveryError(
                "RECOVERY_FAILED",
                path,
                "Committed lines carry different evidence under one recovery id.",
            ) from exc
        except RecoveryError:
            raise
        except (ValueError, TypeError, UnicodeError) as exc:
            raise RecoveryError(
                "RECOVERY_FAILED",
                path,
                "Committed line cannot be deterministically recovered.",
            ) from exc
        record = self._records.get(recovery_id)
        if (
            record is None
            or result.recovery_id != recovery_id
            or result.status != COMMITTED
            or record.sequence != sequence
            or record.attempt_digest != attempt_digest
        ):
            raise RecoveryError(
                "RECOVERY_FAILED",
                path,
                "Recovered record, digest or ordering differs from the committed line.",
            )
        if delivery_count < self._deliveries[recovery_id]:
            raise RecoveryError(
                "RECOVERY_FAILED",
                f"{path}.delivery_count",
                "Delivery evidence cannot shrink during recovery.",
            )
        self._deliveries[recovery_id] = delivery_count

    def waive(self, recovery_id: Any, reason: Any = None) -> None:
        """Refuse unconditionally: negative evidence is never waivable."""

        raise WaiverRefused(
            "WAIVER_REFUSED",
            "recovery_id",
            f"Negative evidence {recovery_id!r} cannot be waived: {reason!r}.",
        )

    def discard(self, recovery_id: Any, reason: Any = None) -> None:
        """Refuse unconditionally: negative evidence is never discardable."""

        raise WaiverRefused(
            "DISCARD_REFUSED",
            "recovery_id",
            f"Negative evidence {recovery_id!r} cannot be discarded: {reason!r}.",
        )


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


__all__ = [
    "ATTEMPT_SCHEMA_VERSION",
    "COMMITTED",
    "FAILURE_KINDS",
    "FAILURE_STAGES",
    "LedgerCapacityError",
    "LedgerConflict",
    "MAX_DELIVERY_COUNT",
    "MAX_DETAIL_LENGTH",
    "MAX_LEDGER_RECORDS",
    "MAX_RECOVERY_ID_LENGTH",
    "MAX_RECOVERY_LINE_LENGTH",
    "MAX_SOURCE_TEXT_LENGTH",
    "MAX_URI_LENGTH",
    "NOT_EXECUTED",
    "NegativeLedgerError",
    "RECORD_SCHEMA_VERSION",
    "REPLAYED",
    "RecoveryError",
    "RecoveryLedger",
    "RecoveryRecord",
    "RecoveryResult",
    "SchemaError",
    "WaiverRefused",
    "canonicalize_attempt",
    "validate_attempt",
]
