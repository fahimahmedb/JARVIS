"""Bounded JSON schema checks and idempotent replay for structured intent.

This R08 candidate embeds the M02 ``structured_intent_schema`` validation
contract so it also runs when the authorized files are verified in isolation.
It adds a strict wire envelope, deterministic UTF-8 JSON canonicalization, and
an in-memory single-commit ledger.  It does not execute an intent, perform I/O,
or grant authority.  A semantic rejection is data in a decision; malformed or
structurally nonconformant input fails closed with ``SchemaError``.

A ``request_id`` is bound to the complete canonical request.  Identical replay
returns the original decision bytes and digest with ``should_emit == False``.
A different valid payload under that identifier raises ``ReplayConflict`` and
adds an immutable entry to the guard's conflict log without changing the
committed record.  Parsing and validation finish before any ledger mutation.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
import math
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

# The M02 validation contract is embedded deliberately: deterministic
# verification stages only the two authorized R08 files, without the M02 tree.
# Keep this section behaviorally identical to structured_intent_schema.py.
SCHEMA_VERSION = "jarvis.structured-intent.v1"
NO_ACTUAL_EFFECT = "none"

_PROPOSAL_FIELDS = frozenset(("schema_version", "intents", "receipt"))
_INTENT_FIELDS = frozenset(
    (
        "intent_id",
        "intent",
        "source",
        "revision",
        "right",
        "evidence_needs",
        "actual_effect",
    )
)
_ALLOWED_INTENT_FIELDS = frozenset(
    ("intent_id", "intent", "source", "revision", "right")
)
_ENVELOPE_FIELDS = frozenset(
    (
        "schema_version",
        "allowed_intents",
        "minimal_evidence_needs",
        "sources",
        "current_rights",
    )
)
_RIGHT_FIELDS = frozenset(("intent", "source", "revision", "status"))
_IDENTITY_FIELDS = ("intent", "source", "revision", "right")
_GRANTED_IDENTITY_FIELDS = ("intent_id",) + _IDENTITY_FIELDS


class ErrorType(str, Enum):
    """Stable, machine-readable error categories for the caller."""

    SCHEMA_CONFORMANCE = "SCHEMA_CONFORMANCE"
    SEMANTIC_SUPPORT = "SEMANTIC_SUPPORT"
    ENVELOPE = "ENVELOPE"


@dataclass(frozen=True)
class IntentValidationError:
    """A returned validation error; invalid model output is not an exception."""

    type: ErrorType
    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {
            "type": self.type.value,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass(frozen=True)
class ValidationResult:
    """Independent schema/semantic verdicts plus an unchanged receipt copy."""

    schema_conformance: str
    semantic_support: str
    errors: Tuple[IntentValidationError, ...]
    intent_count: int
    original_receipt: Any = None

    @property
    def accepted(self) -> bool:
        return (
            self.schema_conformance == "CONFORMANT"
            and self.semantic_support == "SUPPORTED"
        )

    @property
    def conceptual_only(self) -> bool:
        return True

    @property
    def execution_status(self) -> str:
        return "NOT_EXECUTED"

    @property
    def execution_admitted(self) -> bool:
        return False

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(error.code for error in self.errors)

    def as_dict(self) -> Dict[str, Any]:
        """Return a detached representation suitable for a synthetic receipt."""

        return {
            "accepted": self.accepted,
            "schema_conformance": self.schema_conformance,
            "semantic_support": self.semantic_support,
            "conceptual_only": self.conceptual_only,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "intent_count": self.intent_count,
            "errors": [error.as_dict() for error in self.errors],
            "original_receipt": deepcopy(self.original_receipt),
        }


def _error(
    error_type: ErrorType, code: str, path: str, message: str
) -> IntentValidationError:
    return IntentValidationError(error_type, code, path, message)


def _is_text(value: Any) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


def _sorted_keys(values: Iterable[Any]) -> List[Any]:
    """Deterministically report even non-JSON Python keys without raising."""

    return sorted(values, key=lambda value: (type(value).__name__, repr(value)))


def _check_exact_fields(
    value: Mapping[str, Any],
    expected: Iterable[str],
    path: str,
    error_type: ErrorType,
) -> List[IntentValidationError]:
    expected_set = frozenset(expected)
    errors = [
        _error(
            error_type,
            "UNSUPPORTED_FIELD",
            f"{path}.{name}",
            "Field is outside the strict schema.",
        )
        for name in _sorted_keys(set(value) - expected_set)
    ]
    errors.extend(
        _error(
            error_type,
            "MISSING_FIELD",
            f"{path}.{name}",
            "Required field is missing.",
        )
        for name in sorted(expected_set - set(value))
    )
    return errors


def _check_text(
    value: Any, path: str, error_type: ErrorType
) -> List[IntentValidationError]:
    if _is_text(value):
        return []
    return [
        _error(
            error_type,
            "INVALID_FIELD_VALUE",
            path,
            "Expected a non-empty string without surrounding whitespace.",
        )
    ]


def _check_string_list(
    value: Any,
    path: str,
    error_type: ErrorType,
    *,
    duplicate_code: str,
) -> List[IntentValidationError]:
    if type(value) is not list:
        return [
            _error(error_type, "INVALID_FIELD_VALUE", path, "Expected an array.")
        ]
    errors: List[IntentValidationError] = []
    seen: Dict[str, int] = {}
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        errors.extend(_check_text(item, item_path, error_type))
        if _is_text(item):
            if item in seen:
                errors.append(
                    _error(
                        error_type,
                        duplicate_code,
                        item_path,
                        f"Duplicates array item {seen[item]}.",
                    )
                )
            else:
                seen[item] = index
    return errors


def _identity(value: Mapping[str, Any]) -> Optional[Tuple[str, ...]]:
    if all(_is_text(value.get(name)) for name in _IDENTITY_FIELDS):
        return tuple(value[name] for name in _IDENTITY_FIELDS)
    return None


def _validate_proposal(proposal: Any) -> Tuple[List[IntentValidationError], int]:
    if type(proposal) is not dict:
        return (
            [
                _error(
                    ErrorType.SCHEMA_CONFORMANCE,
                    "MALFORMED_PROPOSAL",
                    "$",
                    "Proposal must be an object.",
                )
            ],
            0,
        )

    error_type = ErrorType.SCHEMA_CONFORMANCE
    errors = _check_exact_fields(proposal, _PROPOSAL_FIELDS, "$", error_type)
    if "schema_version" in proposal:
        if proposal["schema_version"] != SCHEMA_VERSION:
            errors.append(
                _error(
                    error_type,
                    "UNSUPPORTED_SCHEMA_VERSION",
                    "$.schema_version",
                    f"Expected {SCHEMA_VERSION!r}.",
                )
            )
    if "receipt" in proposal and type(proposal["receipt"]) is not dict:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "$.receipt",
                "The original receipt must be an object.",
            )
        )

    intents = proposal.get("intents")
    intent_count = len(intents) if type(intents) is list else 0
    if type(intents) is not list:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "$.intents",
                "Expected an array of intents.",
            )
        )
        return errors, intent_count
    if not intents:
        errors.append(
            _error(
                error_type,
                "EMPTY_INTENT_LIST",
                "$.intents",
                "An empty proposal cannot be accepted as valid intent output.",
            )
        )
        return errors, intent_count

    seen_ids: Dict[str, int] = {}
    seen_identities: Dict[Tuple[str, ...], int] = {}
    for index, intent in enumerate(intents):
        path = f"$.intents[{index}]"
        if type(intent) is not dict:
            errors.append(
                _error(
                    error_type,
                    "MALFORMED_INTENT",
                    path,
                    "Each intent must be an object.",
                )
            )
            continue
        errors.extend(_check_exact_fields(intent, _INTENT_FIELDS, path, error_type))
        for name in _GRANTED_IDENTITY_FIELDS + ("actual_effect",):
            if name in intent:
                errors.extend(
                    _check_text(intent[name], f"{path}.{name}", error_type)
                )
        if "evidence_needs" in intent:
            errors.extend(
                _check_string_list(
                    intent["evidence_needs"],
                    f"{path}.evidence_needs",
                    error_type,
                    duplicate_code="DUPLICATE_EVIDENCE_NEED",
                )
            )

        intent_id = intent.get("intent_id")
        if _is_text(intent_id):
            if intent_id in seen_ids:
                errors.append(
                    _error(
                        error_type,
                        "DUPLICATE_INTENT",
                        path,
                        f"Intent id duplicates intent {seen_ids[intent_id]}.",
                    )
                )
            else:
                seen_ids[intent_id] = index
        identity = _identity(intent)
        if identity is not None:
            if identity in seen_identities:
                errors.append(
                    _error(
                        error_type,
                        "DUPLICATE_INTENT",
                        path,
                        f"Intent duplicates intent {seen_identities[identity]}.",
                    )
                )
            else:
                seen_identities[identity] = index
    return errors, intent_count


def _validate_envelope(envelope: Any) -> List[IntentValidationError]:
    if type(envelope) is not dict:
        return [
            _error(
                ErrorType.ENVELOPE,
                "MALFORMED_ENVELOPE",
                "envelope",
                "Envelope must be an object.",
            )
        ]

    error_type = ErrorType.ENVELOPE
    errors = _check_exact_fields(envelope, _ENVELOPE_FIELDS, "envelope", error_type)
    if (
        "schema_version" in envelope
        and envelope["schema_version"] != SCHEMA_VERSION
    ):
        errors.append(
            _error(
                error_type,
                "UNSUPPORTED_SCHEMA_VERSION",
                "envelope.schema_version",
                f"Expected {SCHEMA_VERSION!r}.",
            )
        )

    allowed = envelope.get("allowed_intents")
    allowed_ids: Dict[str, int] = {}
    allowed_identities: Dict[Tuple[str, ...], int] = {}
    if type(allowed) is not list or not allowed:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "envelope.allowed_intents",
                "Expected a non-empty array of granted intents.",
            )
        )
    else:
        for index, intent in enumerate(allowed):
            path = f"envelope.allowed_intents[{index}]"
            if type(intent) is not dict:
                errors.append(
                    _error(
                        error_type,
                        "MALFORMED_ALLOWED_INTENT",
                        path,
                        "Each granted intent must be an object.",
                    )
                )
                continue
            errors.extend(
                _check_exact_fields(intent, _ALLOWED_INTENT_FIELDS, path, error_type)
            )
            for name in _GRANTED_IDENTITY_FIELDS:
                if name in intent:
                    errors.extend(
                        _check_text(intent[name], f"{path}.{name}", error_type)
                    )
            intent_id = intent.get("intent_id")
            if _is_text(intent_id):
                if intent_id in allowed_ids:
                    errors.append(
                        _error(
                            error_type,
                            "DUPLICATE_ALLOWED_INTENT",
                            path,
                            "Granted intent ids must be unique.",
                        )
                    )
                else:
                    allowed_ids[intent_id] = index
            identity = _identity(intent)
            if identity is not None:
                if identity in allowed_identities:
                    errors.append(
                        _error(
                            error_type,
                            "DUPLICATE_ALLOWED_INTENT",
                            path,
                            "Granted intent identities must be unique.",
                        )
                    )
                else:
                    allowed_identities[identity] = index

    minimal = envelope.get("minimal_evidence_needs")
    if type(minimal) is not dict:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "envelope.minimal_evidence_needs",
                "Expected an object keyed by granted intent id.",
            )
        )
    else:
        for intent_id in _sorted_keys(set(minimal) - set(allowed_ids)):
            errors.append(
                _error(
                    error_type,
                    "UNGRANTED_EVIDENCE_ENVELOPE",
                    f"envelope.minimal_evidence_needs.{intent_id}",
                    "Evidence requirements reference no granted intent.",
                )
            )
        for intent_id in sorted(set(allowed_ids) - set(minimal)):
            errors.append(
                _error(
                    error_type,
                    "MISSING_EVIDENCE_ENVELOPE",
                    f"envelope.minimal_evidence_needs.{intent_id}",
                    "Every granted intent needs an explicit minimum, possibly empty.",
                )
            )
        for intent_id, needs in minimal.items():
            if not _is_text(intent_id):
                errors.append(
                    _error(
                        error_type,
                        "INVALID_FIELD_VALUE",
                        "envelope.minimal_evidence_needs",
                        "Evidence requirement keys must be non-empty strings.",
                    )
                )
                continue
            errors.extend(
                _check_string_list(
                    needs,
                    f"envelope.minimal_evidence_needs.{intent_id}",
                    error_type,
                    duplicate_code="DUPLICATE_EVIDENCE_NEED",
                )
            )

    sources = envelope.get("sources")
    if type(sources) is not dict:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "envelope.sources",
                "Expected an object mapping sources to known revisions.",
            )
        )
    else:
        for source, revisions in sources.items():
            path = f"envelope.sources.{source}"
            errors.extend(_check_text(source, path, error_type))
            errors.extend(
                _check_string_list(
                    revisions,
                    path,
                    error_type,
                    duplicate_code="DUPLICATE_SOURCE_REVISION",
                )
            )

    rights = envelope.get("current_rights")
    if type(rights) is not dict:
        errors.append(
            _error(
                error_type,
                "INVALID_FIELD_VALUE",
                "envelope.current_rights",
                "Expected an object keyed by current right id.",
            )
        )
    else:
        for right_id, right in rights.items():
            path = f"envelope.current_rights.{right_id}"
            errors.extend(_check_text(right_id, path, error_type))
            if type(right) is not dict:
                errors.append(
                    _error(
                        error_type,
                        "MALFORMED_CURRENT_RIGHT",
                        path,
                        "Each current right must be an object.",
                    )
                )
                continue
            errors.extend(_check_exact_fields(right, _RIGHT_FIELDS, path, error_type))
            for name in ("intent", "source", "revision", "status"):
                if name in right:
                    errors.extend(
                        _check_text(right[name], f"{path}.{name}", error_type)
                    )
    return errors


def _grant_errors(proposal: Mapping[str, Any], envelope: Mapping[str, Any]):
    error_type = ErrorType.SCHEMA_CONFORMANCE
    errors: List[IntentValidationError] = []
    allowed = envelope["allowed_intents"]
    allowed_by_id = {intent["intent_id"]: intent for intent in allowed}

    for index, intent in enumerate(proposal["intents"]):
        path = f"$.intents[{index}]"
        identity = _identity(intent)
        granted = allowed_by_id.get(intent["intent_id"])
        if granted is None or _identity(granted) != identity:
            errors.append(
                _error(
                    error_type,
                    "INTENT_OUTSIDE_GRANT",
                    path,
                    "The complete intent identity is not explicitly granted.",
                )
            )
        if granted is not None:
            required = set(
                envelope["minimal_evidence_needs"][granted["intent_id"]]
            )
            missing = sorted(required - set(intent["evidence_needs"]))
            if missing:
                errors.append(
                    _error(
                        error_type,
                        "MINIMAL_EVIDENCE_NEED_MISSING",
                        f"{path}.evidence_needs",
                        "Missing minimal evidence needs: " + ", ".join(missing),
                    )
                )
    return errors


def _semantic_errors(proposal: Mapping[str, Any], envelope: Mapping[str, Any]):
    error_type = ErrorType.SEMANTIC_SUPPORT
    errors: List[IntentValidationError] = []
    sources = envelope["sources"]
    rights = envelope["current_rights"]

    for index, intent in enumerate(proposal["intents"]):
        path = f"$.intents[{index}]"
        if intent["source"] not in sources:
            errors.append(
                _error(
                    error_type,
                    "UNKNOWN_SOURCE",
                    f"{path}.source",
                    "Source is absent from the supplied source envelope.",
                )
            )
        elif intent["revision"] not in sources[intent["source"]]:
            errors.append(
                _error(
                    error_type,
                    "UNKNOWN_REVISION",
                    f"{path}.revision",
                    "Revision is not known for this source.",
                )
            )

        right = rights.get(intent["right"])
        if right is None:
            errors.append(
                _error(
                    error_type,
                    "UNKNOWN_CURRENT_RIGHT",
                    f"{path}.right",
                    "Right is absent from the supplied current-right envelope.",
                )
            )
        else:
            if right["status"] != "active":
                code = (
                    "RIGHT_REVOKED"
                    if right["status"] == "revoked"
                    else "RIGHT_NOT_ACTIVE"
                )
                errors.append(
                    _error(
                        error_type,
                        code,
                        f"{path}.right",
                        f"Current right status is {right['status']!r}, not 'active'.",
                    )
                )
            expected_scope = {
                name: intent[name] for name in ("intent", "source", "revision")
            }
            mismatches = [
                name for name, value in expected_scope.items() if right[name] != value
            ]
            if mismatches:
                errors.append(
                    _error(
                        error_type,
                        "RIGHT_SCOPE_MISMATCH",
                        f"{path}.right",
                        "Right scope mismatches: " + ", ".join(mismatches),
                    )
                )

        if intent["actual_effect"] != NO_ACTUAL_EFFECT:
            errors.append(
                _error(
                    error_type,
                    "UNSUPPORTED_ACTUAL_EFFECT",
                    f"{path}.actual_effect",
                    "Only the explicit declaration 'none' is supportable here; "
                    "unknown or claimed effects are outside conceptual validation.",
                )
            )
    return errors


def _receipt_copy(proposal: Any) -> Any:
    if type(proposal) is dict and type(proposal.get("receipt")) is dict:
        return deepcopy(proposal["receipt"])
    return None


def validate_structured_intent(
    proposal: Any, envelope: Any
) -> ValidationResult:
    """Validate a proposal without changing either input or executing intent.

    Structural/envelope failures prevent semantic evaluation because the required
    fields cannot be trusted.  Once structure is valid, semantic support is still
    evaluated independently when an intent is outside the grant or lacks minimal
    evidence; this prevents a well-supported but unauthorized extra intent from
    being silently dropped or misreported as a schema success.
    """

    proposal_errors, intent_count = _validate_proposal(proposal)
    envelope_errors = _validate_envelope(envelope)
    errors = proposal_errors + envelope_errors
    if errors:
        return ValidationResult(
            "NONCONFORMANT",
            "NOT_EVALUATED",
            tuple(errors),
            intent_count,
            _receipt_copy(proposal),
        )

    schema_errors = _grant_errors(proposal, envelope)
    semantic_errors = _semantic_errors(proposal, envelope)
    return ValidationResult(
        "NONCONFORMANT" if schema_errors else "CONFORMANT",
        "UNSUPPORTED" if semantic_errors else "SUPPORTED",
        tuple(schema_errors + semantic_errors),
        intent_count,
        _receipt_copy(proposal),
    )


# A descriptive alias for consumers that name the artifact rather than the lot.
validate_intent_proposal = validate_structured_intent

REQUEST_SCHEMA_VERSION = "jarvis.structured-intent-replay.v1"
DECISION_SCHEMA_VERSION = "jarvis.structured-intent-replay-decision.v1"
COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"
NOT_EXECUTED = "NOT_EXECUTED"

MAX_REQUEST_ID_LENGTH = 128
MAX_STRING_LENGTH = 4096
MAX_OBJECT_KEY_LENGTH = 256
MAX_COLLECTION_ITEMS = 256
MAX_INTENTS = 32
MAX_EVIDENCE_NEEDS = 32
MAX_SOURCE_REVISIONS = 32
MAX_JSON_DEPTH = 12
MAX_NUMBER_DIGITS = 64
MAX_REQUEST_BYTES = 262144
MAX_REPLAY_RECORDS = 10000

_REQUEST_FIELDS = frozenset(("schema_version", "request_id", "proposal", "envelope"))
_REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


class ReplayGuardError(ValueError):
    """Base deterministic refusal with stable machine-readable coordinates."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class SchemaError(ReplayGuardError):
    """Malformed JSON or a request outside the bounded intent schema."""


