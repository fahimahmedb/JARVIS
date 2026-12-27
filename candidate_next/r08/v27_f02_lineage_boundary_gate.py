"""Adversarial boundary gate for argument-lineage receipts (V27 F02).

This gate sits between untrusted, raw JSON text and the already available
argument-lineage semantic checker.  It performs three pure, deterministic
jobs:

* transport: strict JSON decoding with duplicate-key and non-finite constant
  rejection, a bounded payload size, UTF-8 text only, and an object-only root;
* size/depth boundary: bounded nesting depth, container sizes, string lengths
  and integer digit counts over the whole parsed tree, so oversized or deeply
  nested lineage payloads are refused instead of being trimmed or walked to
  exhaustion;
* lineage schema boundary: an exact envelope field set, an exact schema
  version, exact required/allowed node fields per kind, strict JSON types
  (no ``true``/1 or str/list drift), bounded node and support counts, and
  identifier/sha256/enum formats.  Unknown fields, missing required fields,
  type drift, schema-version mismatch and oversized members are refused with
  deterministic codes instead of being coerced, defaulted, repaired or
  silently dropped.

An accepted receipt passes through unchanged and records the admitted schema
version plus the SHA-256 digest of the exact input bytes.  A refused receipt
carries only deterministic violations: no partial payload, no schema version
and no digest, so a refusal can never look like a partial acceptance and the
gate never repairs its input.

Boundary admission is deliberately *not* lineage admission.  Cross-field
semantic rules of ``argument_lineage`` -- fact/kind coherence, source-binding
rules of derived nodes, support topology, digest attestation against the
evidence registry -- stay with that layer and are not duplicated here; this
gate only guarantees that anything it admits is shape- and transport-valid.

Evaluation order is fixed and fail-closed: transport, then size/depth
boundary, then schema boundary; each layer runs only if the previous one is
clean, so the same input always yields the same violation tuple.

Scope: local DEV candidate component for R08 (integration reference
``candidate_next/m02/argument_lineage.py``, inspected read-only; field sets
mirror its envelope and node shapes).  Pure standard library, no I/O, no
network, no model, no tools, no secrets, no authority granted.  Not a
product, model or runtime qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import math
import re
from typing import Any, Dict, Optional, Tuple

LINEAGE_SCHEMA_VERSION = "jarvis.lineage-boundary.v1"

MAX_PAYLOAD_BYTES = 65536
MAX_VALUE_LENGTH = 2048
MAX_CONTAINER_ITEMS = 128
MAX_DEPTH = 8
MAX_NUMBER_DIGITS = 32
MAX_NODES = 64
MAX_SUPPORTS = 8

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

PREMISE = "PREMISE"
SUBCLAIM = "SUBCLAIM"
INFERENCE = "INFERENCE"
CONCLUSION = "CONCLUSION"
_KINDS = frozenset({PREMISE, SUBCLAIM, INFERENCE, CONCLUSION})

OBSERVED = "OBSERVED"
INFERRED = "INFERRED"
_FACTS = frozenset({OBSERVED, INFERRED})

_ENVELOPE_FIELDS = frozenset({"authorization", "nodes", "schema_version"})
_PREMISE_REQUIRED = frozenset(
    {"id", "kind", "fact", "claim", "source", "revision", "digest"}
)
_PREMISE_OPTIONAL = frozenset({"value"})
_DERIVED_REQUIRED = frozenset({"id", "kind", "fact", "supports"})
_DERIVED_OPTIONAL = frozenset(
    {"asserts_complete", "source", "revision", "digest"}
)
_IDENTIFIER_FIELDS = ("claim", "id", "revision", "source")


class BoundaryCode(str, Enum):
    """Machine-readable codes emitted by this gate; one code, one meaning."""

    MALFORMED_PAYLOAD = "MALFORMED_PAYLOAD"
    MALFORMED_JSON = "MALFORMED_JSON"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    OVERSIZED_VALUE = "OVERSIZED_VALUE"
    EXCEEDED_BOUND = "EXCEEDED_BOUND"
    NON_FINITE_NUMBER = "NON_FINITE_NUMBER"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    TYPE_DRIFT = "TYPE_DRIFT"
    INVALID_VALUE = "INVALID_VALUE"
    SCHEMA_VERSION_MISMATCH = "SCHEMA_VERSION_MISMATCH"


def _violation(code: Any, path: str, message: str) -> "BoundaryViolation":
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
class BoundaryReceipt:
    """Verdict of one raw input; a refusal is a result, never an exception.

    ``schema_version`` and ``input_digest`` are only recorded on acceptance;
    ``lineage`` holds the parsed payload deep-copied from the input, or
    ``None`` whenever anything was refused -- there is no partial acceptance.
    """

    accepted: bool
    schema_version: Optional[str]
    input_digest: Optional[str]
    violations: Tuple[BoundaryViolation, ...]
    lineage: Optional[Dict[str, Any]]

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(violation.code for violation in self.violations)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "accepted": self.accepted,
            "schema_version": self.schema_version,
            "input_digest": self.input_digest,
            "violations": [violation.as_dict() for violation in self.violations],
            "lineage": deepcopy(self.lineage),
        }


def _refused(violations) -> BoundaryReceipt:
    return BoundaryReceipt(False, None, None, tuple(violations), None)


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


def parse_lineage_payload(raw: Any) -> Tuple[Optional[Dict[str, Any]], Tuple[BoundaryViolation, ...]]:
    """Decode raw input strictly; return ``(payload, ())`` or ``(None, errors)``.

    Nothing is repaired: a duplicate key, a NaN/Infinity literal, invalid
    UTF-8, oversized text or a non-object root fails closed instead of being
    normalized into input.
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


