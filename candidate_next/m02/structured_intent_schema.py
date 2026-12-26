"""Strict, side-effect-free validation of synthetic structured intent proposals.

The validator consumes an already produced proposal; it never calls a model,
repairs output, admits a plan, or executes a tool.  Its two verdicts are kept
separate:

* schema conformance covers JSON-like shapes, unsupported fields, duplicates,
  the explicitly granted intents, and minimal declared evidence needs;
* semantic support covers known source/revision pairs, current rights, and the
  declaration that no actual effect is being claimed.

``actual_effect == "none"`` is only a validated declaration, not proof about
an external system.  Every result keeps the execution boundary explicit as
``NOT_EXECUTED`` and ``execution_admitted == False``.

This is B125 only: not B108 strategy selection, B94 plan admission, B113
lineage, or B115 independent scoring.
"""

from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple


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


__all__ = [
    "ErrorType",
    "IntentValidationError",
    "NO_ACTUAL_EFFECT",
    "SCHEMA_VERSION",
    "ValidationResult",
    "validate_intent_proposal",
    "validate_structured_intent",
]