class ReplayConflict(ReplayGuardError):
    """A request identifier was already committed to another payload."""

    def __init__(
        self, request_id: str, expected_digest: str, actual_digest: str
    ) -> None:
        super().__init__(
            "REPLAY_CONFLICT",
            "$.request_id",
            "Request id is already committed to a different payload.",
        )
        self.request_id = request_id
        self.expected_digest = expected_digest
        self.actual_digest = actual_digest


class ReplayCapacityError(ReplayGuardError):
    """A new request would exceed the bounded in-memory ledger."""


def _reject(code: str, path: str, message: str) -> None:
    raise SchemaError(code, path, message)


def _valid_unicode(value: str, path: str) -> None:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _reject("INVALID_ENCODING", path, "String must contain Unicode scalar values.")


def _validate_json_value(value: Any, path: str, container_depth: int = 1) -> None:
    """Validate JSON types and bounds, including caller-built Python objects.

    ``container_depth`` counts open arrays/objects, matching the raw-JSON
    pre-scan.  Thus a root container has depth one and a scalar child does not
    add another container level.  Cyclic caller objects fail at the depth bound
    instead of causing unbounded recursion.
    """

    if value is None or type(value) is bool:
        return
    if type(value) is str:
        if len(value) > MAX_STRING_LENGTH:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"String exceeds {MAX_STRING_LENGTH} characters.",
            )
        _valid_unicode(value, path)
        return
    if type(value) is int:
        try:
            digits = len(str(abs(value)))
        except ValueError:
            digits = MAX_NUMBER_DIGITS + 1
        if digits > MAX_NUMBER_DIGITS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            _reject("INVALID_FIELD_VALUE", path, "Number must be finite.")
        return

    if type(value) not in (dict, list):
        _reject("INVALID_TYPE", path, "Expected a JSON value.")
    if container_depth > MAX_JSON_DEPTH:
        _reject(
            "MAX_DEPTH_EXCEEDED",
            path,
            f"JSON nesting exceeds {MAX_JSON_DEPTH} containers.",
        )

    if type(value) is dict:
        if len(value) > MAX_COLLECTION_ITEMS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Object exceeds {MAX_COLLECTION_ITEMS} fields.",
            )
        for key, item in value.items():
            if type(key) is not str:
                _reject("INVALID_TYPE", path, "Object keys must be strings.")
            if not key:
                _reject("EMPTY_FIELD", path, "Object keys must not be empty.")
            if len(key) > MAX_OBJECT_KEY_LENGTH:
                _reject(
                    "OVERSIZED_FIELD",
                    path,
                    f"Object key exceeds {MAX_OBJECT_KEY_LENGTH} characters.",
                )
            _valid_unicode(key, path)
            _validate_json_value(item, f"{path}.{key}", container_depth + 1)
        return

    if len(value) > MAX_COLLECTION_ITEMS:
        _reject(
            "OVERSIZED_FIELD",
            path,
            f"Array exceeds {MAX_COLLECTION_ITEMS} entries.",
        )
    for index, item in enumerate(value):
        _validate_json_value(item, f"{path}[{index}]", container_depth + 1)


