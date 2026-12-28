"""Schema boundary and idempotency guards for intent and freshness (V27 R08).

The guard sits between one untrusted raw submission and accepted intent
state.  A submission is a strict JSON object carrying four fields: the
``intent`` proposal, its ``lineage`` result, the lineage ``evidence``
registry, and the submission ``schema_version``.  Six pure, deterministic
layers run in a fixed order and the first failing layer stops evaluation:

1. transport        -- strict JSON decoding (duplicate keys, non-finite
                        constants, bounded payload size, UTF-8, object root),
                        reused unchanged from ``v27_schema_boundary_idempotency_f12``;
2. submission schema -- exact top-level fields and submission schema version;
3. size/depth bounds -- bounded nesting, container sizes and value sizes
                        wrapped around the payload and its envelope;
4. intent schema     -- ``structured_intent_schema``: unknown fields, wrong
                        types, duplicates, grants and rights are rejected
                        with their stable codes, never normalized;
5. argument lineage  -- ``preflight1.argument_lineage``: malformed lineage or
                        evidence is rejected with ``LINEAGE_<reason>``
                        codes, and any premise that is not ``SUPPORTED``
                        (stale, missing, revoked, conflicting, unknown
                        digest) is refused as ``UNVERIFIABLE_LINEAGE`` so a
                        stale or unverifiable source is never promoted;
6. source freshness  -- ``source_freshness``: every intent ``(source,
                        revision)`` pair must be current, ACL-authorized
                        evidence at the explicit reference time or the
                        intent is rejected (``EVIDENCE_ABSENT`` /
                        ``STALE_SOURCE_EVIDENCE``).

``IntentIdempotencyLedger`` then binds one idempotency key to one payload
fingerprint (canonical SHA-256 of the parsed payload, so whitespace and key
order are not payload content):

* the first accepted submission under a key records its state exactly once;
* an identical payload replayed under the same key returns the recorded
  verdict with ``duplicate=True`` and performs no evaluation or side effect;
* a replay under the same key whose payload differs -- or cannot be parsed
  again -- is rejected with ``REPLAY_PAYLOAD_MISMATCH`` and the previously
  accepted result is left untouched;
* rejected submissions are never recorded, so a corrected resubmission under
  the same key is evaluated on its own merits.

No I/O, no network, no model, no wall clock, no secrets.  Every result keeps
the execution boundary explicit: ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False``.  Scope: local DEV candidate component for
M02; not a product or model qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
import hashlib
import json
from typing import Any, Dict, Optional, Tuple

try:  # repository-root import (package layout)
    from candidate_next.m02.preflight1.argument_lineage import (
        InvalidLineage,
        evaluate as evaluate_lineage,
    )
    from candidate_next.m02.source_freshness import SourceRef, judge_source_freshness
    from candidate_next.m02.structured_intent_schema import validate_structured_intent
    from candidate_next.m02.v27_schema_boundary_idempotency_f12 import (
        BoundaryViolation,
        MAX_CONTAINER_ITEMS,
        MAX_DEPTH,
        MAX_NUMBER_DIGITS,
        MAX_PAYLOAD_BYTES,
        MAX_VALUE_LENGTH,
        NOT_EXECUTED,
        check_schema_boundaries,
        parse_intent_payload,
    )
except ImportError:  # sibling layout (test discovery inserts candidate_next/m02)
    from preflight1.argument_lineage import InvalidLineage, evaluate as evaluate_lineage
    from source_freshness import SourceRef, judge_source_freshness
    from structured_intent_schema import validate_structured_intent
    from v27_schema_boundary_idempotency_f12 import (
        BoundaryViolation,
        MAX_CONTAINER_ITEMS,
        MAX_DEPTH,
        MAX_NUMBER_DIGITS,
        MAX_PAYLOAD_BYTES,
        MAX_VALUE_LENGTH,
        NOT_EXECUTED,
        check_schema_boundaries,
        parse_intent_payload,
    )

SUBMISSION_SCHEMA_VERSION = "jarvis.intent-submission.v1"
MAX_IDEMPOTENCY_KEY_LENGTH = 128

_SUBMISSION_FIELDS = frozenset({"schema_version", "intent", "lineage", "evidence"})
_LINEAGE_EVIDENCE_PATHS = {"MALFORMED_EVIDENCE": "$.evidence"}


class GuardCode(str, Enum):
    """Stable machine-readable codes emitted by this guard's own layers.

    Transport and size/depth codes reuse ``BoundaryCode`` values from
    ``v27_schema_boundary_idempotency_f12`` (``MALFORMED_PAYLOAD``,
    ``MALFORMED_JSON``, ``PAYLOAD_TOO_LARGE``, ``OVERSIZED_VALUE``,
    ``MALFORMED_BOUNDARY``); intent-schema codes are passed through unchanged
    from ``structured_intent_schema``; lineage codes are ``LINEAGE_<reason>``
    where ``reason`` is the stable ``InvalidLineage.reason``.
    """

    UNSUPPORTED_FIELD = "UNSUPPORTED_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    UNSUPPORTED_SCHEMA_VERSION = "UNSUPPORTED_SCHEMA_VERSION"
    LINEAGE_MALFORMED_ENVELOPE = "LINEAGE_MALFORMED_ENVELOPE"
    LINEAGE_MALFORMED_EVIDENCE = "LINEAGE_MALFORMED_EVIDENCE"
    LINEAGE_MALFORMED_NODE = "LINEAGE_MALFORMED_NODE"
    LINEAGE_DUPLICATE_IDENTITY = "LINEAGE_DUPLICATE_IDENTITY"
    LINEAGE_PREMISE_CANNOT_INFER = "LINEAGE_PREMISE_CANNOT_INFER"
    LINEAGE_DERIVED_CANNOT_OBSERVE = "LINEAGE_DERIVED_CANNOT_OBSERVE"
    LINEAGE_DISCONNECTED_SUPPORT = "LINEAGE_DISCONNECTED_SUPPORT"
    LINEAGE_CYCLE = "LINEAGE_CYCLE"
    LINEAGE_DIGEST_MISMATCH = "LINEAGE_DIGEST_MISMATCH"
    LINEAGE_FALSE_COMPLETE_CONCLUSION = "LINEAGE_FALSE_COMPLETE_CONCLUSION"
    UNVERIFIABLE_LINEAGE = "UNVERIFIABLE_LINEAGE"
    EVIDENCE_ABSENT = "EVIDENCE_ABSENT"
    STALE_SOURCE_EVIDENCE = "STALE_SOURCE_EVIDENCE"
    INVALID_IDEMPOTENCY_KEY = "INVALID_IDEMPOTENCY_KEY"
    REPLAY_PAYLOAD_MISMATCH = "REPLAY_PAYLOAD_MISMATCH"


def _violation(code: Any, path: str, message: str) -> BoundaryViolation:
    value = code.value if isinstance(code, Enum) else str(code)
    return BoundaryViolation(value, path, message)


def _rejected(
    violations: Tuple[BoundaryViolation, ...],
    idempotency_key: Optional[str] = None,
    duplicate: bool = False,
) -> "SubmissionResult":
    return SubmissionResult(False, idempotency_key, duplicate, tuple(violations), None)


@dataclass(frozen=True)
class SubmissionResult:
    """Verdict of one submission; invalid input is a result, never an exception."""

    accepted: bool
    idempotency_key: Optional[str]
    duplicate: bool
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
            "submission_schema": SUBMISSION_SCHEMA_VERSION,
            "accepted": self.accepted,
            "idempotency_key": self.idempotency_key,
            "duplicate": self.duplicate,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "violations": [violation.as_dict() for violation in self.violations],
            "intent_state": deepcopy(self.intent_state),
        }


# --- layer 2: submission schema -------------------------------------------


def _submission_violations(payload: Mapping[str, Any]) -> Tuple[BoundaryViolation, ...]:
    violations = [
        _violation(
            GuardCode.UNSUPPORTED_FIELD,
            f"$.{name}",
            "Field is outside the strict submission schema.",
        )
        for name in sorted(set(payload) - _SUBMISSION_FIELDS)
    ]
    violations.extend(
        _violation(
            GuardCode.MISSING_FIELD,
            f"$.{name}",
            "Required submission field is missing.",
        )
        for name in sorted(_SUBMISSION_FIELDS - set(payload))
    )
    if (
        "schema_version" in payload
        and payload["schema_version"] != SUBMISSION_SCHEMA_VERSION
    ):
        violations.append(
            _violation(
                GuardCode.UNSUPPORTED_SCHEMA_VERSION,
                "$.schema_version",
                f"Expected {SUBMISSION_SCHEMA_VERSION!r}.",
            )
        )
    return tuple(violations)


# --- layer 4: intent schema ------------------------------------------------


def _intent_schema_violations(intent: Any, envelope: Any) -> Tuple[BoundaryViolation, ...]:
    validation = validate_structured_intent(intent, envelope)
    if validation.accepted:
        return ()
    violations = []
    for error in validation.errors:
        path = error.path
        if path.startswith("$"):  # proposal paths are relative to the intent object
            path = "$.intent" + path[1:]
        violations.append(_violation(error.code, path, error.message))
    return tuple(violations)


# --- layer 5: argument lineage --------------------------------------------


def _lineage_violations(payload: Mapping[str, Any]) -> Tuple[BoundaryViolation, ...]:
    try:
        evaluation = evaluate_lineage(payload["lineage"], payload["evidence"])
    except InvalidLineage as exc:
        path = _LINEAGE_EVIDENCE_PATHS.get(exc.reason, "$.lineage")
        detail = exc.detail or "lineage admission was refused"
        return (_violation(f"LINEAGE_{exc.reason}", path, detail),)

    unsupported = sum(
        1
        for node in evaluation["nodes"]
        if node["kind"] == "PREMISE" and node["status"] != "SUPPORTED"
    )
    if unsupported:
        # Aggregate count only: identities of non-current sources stay undisclosed.
        return (
            _violation(
                GuardCode.UNVERIFIABLE_LINEAGE,
                "$.lineage",
                f"{unsupported} premise(s) are not supported by current, "
                "verifiable evidence.",
            ),
        )
    return ()


# --- layer 6: source freshness --------------------------------------------


def freshness_violations(
    intents: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> Tuple[BoundaryViolation, ...]:
    """Refuse intents whose source evidence is absent, stale or unauthorized."""

    if not isinstance(source_refs, Mapping):
        raise TypeError("source_refs must be a mapping of source to SourceRef")
    refs = tuple(source_refs.values())
    for ref in refs:
        if not isinstance(ref, SourceRef):
            raise TypeError("source_refs must contain only SourceRef instances")

    judgment = judge_source_freshness(
        refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    current = {(ref.identity, ref.version) for ref in judgment.references}
    known_identities = {ref.identity for ref in refs}

    violations = []
    for index, intent in enumerate(intents):
        path = f"$.intent.intents[{index}]"
        source = intent["source"]
        revision = intent["revision"]
        if source not in known_identities:
            violations.append(
                _violation(
                    GuardCode.EVIDENCE_ABSENT,
                    f"{path}.source",
                    "No provenance reference was supplied for this source.",
                )
            )
        elif (source, revision) not in current:
            violations.append(
                _violation(
                    GuardCode.STALE_SOURCE_EVIDENCE,
                    f"{path}.revision",
                    "Source evidence is not current, ACL-authorized evidence "
                    "at the reference time.",
                )
            )
    return tuple(violations)


# --- accepted intent state -------------------------------------------------


def _accepted_state(payload: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "submission_schema": SUBMISSION_SCHEMA_VERSION,
        "intent": deepcopy(payload["intent"]),
        "lineage_status": "LINEAGE_ADMITTED",
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
    }


def evaluate_intent_submission(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> SubmissionResult:
    """Validate one raw submission end to end; every layer fails closed.

    Layers run in a fixed order -- transport, submission schema, size/depth
    bounds, intent schema, argument lineage, source freshness -- so the same
    input always yields the same first violation.  Accepted state is only
    produced when every layer passes; neither input is mutated.
    """

    payload, violations = parse_intent_payload(raw)
    if payload is None:
        return _rejected(violations)

    violations = _submission_violations(payload)
    if violations:
        return _rejected(violations)

    violations = check_schema_boundaries(payload, envelope)
    if violations:
        return _rejected(violations)

    violations = _intent_schema_violations(payload["intent"], envelope)
    if violations:
        return _rejected(violations)

    violations = _lineage_violations(payload)
    if violations:
        return _rejected(violations)

    violations = freshness_violations(
        payload["intent"]["intents"],
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    if violations:
        return _rejected(violations)

    return SubmissionResult(True, None, False, (), _accepted_state(payload))


# --- idempotency -----------------------------------------------------------


def _key_violation(key: Any) -> Optional[BoundaryViolation]:
    if (
        type(key) is not str
        or not key
        or key != key.strip()
        or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH
    ):
        return _violation(
            GuardCode.INVALID_IDEMPOTENCY_KEY,
            "idempotency_key",
            f"Idempotency key must be a non-empty, trimmed string of at most "
            f"{MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    return None


def payload_fingerprint(raw: Any) -> Optional[str]:
    """Canonical SHA-256 fingerprint of a strict JSON payload, else ``None``.

    Key order and whitespace are not payload content: two raw texts whose
    parsed payloads are equal share one fingerprint.  Unparseable or oversized
    input yields ``None``, which never equals a recorded fingerprint.
    """

    payload, _violations = parse_intent_payload(raw)
    if payload is None:
        return None
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IntentIdempotencyLedger:
    """Single-acceptance ledger binding one idempotency key to one payload.

    The first accepted submission under a key records its verdict and state
    together with the payload fingerprint.  A later submission under the same
    key is a duplicate acceptance when its payload fingerprints equally, and a
    ``REPLAY_PAYLOAD_MISMATCH`` rejection when the payload differs or cannot
    be re-parsed -- in both cases without re-evaluation, state mutation or
    any other side effect.  Rejected submissions are never recorded, and an
    invalid key never enters the ledger.
    """

    def __init__(
        self,
        envelope: Any,
        *,
        source_refs: Mapping[str, SourceRef],
        current_versions: Mapping[str, str],
        current_acl: Mapping[str, bool],
        reference_time: Any,
    ) -> None:
        self._envelope = envelope
        self._source_refs = source_refs
        self._current_versions = current_versions
        self._current_acl = current_acl
        self._reference_time = reference_time
        self._records: Dict[str, Tuple[Optional[str], SubmissionResult]] = {}
        self._states: Dict[str, Dict[str, Any]] = {}
        self._acceptances = 0
        self._evaluations = 0

    @property
    def state(self) -> Dict[str, Dict[str, Any]]:
        """Detached copy of accepted intent state keyed by idempotency key."""

        return deepcopy(self._states)

    @property
    def accepted_count(self) -> int:
        return self._acceptances

    @property
    def evaluation_count(self) -> int:
        return self._evaluations

    @property
    def accepted_keys(self) -> Tuple[str, ...]:
        """Idempotency keys whose verdict is recorded (i.e. accepted)."""

        return tuple(sorted(self._records))

    def submit(self, idempotency_key: Any, raw: Any) -> SubmissionResult:
        issue = _key_violation(idempotency_key)
        if issue is not None:
            return _rejected((issue,))

        record = self._records.get(idempotency_key)
        if record is not None:
            stored_fingerprint, verdict = record
            if payload_fingerprint(raw) != stored_fingerprint:
                return SubmissionResult(
                    False,
                    idempotency_key,
                    True,
                    (
                        _violation(
                            GuardCode.REPLAY_PAYLOAD_MISMATCH,
                            "payload",
                            "Replayed payload differs from the accepted "
                            "submission recorded for this idempotency key.",
                        ),
                    ),
                    None,
                )
            return replace(
                verdict,
                duplicate=True,
                intent_state=deepcopy(verdict.intent_state),
            )

        self._evaluations += 1
        result = evaluate_intent_submission(
            raw,
            self._envelope,
            source_refs=self._source_refs,
            current_versions=self._current_versions,
            current_acl=self._current_acl,
            reference_time=self._reference_time,
        )
        result = replace(result, idempotency_key=idempotency_key)
        if result.accepted:
            self._records[idempotency_key] = (
                payload_fingerprint(raw),
                replace(result, intent_state=deepcopy(result.intent_state)),
            )
            self._states[idempotency_key] = deepcopy(result.intent_state)
            self._acceptances += 1
        return result


__all__ = [
    "GuardCode",
    "IntentIdempotencyLedger",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_IDEMPOTENCY_KEY_LENGTH",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_VALUE_LENGTH",
    "NOT_EXECUTED",
    "SUBMISSION_SCHEMA_VERSION",
    "BoundaryViolation",
    "SourceRef",
    "SubmissionResult",
    "check_schema_boundaries",
    "evaluate_intent_submission",
    "freshness_violations",
    "parse_intent_payload",
    "payload_fingerprint",
]
