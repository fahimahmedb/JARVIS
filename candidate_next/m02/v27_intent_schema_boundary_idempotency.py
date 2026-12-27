"""Boundary-bounded, idempotent ingestion guard for structured intent output.

This guard wraps the existing ``structured_intent_schema`` validator (B125)
with two ingestion properties that the validator alone does not provide:

* strict resource boundaries on every JSON-like input — string lengths, list
  widths, container depth, numeric magnitude, total node count, and the
  identifier/enum edges — accepted or rejected deterministically, with every
  violation collected in one traversal order so the same input always yields
  the same report;
* idempotent replay under an explicit ``idempotency_key``: an identical
  payload replayed under the same key returns the same stored result and
  creates no duplicate side effect, while any mutated payload under an
  already-committed key is rejected as ``IDEMPOTENCY_CONFLICT`` and leaves the
  stored record untouched.

Validation is fully complete before any commit; a rejected ingestion — even a
malformed nested field — writes nothing, consumes no key, and appends no
effect.  The single record assignment plus its paired effect entry form the
commit boundary.  Inputs are never mutated; returned records are detached
copies.

The guard validates and records only.  It never calls a model, executes an
intent, performs I/O, or grants execution authority: every result keeps
``execution_status == "NOT_EXECUTED"`` and ``execution_admitted == False``.
This is a local M02 candidate, not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

try:  # flat import, as used by ``unittest discover -s candidate_next/m02``
    from structured_intent_schema import validate_structured_intent
except ImportError:  # package-style import from the repository root
    from candidate_next.m02.structured_intent_schema import (
        validate_structured_intent,
    )


INGEST_SCHEMA_VERSION = "jarvis.intent-ingest-boundary.v1"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_REPLAYED = "REPLAYED"
STATUS_REJECTED = "REJECTED"

NOT_EXECUTED = "NOT_EXECUTED"

# Explicit resource boundaries.  Values at the limit are accepted; the first
# value past the limit is rejected deterministically.
MAX_IDEMPOTENCY_KEY_LENGTH = 128
MAX_STRING_LENGTH = 2048
MAX_LIST_ITEMS = 64
MAX_DICT_ITEMS = 64
MAX_DEPTH = 8
MAX_INTEGER_DIGITS = 32
MAX_TOTAL_NODES = 4096

_IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

CODE_INVALID_KEY = "INVALID_IDEMPOTENCY_KEY"
CODE_INVALID_VALUE_TYPE = "NON_JSON_VALUE"
CODE_INVALID_OBJECT_KEY = "INVALID_OBJECT_KEY"
CODE_STRING_TOO_LONG = "STRING_TOO_LONG"
CODE_TOO_MANY_ITEMS = "TOO_MANY_CONTAINER_ITEMS"
CODE_TOO_DEEP = "CONTAINER_TOO_DEEP"
CODE_TOO_MANY_DIGITS = "INTEGER_TOO_LARGE"
CODE_TOO_MANY_NODES = "PAYLOAD_TOO_LARGE"
CODE_NOT_FINITE = "NON_FINITE_NUMBER"
CODE_SCHEMA_REJECTED = "SCHEMA_VALIDATION_REJECTED"
CODE_IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"


class IngestError:
    """A returned ingestion error; malformed input is data, never an exception."""

    __slots__ = ("code", "path", "message")

    def __init__(self, code: str, path: str, message: str) -> None:
        self.code = code
        self.path = path
        self.message = message

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, IngestError)
            and self.as_dict() == other.as_dict()
        )

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"IngestError({self.code!r}, {self.path!r})"


@dataclass(frozen=True)
class IngestResult:
    """One terminal ingestion verdict: ACCEPTED, REPLAYED, or REJECTED."""

    status: str
    accepted: bool
    idempotency_key: Optional[str]
    payload_digest: Optional[str]
    errors: Tuple[IngestError, ...]
    validation: Optional[Dict[str, Any]]
    effect_count: int

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(error.code for error in self.errors)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "accepted": self.accepted,
            "idempotency_key": self.idempotency_key,
            "payload_digest": self.payload_digest,
            "errors": [error.as_dict() for error in self.errors],
            "validation": deepcopy(self.validation),
            "effect_count": self.effect_count,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
        }


def _error(code: str, path: str, message: str) -> IngestError:
    return IngestError(code, path, message)


def _reject_key(key: Any) -> Optional[IngestError]:
    if type(key) is not str or not _IDEMPOTENCY_KEY.match(key):
        return _error(
            CODE_INVALID_KEY,
            "idempotency_key",
            "Expected a non-empty identifier matching "
            "[A-Za-z0-9][A-Za-z0-9._:-]* of at most "
            f"{MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    return None


class _Budget:
    """Shared deterministic node budget across one input traversal."""

    __slots__ = ("nodes", "overflow_reported")

    def __init__(self) -> None:
        self.nodes = 0
        self.overflow_reported = False


def _canonicalize(
    value: Any, path: str, depth: int, budget: _Budget, errors: List[IngestError]
) -> Any:
    """Return a canonical JSON-like copy or append deterministic boundary errors.

    Containers are processed in sorted-key order so reports do not depend on
    insertion order; list order is preserved.  The traversal never raises on
    hostile input — unknown types become typed errors (fail closed).
    """

    budget.nodes += 1
    if budget.nodes > MAX_TOTAL_NODES:
        if not budget.overflow_reported:
            budget.overflow_reported = True
            errors.append(
                _error(
                    CODE_TOO_MANY_NODES,
                    path,
                    f"Payload exceeds {MAX_TOTAL_NODES} nodes.",
                )
            )
        return None
    if depth > MAX_DEPTH:
        errors.append(
            _error(
                CODE_TOO_DEEP,
                path,
                f"Container nesting exceeds {MAX_DEPTH} levels.",
            )
        )
        return None

    kind = type(value)
    if kind is dict:
        items = list(value.items())
        if len(items) > MAX_DICT_ITEMS:
            errors.append(
                _error(
                    CODE_TOO_MANY_ITEMS,
                    path,
                    f"Object has more than {MAX_DICT_ITEMS} members.",
                )
            )
        canonical: Dict[str, Any] = {}
        for key, item in sorted(items, key=lambda pair: repr(pair[0])):
            if type(key) is not str:
                errors.append(
                    _error(
                        CODE_INVALID_OBJECT_KEY,
                        path,
                        "Object keys must be strings.",
                    )
                )
                continue
            if len(key) > MAX_STRING_LENGTH:
                errors.append(
                    _error(
                        CODE_STRING_TOO_LONG,
                        path,
                        f"Object key exceeds {MAX_STRING_LENGTH} characters.",
                    )
                )
                continue
            canonical[key] = _canonicalize(
                item, f"{path}.{key}", depth + 1, budget, errors
            )
        return canonical
    if kind is list:
        if len(value) > MAX_LIST_ITEMS:
            errors.append(
                _error(
                    CODE_TOO_MANY_ITEMS,
                    path,
                    f"Array has more than {MAX_LIST_ITEMS} items.",
                )
            )
        return [
            _canonicalize(
                item, f"{path}[{index}]", depth + 1, budget, errors
            )
            for index, item in enumerate(value)
        ]
    if kind is str:
        if len(value) > MAX_STRING_LENGTH:
            errors.append(
                _error(
                    CODE_STRING_TOO_LONG,
                    path,
                    f"String exceeds {MAX_STRING_LENGTH} characters.",
                )
            )
        return value
    if kind is bool:
        return value
    if kind is int:
        if len(str(abs(value))) > MAX_INTEGER_DIGITS:
            errors.append(
                _error(
                    CODE_TOO_MANY_DIGITS,
                    path,
                    f"Integer exceeds {MAX_INTEGER_DIGITS} digits.",
                )
            )
        return value
    if kind is float:
        if not math.isfinite(value):
            errors.append(
                _error(
                    CODE_NOT_FINITE,
                    path,
                    "Only finite numbers are representable.",
                )
            )
        return value
    if kind is type(None):
        return None
    errors.append(
        _error(
            CODE_INVALID_VALUE_TYPE,
            path,
            f"Unsupported value type {kind.__name__!r}.",
        )
    )
    return None


def _canonical_pair(
    proposal: Any, envelope: Any
) -> Tuple[Optional[Dict[str, Any]], List[IngestError]]:
    budget = _Budget()
    errors: List[IngestError] = []
    canonical_proposal = _canonicalize(proposal, "$.proposal", 1, budget, errors)
    canonical_envelope = _canonicalize(envelope, "$.envelope", 1, budget, errors)
    if errors:
        return None, errors
    return {"proposal": canonical_proposal, "envelope": canonical_envelope}, errors


def _digest(canonical: Dict[str, Any]) -> str:
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class IntentIngestionGuard:
    """Deterministic schema-boundary and idempotent-replay ingestion gate.

    ``ingest`` is the only entry point that can change state.  State advances
    exclusively through one record assignment paired with one effect entry,
    and only after every validation step has passed, so malformed or replayed
    input leaves the guard exactly as it found it.
    """

    def __init__(self) -> None:
        self._records: Dict[str, Dict[str, Any]] = {}
        self._effects: List[str] = []

    @property
    def committed_count(self) -> int:
        return len(self._records)

    @property
    def effects(self) -> Tuple[str, ...]:
        """Digests of committed ingestion side effects, in commit order."""

        return tuple(self._effects)

    def record_for(self, idempotency_key: str) -> Optional[Dict[str, Any]]:
        """Return a detached copy of a committed record, or ``None``."""

        record = self._records.get(idempotency_key)
        return deepcopy(record) if record is not None else None

    def _rejected(
        self,
        key: Optional[str],
        errors: List[IngestError],
        validation: Optional[Dict[str, Any]] = None,
    ) -> IngestResult:
        return IngestResult(
            status=STATUS_REJECTED,
            accepted=False,
            idempotency_key=key,
            payload_digest=None,
            errors=tuple(errors),
            validation=validation,
            effect_count=len(self._effects),
        )

    def _replayed(self, key: str, record: Dict[str, Any]) -> IngestResult:
        return IngestResult(
            status=STATUS_REPLAYED,
            accepted=True,
            idempotency_key=key,
            payload_digest=record["digest"],
            errors=(),
            validation=deepcopy(record["validation"]),
            effect_count=len(self._effects),
        )

    def ingest(self, idempotency_key: Any, proposal: Any, envelope: Any) -> IngestResult:
        """Validate one intent ingestion and commit it at most once per key.

        Order is fixed: key shape, resource boundaries, the structured-intent
        schema/semantic verdict, then the idempotency comparison.  A rejected
        ingestion never writes a record, never consumes a key, and appends no
        effect; identical payloads under one key replay the stored result.
        """

        key_error = _reject_key(idempotency_key)
        if key_error is not None:
            return self._rejected(None, [key_error])

        canonical, boundary_errors = _canonical_pair(proposal, envelope)
        if canonical is None:
            return self._rejected(idempotency_key, boundary_errors)

        verdict = validate_structured_intent(
            canonical["proposal"], canonical["envelope"]
        )
        if not verdict.accepted:
            errors = [
                _error(error.code, error.path, error.message)
                for error in verdict.errors
            ]
            if not errors:
                errors = [_error(CODE_SCHEMA_REJECTED, "$", "Validation rejected.")]
            return self._rejected(idempotency_key, errors, verdict.as_dict())

        digest = _digest(canonical)
        stored = self._records.get(idempotency_key)
        if stored is not None:
            if stored["digest"] == digest:
                return self._replayed(idempotency_key, stored)
            return self._rejected(
                idempotency_key,
                [
                    _error(
                        CODE_IDEMPOTENCY_CONFLICT,
                        "idempotency_key",
                        "Payload differs from the payload already committed "
                        "under this idempotency key; the stored record was "
                        "kept unchanged.",
                    )
                ],
            )

        # All checks passed: this is the only place state advances.
        validation = verdict.as_dict()
        self._records[idempotency_key] = {
            "digest": digest,
            "validation": deepcopy(validation),
        }
        self._effects.append(digest)
        return IngestResult(
            status=STATUS_ACCEPTED,
            accepted=True,
            idempotency_key=idempotency_key,
            payload_digest=digest,
            errors=(),
            validation=validation,
            effect_count=len(self._effects),
        )


__all__ = [
    "CODE_IDEMPOTENCY_CONFLICT",
    "CODE_INVALID_KEY",
    "CODE_INVALID_OBJECT_KEY",
    "CODE_INVALID_VALUE_TYPE",
    "CODE_NOT_FINITE",
    "CODE_SCHEMA_REJECTED",
    "CODE_STRING_TOO_LONG",
    "CODE_TOO_DEEP",
    "CODE_TOO_MANY_DIGITS",
    "CODE_TOO_MANY_ITEMS",
    "CODE_TOO_MANY_NODES",
    "INGEST_SCHEMA_VERSION",
    "IngestError",
    "IngestResult",
    "IntentIngestionGuard",
    "MAX_DEPTH",
    "MAX_DICT_ITEMS",
    "MAX_IDEMPOTENCY_KEY_LENGTH",
    "MAX_INTEGER_DIGITS",
    "MAX_LIST_ITEMS",
    "MAX_STRING_LENGTH",
    "MAX_TOTAL_NODES",
    "NOT_EXECUTED",
    "STATUS_ACCEPTED",
    "STATUS_REJECTED",
    "STATUS_REPLAYED",
]