# --- size / depth boundary -------------------------------------------------


def _walk_boundaries(value: Any, path: str, depth: int, violations) -> None:
    if depth > MAX_DEPTH:
        violations.append(
            _violation(
                BoundaryCode.EXCEEDED_BOUND,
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
                    BoundaryCode.EXCEEDED_BOUND,
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            violations.append(
                _violation(
                    BoundaryCode.NON_FINITE_NUMBER,
                    path,
                    "Number must be finite.",
                )
            )
        return
    if type(value) is dict:
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    BoundaryCode.EXCEEDED_BOUND,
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
                    BoundaryCode.EXCEEDED_BOUND,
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
            BoundaryCode.MALFORMED_PAYLOAD,
            path,
            "Value type is outside the JSON data model.",
        )
    )


# --- lineage schema boundary ----------------------------------------------


def _check_identifier_field(key: str, value: Any, path: str, violations) -> None:
    if type(value) is not str:
        violations.append(
            _violation(
                BoundaryCode.TYPE_DRIFT,
                path,
                f"Field '{key}' must be a string identifier.",
            )
        )
    elif _REF.fullmatch(value) is None:
        violations.append(
            _violation(
                BoundaryCode.INVALID_VALUE,
                path,
                f"Field '{key}' must be a valid identifier "
                f"(letter/digit start, then letters, digits, '.', '_', ':' or '-').",
            )
        )


def _check_supports(value: Any, path: str, violations) -> None:
    if type(value) is not list:
        violations.append(
            _violation(
                BoundaryCode.TYPE_DRIFT,
                path,
                "Field 'supports' must be a list of identifiers.",
            )
        )
        return
    if len(value) > MAX_SUPPORTS:
        violations.append(
            _violation(
                BoundaryCode.EXCEEDED_BOUND,
                path,
                f"Supports exceed {MAX_SUPPORTS} entries.",
            )
        )
    if not value:
        violations.append(
            _violation(
                BoundaryCode.INVALID_VALUE,
                path,
                "Field 'supports' must declare at least one entry.",
            )
        )
        return
    seen = set()
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        if type(item) is not str:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    item_path,
                    "Support must be a string identifier.",
                )
            )
            continue
        if _REF.fullmatch(item) is None:
            violations.append(
                _violation(
                    BoundaryCode.INVALID_VALUE,
                    item_path,
                    "Support must be a valid identifier.",
                )
            )
            continue
        if item in seen:
            violations.append(
                _violation(
                    BoundaryCode.INVALID_VALUE,
                    item_path,
                    "Support repeats an earlier entry.",
                )
            )
            continue
        seen.add(item)


