"""Cross-module M02 + M03 contract integration behind the conversation router.

Wires two already-qualified DEV contracts through one deterministic handoff so
neither contract can be bypassed and neither is only unit-tested in isolation
(SFD ``V27-AI-M02-INTEGRATE-M02-M03-CONTRACT-9f99ada7``, refs
``PRODUCT:F01``/``PRODUCT:F02``/``PRODUCT:INT01``):

* **M02 contract** -- ``candidate_next/m02/v27_f01_f02_routing_gap_closure.py``,
  the deterministic conversation routing matrix for F01/F02.  It decides
  *which role-scoped handler* receives a turn.  Loaded here by exact file path,
  interface-checked against its qualified schema
  (``JARVIS-M02-F01-F02-ROUTING/1``) and its qualified route matrix.
* **M03 contract** -- ``candidate_next/m03/v27_f23_egress_root_boundary.py``,
  the fail-closed egress policy and project-root boundary.  It decides whether
  the destination a routed turn wants to touch may be reached at all.  Also
  loaded by exact file path and interface-checked.

Deployment context (read-only inspection at the base SHA): the conversation
service lives in ``deploy/conversation/chat.py``; ``deploy/conversation/router.py``
does not exist yet, so no interface is invented for it -- this component is the
pure routing/handoff layer that the deployment wires in, mirroring the F23
convention: the policy decides, the deployment layer enforces.

Deterministic pipeline (every stage fail-closed, no stage skipped):

1. ``REQUEST``     -- strict mapping validation (required fields, unknown
                      fields, non-string keys, bounded field values) with the
                      stable tokens ``INVALID_PAYLOAD``, ``MISSING_FIELD``,
                      ``UNKNOWN_FIELD``, ``FIELD_INVALID``;
2. ``M02_ROUTER``  -- the *real* M02 ``route_payload`` decides the route.  A
                      fallback decision rolls the handoff back
                      (``M02_ROUTE_FALLBACK``, router codes preserved in
                      ``m02_reasons``).  A caller-supplied ``claimed_route``
                      that does not equal the recomputed route, or any routed
                      decision whose route is absent from the qualified
                      matrix, is a contract bypass and is refused
                      (``M02_CONTRACT_BYPASSED``);
3. ``M03_CONTRACT``-- the *real* M03 ``EgressPolicy.check_url`` evaluates the
                      destination (no resolver is invented: a hostname without
                      a caller-supplied resolver is denied), and
                      ``is_within_root`` evaluates an optional project path.
                      Any denial rolls the handoff back (``M03_EGRESS_DENIED``
                      with the M03 reason tokens preserved in ``m03_reasons``,
                      plus ``M03_ROOT_UNCONFIGURED`` / ``M03_ROOT_BOUNDARY_DENIED``);
4. ``COMMIT``      -- only after both contracts pass is the handoff appended
                      to the ledger with a deterministic ``handoff_id``
                      (SHA-256 over the handoff identity and ledger index).

Rollback behavior: the ledger snapshot taken before the pipeline is restored on
*every* failure path (including an unexpected commit failure), so a rejected
handoff leaves the ledger byte-identical to its pre-call state.  ``rollback_last``
explicitly undoes the most recent commit; re-running the same request after a
rollback reproduces the same ``handoff_id``.

Contract availability is itself fail-closed: a missing or interface-invalid
contract yields ``M02_CONTRACT_UNAVAILABLE`` / ``M02_CONTRACT_INTERFACE_INVALID``
(or the M03 equivalents) and a rolled-back handoff, never a silent bypass of
the missing contract.

Hard boundaries (DEV candidate only): stdlib-first pure Python, no network, no
wall clock, no randomness, no production mutation, no secrets, no model call
(``model_invoked`` is always ``False``); every handoff result carries
``external_effect is False`` and ``executable is False``: routing and handoff
are not execution.  This module is a local integration candidate, not a
product, native or model qualification claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
from typing import Any, Dict, Optional, Tuple

SCHEMA = "JARVIS-V27-M02-M03-CONTRACT-HANDOFF/1"

_HERE = Path(__file__).resolve().parent
M02_CONTRACT_PATH = _HERE / "v27_f01_f02_routing_gap_closure.py"
M03_CONTRACT_PATH = _HERE.parent / "m03" / "v27_f23_egress_root_boundary.py"
M02_EXPECTED_SCHEMA = "JARVIS-M02-F01-F02-ROUTING/1"

# Reference integration targets (read-only inspection in this candidate).
INTEGRATION_TARGETS = ("deploy/conversation/chat.py", "deploy/conversation/router.py")
PRODUCT_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:INT01")

MAX_FIELD_LENGTH = 64
MAX_ROUTE_LENGTH = 256
MAX_URL_LENGTH = 2048
MAX_PATH_LENGTH = 1024

STATUS_COMMITTED = "COMMITTED"
STATUS_ROLLED_BACK = "ROLLED_BACK"

STAGE_REQUEST = "REQUEST"
STAGE_M02_ROUTER = "M02_ROUTER"
STAGE_M03_CONTRACT = "M03_CONTRACT"
STAGE_COMMIT = "COMMIT"
STAGE_COMPLETE = "COMPLETE"
STAGES = (STAGE_REQUEST, STAGE_M02_ROUTER, STAGE_M03_CONTRACT, STAGE_COMMIT, STAGE_COMPLETE)

# Stable reason tokens.
INVALID_PAYLOAD = "INVALID_PAYLOAD"
MISSING_FIELD = "MISSING_FIELD"
UNKNOWN_FIELD = "UNKNOWN_FIELD"
FIELD_INVALID = "FIELD_INVALID"

M02_CONTRACT_UNAVAILABLE = "M02_CONTRACT_UNAVAILABLE"
M02_CONTRACT_INTERFACE_INVALID = "M02_CONTRACT_INTERFACE_INVALID"
M02_ROUTE_FALLBACK = "M02_ROUTE_FALLBACK"
M02_CONTRACT_BYPASSED = "M02_CONTRACT_BYPASSED"

M03_CONTRACT_UNAVAILABLE = "M03_CONTRACT_UNAVAILABLE"
M03_CONTRACT_INTERFACE_INVALID = "M03_CONTRACT_INTERFACE_INVALID"
M03_POLICY_INVALID = "M03_POLICY_INVALID"
M03_EGRESS_DENIED = "M03_EGRESS_DENIED"
M03_ROOT_UNCONFIGURED = "M03_ROOT_UNCONFIGURED"
M03_ROOT_BOUNDARY_DENIED = "M03_ROOT_BOUNDARY_DENIED"

COMMIT_FAILED = "COMMIT_FAILED"

MODEL_POLICY = "NO_EXTERNAL_MODEL_CALL"

_REQUEST_FIELDS = frozenset(
    {
        "role",
        "function_ref",
        "operation",
        "destination",
        "path",
        "requested_model",
        "claimed_route",
    }
)
_REQUIRED_FIELDS = frozenset({"role", "function_ref", "operation", "destination"})
# Fixed local value-check order -> deterministic reasons and detail order.
_VALUE_FIELDS = ("destination", "path", "claimed_route")
_FIELD_LIMITS = {
    "destination": MAX_URL_LENGTH,
    "path": MAX_PATH_LENGTH,
    "claimed_route": MAX_ROUTE_LENGTH,
}


class ContractUnavailable(Exception):
    """A contract file could not be loaded; callers must fail closed."""

    def __init__(self, reason: str, path: Path):
        super().__init__(f"{reason}: {path}")
        self.reason = reason
        self.path = path


def _load_contract(path: Path, module_name: str, unavailable_reason: str) -> ModuleType:
    """Load one contract by exact file path (no package guessing).

    Registered in ``sys.modules`` before execution because ``@dataclass``
    declarations resolve annotations through that registry on CPython 3.12.
    Repeated calls share one instance so both contracts stay identical objects.
    """
    cached = sys.modules.get(module_name)
    if isinstance(cached, ModuleType) and getattr(cached, "__file__", None) == str(path):
        return cached
    if not path.is_file():
        raise ContractUnavailable(unavailable_reason, path)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ContractUnavailable(unavailable_reason, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise ContractUnavailable(unavailable_reason, path) from None
    return module


def _validate_m02_contract(module: Optional[ModuleType]) -> Optional[str]:
    """Return a stable failure reason, or ``None`` when the M02 contract qualifies."""
    if module is None:
        return M02_CONTRACT_UNAVAILABLE
    if getattr(module, "SCHEMA", None) != M02_EXPECTED_SCHEMA:
        return M02_CONTRACT_INTERFACE_INVALID
    if not callable(getattr(module, "route_payload", None)):
        return M02_CONTRACT_INTERFACE_INVALID
    if not callable(getattr(module, "select_route", None)):
        return M02_CONTRACT_INTERFACE_INVALID
    if not callable(getattr(module, "matrix_snapshot", None)):
        return M02_CONTRACT_INTERFACE_INVALID
    if getattr(module, "STATUS_ROUTED", None) is None:
        return M02_CONTRACT_INTERFACE_INVALID
    try:
        snapshot = module.matrix_snapshot()
    except BaseException:
        return M02_CONTRACT_INTERFACE_INVALID
    if not snapshot:
        return M02_CONTRACT_INTERFACE_INVALID
    for spec in snapshot:
        if not isinstance(getattr(spec, "route", None), str) or not getattr(spec, "route", ""):
            return M02_CONTRACT_INTERFACE_INVALID
    return None


def _validate_m03_contract(module: Optional[ModuleType]) -> Optional[str]:
    """Return a stable failure reason, or ``None`` when the M03 contract qualifies."""
    if module is None:
        return M03_CONTRACT_UNAVAILABLE
    if not callable(getattr(module, "EgressPolicy", None)):
        return M03_CONTRACT_INTERFACE_INVALID
    if not isinstance(getattr(module, "Decision", None), type):
        return M03_CONTRACT_INTERFACE_INVALID
    if not callable(getattr(module, "is_within_root", None)):
        return M03_CONTRACT_INTERFACE_INVALID
    return None


@dataclass(frozen=True)
class CommittedHandoff:
    """One immutable entry of the handoff ledger."""

    handoff_id: str
    index: int
    route: str
    role: str
    function_ref: str
    operation: str
    destination: str
    host: str


@dataclass(frozen=True)
class HandoffResult:
    """Outcome of one handoff attempt; failures are rolled back deterministically."""

    schema: str
    status: str
    stage: str
    reasons: Tuple[str, ...]
    detail: Tuple[str, ...]
    route: Optional[str]
    role: Optional[str]
    function_ref: Optional[str]
    operation: Optional[str]
    handler: Optional[str]
    destination: Optional[str]
    host: str
    m02_reasons: Tuple[str, ...]
    m03_reasons: Tuple[str, ...]
    handoff_id: Optional[str]
    committed: bool
    ledger_size: int
    model_invoked: bool = False
    model_policy: str = MODEL_POLICY
    external_effect: bool = False
    executable: bool = False

    @property
    def committed_ok(self) -> bool:
        return self.status == STATUS_COMMITTED

    def record(self) -> Dict[str, Any]:
        """Canonical JSON-serializable view (ordered keys, lists not tuples)."""
        return {
            "schema": self.schema,
            "status": self.status,
            "stage": self.stage,
            "reasons": list(self.reasons),
            "detail": list(self.detail),
            "route": self.route,
            "role": self.role,
            "function_ref": self.function_ref,
            "operation": self.operation,
            "handler": self.handler,
            "destination": self.destination,
            "host": self.host,
            "m02_reasons": list(self.m02_reasons),
            "m03_reasons": list(self.m03_reasons),
            "handoff_id": self.handoff_id,
            "committed": self.committed,
            "ledger_size": self.ledger_size,
            "model_invoked": self.model_invoked,
            "model_policy": self.model_policy,
            "external_effect": self.external_effect,
            "executable": self.executable,
        }


class _Auto:
    """Sentinel: "load the real contract file"; any other value is injected."""


_AUTO = _Auto()


class ConversationHandoffRouter:
    """Deterministic conversation handoff wiring the M02 and M03 contracts.

    The router never executes a handler, never calls a model and performs no
    I/O beyond the two read-only contract file loads performed once at
    construction (``m02_contract`` / ``m03_contract`` inject a preloaded or
    deliberately unavailable contract for fail-closed tests).
    """

    def __init__(
        self,
        allowed_hosts=(),
        allowed_schemes=("https",),
        root: Optional[str] = None,
        resolver=None,
        *,
        m02_contract: Any = _AUTO,
        m03_contract: Any = _AUTO,
    ):
        self.allowed_hosts = tuple(allowed_hosts)
        self.allowed_schemes = tuple(allowed_schemes)
        self.root = root
        self.resolver = resolver
        self._ledger = []
        self._m02: Optional[ModuleType] = None
        self._m02_error: Optional[str] = None
        self._m02_routes = frozenset()
        self._m03: Optional[ModuleType] = None
        self._m03_error: Optional[str] = None
        self._policy = None

        self._init_m02(m02_contract)
        self._init_m03(m03_contract)

    # -- contract wiring -------------------------------------------------

    def _init_m02(self, contract: Any) -> None:
        if contract is _AUTO:
            try:
                contract = _load_contract(
                    M02_CONTRACT_PATH,
                    "jarvis_v27_m02_router_contract",
                    M02_CONTRACT_UNAVAILABLE,
                )
            except ContractUnavailable as exc:
                self._m02_error = exc.reason
                return
        error = _validate_m02_contract(contract)
        if error is not None:
            self._m02_error = error
            return
        try:
            routes = frozenset(spec.route for spec in contract.matrix_snapshot())
        except BaseException:
            self._m02_error = M02_CONTRACT_INTERFACE_INVALID
            return
        self._m02 = contract
        self._m02_routes = routes

    def _init_m03(self, contract: Any) -> None:
        if contract is _AUTO:
            try:
                contract = _load_contract(
                    M03_CONTRACT_PATH,
                    "jarvis_v27_m03_boundary_contract",
                    M03_CONTRACT_UNAVAILABLE,
                )
            except ContractUnavailable as exc:
                self._m03_error = exc.reason
                return
        error = _validate_m03_contract(contract)
        if error is not None:
            self._m03_error = error
            return
        try:
            policy = contract.EgressPolicy(
                allowed_hosts=self.allowed_hosts,
                allowed_schemes=self.allowed_schemes,
            )
        except ValueError:
            self._m03_error = M03_POLICY_INVALID
            return
        self._m03 = contract
        self._policy = policy

    @property
    def m02(self) -> Optional[ModuleType]:
        return self._m02

    @property
    def m03(self) -> Optional[ModuleType]:
        return self._m03

    @property
    def policy(self):
        return self._policy

    def integration_status(self) -> Dict[str, Any]:
        """JSON-serializable availability report for both contracts."""
        return {
            "schema": SCHEMA,
            "m02_available": self._m02 is not None,
            "m02_error": self._m02_error,
            "m02_path": str(M02_CONTRACT_PATH),
            "m02_contract_schema": getattr(self._m02, "SCHEMA", None),
            "m03_available": self._m03 is not None,
            "m03_error": self._m03_error,
            "m03_path": str(M03_CONTRACT_PATH),
            "qualified_routes": len(self._m02_routes),
        }

    # -- ledger -----------------------------------------------------------

    def snapshot(self) -> Tuple[CommittedHandoff, ...]:
        """Immutable snapshot of the committed handoffs."""
        return tuple(self._ledger)

    committed = snapshot

    def _restore(self, snapshot: Tuple[CommittedHandoff, ...]) -> None:
        self._ledger[:] = list(snapshot)

    def rollback_last(self) -> Optional[CommittedHandoff]:
        """Explicitly undo the most recent commit; ``None`` on an empty ledger."""
        if not self._ledger:
            return None
        return self._ledger.pop()

    # -- strict request validation ---------------------------------------

    @staticmethod
    def _str_field(request: Any, key: str) -> Optional[str]:
        if not isinstance(request, Mapping):
            return None
        value = request.get(key)
        return value if isinstance(value, str) else None

    def _validate_request(self, request: Any) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
        """Return ``(reasons, detail)``; both tuples are deterministically ordered."""
        if not isinstance(request, Mapping):
            return (INVALID_PAYLOAD,), ()
        keys = set(request.keys())
        if any(type(key) is not str for key in keys):
            return (UNKNOWN_FIELD,), ()
        reasons: list = []
        detail: list = []
        missing = sorted(_REQUIRED_FIELDS - keys)
        if missing:
            reasons.append(MISSING_FIELD)
            detail.extend(missing)
        extra = sorted(keys - _REQUEST_FIELDS)
        if extra:
            reasons.append(UNKNOWN_FIELD)
            detail.extend(extra)
        if not reasons:
            for name in _VALUE_FIELDS:
                if name not in keys:
                    continue
                value = request[name]
                limit = _FIELD_LIMITS[name]
                if type(value) is not str or not (1 <= len(value) <= limit):
                    if FIELD_INVALID not in reasons:
                        reasons.append(FIELD_INVALID)
                    detail.append(name)
        return tuple(reasons), tuple(detail)

    # -- pipeline ---------------------------------------------------------

    def _fail(
        self,
        stage: str,
        reasons,
        snapshot: Tuple[CommittedHandoff, ...],
        *,
        detail=(),
        route=None,
        role=None,
        function_ref=None,
        operation=None,
        handler=None,
        destination=None,
        host="",
        m02_reasons=(),
        m03_reasons=(),
    ) -> HandoffResult:
        """Roll back to ``snapshot`` and return the deterministic failure result."""
        self._restore(snapshot)
        return HandoffResult(
            schema=SCHEMA,
            status=STATUS_ROLLED_BACK,
            stage=stage,
            reasons=tuple(reasons),
            detail=tuple(detail),
            route=route,
            role=role,
            function_ref=function_ref,
            operation=operation,
            handler=handler,
            destination=destination,
            host=host,
            m02_reasons=tuple(m02_reasons),
            m03_reasons=tuple(m03_reasons),
            handoff_id=None,
            committed=False,
            ledger_size=len(self._ledger),
        )

    def handle(self, request: Any) -> HandoffResult:
        """Run one deterministic handoff attempt; never raises on malformed input."""
        snapshot = self.snapshot()
        role = self._str_field(request, "role")
        function_ref = self._str_field(request, "function_ref")
        operation = self._str_field(request, "operation")
        destination = self._str_field(request, "destination")
        claimed_route = request.get("claimed_route") if isinstance(request, Mapping) else None

        reasons, detail = self._validate_request(request)
        if reasons:
            return self._fail(
                STAGE_REQUEST,
                reasons,
                snapshot,
                detail=detail,
                role=role,
                function_ref=function_ref,
                operation=operation,
                destination=destination,
            )

        # Stage 2: the real M02 router decides the route.
        if self._m02 is None:
            return self._fail(
                STAGE_M02_ROUTER,
                (self._m02_error or M02_CONTRACT_UNAVAILABLE,),
                snapshot,
                role=role,
                function_ref=function_ref,
                operation=operation,
                destination=destination,
            )
        payload = {
            "role": request["role"],
            "function_ref": request["function_ref"],
            "operation": request["operation"],
        }
        if "requested_model" in request:
            payload["requested_model"] = request["requested_model"]
        decision = self._m02.route_payload(payload)
        m02_reasons = tuple(getattr(decision, "reasons", ()) or ())
        routed = bool(getattr(decision, "routed", False))
        route = getattr(decision, "route", None)
        handler = getattr(decision, "handler", None)
        route_known = isinstance(route, str) and route != ""
        if not routed or getattr(decision, "status", None) != self._m02.STATUS_ROUTED:
            return self._fail(
                STAGE_M02_ROUTER,
                (M02_ROUTE_FALLBACK,),
                snapshot,
                role=role,
                function_ref=function_ref,
                operation=operation,
                handler=handler if isinstance(handler, str) else None,
                destination=destination,
                m02_reasons=m02_reasons,
            )
        # A routed decision outside the qualified matrix is a contract bypass.
        if not route_known or route not in self._m02_routes:
            return self._fail(
                STAGE_M02_ROUTER,
                (M02_CONTRACT_BYPASSED,),
                snapshot,
                role=role,
                function_ref=function_ref,
                operation=operation,
                destination=destination,
                m02_reasons=m02_reasons,
            )
        if claimed_route is not None and claimed_route != route:
            return self._fail(
                STAGE_M02_ROUTER,
                (M02_CONTRACT_BYPASSED,),
                snapshot,
                route=route,
                role=role,
                function_ref=function_ref,
                operation=operation,
                handler=handler if isinstance(handler, str) else None,
                destination=destination,
                m02_reasons=m02_reasons,
            )

        # Stage 3: the real M03 contract gates the destination.
        if self._m03 is None or self._policy is None:
            return self._fail(
                STAGE_M03_CONTRACT,
                (self._m03_error or M03_CONTRACT_UNAVAILABLE,),
                snapshot,
                route=route,
                role=role,
                function_ref=function_ref,
                operation=operation,
                handler=handler if isinstance(handler, str) else None,
                destination=destination,
                m02_reasons=m02_reasons,
            )
        m03_decision = self._policy.check_url(destination, resolver=self.resolver)
        m03_reasons = tuple(getattr(m03_decision, "reasons", ()) or ())
        host = getattr(m03_decision, "host", "")
        if not getattr(m03_decision, "allowed", False):
            return self._fail(
                STAGE_M03_CONTRACT,
                (M03_EGRESS_DENIED,),
                snapshot,
                route=route,
                role=role,
                function_ref=function_ref,
                operation=operation,
                handler=handler if isinstance(handler, str) else None,
                destination=destination,
                host=host if isinstance(host, str) else "",
                m02_reasons=m02_reasons,
                m03_reasons=m03_reasons,
            )
        if "path" in request:
            if self.root is None:
                return self._fail(
                    STAGE_M03_CONTRACT,
                    (M03_ROOT_UNCONFIGURED,),
                    snapshot,
                    route=route,
                    role=role,
                    function_ref=function_ref,
                    operation=operation,
                    handler=handler if isinstance(handler, str) else None,
                    destination=destination,
                    host=host,
                    m02_reasons=m02_reasons,
                    m03_reasons=m03_reasons,
                )
            if not self._m03.is_within_root(self.root, request["path"]):
                return self._fail(
                    STAGE_M03_CONTRACT,
                    (M03_ROOT_BOUNDARY_DENIED,),
                    snapshot,
                    route=route,
                    role=role,
                    function_ref=function_ref,
                    operation=operation,
                    handler=handler if isinstance(handler, str) else None,
                    destination=destination,
                    host=host,
                    m02_reasons=m02_reasons,
                    m03_reasons=m03_reasons,
                )

        # Stage 4: commit only after both contracts passed.
        index = len(snapshot)
        identity = "|".join(
            (str(index), route, role, function_ref, operation, destination, host)
        )
        handoff_id = "HO-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        try:
            entry = CommittedHandoff(
                handoff_id=handoff_id,
                index=index,
                route=route,
                role=role,
                function_ref=function_ref,
                operation=operation,
                destination=destination,
                host=host,
            )
            self._ledger.append(entry)
        except BaseException:
            return self._fail(
                STAGE_COMMIT,
                (COMMIT_FAILED,),
                snapshot,
                route=route,
                role=role,
                function_ref=function_ref,
                operation=operation,
                handler=handler if isinstance(handler, str) else None,
                destination=destination,
                host=host,
                m02_reasons=m02_reasons,
                m03_reasons=m03_reasons,
            )
        return HandoffResult(
            schema=SCHEMA,
            status=STATUS_COMMITTED,
            stage=STAGE_COMPLETE,
            reasons=(),
            detail=(),
            route=route,
            role=role,
            function_ref=function_ref,
            operation=operation,
            handler=handler if isinstance(handler, str) else None,
            destination=destination,
            host=host,
            m02_reasons=m02_reasons,
            m03_reasons=m03_reasons,
            handoff_id=handoff_id,
            committed=True,
            ledger_size=len(self._ledger),
        )

    route_and_handoff = handle