def _object(value: Any, path: str, fields: Iterable[str]) -> Mapping[str, Any]:
    if type(value) is not dict:
        _reject("INVALID_TYPE", path, "Expected an object.")
    expected = frozenset(fields)
    keys = set(value)
    missing = sorted(expected - keys)
    if missing:
        _reject("MISSING_FIELD", f"{path}.{missing[0]}", "Required field is absent.")
    unknown = sorted(keys - expected)
    if unknown:
        _reject(
            "UNSUPPORTED_FIELD",
            f"{path}.{unknown[0]}",
            "Field is not part of this schema.",
        )
    return value


def _bounded_list(
    value: Any, path: str, limit: int, description: str
) -> None:
    if type(value) is list and len(value) > limit:
        _reject(
            "OVERSIZED_FIELD",
            path,
            f"{description} exceeds {limit} entries.",
        )


def _check_specific_bounds(request: Mapping[str, Any]) -> None:
    """Apply smaller domain limits before delegating strict shape checks."""

    proposal = request["proposal"]
    envelope = request["envelope"]
    if type(proposal) is dict:
        _bounded_list(
            proposal.get("intents"), "$.proposal.intents", MAX_INTENTS, "Intent array"
        )
        intents = proposal.get("intents")
        if type(intents) is list:
            for index, intent in enumerate(intents):
                if type(intent) is dict:
                    _bounded_list(
                        intent.get("evidence_needs"),
                        f"$.proposal.intents[{index}].evidence_needs",
                        MAX_EVIDENCE_NEEDS,
                        "Evidence-needs array",
                    )
    if type(envelope) is dict:
        _bounded_list(
            envelope.get("allowed_intents"),
            "$.envelope.allowed_intents",
            MAX_INTENTS,
            "Granted-intent array",
        )
        minimal = envelope.get("minimal_evidence_needs")
        if type(minimal) is dict:
            for intent_id, needs in minimal.items():
                _bounded_list(
                    needs,
                    f"$.envelope.minimal_evidence_needs.{intent_id}",
                    MAX_EVIDENCE_NEEDS,
                    "Evidence-needs array",
                )
        sources = envelope.get("sources")
        if type(sources) is dict:
            for source, revisions in sources.items():
                _bounded_list(
                    revisions,
                    f"$.envelope.sources.{source}",
                    MAX_SOURCE_REVISIONS,
                    "Revision array",
                )