def _check_field(key: str, value: Any, path: str, violations) -> None:
    if key in _IDENTIFIER_FIELDS:
        _check_identifier_field(key, value, path, violations)
        return
    if key == "digest":
        if type(value) is not str:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    path,
                    "Field 'digest' must be a string.",
                )
            )
        elif _SHA256.fullmatch(value) is None:
            violations.append(
                _violation(
                    BoundaryCode.INVALID_VALUE,
                    path,
                    "Field 'digest' must be 64 lowercase hex characters.",
                )
            )
        return
    if key == "fact":
        if type(value) is not str:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    path,
                    "Field 'fact' must be a string.",
                )
            )
        elif value not in _FACTS:
            violations.append(
                _violation(
                    BoundaryCode.INVALID_VALUE,
                    path,
                    "Field 'fact' must be OBSERVED or INFERRED.",
                )
            )
        return
    if key == "supports":
        _check_supports(value, path, violations)
        return
    if key == "asserts_complete":
        if type(value) is not bool:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    path,
                    "Field 'asserts_complete' must be a JSON boolean "
                    "(true/false, not 0/1 or a string).",
                )
            )
        return
    if key == "value":
        if value is None or type(value) in (str, int, bool, float):
            # Non-finite floats are already refused by the boundary walk,
            # which runs before this layer; keep the check as defense in
            # depth so a layer reorder can never admit a NaN/Infinity value.
            if type(value) is float and not math.isfinite(value):
                violations.append(
                    _violation(
                        BoundaryCode.NON_FINITE_NUMBER,
                        path,
                        "Number must be finite.",
                    )
                )
        else:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    path,
                    "Field 'value' must be a finite scalar or absent "
                    "(not a list or object).",
                )
            )
        return
    # 'kind' and 'fact'-bearing 'kind' are validated by the caller.


def _check_node(raw: Any, path: str, violations) -> None:
    if type(raw) is not dict:
        violations.append(
            _violation(
                BoundaryCode.TYPE_DRIFT,
                path,
                "Lineage node must be a JSON object.",
            )
        )
        return
    if "kind" not in raw:
        violations.append(
            _violation(
                BoundaryCode.MISSING_FIELD,
                f"{path}.kind",
                "Required field 'kind' is absent.",
            )
        )
        return
    kind = raw["kind"]
    if type(kind) is not str:
        violations.append(
            _violation(
                BoundaryCode.TYPE_DRIFT,
                f"{path}.kind",
                "Field 'kind' must be a string.",
            )
        )
        return
    if kind not in _KINDS:
        violations.append(
            _violation(
                BoundaryCode.INVALID_VALUE,
                f"{path}.kind",
                "Field 'kind' must be PREMISE, SUBCLAIM, INFERENCE or CONCLUSION.",
            )
        )
        return
    if kind == PREMISE:
        required, optional = _PREMISE_REQUIRED, _PREMISE_OPTIONAL
    else:
        required, optional = _DERIVED_REQUIRED, _DERIVED_OPTIONAL
    allowed = required | optional
    keys = set(raw)
    for key in sorted(keys - allowed):
        violations.append(
            _violation(
                BoundaryCode.UNKNOWN_FIELD,
                f"{path}.{key}",
                f"Unknown field '{key}' on a {kind} node.",
            )
        )
    for key in sorted(required - keys):
        violations.append(
            _violation(
                BoundaryCode.MISSING_FIELD,
                f"{path}.{key}",
                f"Required field '{key}' is absent on a {kind} node.",
            )
        )
    for key in sorted(keys & allowed):
        if key == "kind":
            continue  # already validated above
        _check_field(key, raw[key], f"{path}.{key}", violations)


