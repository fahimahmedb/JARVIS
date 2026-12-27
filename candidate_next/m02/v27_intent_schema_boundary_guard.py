"""Fail-closed schema boundary and adversarial input guard for structured intents.

This module sits in front of the strict structured-intent validator
(``structured_intent_schema``) and the evidence-preserving argument lineage
checker (``argument_lineage``, B113).  It is a pure, deterministic, stdlib-only
guard with no I/O, no network, no model, no secrets and no execution.

It performs four jobs, all failing closed:

* strict transport: UTF-8 text or bytes only, bounded payload size, strict JSON
  decoding that rejects duplicate object keys and non-finite constants, and an
  object-only root; nothing is repaired, coerced, trimmed or silently dropped;
* schema boundaries: bounded nesting depth, container sizes, string and number
  sizes, rejection of cyclic in-memory structures and of any Python type
  outside the JSON data model (type confusion);
* strict schema/semantic validation delegated to ``structured_intent_schema``;
* argument lineage: the caller-supplied B113 lineage result and evidence are
  bounded, evaluated on every submission -- including submissions already
  rejected by an earlier layer -- and captured in a tamper-evident audit record
  with digests, so a schema boundary violation can never bypass lineage checks
  nor leave a rejected intent without an auditable lineage trail.

Accepted state is produced only when every layer passes.  A rejected
submission never exposes partial accepted intents and never mutates its
inputs.  Every result keeps the execution boundary explicit: ``NOT_EXECUTED``
and ``execution_admitted is False``.  Scope: local DEV candidate component for
M02 (PRODUCT:F03/F04); not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import math
from typing import Any, Dict, Optional, Tuple

try:  # repository-root import (package layout)
    from candidate_next.m02.preflight1 import argument_lineage as _lineage
    from candidate_next.m02.structured_intent_schema import (
        validate_structured_intent,
    )
except ImportError:  # sibling layout (test discovery inserts this directory)
    try:
        from preflight1 import argument_lineage as _lineage
    except ImportError:  # flat layout (preflight1 on sys.path)
        import argument_lineage as _lineage
    from structured_intent_schema import validate_structured_intent

GUARD_SCHEMA_VERSION = "jarvis.intent-schema-boundary-guard.v1"

MAX_PAYLOAD_BYTES = 65536
MAX_VALUE_LENGTH = 2048
MAX_CONTAINER_ITEMS = 128
MAX_DEPTH = 8
MAX_NUMBER_DIGITS = 32
MAX_KEY_LENGTH = 128

NOT_EXECUTED = "NOT_EXECUTED"

LINEAGE_ADMITTED = "ADMITTED"
LINEAGE_REFUSED = "REFUSED"
LINEAGE_ABSENT = "ABSENT"

_HEX = frozenset("0123456789abcdef")


class GuardCode(str, Enum):
    """Stable, machine-readable diagnostic codes emitted by this guard."""

    MALFORMED_PAYLOAD = "MALFORMED_PAYLOAD"
    MALFORMED_JSON = "MALFORMED_JSON"
    DUPLICATE_KEY = "DUPLICATE_KEY"
    NON_FINITE_NUMBER = "NON_FINITE_NUMBER"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    EXCESSIVE_NESTING = "EXCESSIVE_NESTING"
    CONTAINER_TOO_LARGE = "CONTAINER_TOO_LARGE"
    OVERSIZED_VALUE = "OVERSIZED_VALUE"
    TYPE_CONFUSION = "TYPE_CONFUSION"
    MALFORMED_BOUNDARY = "MALFORMED_BOUNDARY"
    LINEAGE_ABSENT = "LINEAGE_ABSENT"
    LINEAGE_MALFORMED_BOUNDARY = "LINEAGE_MALFORMED_BOUNDARY"


class _ParseRejection(ValueError):
    """Internal transport-level refusal carrying a stable code and message."""

    def __init__(self, code: GuardCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class GuardViolation:
    """One deterministic, machine-readable rejection reason."""

    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class LineageAudit:
    """Detached, tamper-evident audit trail of one B113 lineage evaluation."""

    status: str
    reason: Optional[str]
    detail: str
    authorization: Optional[str]
    evaluation: Optional[Dict[str, Any]]
    supported_conclusions: Tuple[str, ...]
    non_supported_conclusions: Tuple[str, ...]
    result_digest: Optional[str]
    evidence_digest: Optional[str]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail,
            "authorization": self.authorization,
            "evaluation": deepcopy(self.evaluation),
            "supported_conclusions": list(self.supported_conclusions),
            "non_supported_conclusions": list(self.non_supported_conclusions),
            "result_digest": self.result_digest,
            "evidence_digest": self.evidence_digest,
        }


@dataclass(frozen=True)
class GuardResult:
    """Verdict of one guarded structured intent submission.

    Invalid input is always a result, never an exception.  ``lineage_audit``
    is populated for every submission, accepted or rejected.
    """

    accepted: bool
    violations: Tuple[GuardViolation, ...]
    input_digest: str
    lineage_audit: LineageAudit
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
            "guard_schema": GUARD_SCHEMA_VERSION,
            "accepted": self.accepted,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "input_digest": self.input_digest,
            "violations": [violation.as_dict() for violation in self.violations],
            "lineage_audit": self.lineage_audit.as_dict(),
            "intent_state": deepcopy(self.intent_state),
        }


def _violation(code: Any, path: str, message: str) -> GuardViolation:
    value = code.value if isinstance(code, Enum) else str(code)
    return GuardViolation(value, path, message)


def _input_digest(raw: Any) -> str:
    if type(raw) is bytes:
        data = raw
    elif type(raw) is str:
        try:
            data = raw.encode("utf-8")
        except UnicodeEncodeError:
            data = raw.encode("utf-8", "surrogatepass")
    else:
        data = f"{type(raw).__name__}".encode("ascii")
    return hashlib.sha256(data).hexdigest()


def _canonical_digest(value: Any) -> Optional[str]:
    try:
        rendered = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError, RecursionError):
        return None
    return hashlib.sha256(rendered.encode("ascii")).hexdigest()


# --- strict transport -----------------------------------------------------


def _object_without_duplicates(pairs):
    seen = set()
    for key, _value in pairs:
        if key in seen:
            raise _ParseRejection(
                GuardCode.DUPLICATE_KEY,
                "Duplicate object key is not allowed.",
            )
        seen.add(key)
    return dict(pairs)


def _reject_constant(value: str) -> None:
    raise _ParseRejection(
        GuardCode.NON_FINITE_NUMBER,
        "Non-finite JSON constants are not allowed.",
    )


def _parse_int(text: str) -> int:
    digits = text[1:] if text.startswith("-") else text
    if len(digits) > MAX_NUMBER_DIGITS:
        raise _ParseRejection(
            GuardCode.OVERSIZED_VALUE,
            f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
        )
    return int(text)


def _parse_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise _ParseRejection(
            GuardCode.NON_FINITE_NUMBER,
            "Number must be finite.",
        )
    return value


def parse_intent_payload(
    raw: Any,
) -> Tuple[Optional[Dict[str, Any]], Tuple[GuardViolation, ...]]:
    """Decode raw input strictly; return ``(payload, ())`` or ``(None, errors)``.

    Nothing is repaired: duplicate keys, NaN/Infinity literals, invalid UTF-8,
    oversized payloads and non-object roots fail closed before any schema or
    lineage logic sees the data.
    """

    if type(raw) is str:
        text = raw
    elif type(raw) is bytes:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, (
                _violation(
                    GuardCode.MALFORMED_JSON,
                    "$",
                    "Payload bytes are not valid UTF-8.",
                ),
            )
    else:
        return None, (
            _violation(
                GuardCode.MALFORMED_PAYLOAD,
                "$",
                "Payload must be str or bytes.",
            ),
        )

    try:
        byte_length = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        return None, (
            _violation(
                GuardCode.MALFORMED_JSON,
                "$",
                "Payload text contains invalid Unicode surrogates.",
            ),
        )
    if byte_length > MAX_PAYLOAD_BYTES:
        return None, (
            _violation(
                GuardCode.PAYLOAD_TOO_LARGE,
                "$",
                f"Payload exceeds {MAX_PAYLOAD_BYTES} UTF-8 bytes.",
            ),
        )

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
            parse_int=_parse_int,
            parse_float=_parse_float,
        )
    except _ParseRejection as rejection:
        return None, (_violation(rejection.code, "$", rejection.message),)
    except (ValueError, RecursionError):
        return None, (
            _violation(
                GuardCode.MALFORMED_JSON,
                "$",
                "Payload is not strict, well-formed JSON.",
            ),
        )

    if type(payload) is not dict:
        return None, (
            _violation(
                GuardCode.MALFORMED_BOUNDARY,
                "$",
                "Payload root must be a JSON object.",
            ),
        )
    return payload, ()


# --- boundary / type-confusion checks -------------------------------------


def _walk_boundaries(
    value: Any,
    path: str,
    depth: int,
    violations: list,
    active: set,
) -> None:
    if depth > MAX_DEPTH:
        violations.append(
            _violation(
                GuardCode.EXCESSIVE_NESTING,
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
                    GuardCode.OVERSIZED_VALUE,
                    path,
                    f"String exceeds {MAX_VALUE_LENGTH} characters.",
                )
            )
        return
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            violations.append(
                _violation(
                    GuardCode.OVERSIZED_VALUE,
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            violations.append(
                _violation(
                    GuardCode.NON_FINITE_NUMBER,
                    path,
                    "Number must be finite.",
                )
            )
        return
    if type(value) is dict:
        marker = id(value)
        if marker in active:
            violations.append(
                _violation(
                    GuardCode.MALFORMED_BOUNDARY,
                    path,
                    "Cyclic object reference is not allowed.",
                )
            )
            return
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    GuardCode.CONTAINER_TOO_LARGE,
                    path,
                    f"Object exceeds {MAX_CONTAINER_ITEMS} members.",
                )
            )
            return
        active.add(marker)
        try:
            for key, item in value.items():
                if type(key) is not str:
                    violations.append(
                        _violation(
                            GuardCode.TYPE_CONFUSION,
                            path,
                            "Object keys must be exactly JSON strings.",
                        )
                    )
                    continue
                if not key or key != key.strip() or len(key) > MAX_KEY_LENGTH:
                    violations.append(
                        _violation(
                            GuardCode.MALFORMED_BOUNDARY,
                            f"{path}.{key}",
                            f"Object keys must be trimmed, non-empty and at "
                            f"most {MAX_KEY_LENGTH} characters.",
                        )
                    )
                    continue
                _walk_boundaries(item, f"{path}.{key}", depth + 1, violations, active)
        finally:
            active.remove(marker)
        return
    if type(value) is list:
        marker = id(value)
        if marker in active:
            violations.append(
                _violation(
                    GuardCode.MALFORMED_BOUNDARY,
                    path,
                    "Cyclic array reference is not allowed.",
                )
            )
            return
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    GuardCode.CONTAINER_TOO_LARGE,
                    path,
                    f"Array exceeds {MAX_CONTAINER_ITEMS} items.",
                )
            )
            return
        active.add(marker)
        try:
            for index, item in enumerate(value):
                _walk_boundaries(
                    item, f"{path}[{index}]", depth + 1, violations, active
                )
        finally:
            active.remove(marker)
        return
    violations.append(
        _violation(
            GuardCode.TYPE_CONFUSION,
            path,
            "Value type is outside the JSON data model.",
        )
    )


def check_schema_boundaries(value: Any, path: str = "$") -> Tuple[GuardViolation, ...]:
    """Bound one already-decoded value without mutating it."""

    violations: list = []
    _walk_boundaries(value, path, 0, violations, set())
    return tuple(violations)


# --- lineage audit --------------------------------------------------------


def _audit_lineage(
    lineage_result: Any,
    lineage_evidence: Any,
) -> Tuple[LineageAudit, Tuple[GuardViolation, ...]]:
    """Evaluate B113 lineage independently and capture a detached audit trail."""

    if lineage_result is None or lineage_evidence is None:
        audit = LineageAudit(
            LINEAGE_ABSENT,
            "LINEAGE_ABSENT",
            "Lineage result and evidence are required for every submission.",
            None,
            None,
            (),
            (),
            None,
            None,
        )
        return audit, (
            _violation(
                GuardCode.LINEAGE_ABSENT,
                "lineage",
                "Argument lineage result and evidence must be supplied.",
            ),
        )

    boundary_violations = list(
        check_schema_boundaries(lineage_result, "lineage.result")
    )
    boundary_violations.extend(
        check_schema_boundaries(lineage_evidence, "lineage.evidence")
    )
    if boundary_violations:
        audit = LineageAudit(
            LINEAGE_REFUSED,
            "LINEAGE_MALFORMED_BOUNDARY",
            "Lineage inputs violate the schema boundary.",
            None,
            None,
            (),
            (),
            None,
            None,
        )
        return audit, tuple(boundary_violations)

    result_digest = _canonical_digest(lineage_result)
    evidence_digest = _canonical_digest(lineage_evidence)
    try:
        evaluation = _lineage.evaluate(lineage_result, lineage_evidence)
    except _lineage.InvalidLineage as refusal:
        detail = (
            f"{refusal.reason}: {refusal.detail}"
            if refusal.detail
            else refusal.reason
        )
        audit = LineageAudit(
            LINEAGE_REFUSED,
            refusal.reason,
            detail,
            None,
            None,
            (),
            (),
            result_digest,
            evidence_digest,
        )
        return audit, (
            _violation(refusal.reason, "lineage", f"Lineage refused: {detail}"),
        )

    audit = LineageAudit(
        LINEAGE_ADMITTED,
        None,
        "",
        evaluation.get("authorization"),
        deepcopy(evaluation),
        tuple(evaluation.get("supported_conclusions", ())),
        tuple(evaluation.get("non_supported_conclusions", ())),
        result_digest,
        evidence_digest,
    )
    return audit, ()


# --- orchestration --------------------------------------------------------


def guard_intent_input(
    raw: Any,
    envelope: Any,
    *,
    lineage_result: Any = None,
    lineage_evidence: Any = None,
) -> GuardResult:
    """Guard one raw structured-intent submission end to end.

    Layer order: strict transport, payload+envelope schema boundaries, strict
    ``structured_intent_schema`` validation, and B113 argument lineage.  The
    lineage audit always runs, even when transport or boundary checks already
    failed, so a schema boundary violation cannot bypass lineage checks and
    every rejected intent carries an auditable lineage trail.  Acceptance
    requires every layer to pass; rejected results never expose partial
    intent state.
    """

    input_digest = _input_digest(raw)
    payload, violations = parse_intent_payload(raw)
    all_violations = list(violations)

    boundary_ok = False
    if payload is not None:
        payload_boundary = check_schema_boundaries(payload, "$")
        if type(envelope) is not dict:
            envelope_boundary = (
                _violation(
                    GuardCode.MALFORMED_BOUNDARY,
                    "envelope",
                    "Envelope must be a JSON object.",
                ),
            )
        else:
            envelope_boundary = check_schema_boundaries(envelope, "envelope")
        all_violations.extend(payload_boundary)
        all_violations.extend(envelope_boundary)
        boundary_ok = not payload_boundary and not envelope_boundary

    lineage_audit, lineage_violations = _audit_lineage(
        lineage_result, lineage_evidence
    )
    lineage_ok = not lineage_violations

    schema_ok = False
    if payload is not None and boundary_ok:
        validation = validate_structured_intent(payload, envelope)
        if validation.accepted:
            schema_ok = True
        else:
            all_violations.extend(
                _violation(error.code, error.path, error.message)
                for error in validation.errors
            )

    all_violations.extend(lineage_violations)

    if payload is not None and boundary_ok and schema_ok and lineage_ok:
        intent_state = {
            "schema_version": payload["schema_version"],
            "intents": deepcopy(payload["intents"]),
            "execution_status": NOT_EXECUTED,
            "execution_admitted": False,
        }
        return GuardResult(
            True,
            (),
            input_digest,
            lineage_audit,
            intent_state,
        )

    return GuardResult(
        False,
        tuple(all_violations),
        input_digest,
        lineage_audit,
        None,
    )


# Descriptive aliases for consumers naming the artifact or the boundary.
evaluate_schema_boundary_guard = guard_intent_input
validate_intent_boundary = guard_intent_input


__all__ = [
    "GUARD_SCHEMA_VERSION",
    "GuardCode",
    "GuardResult",
    "GuardViolation",
    "LINEAGE_ABSENT",
    "LINEAGE_ADMITTED",
    "LINEAGE_REFUSED",
    "LineageAudit",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_KEY_LENGTH",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_VALUE_LENGTH",
    "NOT_EXECUTED",
    "check_schema_boundaries",
    "evaluate_schema_boundary_guard",
    "guard_intent_input",
    "parse_intent_payload",
    "validate_intent_boundary",
]
