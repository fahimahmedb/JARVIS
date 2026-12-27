"""Fail-closed intent boundaries, freshness verdicts, and idempotent replay.

This local M02 candidate connects the existing ``structured_intent_schema``
and ``source_freshness`` validators without changing either interface.  It
accepts only bounded, strict JSON proposals, never repairs untrusted values,
and never executes an accepted intent.

One idempotency key is bound to the canonical SHA-256 digest of the first
accepted payload.  An identical replay returns a detached copy of the original
result without another evaluation or state mutation.  A different or malformed
payload under that key is a ``REPLAY_CONFLICT`` and cannot overwrite the record.
Rejected first submissions do not consume a key.

Freshness failures distinguish missing provenance, stale evidence, malformed
freshness metadata, and inaccessible evidence.  No wall clock, I/O, network,
model, secret, or production state is used.  This is not a product/model
qualification and every result remains ``NOT_EXECUTED``.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
import hashlib
import json
import math
from typing import Any, Dict, Optional, Tuple

try:  # repository-root import
    from candidate_next.m02.source_freshness import SourceRef, judge_source_freshness
    from candidate_next.m02.structured_intent_schema import (
        SCHEMA_VERSION as INTENT_SCHEMA_VERSION,
        validate_structured_intent,
    )
except ImportError:  # sibling import during direct unittest discovery
    from source_freshness import SourceRef, judge_source_freshness
    from structured_intent_schema import (
        SCHEMA_VERSION as INTENT_SCHEMA_VERSION,
        validate_structured_intent,
    )


BOUNDARY_SCHEMA_VERSION = "jarvis.intent-boundary-idempotent-replay.v1"
NOT_EXECUTED = "NOT_EXECUTED"

MAX_PAYLOAD_BYTES = 65536
MAX_STRING_LENGTH = 2048
MAX_CONTAINER_ITEMS = 128
MAX_DEPTH = 8
MAX_NUMBER_DIGITS = 32
MAX_BOUNDARY_NODES = 4096
MAX_BOUNDARY_VIOLATIONS = 32
MAX_IDEMPOTENCY_KEY_LENGTH = 128
MAX_REPLAY_RECORDS = 10000


class BoundaryCode(str, Enum):
    """Stable error codes owned by this boundary and replay layer."""

    MALFORMED_PAYLOAD = "MALFORMED_PAYLOAD"
    MALFORMED_JSON = "MALFORMED_JSON"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    OVERSIZED_FIELD = "OVERSIZED_FIELD"
    INVALID_TYPE = "INVALID_TYPE"
    INVALID_ENCODING = "INVALID_ENCODING"
    MALFORMED_BOUNDARY = "MALFORMED_BOUNDARY"
    MISSING_SOURCE_EVIDENCE = "MISSING_SOURCE_EVIDENCE"
    STALE_SOURCE_EVIDENCE = "STALE_SOURCE_EVIDENCE"
    MALFORMED_FRESHNESS_METADATA = "MALFORMED_FRESHNESS_METADATA"
    INACCESSIBLE_SOURCE_EVIDENCE = "INACCESSIBLE_SOURCE_EVIDENCE"
    INVALID_IDEMPOTENCY_KEY = "INVALID_IDEMPOTENCY_KEY"
    REPLAY_CONFLICT = "REPLAY_CONFLICT"
    REPLAY_CAPACITY = "REPLAY_CAPACITY"


@dataclass(frozen=True)
class BoundaryViolation:
    """One deterministic, machine-readable rejection reason."""

    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class BoundaryResult:
    """A validation/replay verdict; invalid input is returned, not raised."""

    accepted: bool
    idempotency_key: Optional[str] = None
    duplicate: bool = False
    conflict: bool = False
    violations: Tuple[BoundaryViolation, ...] = ()
    intent_state: Optional[Dict[str, Any]] = None
    payload_digest: Optional[str] = None

    @property
    def status(self) -> str:
        if self.conflict:
            return "REPLAY_CONFLICT"
        if self.duplicate:
            return "REPLAYED"
        return "ACCEPTED" if self.accepted else "REJECTED"

    @property
    def replay_id(self) -> Optional[str]:
        """Compatibility name used by the earlier local replay candidate."""

        return self.idempotency_key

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
            "boundary_schema": BOUNDARY_SCHEMA_VERSION,
            "accepted": self.accepted,
            "status": self.status,
            "idempotency_key": self.idempotency_key,
            "duplicate": self.duplicate,
            "conflict": self.conflict,
            "payload_digest": self.payload_digest,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "violations": [violation.as_dict() for violation in self.violations],
            "intent_state": deepcopy(self.intent_state),
        }


def _violation(code: Any, path: str, message: str) -> BoundaryViolation:
    value = code.value if isinstance(code, Enum) else str(code)
    return BoundaryViolation(value, path, message)


def _rejected(
    violations: Tuple[BoundaryViolation, ...],
    *,
    idempotency_key: Optional[str] = None,
    conflict: bool = False,
    payload_digest: Optional[str] = None,
) -> BoundaryResult:
    return BoundaryResult(
        accepted=False,
        idempotency_key=idempotency_key,
        conflict=conflict,
        violations=tuple(violations),
        payload_digest=payload_digest,
    )


# --- strict transport and canonical replay identity ------------------------


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def parse_intent_payload(
    raw: Any,
) -> Tuple[Optional[Dict[str, Any]], Tuple[BoundaryViolation, ...]]:
    """Decode bounded UTF-8 JSON without coercing or repairing its content."""

    if type(raw) is bytes:
        if len(raw) > MAX_PAYLOAD_BYTES:
            return None, (
                _violation(
                    BoundaryCode.PAYLOAD_TOO_LARGE,
                    "$",
                    f"Payload exceeds {MAX_PAYLOAD_BYTES} UTF-8 bytes.",
                ),
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, (
                _violation(
                    BoundaryCode.MALFORMED_JSON,
                    "$",
                    "Payload bytes are not valid UTF-8.",
                ),
            )
    elif type(raw) is str:
        text = raw
        if len(text) > MAX_PAYLOAD_BYTES:
            return None, (
                _violation(
                    BoundaryCode.PAYLOAD_TOO_LARGE,
                    "$",
                    f"Payload exceeds {MAX_PAYLOAD_BYTES} UTF-8 bytes.",
                ),
            )
        try:
            encoded = text.encode("utf-8")
        except UnicodeEncodeError:
            return None, (
                _violation(
                    BoundaryCode.INVALID_ENCODING,
                    "$",
                    "Payload must contain Unicode scalar values.",
                ),
            )
        if len(encoded) > MAX_PAYLOAD_BYTES:
            return None, (
                _violation(
                    BoundaryCode.PAYLOAD_TOO_LARGE,
                    "$",
                    f"Payload exceeds {MAX_PAYLOAD_BYTES} UTF-8 bytes.",
                ),
            )
    else:
        return None, (
            _violation(
                BoundaryCode.MALFORMED_PAYLOAD,
                "$",
                "Payload must be str or bytes.",
            ),
        )

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError):
        return None, (
            _violation(
                BoundaryCode.MALFORMED_JSON,
                "$",
                "Payload is not strict, well-formed JSON.",
            ),
        )
    if type(payload) is not dict:
        return None, (
            _violation(
                BoundaryCode.MALFORMED_PAYLOAD,
                "$",
                "Payload root must be a JSON object.",
            ),
        )
    return payload, ()


def _walk_boundaries(
    value: Any,
    path: str,
    depth: int,
    violations: list[BoundaryViolation],
    budget: dict[str, Any],
) -> None:
    if budget["exceeded"] or len(violations) >= MAX_BOUNDARY_VIOLATIONS:
        return
    budget["nodes"] += 1
    if budget["nodes"] > MAX_BOUNDARY_NODES:
        budget["exceeded"] = True
        violations.append(
            _violation(
                BoundaryCode.MALFORMED_BOUNDARY,
                path,
                f"Input exceeds {MAX_BOUNDARY_NODES} visited values.",
            )
        )
        return
    if depth > MAX_DEPTH:
        violations.append(
            _violation(
                BoundaryCode.MALFORMED_BOUNDARY,
                path,
                f"Maximum nesting depth of {MAX_DEPTH} exceeded.",
            )
        )
        return
    if value is None or type(value) is bool:
        return
    if type(value) is str:
        if len(value) > MAX_STRING_LENGTH:
            violations.append(
                _violation(
                    BoundaryCode.OVERSIZED_FIELD,
                    path,
                    f"String exceeds {MAX_STRING_LENGTH} characters.",
                )
            )
            return
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            violations.append(
                _violation(
                    BoundaryCode.INVALID_ENCODING,
                    path,
                    "String must contain Unicode scalar values.",
                )
            )
        return
    if type(value) is int:
        try:
            digits = len(str(abs(value)))
        except ValueError:
            digits = MAX_NUMBER_DIGITS + 1
        if digits > MAX_NUMBER_DIGITS:
            violations.append(
                _violation(
                    BoundaryCode.OVERSIZED_FIELD,
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            violations.append(
                _violation(
                    BoundaryCode.MALFORMED_BOUNDARY,
                    path,
                    "Number must be finite.",
                )
            )
        return
    if type(value) is dict:
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    BoundaryCode.MALFORMED_BOUNDARY,
                    path,
                    f"Object exceeds {MAX_CONTAINER_ITEMS} members.",
                )
            )
            return
        if any(type(key) is not str for key in value):
            violations.append(
                _violation(
                    BoundaryCode.INVALID_TYPE,
                    path,
                    "Object keys must be strings.",
                )
            )
            return
        for key in sorted(value):
            if len(key) > MAX_STRING_LENGTH:
                violations.append(
                    _violation(
                        BoundaryCode.OVERSIZED_FIELD,
                        path,
                        f"Object key exceeds {MAX_STRING_LENGTH} characters.",
                    )
                )
                continue
            try:
                key.encode("utf-8")
            except UnicodeEncodeError:
                violations.append(
                    _violation(
                        BoundaryCode.INVALID_ENCODING,
                        path,
                        "Object keys must contain Unicode scalar values.",
                    )
                )
                continue
            _walk_boundaries(
                value[key], f"{path}.{key}", depth + 1, violations, budget
            )
        return
    if type(value) is list:
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    BoundaryCode.MALFORMED_BOUNDARY,
                    path,
                    f"Array exceeds {MAX_CONTAINER_ITEMS} items.",
                )
            )
            return
        for index, item in enumerate(value):
            _walk_boundaries(item, f"{path}[{index}]", depth + 1, violations, budget)
        return
    violations.append(
        _violation(
            BoundaryCode.INVALID_TYPE,
            path,
            "Value type is outside the JSON data model.",
        )
    )


def _boundary_violations(value: Any, path: str) -> Tuple[BoundaryViolation, ...]:
    violations: list[BoundaryViolation] = []
    _walk_boundaries(value, path, 0, violations, {"nodes": 0, "exceeded": False})
    return tuple(violations)


def check_schema_boundaries(
    payload: Any, envelope: Any
) -> Tuple[BoundaryViolation, ...]:
    """Bound both the proposal and the caller-supplied validation envelope."""

    violations = list(_boundary_violations(payload, "$"))
    if type(envelope) is not dict:
        violations.append(
            _violation(
                BoundaryCode.INVALID_TYPE,
                "envelope",
                "Envelope must be an object.",
            )
        )
    else:
        violations.extend(_boundary_violations(envelope, "envelope"))
    return tuple(violations[:MAX_BOUNDARY_VIOLATIONS])


def _canonical_digest(payload: Any) -> Optional[str]:
    try:
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        return None
    return hashlib.sha256(canonical).hexdigest()


def payload_fingerprint(raw: Any) -> Optional[str]:
    """Return canonical payload SHA-256, or ``None`` for an invalid payload."""

    payload, violations = parse_intent_payload(raw)
    if payload is None or violations:
        return None
    if _boundary_violations(payload, "$"):
        return None
    return _canonical_digest(payload)


# --- structured intent and freshness boundaries ----------------------------


_MALFORMED_FRESHNESS_REASONS = frozenset(
    (
        "INVALID_VALIDITY_CUTOFF",
        "INVALID_OBSERVATION_TIME",
        "MISSING_REFERENCE_TIME",
        "INVALID_REFERENCE_TIME",
        "CONTRADICTORY_SAME_ID_VERSION",
        "CURRENT_VERSION_UNKNOWN",
        "MISSING_VALIDITY_CUTOFF",
        "MISSING_OBSERVATION_TIME",
        "FUTURE_OBSERVATION",
    )
)
_STALE_FRESHNESS_REASONS = frozenset(
    (
        "CURRENT_VERSION_NOT_PRESENT",
        "EXPLICITLY_SUPERSEDED",
        "VALIDITY_CUTOFF_PASSED",
    )
)


def _freshness_problem(path: str) -> Tuple[BoundaryViolation, ...]:
    return (
        _violation(
            BoundaryCode.MALFORMED_FRESHNESS_METADATA,
            path,
            "Freshness registries must contain bounded, well-typed metadata.",
        ),
    )


def _freshness_rejection_code(judgment: Any) -> BoundaryCode:
    reasons = {item.reason for item in judgment.rejections}
    if "CURRENT_ACL_NOT_GRANTED" in reasons:
        return BoundaryCode.INACCESSIBLE_SOURCE_EVIDENCE
    known = (
        _MALFORMED_FRESHNESS_REASONS
        | _STALE_FRESHNESS_REASONS
        | frozenset(("CURRENT_ACL_NOT_GRANTED",))
    )
    if reasons - known or reasons & _MALFORMED_FRESHNESS_REASONS:
        return BoundaryCode.MALFORMED_FRESHNESS_METADATA
    if reasons and reasons <= _STALE_FRESHNESS_REASONS:
        return BoundaryCode.STALE_SOURCE_EVIDENCE
    # A different revision can be current while the requested revision is not.
    if judgment.references:
        return BoundaryCode.STALE_SOURCE_EVIDENCE
    # An unrecognized empty verdict is never promoted to fresh evidence.
    return BoundaryCode.MALFORMED_FRESHNESS_METADATA


def freshness_violations(
    intents: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> Tuple[BoundaryViolation, ...]:
    """Return per-intent freshness failures using the real freshness oracle.

    ``intents`` is expected to have passed ``structured_intent_schema`` first.
    The oracle is called separately for each requested identity because its
    aggregate rejection diagnostics deliberately do not disclose identities.
    """

    for value, path in (
        (source_refs, "source_refs"),
        (current_versions, "current_versions"),
        (current_acl, "current_acl"),
    ):
        if not isinstance(value, Mapping):
            return _freshness_problem(path)
        if len(value) > MAX_CONTAINER_ITEMS:
            return _freshness_problem(path)
    refs = tuple(source_refs.values())
    if any(not isinstance(ref, SourceRef) for ref in refs):
        return _freshness_problem("source_refs")

    violations: list[BoundaryViolation] = []
    judgments: dict[str, Any] = {}
    for index, intent in enumerate(intents):
        source = intent["source"]
        revision = intent["revision"]
        path = f"$.intents[{index}]"
        matching_refs = tuple(ref for ref in refs if ref.identity == source)
        if not matching_refs:
            violations.append(
                _violation(
                    BoundaryCode.MISSING_SOURCE_EVIDENCE,
                    f"{path}.source",
                    "No provenance reference was supplied for this source.",
                )
            )
            continue
        if source not in judgments:
            try:
                judgments[source] = judge_source_freshness(
                    matching_refs,
                    current_versions=current_versions,
                    current_acl=current_acl,
                    reference_time=reference_time,
                )
            except (TypeError, ValueError):
                judgments[source] = None
        judgment = judgments[source]
        if judgment is None:
            violations.extend(_freshness_problem(f"{path}.source"))
            continue
        if any(
            (ref.identity, ref.version) == (source, revision)
            for ref in judgment.references
        ):
            continue
        code = _freshness_rejection_code(judgment)
        messages = {
            BoundaryCode.STALE_SOURCE_EVIDENCE: (
                "Source evidence is not current at the explicit reference time."
            ),
            BoundaryCode.MALFORMED_FRESHNESS_METADATA: (
                "Freshness metadata is missing, malformed, or contradictory."
            ),
            BoundaryCode.INACCESSIBLE_SOURCE_EVIDENCE: (
                "Current ACL does not grant access to this source evidence."
            ),
        }
        field = "revision" if code is BoundaryCode.STALE_SOURCE_EVIDENCE else "source"
        violations.append(_violation(code, f"{path}.{field}", messages[code]))
    return tuple(violations)


def _accepted_state(payload: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "schema_version": payload["schema_version"],
        "intents": deepcopy(payload["intents"]),
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
    }


def evaluate_intent_payload(
    payload: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
    _payload_digest: Optional[str] = None,
    _idempotency_key: Optional[str] = None,
) -> BoundaryResult:
    """Validate an already decoded proposal through every fail-closed layer."""

    violations = check_schema_boundaries(payload, envelope)
    if violations:
        return _rejected(
            violations,
            idempotency_key=_idempotency_key,
            payload_digest=_payload_digest,
        )
    digest = _payload_digest or _canonical_digest(payload)
    if digest is None:
        return _rejected(
            (
                _violation(
                    BoundaryCode.INVALID_ENCODING,
                    "$",
                    "Payload is not canonical UTF-8 JSON data.",
                ),
            ),
            idempotency_key=_idempotency_key,
        )

    validation = validate_structured_intent(payload, envelope)
    if not validation.accepted:
        return _rejected(
            tuple(
                _violation(error.code, error.path, error.message)
                for error in validation.errors
            ),
            idempotency_key=_idempotency_key,
            payload_digest=digest,
        )

    violations = freshness_violations(
        payload["intents"],
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    if violations:
        return _rejected(
            violations,
            idempotency_key=_idempotency_key,
            payload_digest=digest,
        )
    return BoundaryResult(
        accepted=True,
        idempotency_key=_idempotency_key,
        intent_state=_accepted_state(payload),
        payload_digest=digest,
    )


def evaluate_intent_input(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> BoundaryResult:
    """Statelessly validate one raw intent proposal, with no replay state."""

    payload, violations = parse_intent_payload(raw)
    if payload is None:
        return _rejected(violations)
    return evaluate_intent_payload(
        payload,
        envelope,
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )


# Descriptive alias for consumers that call the raw proposal a submission.
evaluate_intent_submission = evaluate_intent_input


# --- bounded idempotent replay ledger --------------------------------------


def _key_violation(key: Any) -> Optional[BoundaryViolation]:
    valid = type(key) is str and bool(key) and key == key.strip()
    if valid and len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        valid = False
    if valid:
        try:
            key.encode("utf-8")
        except UnicodeEncodeError:
            valid = False
    if not valid:
        return _violation(
            BoundaryCode.INVALID_IDEMPOTENCY_KEY,
            "idempotency_key",
            "Idempotency key must be a non-empty, trimmed Unicode string of "
            f"at most {MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    return None


@dataclass(frozen=True)
class _ReplayRecord:
    payload_digest: str
    verdict: BoundaryResult


class IntentReplayLedger:
    """Bounded in-memory ledger: one accepted state per idempotency key."""

    def __init__(
        self,
        envelope: Any,
        *,
        source_refs: Mapping[str, SourceRef],
        current_versions: Mapping[str, str],
        current_acl: Mapping[str, bool],
        reference_time: Any,
    ) -> None:
        # Freeze the evaluation context against later caller mutation.
        self._envelope = deepcopy(envelope)
        self._source_refs = deepcopy(source_refs)
        self._current_versions = deepcopy(current_versions)
        self._current_acl = deepcopy(current_acl)
        self._reference_time = deepcopy(reference_time)
        self._records: Dict[str, _ReplayRecord] = {}
        self._states: Dict[str, Dict[str, Any]] = {}
        self._evaluations = 0

    @property
    def state(self) -> Dict[str, Dict[str, Any]]:
        return deepcopy(self._states)

    @property
    def accepted_count(self) -> int:
        return len(self._records)

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def evaluation_count(self) -> int:
        return self._evaluations

    @property
    def accepted_keys(self) -> Tuple[str, ...]:
        return tuple(sorted(self._records))

    @property
    def accepted_replay_ids(self) -> Tuple[str, ...]:
        return self.accepted_keys

    def submit(self, idempotency_key: Any, raw: Any) -> BoundaryResult:
        issue = _key_violation(idempotency_key)
        if issue is not None:
            return _rejected((issue,))

        payload, parse_violations = parse_intent_payload(raw)
        boundary_violations: Tuple[BoundaryViolation, ...] = ()
        digest: Optional[str] = None
        if payload is not None and not parse_violations:
            boundary_violations = _boundary_violations(payload, "$")
            if not boundary_violations:
                digest = _canonical_digest(payload)

        recorded = self._records.get(idempotency_key)
        if recorded is not None:
            if digest is None or digest != recorded.payload_digest:
                return _rejected(
                    (
                        _violation(
                            BoundaryCode.REPLAY_CONFLICT,
                            "idempotency_key",
                            "Replayed payload differs from the payload recorded "
                            "for this idempotency key.",
                        ),
                    ),
                    idempotency_key=idempotency_key,
                    conflict=True,
                    payload_digest=digest,
                )
            return replace(
                recorded.verdict,
                duplicate=True,
                conflict=False,
                intent_state=deepcopy(recorded.verdict.intent_state),
            )

        if len(self._records) >= MAX_REPLAY_RECORDS:
            return _rejected(
                (
                    _violation(
                        BoundaryCode.REPLAY_CAPACITY,
                        "idempotency_key",
                        f"At most {MAX_REPLAY_RECORDS} records are accepted.",
                    ),
                ),
                idempotency_key=idempotency_key,
                payload_digest=digest,
            )

        self._evaluations += 1
        if payload is None:
            return _rejected(
                parse_violations,
                idempotency_key=idempotency_key,
            )
        if boundary_violations:
            return _rejected(
                boundary_violations,
                idempotency_key=idempotency_key,
            )
        if digest is None:
            return _rejected(
                (
                    _violation(
                        BoundaryCode.INVALID_ENCODING,
                        "$",
                        "Payload is not canonical UTF-8 JSON data.",
                    ),
                ),
                idempotency_key=idempotency_key,
            )

        result = evaluate_intent_payload(
            payload,
            self._envelope,
            source_refs=self._source_refs,
            current_versions=self._current_versions,
            current_acl=self._current_acl,
            reference_time=self._reference_time,
            _payload_digest=digest,
            _idempotency_key=idempotency_key,
        )
        if result.accepted:
            stored = replace(result, intent_state=deepcopy(result.intent_state))
            # Commit before returning: any later identical call is replay-safe.
            self._records[idempotency_key] = _ReplayRecord(digest, stored)
            self._states[idempotency_key] = deepcopy(result.intent_state)
        return result

    replay = submit


# The earlier local candidate used ``Gate``; both names denote this stricter
# ledger, which unlike the old gate rejects altered replay payloads.
IntentReplayGate = IntentReplayLedger


__all__ = [
    "BOUNDARY_SCHEMA_VERSION",
    "BoundaryCode",
    "BoundaryResult",
    "BoundaryViolation",
    "INTENT_SCHEMA_VERSION",
    "IntentReplayGate",
    "IntentReplayLedger",
    "MAX_BOUNDARY_NODES",
    "MAX_BOUNDARY_VIOLATIONS",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_IDEMPOTENCY_KEY_LENGTH",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_REPLAY_RECORDS",
    "MAX_STRING_LENGTH",
    "NOT_EXECUTED",
    "SourceRef",
    "check_schema_boundaries",
    "evaluate_intent_input",
    "evaluate_intent_payload",
    "evaluate_intent_submission",
    "freshness_violations",
    "parse_intent_payload",
    "payload_fingerprint",
]