def _check_envelope(payload: Dict[str, Any], violations) -> None:
    keys = set(payload)
    for key in sorted(keys - _ENVELOPE_FIELDS):
        violations.append(
            _violation(
                BoundaryCode.UNKNOWN_FIELD,
                f"$.{key}",
                f"Unknown envelope field '{key}'.",
            )
        )
    for key in sorted(_ENVELOPE_FIELDS - keys):
        violations.append(
            _violation(
                BoundaryCode.MISSING_FIELD,
                f"$.{key}",
                f"Required envelope field '{key}' is absent.",
            )
        )
    if "schema_version" in payload:
        version = payload["schema_version"]
        if type(version) is not str:
            violations.append(
                _violation(
                    BoundaryCode.TYPE_DRIFT,
                    "$.schema_version",
                    "Field 'schema_version' must be a string.",
                )
            )
        elif version != LINEAGE_SCHEMA_VERSION:
            violations.append(
                _violation(
                    BoundaryCode.SCHEMA_VERSION_MISMATCH,
                    "$.schema_version",
                    f"Field 'schema_version' must be exactly "
                    f"{LINEAGE_SCHEMA_VERSION!r}; the input is refused, "
                    f"never coerced or repaired.",
                )
            )
    if "authorization" in payload:
        _check_identifier_field(
            "authorization", payload["authorization"], "$.authorization", violations
        )
    if "nodes" not in payload:
        return
    nodes = payload["nodes"]
    if type(nodes) is not list:
        violations.append(
            _violation(
                BoundaryCode.TYPE_DRIFT,
                "$.nodes",
                "Field 'nodes' must be a list of lineage nodes.",
            )
        )
        return
    if not nodes:
        violations.append(
            _violation(
                BoundaryCode.INVALID_VALUE,
                "$.nodes",
                "Field 'nodes' must contain at least one node.",
            )
        )
        return
    if len(nodes) > MAX_NODES:
        violations.append(
            _violation(
                BoundaryCode.EXCEEDED_BOUND,
                "$.nodes",
                f"Lineage payload exceeds {MAX_NODES} nodes.",
            )
        )
        return
    for index, raw in enumerate(nodes):
        _check_node(raw, f"$.nodes[{index}]", violations)


# --- gate -----------------------------------------------------------------


def check_lineage_boundary(raw: Any) -> BoundaryReceipt:
    """Admit or refuse one raw lineage receipt at the boundary.

    Layers run in a fixed, fail-closed order -- transport, size/depth
    boundary, schema boundary -- and the first failing layer decides, so the
    same input always yields the same violation tuple.  On acceptance the
    receipt returns the parsed payload unchanged together with the admitted
    ``schema_version`` and the SHA-256 digest of the exact input bytes.  On
    refusal nothing is recorded but the violations: no payload, no schema
    version, no digest, no repair.  Pure function: no I/O, no model, no
    tool execution, no authority granted.
    """

    payload, violations = parse_lineage_payload(raw)
    if payload is None:
        return _refused(violations)

    boundary_violations = []
    _walk_boundaries(payload, "$", 0, boundary_violations)
    if boundary_violations:
        return _refused(boundary_violations)

    schema_violations = []
    _check_envelope(payload, schema_violations)
    if schema_violations:
        return _refused(schema_violations)

    digest_source = raw.encode("utf-8") if type(raw) is str else raw
    input_digest = hashlib.sha256(digest_source).hexdigest()
    return BoundaryReceipt(
        True,
        LINEAGE_SCHEMA_VERSION,
        input_digest,
        (),
        deepcopy(payload),
    )


__all__ = [
    "BoundaryCode",
    "BoundaryReceipt",
    "BoundaryViolation",
    "CONCLUSION",
    "INFERENCE",
    "LINEAGE_SCHEMA_VERSION",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_NODES",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_SUPPORTS",
    "MAX_VALUE_LENGTH",
    "OBSERVED",
    "INFERRED",
    "PREMISE",
    "SUBCLAIM",
    "check_lineage_boundary",
    "parse_lineage_payload",
]
