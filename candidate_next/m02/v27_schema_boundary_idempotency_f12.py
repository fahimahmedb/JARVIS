"""Fail-closed schema boundaries and idempotent replay gating (V27 F12/F13).

The module sits between an untrusted, raw intent input and the already
available strict structured-intent validator.  It performs three pure,
deterministic jobs:

* transport: strict JSON decoding with duplicate-key and non-finite constant
  rejection, a bounded payload size, UTF-8 text only, and an object-only root;
* schema boundary: bounded nesting depth, container sizes and value sizes
  wrapped around ``structured_intent_schema``, so unknown fields, oversized
  values and malformed boundaries are rejected instead of being normalized,
  trimmed, coerced or silently dropped;
* replay idempotency: ``IntentReplayGate`` records the first submission under
  its replay identifier and every later submission carrying the same
  identifier is ignored, returning the recorded verdict without mutating any
  accepted intent state.

Freshness is delegated to ``source_freshness``: an intent only reaches
accepted state when its ``(source, revision)`` pair is current,
ACL-authorized evidence at the explicit reference time.  Malformed JSON,
boundary violations and stale source evidence therefore never produce
accepted intent state.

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
import json
import math
from typing import Any, Dict, Optional, Tuple

try:  # repository-root import (package layout)
    from candidate_next.m02.source_freshness import SourceRef, judge_source_freshness
    from candidate_next.m02.structured_intent_schema import validate_structured_intent
except ImportError:  # sibling layout (test discovery inserts this directory)
    from source_freshness import SourceRef, judge_source_freshness
    from structured_intent_schema import validate_structured_intent

BOUNDARY_SCHEMA_VERSION = "jarvis.intent-boundary.v1"

MAX_PAYLOAD_BYTES = 65536
MAX_VALUE_LENGTH = 2048
MAX_CONTAINER_ITEMS = 128
MAX_DEPTH = 8
MAX_NUMBER_DIGITS = 32
MAX_REPLAY_ID_LENGTH = 128

NOT_EXECUTED = "NOT_EXECUTED"


class BoundaryCode(str, Enum):
    """Machine-readable codes emitted by this boundary layer."""

    MALFORMED_PAYLOAD = "MALFORMED_PAYLOAD"
    MALFORMED_JSON = "MALFORMED_JSON"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    OVERSIZED_VALUE = "OVERSIZED_VALUE"
    MALFORMED_BOUNDARY = "MALFORMED_BOUNDARY"
    INVALID_REPLAY_ID = "INVALID_REPLAY_ID"
    EVIDENCE_ABSENT = "EVIDENCE_ABSENT"
    STALE_SOURCE_EVIDENCE = "STALE_SOURCE_EVIDENCE"


def _violation(code: Any, path: str, message: str) -> BoundaryViolation:
    value = code.value if isinstance(code, Enum) else str(code)
    return BoundaryViolation(value, path, message)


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
    """Verdict of one input; invalid input is a result, never an exception."""

    accepted: bool
    replay_id: Optional[str]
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
            "boundary_schema": BOUNDARY_SCHEMA_VERSION,
            "accepted": self.accepted,
            "replay_id": self.replay_id,
            "duplicate": self.duplicate,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "violations": [violation.as_dict() for violation in self.violations],
            "intent_state": deepcopy(self.intent_state),
        }


def _rejected(violations, replay_id=None, duplicate=False) -> BoundaryResult:
    return BoundaryResult(False, replay_id, duplicate, tuple(violations), None)


# --- transport boundary ---------------------------------------------------


def _object_without_duplicates(pairs):
    seen = set()
    for key, _value in pairs:
        if key in seen:
            raise ValueError(f"duplicate object key {key!r}")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value!r}")


def parse_intent_payload(raw: Any) -> Tuple[Optional[Dict[str, Any]], Tuple[BoundaryViolation, ...]]:
    """Decode raw input strictly; return ``(payload, ())`` or ``(None, errors)``.

    Nothing is repaired: a duplicate key, a NaN literal, invalid UTF-8 or a
    non-object root fails closed instead of being normalized into input.
    """

    if type(raw) is str:
        text = raw
    elif type(raw) is bytes:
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
    else:
        return None, (
            _violation(
                BoundaryCode.MALFORMED_PAYLOAD,
                "$",
                "Payload must be str or bytes.",
            ),
        )

    if len(text) > MAX_PAYLOAD_BYTES:
        return None, (
            _violation(
                BoundaryCode.PAYLOAD_TOO_LARGE,
                "$",
                f"Payload exceeds {MAX_PAYLOAD_BYTES} characters.",
            ),
        )

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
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


# --- size / depth boundaries ---------------------------------------------


def _walk_boundaries(value: Any, path: str, depth: int, violations) -> None:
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
        if len(value) > MAX_VALUE_LENGTH:
            violations.append(
                _violation(
                    BoundaryCode.OVERSIZED_VALUE,
                    path,
                    f"String exceeds {MAX_VALUE_LENGTH} characters.",
                )
            )
        return
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            violations.append(
                _violation(
                    BoundaryCode.OVERSIZED_VALUE,
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            violations.append(
                _violation(
                    BoundaryCode.OVERSIZED_VALUE,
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
        for key, item in value.items():
            _walk_boundaries(item, f"{path}.{key}", depth + 1, violations)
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
            _walk_boundaries(item, f"{path}[{index}]", depth + 1, violations)
        return
    violations.append(
        _violation(
            BoundaryCode.MALFORMED_BOUNDARY,
            path,
            "Value type is outside the JSON data model.",
        )
    )


def check_schema_boundaries(payload: Any, envelope: Any) -> Tuple[BoundaryViolation, ...]:
    """Bound both the untrusted payload and its caller-supplied envelope."""

    violations = []
    _walk_boundaries(payload, "$", 0, violations)
    if type(envelope) is not dict:
        violations.append(
            _violation(
                BoundaryCode.MALFORMED_BOUNDARY,
                "envelope",
                "Envelope must be an object.",
            )
        )
    else:
        _walk_boundaries(envelope, "envelope", 0, violations)
    return tuple(violations)


# --- freshness boundary ---------------------------------------------------


def _freshness_violations(
    payload: Mapping[str, Any],
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> Tuple[BoundaryViolation, ...]:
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
    for index, intent in enumerate(payload["intents"]):
        path = f"$.intents[{index}]"
        source = intent["source"]
        revision = intent["revision"]
        if source not in known_identities:
            violations.append(
                _violation(
                    BoundaryCode.EVIDENCE_ABSENT,
                    f"{path}.source",
                    "No provenance reference was supplied for this source.",
                )
            )
        elif (source, revision) not in current:
            violations.append(
                _violation(
                    BoundaryCode.STALE_SOURCE_EVIDENCE,
                    f"{path}.revision",
                    "Source evidence is not current, authorized evidence at "
                    "the reference time.",
                )
            )
    return tuple(violations)


# --- accepted intent state ------------------------------------------------


def _accepted_state(payload: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "schema_version": payload["schema_version"],
        "intents": deepcopy(payload["intents"]),
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
    }


def evaluate_intent_input(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> BoundaryResult:
    """Validate one raw input end to end; every layer fails closed.

    Layers are evaluated in order and stop at the first failing layer:
    transport, size/depth boundary, strict schema/semantic validation, then
    source freshness.  Accepted state is only produced when all layers pass.
    """

    payload, violations = parse_intent_payload(raw)
    if payload is None:
        return _rejected(violations)

    violations = check_schema_boundaries(payload, envelope)
    if violations:
        return _rejected(violations)

    validation = validate_structured_intent(payload, envelope)
    if not validation.accepted:
        return _rejected(
            tuple(
                _violation(error.code, error.path, error.message)
                for error in validation.errors
            )
        )

    violations = _freshness_violations(
        payload,
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    if violations:
        return _rejected(violations)

    return BoundaryResult(True, None, False, (), _accepted_state(payload))


# --- idempotent replay ---------------------------------------------------


def _replay_id_violation(replay_id: Any) -> Optional[BoundaryViolation]:
    if (
        type(replay_id) is not str
        or not replay_id
        or replay_id != replay_id.strip()
        or len(replay_id) > MAX_REPLAY_ID_LENGTH
    ):
        return _violation(
            BoundaryCode.INVALID_REPLAY_ID,
            "replay_id",
            f"Replay id must be a non-empty, trimmed string of at most "
            f"{MAX_REPLAY_ID_LENGTH} characters.",
        )
    return None


class IntentReplayGate:
    """Single-acceptance ledger: one replay id, one recorded acceptance.

    The first submission under a replay identifier is evaluated and, when
    accepted, its intent state is recorded once.  Any later submission with
    the same identifier is ignored: the recorded verdict is returned with
    ``duplicate=True`` and no evaluation, acceptance or state mutation
    occurs.  A rejected submission never enters the ledger because it never
    produced state, so a corrected resubmission under the same identifier is
    evaluated again; an invalid replay identifier is rejected without
    entering the ledger either.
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
        self._verdicts: Dict[str, BoundaryResult] = {}
        self._states: Dict[str, Dict[str, Any]] = {}
        self._acceptances = 0
        self._evaluations = 0

    @property
    def state(self) -> Dict[str, Dict[str, Any]]:
        """Detached copy of accepted intent state keyed by replay id."""

        return deepcopy(self._states)

    @property
    def accepted_count(self) -> int:
        return self._acceptances

    @property
    def evaluation_count(self) -> int:
        return self._evaluations

    @property
    def accepted_replay_ids(self) -> Tuple[str, ...]:
        """Replay identifiers whose verdict is recorded (i.e. accepted)."""

        return tuple(sorted(self._verdicts))

    def submit(self, replay_id: Any, raw: Any) -> BoundaryResult:
        issue = _replay_id_violation(replay_id)
        if issue is not None:
            return _rejected((issue,))

        recorded = self._verdicts.get(replay_id)
        if recorded is not None:
            return replace(
                recorded,
                duplicate=True,
                intent_state=deepcopy(recorded.intent_state),
            )

        self._evaluations += 1
        result = evaluate_intent_input(
            raw,
            self._envelope,
            source_refs=self._source_refs,
            current_versions=self._current_versions,
            current_acl=self._current_acl,
            reference_time=self._reference_time,
        )
        result = replace(result, replay_id=replay_id)
        if result.accepted:
            self._states[replay_id] = deepcopy(result.intent_state)
            self._verdicts[replay_id] = replace(
                result, intent_state=deepcopy(result.intent_state)
            )
            self._acceptances += 1
        return result


__all__ = [
    "BOUNDARY_SCHEMA_VERSION",
    "BoundaryCode",
    "BoundaryResult",
    "BoundaryViolation",
    "IntentReplayGate",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_REPLAY_ID_LENGTH",
    "MAX_VALUE_LENGTH",
    "NOT_EXECUTED",
    "SourceRef",
    "check_schema_boundaries",
    "evaluate_intent_input",
    "parse_intent_payload",
]