def _schema_error(error: Any) -> SchemaError:
    if error.type is ErrorType.ENVELOPE:
        path = f"$.{error.path}"
    else:
        suffix = error.path[1:] if error.path.startswith("$") else "." + error.path
        path = "$.proposal" + suffix
    return SchemaError(error.code, path, error.message)


def _prepare(request: Any) -> Tuple[Dict[str, Any], ValidationResult]:
    _validate_json_value(request, "$")
    checked = _object(request, "$", _REQUEST_FIELDS)
    schema_version = checked["schema_version"]
    if type(schema_version) is not str:
        _reject("INVALID_TYPE", "$.schema_version", "Expected a string.")
    if schema_version != REQUEST_SCHEMA_VERSION:
        _reject(
            "INVALID_FIELD_VALUE",
            "$.schema_version",
            f"Expected {REQUEST_SCHEMA_VERSION!r}.",
        )
    request_id = checked["request_id"]
    if type(request_id) is not str:
        _reject("INVALID_TYPE", "$.request_id", "Expected a string.")
    if not request_id:
        _reject("EMPTY_FIELD", "$.request_id", "Request id must not be empty.")
    if len(request_id) > MAX_REQUEST_ID_LENGTH:
        _reject(
            "OVERSIZED_FIELD",
            "$.request_id",
            f"Request id exceeds {MAX_REQUEST_ID_LENGTH} characters.",
        )
    if request_id != request_id.strip() or _REQUEST_ID.fullmatch(request_id) is None:
        _reject(
            "INVALID_FIELD_VALUE", "$.request_id", "Request id is not a valid identifier."
        )

    _check_specific_bounds(checked)
    validation = validate_structured_intent(checked["proposal"], checked["envelope"])
    if validation.schema_conformance != "CONFORMANT":
        if not validation.errors:
            raise AssertionError("M02 returned nonconformance without an error")
        raise _schema_error(validation.errors[0])

    # Detach all retained data from caller-owned mutable objects.
    normalized = deepcopy(checked)
    return normalized, validation


