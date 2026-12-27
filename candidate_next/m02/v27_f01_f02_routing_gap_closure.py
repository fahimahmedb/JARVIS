"""Deterministic conversation routing matrix for F01 and F02 (V27 M02 DEV).

Closes the conversation routing gap between the conversation service
(``deploy/conversation/chat.py``) and two product functions:

* ``F01`` -- mandate, roles, skills and project context (operations:
  ``mandate``, ``role``, ``skill``, ``context``);
* ``F02`` -- queue, dependencies, assignment, resume and idempotence
  (operations: ``enqueue``, ``dependency``, ``assign``, ``resume``,
  ``idempotence``).

The router is a pure, deterministic, side-effect-free decision function.  It
returns a frozen ``RouteDecision`` describing *which role-scoped handler*
should receive the conversation turn; it never calls that handler, never
calls a model, never performs network I/O and never mutates state.  The
caller stays responsible for execution and admission.

Routing contract (fail closed):

* the matrix is complete: every canonical role has exactly one route for F01
  and one route for F02, each route is bound to that same role so a request
  can never leak into another role's handler;
* an operation must belong to the declared function; an F02 operation with an
  F01 declaration (or the reverse) is refused to the deterministic fallback;
* any malformed input (wrong type, unknown role/function/operation, extra
  field, oversized or non-UTF-8 JSON, duplicate JSON key, non-finite number)
  produces the same deterministic fallback decision with stable reason codes
  and a ``FALLBACK`` role -- never a valid role-scoped route;
* a caller may name a model only from the free approved allowlist from the
  mission authorization; naming any other model is refused to fallback, and
  even an approved model name never causes an invocation here
  (``model_invoked is False`` always);
* all decisions carry ``external_effect is False`` and ``executable is False``:
  routing is not execution.

No secrets, no wall clock, no randomness, no external effect.  DEV candidate
component only; not a product, native or model qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
import re
from types import MappingProxyType
from typing import Any, Dict, Optional, Tuple

SCHEMA = "JARVIS-M02-F01-F02-ROUTING/1"
DECISION_SCHEMA = "JARVIS-M02-F01-F02-ROUTE-DECISION/1"

F01 = "F01"
F02 = "F02"
FUNCTIONS = (F01, F02)

ROLES = (
    "M01",
    "M02",
    "M03",
    "M04",
    "M05",
    "M06",
    "TRANSVERSE",
    "R07",
    "R08",
    "R09",
)
_ROLE_SET = frozenset(ROLES)

F01_OPERATIONS = ("mandate", "role", "skill", "context")
F02_OPERATIONS = ("enqueue", "dependency", "assign", "resume", "idempotence")
_OPERATIONS_BY_FUNCTION = {
    F01: frozenset(F01_OPERATIONS),
    F02: frozenset(F02_OPERATIONS),
}

# Approved free models from the mission authorization.  They are accepted as
# metadata only: this router never invokes any model.
APPROVED_FREE_MODELS = frozenset(
    {
        "qwen3.8-flash-next:free",
        "deepseek-v4.1-flash-1214:free",
    }
)

STATUS_ROUTED = "ROUTED"
STATUS_FALLBACK = "FALLBACK"
FALLBACK_ROUTE = "conversation.fallback.deterministic_clarification"
FALLBACK_ROLE = "FALLBACK"
FALLBACK_FUNCTION = "FALLBACK"
FALLBACK_HANDLER = "deterministic_clarification"

MODEL_POLICY = "NO_EXTERNAL_MODEL_CALL"

MAX_PAYLOAD_BYTES = 4096
MAX_FIELD_LENGTH = 64

# Stable reason codes, in fixed precedence order.
INVALID_PAYLOAD = "INVALID_PAYLOAD"
UNKNOWN_FIELD = "UNKNOWN_FIELD"
INVALID_ROLE = "INVALID_ROLE"
INVALID_FUNCTION = "INVALID_FUNCTION"
INVALID_OPERATION = "INVALID_OPERATION"
OPERATION_FUNCTION_MISMATCH = "OPERATION_FUNCTION_MISMATCH"
UNAPPROVED_MODEL = "UNAPPROVED_MODEL"
INVALID_JSON = "INVALID_JSON"
DUPLICATE_JSON_KEY = "DUPLICATE_JSON_KEY"
NON_FINITE_NUMBER = "NON_FINITE_NUMBER"
PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
INVALID_UTF8 = "INVALID_UTF8"
ROUTE_ABSENT = "ROUTE_ABSENT"

REASON_ORDER = (
    INVALID_PAYLOAD,
    INVALID_UTF8,
    PAYLOAD_TOO_LARGE,
    DUPLICATE_JSON_KEY,
    NON_FINITE_NUMBER,
    INVALID_JSON,
    UNKNOWN_FIELD,
    INVALID_ROLE,
    INVALID_FUNCTION,
    INVALID_OPERATION,
    OPERATION_FUNCTION_MISMATCH,
    UNAPPROVED_MODEL,
    ROUTE_ABSENT,
)

_FIELD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_REQUEST_FIELDS = frozenset({"role", "function_ref", "operation", "requested_model"})
_REQUIRED_FIELDS = frozenset({"role", "function_ref", "operation"})


@dataclass(frozen=True)
class RouteSpec:
    """One immutable cell of the routing matrix."""

    route: str
    role: str
    function_ref: str
    handler: str
    operations: Tuple[str, ...]


def _build_matrix() -> Dict[Tuple[str, str], RouteSpec]:
    matrix: Dict[Tuple[str, str], RouteSpec] = {}
    for role in ROLES:
        role_slug = role.lower()
        matrix[(role, F01)] = RouteSpec(
            route=f"conversation.{role_slug}.f01.role_context",
            role=role,
            function_ref=F01,
            handler="role_context_handler",
            operations=F01_OPERATIONS,
        )
        matrix[(role, F02)] = RouteSpec(
            route=f"conversation.{role_slug}.f02.task_queue",
            role=role,
            function_ref=F02,
            handler="task_queue_handler",
            operations=F02_OPERATIONS,
        )
    return matrix


ROUTING_MATRIX = MappingProxyType(_build_matrix())


@dataclass(frozen=True)
class RouteDecision:
    """Result of one routing evaluation; malformed input yields fallback."""

    schema: str
    status: str
    route: str
    role: str
    function_ref: str
    operation: Optional[str]
    handler: str
    fallback: bool
    reasons: Tuple[str, ...]
    requested_model: Optional[str] = None
    model_policy: str = MODEL_POLICY
    model_invoked: bool = False
    external_effect: bool = False
    executable: bool = False

    @property
    def routed(self) -> bool:
        return self.status == STATUS_ROUTED

    def record(self) -> Dict[str, Any]:
        """Canonical JSON-serializable view (ordered keys, no callable)."""
        return {
            "schema": self.schema,
            "status": self.status,
            "route": self.route,
            "role": self.role,
            "function_ref": self.function_ref,
            "operation": self.operation,
            "handler": self.handler,
            "fallback": self.fallback,
            "reasons": list(self.reasons),
            "requested_model": self.requested_model,
            "model_policy": self.model_policy,
            "model_invoked": self.model_invoked,
            "external_effect": self.external_effect,
            "executable": self.executable,
        }


def _ordered(reasons) -> Tuple[str, ...]:
    seen = set(reasons)
    return tuple(code for code in REASON_ORDER if code in seen)


def fallback_decision(reasons=()) -> RouteDecision:
    """The single deterministic fallback decision for every malformed input."""
    return RouteDecision(
        schema=DECISION_SCHEMA,
        status=STATUS_FALLBACK,
        route=FALLBACK_ROUTE,
        role=FALLBACK_ROLE,
        function_ref=FALLBACK_FUNCTION,
        operation=None,
        handler=FALLBACK_HANDLER,
        fallback=True,
        reasons=_ordered(reasons) or (INVALID_PAYLOAD,),
    )


def _valid_field(value: object) -> bool:
    return (
        type(value) is str
        and 1 <= len(value) <= MAX_FIELD_LENGTH
        and _FIELD_RE.fullmatch(value) is not None
    )


def select_route(
    role: object,
    function_ref: object,
    operation: object,
    requested_model: object = None,
) -> RouteDecision:
    """Evaluate a routing request; never raises on malformed values."""
    reasons = []

    role_ok = _valid_field(role) and role in _ROLE_SET
    if not role_ok:
        reasons.append(INVALID_ROLE)

    function_ok = _valid_field(function_ref) and function_ref in FUNCTIONS
    if not function_ok:
        reasons.append(INVALID_FUNCTION)

    operation_ok = _valid_field(operation) and any(
        operation in ops for ops in _OPERATIONS_BY_FUNCTION.values()
    )
    if not operation_ok:
        reasons.append(INVALID_OPERATION)

    if function_ok and operation_ok and operation not in _OPERATIONS_BY_FUNCTION[function_ref]:
        reasons.append(OPERATION_FUNCTION_MISMATCH)

    model_ok = True
    if requested_model is not None:
        model_ok = (
            type(requested_model) is str
            and requested_model in APPROVED_FREE_MODELS
        )
        if not model_ok:
            reasons.append(UNAPPROVED_MODEL)

    if reasons:
        return fallback_decision(reasons)

    spec = ROUTING_MATRIX.get((role, function_ref))
    if spec is None or operation not in spec.operations:
        return fallback_decision((ROUTE_ABSENT,))

    # Invariant: a valid route stays scoped to its own role and function.
    if spec.role != role or spec.function_ref != function_ref:
        return fallback_decision((ROUTE_ABSENT,))

    return RouteDecision(
        schema=DECISION_SCHEMA,
        status=STATUS_ROUTED,
        route=spec.route,
        role=spec.role,
        function_ref=spec.function_ref,
        operation=operation,
        handler=spec.handler,
        fallback=False,
        reasons=(),
        requested_model=requested_model if model_ok else None,
        model_policy=MODEL_POLICY,
        model_invoked=False,
        external_effect=False,
        executable=False,
    )


def route_payload(payload: object) -> RouteDecision:
    """Strict mapping entrypoint; malformed structure routes to fallback."""
    if not isinstance(payload, Mapping):
        return fallback_decision((INVALID_PAYLOAD,))
    keys = set(payload.keys())
    if any(type(key) is not str for key in keys):
        return fallback_decision((UNKNOWN_FIELD,))
    if not _REQUIRED_FIELDS.issubset(keys):
        return fallback_decision((INVALID_PAYLOAD,))
    if not keys.issubset(_REQUEST_FIELDS):
        return fallback_decision((UNKNOWN_FIELD,))
    return select_route(
        payload.get("role"),
        payload.get("function_ref"),
        payload.get("operation"),
        payload.get("requested_model"),
    )


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey()
        result[key] = value
    return result


class _DuplicateKey(Exception):
    pass


def _reject_non_finite(constant):
    raise ValueError(constant)


def route_json(raw: object) -> RouteDecision:
    """Decode bounded strict JSON (no duplicate keys / NaN) then route it."""
    if type(raw) == str:
        try:
            data = raw.encode("utf-8")
        except UnicodeEncodeError:
            return fallback_decision((INVALID_UTF8,))
    elif type(raw) in (bytes, bytearray):
        data = bytes(raw)
    else:
        return fallback_decision((INVALID_PAYLOAD,))

    if len(data) > MAX_PAYLOAD_BYTES:
        return fallback_decision((PAYLOAD_TOO_LARGE,))
    try:
        text_value = data.decode("utf-8")
    except UnicodeDecodeError:
        return fallback_decision((INVALID_UTF8,))
    if text_value == "":
        return fallback_decision((INVALID_JSON,))
    try:
        payload = json.loads(
            text_value,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except _DuplicateKey:
        return fallback_decision((DUPLICATE_JSON_KEY,))
    except ValueError as exc:
        if str(exc) in ("NaN", "Infinity", "-Infinity"):
            return fallback_decision((NON_FINITE_NUMBER,))
        return fallback_decision((INVALID_JSON,))
    return route_payload(payload)


def matrix_snapshot() -> Tuple[RouteSpec, ...]:
    """Deterministic immutable snapshot of every matrix cell."""
    return tuple(ROUTING_MATRIX[key] for key in sorted(ROUTING_MATRIX))