def _json_bytes(value: Any, path: str) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise SchemaError(
            "INVALID_ENCODING", path, "Value is not canonical UTF-8 JSON data."
        ) from exc


def _canonical_bytes(normalized: Mapping[str, Any]) -> bytes:
    encoded = _json_bytes(normalized, "$")
    if len(encoded) > MAX_REQUEST_BYTES:
        _reject(
            "OVERSIZED_FIELD",
            "$",
            f"Canonical request exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return encoded


def validate_request(request: Any) -> Dict[str, Any]:
    """Return a detached, bounded request or raise ``SchemaError``.

    Schema, grant, and envelope failures are exceptions.  Semantic support is
    deliberately represented by ``evaluate_request`` rather than hidden here.
    """

    normalized, _validation = _prepare(request)
    _canonical_bytes(normalized)
    return normalized


def canonicalize_request(request: Any) -> bytes:
    """Validate and return the canonical bytes used as replay identity."""

    normalized, _validation = _prepare(request)
    return _canonical_bytes(normalized)


def digest_request(request: Any) -> str:
    """Return the SHA-256 digest of the complete canonical request."""

    return hashlib.sha256(canonicalize_request(request)).hexdigest()


def _decision_bytes(
    normalized: Mapping[str, Any], request_digest: str, validation: ValidationResult
) -> bytes:
    decision = {
        "schema_version": DECISION_SCHEMA_VERSION,
        "request_id": normalized["request_id"],
        "input_digest": request_digest,
        "accepted": validation.accepted,
        "validation": validation.as_dict(),
        "execution_status": NOT_EXECUTED,
        "execution_admitted": False,
        "authority_granted": False,
    }
    return _json_bytes(decision, "decision")


def evaluate_request(request: Any) -> bytes:
    """Statelessly return a deterministic decision without recording it."""

    normalized, validation = _prepare(request)
    request_bytes = _canonical_bytes(normalized)
    digest = hashlib.sha256(request_bytes).hexdigest()
    return _decision_bytes(normalized, digest, validation)


class _DuplicateObjectKey(ValueError):
    pass


class _NonFiniteConstant(ValueError):
    pass


def _object_without_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateObjectKey(key)
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise _NonFiniteConstant(value)


def _prescan_json_depth(payload: str) -> None:
    """Reject excess nesting before the stdlib decoder can recurse deeply."""

    depth = 0
    in_string = False
    escaped = False
    for character in payload:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                _reject(
                    "MAX_DEPTH_EXCEEDED",
                    "$",
                    f"JSON nesting exceeds {MAX_JSON_DEPTH} containers.",
                )
        elif character in "]}":
            depth -= 1
            if depth < 0:
                _reject("MALFORMED_JSON", "$", "JSON containers are unbalanced.")


def decode_request(payload: Any) -> Dict[str, Any]:
    """Decode one complete JSON value, then apply all request validations."""

    if type(payload) not in (str, bytes):
        _reject("INVALID_TYPE", "$", "Expected JSON text or UTF-8 bytes.")
    if type(payload) is bytes:
        if len(payload) > MAX_REQUEST_BYTES:
            _reject("OVERSIZED_FIELD", "$", "Raw JSON request is too large.")
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SchemaError(
                "INVALID_ENCODING", "$", "Raw JSON must be valid UTF-8."
            ) from exc
    else:
        _valid_unicode(payload, "$")
        if len(payload.encode("utf-8")) > MAX_REQUEST_BYTES:
            _reject("OVERSIZED_FIELD", "$", "Raw JSON request is too large.")
        text = payload

    _prescan_json_depth(text)
    try:
        decoded = json.loads(
            text,
            object_pairs_hook=_object_without_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except _DuplicateObjectKey as exc:
        raise SchemaError(
            "DUPLICATE_OBJECT_KEY", "$", "JSON object keys must be unique."
        ) from exc
    except _NonFiniteConstant as exc:
        raise SchemaError(
            "INVALID_FIELD_VALUE", "$", "Non-finite JSON constants are forbidden."
        ) from exc
    except RecursionError as exc:
        raise SchemaError(
            "MAX_DEPTH_EXCEEDED", "$", "JSON nesting exceeds decoder capacity."
        ) from exc
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise SchemaError(
            "MALFORMED_JSON", "$", "Expected one complete, well-formed JSON value."
        ) from exc
    return validate_request(decoded)


@dataclass(frozen=True)
class ReplayConflictRecord:
    """Immutable audit entry for a rejected conflicting replay."""

    request_id: str
    expected_digest: str
    actual_digest: str
    code: str = "REPLAY_CONFLICT"


@dataclass(frozen=True)
class ReplayRecord:
    """One committed request; canonical request bytes are redacted from repr."""

    sequence: int
    request_id: str
    request_digest: str
    decision_bytes: bytes
    accepted: bool
    request_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class ReplayResult:
    """A commit or duplicate result; only a new commit requests emission."""

    status: str
    request_id: str
    request_digest: str
    decision_bytes: bytes
    sequence: int

    @property
    def committed(self) -> bool:
        return self.status == COMMITTED

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAYED

    @property
    def should_emit(self) -> bool:
        return self.status == COMMITTED


class ReplayGuard:
    """Pure in-memory ledger with atomic validate-then-commit semantics."""

    def __init__(self) -> None:
        self._records: Dict[str, ReplayRecord] = {}
        self._conflicts: List[ReplayConflictRecord] = []

    @property
    def records(self) -> Tuple[ReplayRecord, ...]:
        return tuple(sorted(self._records.values(), key=lambda record: record.sequence))

    @property
    def conflicts(self) -> Tuple[ReplayConflictRecord, ...]:
        return tuple(self._conflicts)

    conflict_log = conflicts

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def decision_count(self) -> int:
        return len(self._records)

    @property
    def conflict_count(self) -> int:
        return len(self._conflicts)

    def submit(self, request: Any) -> ReplayResult:
        """Commit once, replay identical input, or reject and log a conflict."""

        normalized, validation = _prepare(request)
        request_bytes = _canonical_bytes(normalized)
        digest = hashlib.sha256(request_bytes).hexdigest()
        request_id = normalized["request_id"]
        recorded = self._records.get(request_id)
        if recorded is not None:
            if recorded.request_digest != digest or recorded.request_bytes != request_bytes:
                entry = ReplayConflictRecord(request_id, recorded.request_digest, digest)
                self._conflicts.append(entry)
                raise ReplayConflict(request_id, recorded.request_digest, digest)
            return ReplayResult(
                REPLAYED,
                request_id,
                recorded.request_digest,
                recorded.decision_bytes,
                recorded.sequence,
            )

        if len(self._records) >= MAX_REPLAY_RECORDS:
            raise ReplayCapacityError(
                "REPLAY_CAPACITY",
                "$.request_id",
                f"At most {MAX_REPLAY_RECORDS} committed records are accepted.",
            )
        decision_bytes = _decision_bytes(normalized, digest, validation)
        record = ReplayRecord(
            sequence=len(self._records),
            request_id=request_id,
            request_digest=digest,
            decision_bytes=decision_bytes,
            accepted=validation.accepted,
            request_bytes=request_bytes,
        )
        # The single assignment is the commit boundary; nothing escapes before it.
        self._records[request_id] = record
        return ReplayResult(
            COMMITTED, request_id, digest, decision_bytes, record.sequence
        )

    deliver = submit

    def submit_json(self, payload: Any) -> ReplayResult:
        """Decode and submit raw JSON; decode failures cannot mutate the guard."""

        return self.submit(decode_request(payload))


__all__ = [
    "COMMITTED",
    "DECISION_SCHEMA_VERSION",
    "MAX_COLLECTION_ITEMS",
    "MAX_EVIDENCE_NEEDS",
    "MAX_INTENTS",
    "MAX_JSON_DEPTH",
    "MAX_NUMBER_DIGITS",
    "MAX_OBJECT_KEY_LENGTH",
    "MAX_REPLAY_RECORDS",
    "MAX_REQUEST_BYTES",
    "MAX_REQUEST_ID_LENGTH",
    "MAX_SOURCE_REVISIONS",
    "MAX_STRING_LENGTH",
    "NOT_EXECUTED",
    "REPLAYED",
    "REQUEST_SCHEMA_VERSION",
    "ReplayCapacityError",
    "ReplayConflict",
    "ReplayConflictRecord",
    "ReplayGuard",
    "ReplayGuardError",
    "ReplayRecord",
    "ReplayResult",
    "SchemaError",
    "canonicalize_request",
    "decode_request",
    "digest_request",
    "evaluate_request",
    "validate_request",
]
