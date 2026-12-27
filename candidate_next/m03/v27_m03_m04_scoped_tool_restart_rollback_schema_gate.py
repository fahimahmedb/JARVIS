"""M03 -> M04 scoped tool dispatch: restart idempotency, rollback, schema gate.

Scope
-----
This DEV candidate implements the contract between the M03 chat.py tool
dispatch caller inspected read-only at ``deploy/conversation/chat.py`` and the
M04 scoped-tool executor.  The M04 tool surface is not present at base SHA
``8a341233b51d``, so -- exactly like the sibling
``v27_m03_m05_cockpit_turn_order_receipt_guard`` module does for the cockpit --
this module states the contract the M04 executor must satisfy and provides an
in-memory DEV fixture for it.  Local, stdlib-only, no network, no production
mutation, no secrets.  DEV_CANDIDATE_ONLY: fixture tests, not product
qualification.

What the current callers do **not** provide
--------------------------------------------
``deploy/conversation/chat.py`` admits a turn exactly once per idempotency key
(``submit`` acknowledges a lost-ack resend as-is with ``Identifiant déjà
utilisé`` over the unique ``tid``), durably stages the receipt *before* the
side-effect append (``receipt_stage``), and after a restart
``reconcile_interrupted`` only completes the bookkeeping of output that already
exists -- it never re-executes.  Nothing in that path, however, binds a scoped
tool call to (a) an exact argument **schema boundary** validated *before* the
M04 dispatch, (b) a durable authorization that can be revoked by an epoch
rotation or a deadline, or (c) an exactly-once effect ledger with rollback for
a partial M04 effect.  A naive caller that re-runs the tool after a restart
would therefore duplicate the side effect, and a caller that dispatches before
validating would let malformed or extra tool fields reach M04.

Contracts
---------
* :func:`validate_tool_call` -- fail-closed schema boundary.  The call must be
  a JSON object whose key set is **exactly** ``{scope, tool, arguments,
  idempotency_key, epoch}``: a missing *or* extra field, a foreign scope, a
  non chat.py-shaped idempotency key (``[a-f0-9]{32}``, mirroring chat.py
  ``valid_id``), a non-int epoch (``bool`` included) or malformed arguments
  (:func:`_validate_arguments`: exactly ``{"effects"}``, 1..16 operations,
  exact ``{op, key, value}`` per operation, JSON-round-trippable values) is
  refused **before any M04 effect**.
* :class:`ScopedToolGate` -- the M03 -> M04 boundary controller:
  ``authorize`` records a durable :class:`Authorization` (idempotency key +
  call SHA-256 + epoch + deadline) without any effect; ``dispatch`` re-checks
  the record and the schema, then executes the M04 effect exactly once.
* **Restart idempotency** -- :class:`GateStore` (authorizations, effects,
  receipts, negative receipts) and :class:`M04EffectTarget` are snapshot
  transparent: reconstructing them after a "restart" and re-dispatching the
  same key returns the *byte-identical prior receipt* and performs **no second
  effect**.  A duplicate key bound to a *different* call is an explicit
  conflict (``DUPLICATE_KEY_CONFLICT``), never a silent absorb.
* **Rollback** -- :meth:`M04EffectTarget.apply` can fail after partially
  applying its operations; the gate restores the pre-effect snapshot, records
  a ``rolled_back`` negative receipt and raises :class:`DispatchFailed`
  (fail closed: no unrolled-back mutation, no effect record, no applied
  receipt).
* **Stale authorization** -- an epoch rotation (chat.py ``policy.epoch``) or
  an expired deadline refuses the dispatch with an ``stale`` negative receipt
  and no effect.  A stale or tampered authorization never becomes a receipt.
* :func:`trace_from_store` / :func:`dispatch_invariants` -- the measurable
  regression checker: per idempotency key at most one effect id, byte-stable
  receipts, and no applied receipt without an effect.  The regression test in
  the sibling test module proves an ungated ("current candidate") dispatcher
  violates these invariants while this gate does not.

Verdicts carried by receipts: ``applied`` (effect executed once, stable
receipt), ``rejected`` (schema/arguments refusal), ``stale`` (expired or
rotated authorization), ``conflict`` (duplicate key or tampered
authorization), ``rolled_back`` (M04 effect failed and was undone).  Only
``applied`` receipts enter ``GateStore.receipts``; every refusal is recorded
once as a negative receipt in ``GateStore.negative_receipts`` without touching
the M04 target state or the effect ledger.

Acceptance mapping
------------------
* N1 nominal -- replay after restart with the same idempotency key yields one
  effect and a stable receipt (PRODUCT:F04).
* N2 nominal -- schema boundary rejects missing/extra required tool fields
  before M04 dispatch and records a negative receipt without mutating state
  (PRODUCT:F04, PRODUCT:F05).
* X1 negative -- restart between M03 authorization and M04 execution never
  duplicates side effects; a duplicate key returns the prior receipt or an
  explicit conflict (PRODUCT:F05).
* X2 negative -- malformed arguments, stale authorization, or rollback after
  a partial M04 effect fail closed and leave no unrolled-back mutation; the
  regression checker fails on an ungated candidate (PRODUCT:F06).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import time

__all__ = [
    "SCHEMA_GATE_VERSION",
    "SCOPE",
    "TOOL_CALL_FIELDS",
    "EFFECTS_PER_CALL_MAX",
    "GateRefusal",
    "SchemaViolation",
    "MalformedArguments",
    "StaleAuthorization",
    "AuthorizationTampered",
    "DispatchConflict",
    "DispatchFailed",
    "M04EffectError",
    "Authorization",
    "GateStore",
    "M04EffectTarget",
    "ScopedToolGate",
    "canonical_json",
    "sha256_hex",
    "validate_tool_call",
    "trace_from_store",
    "dispatch_invariants",
]

SCHEMA_GATE_VERSION = "v27.m03.m04.scoped-tool.v1"
SCOPE = "M03->M04"
TOOL_CALL_FIELDS = ("scope", "tool", "arguments", "idempotency_key", "epoch")
ARGUMENTS_FIELDS = ("effects",)
EFFECT_FIELDS = ("op", "key", "value")
EFFECTS_PER_CALL_MAX = 16

# chat.py valid_id: [a-f0-9]{32} -- the idempotency key reuses the caller shape.
_KEY_RE = re.compile(r"[a-f0-9]{32}")
_TOOL_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")
_EFFECT_OPS = ("set", "remove")
_MAX_KEY_LEN = 128


# --------------------------------------------------------------------------- #
# Canonical encoding
# --------------------------------------------------------------------------- #
def canonical_json(payload):
    """Deterministic JSON (sorted keys, no whitespace) or ValueError/TypeError."""
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def sha256_hex(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Fail-closed refusals
# --------------------------------------------------------------------------- #
class GateRefusal(Exception):
    """Base refusal.  ``receipt`` is filled by the gate when one is recorded."""

    code = "GATE_REFUSAL"
    status = "rejected"

    def __init__(self, message="", receipt=None):
        super().__init__(message)
        self.receipt = receipt


class SchemaViolation(GateRefusal):
    """Required tool field missing/extra, bad scope, bad key or epoch shape."""

    code = "SCHEMA_INVALID"
    status = "rejected"


class MalformedArguments(GateRefusal):
    """The tool ``arguments`` payload does not match the M04 schema."""

    code = "ARGUMENTS_MALFORMED"
    status = "rejected"


class StaleAuthorization(GateRefusal):
    """Missing, expired or epoch-rotated authorization: fail closed, no effect."""

    code = "AUTH_STALE"
    status = "stale"


class AuthorizationTampered(GateRefusal):
    """Authorization call does not hash to its durable record: explicit conflict."""

    code = "AUTH_TAMPERED"
    status = "conflict"


class DispatchConflict(GateRefusal):
    """Duplicate idempotency key bound to a different tool call."""

    code = "DUPLICATE_KEY_CONFLICT"
    status = "conflict"


class DispatchFailed(GateRefusal):
    """M04 effect failed after (partial) application; the effect was rolled back."""

    code = "EFFECT_FAILED"
    status = "rolled_back"


class M04EffectError(Exception):
    """Simulated M04-side failure raised by :class:`M04EffectTarget`."""


# --------------------------------------------------------------------------- #
# Schema boundary
# --------------------------------------------------------------------------- #
def _validate_arguments(arguments):
    if type(arguments) is not dict:
        raise MalformedArguments("arguments must be a JSON object")
    if "effects" not in arguments:
        raise MalformedArguments("missing required argument field: effects")
    extra = sorted(set(arguments) - set(ARGUMENTS_FIELDS), key=str)
    if extra:
        raise MalformedArguments(f"unexpected argument fields: {extra!r}")
    effects = arguments["effects"]
    if type(effects) is not list:
        raise MalformedArguments("arguments.effects must be a list")
    if not 1 <= len(effects) <= EFFECTS_PER_CALL_MAX:
        raise MalformedArguments(
            f"arguments.effects must hold 1..{EFFECTS_PER_CALL_MAX} operations"
        )
    for index, effect in enumerate(effects):
        if type(effect) is not dict:
            raise MalformedArguments(f"effect #{index} must be a JSON object")
        missing = [f for f in EFFECT_FIELDS if f not in effect]
        extra = sorted(set(effect) - set(EFFECT_FIELDS), key=str)
        if missing or extra:
            raise MalformedArguments(
                f"effect #{index} fields differ from {list(EFFECT_FIELDS)!r} "
                f"(missing={missing!r}, extra={extra!r})"
            )
        if type(effect["op"]) is not str or effect["op"] not in _EFFECT_OPS:
            raise MalformedArguments(
                f"effect #{index} op must be one of {list(_EFFECT_OPS)!r}"
            )
        key = effect["key"]
        if type(key) is not str or not key or len(key.encode()) > _MAX_KEY_LEN:
            raise MalformedArguments(f"effect #{index} key must be a non-empty string")
        value = effect["value"]
        try:
            decoded = json.loads(canonical_json(value))
        except (TypeError, ValueError) as exc:
            raise MalformedArguments(
                f"effect #{index} value is not JSON-serializable"
            ) from exc
        if decoded != value:
            # e.g. non-string dict keys or a non-round-trippable container.
            raise MalformedArguments(
                f"effect #{index} value does not survive canonical JSON round-trip"
            )
    return arguments


def validate_tool_call(call):
    """Exact schema boundary; raises :class:`SchemaViolation`/``MalformedArguments``.

    Validation is total and side-effect free: it never touches the ledger or
    the M04 target, so a refusal cannot mutate state.
    """
    if type(call) is not dict:
        raise SchemaViolation("tool call must be a JSON object")
    missing = [f for f in TOOL_CALL_FIELDS if f not in call]
    extra = sorted(set(call) - set(TOOL_CALL_FIELDS), key=str)
    if missing or extra:
        raise SchemaViolation(
            f"tool fields differ from {list(TOOL_CALL_FIELDS)!r} "
            f"(missing={missing!r}, extra={extra!r})"
        )
    if call["scope"] != SCOPE:
        raise SchemaViolation(f"scope must be {SCOPE!r}")
    if type(call["tool"]) is not str or not _TOOL_RE.fullmatch(call["tool"]):
        raise SchemaViolation("tool must match [a-z][a-z0-9_]{0,63}")
    if type(call["idempotency_key"]) is not str or not _KEY_RE.fullmatch(
        call["idempotency_key"]
    ):
        raise SchemaViolation("idempotency_key must match [a-f0-9]{32}")
    epoch = call["epoch"]
    if type(epoch) is not int or epoch < 0:
        # type(...) is int deliberately rejects bool epochs.
        raise SchemaViolation("epoch must be a non-negative int")
    _validate_arguments(call["arguments"])
    return call


# --------------------------------------------------------------------------- #
# Durable state (restart-transparent)
# --------------------------------------------------------------------------- #
class GateStore:
    """Durable M03/M04 boundary ledger: authorizations, effects, receipts."""

    def __init__(self, authorizations=None, effects=None, receipts=None,
                 negative_receipts=None):
        self.authorizations = dict(authorizations or {})
        self.effects = dict(effects or {})
        self.receipts = dict(receipts or {})
        self.negative_receipts = list(negative_receipts or [])

    def snapshot(self):
        return {
            "authorizations": copy.deepcopy(self.authorizations),
            "effects": copy.deepcopy(self.effects),
            "receipts": copy.deepcopy(self.receipts),
            "negative_receipts": copy.deepcopy(self.negative_receipts),
        }

    @classmethod
    def from_snapshot(cls, snapshot):
        return cls(
            authorizations=copy.deepcopy(snapshot.get("authorizations")),
            effects=copy.deepcopy(snapshot.get("effects")),
            receipts=copy.deepcopy(snapshot.get("receipts")),
            negative_receipts=copy.deepcopy(snapshot.get("negative_receipts")),
        )


class Authorization:
    """Caller-held capability returned by :meth:`ScopedToolGate.authorize`."""

    __slots__ = ("key", "call", "epoch", "expires_at")

    def __init__(self, key, call, epoch, expires_at):
        self.key = key
        self.call = call
        self.epoch = epoch
        self.expires_at = expires_at


class M04EffectTarget:
    """In-memory stand-in for the M04 tool surface (DEV fixture, no I/O)."""

    def __init__(self, state=None, *, fail_after=None):
        self.state = copy.deepcopy(dict(state)) if state else {}
        self.fail_after = fail_after
        self.log = []
        self.apply_count = 0

    def snapshot(self):
        return {
            "state": copy.deepcopy(self.state),
            "log": copy.deepcopy(self.log),
            "apply_count": self.apply_count,
        }

    @classmethod
    def from_snapshot(cls, snapshot):
        target = cls(state=snapshot.get("state"))
        target.log = copy.deepcopy(snapshot.get("log"))
        target.apply_count = snapshot.get("apply_count", 0)
        return target

    def restore(self, snapshot):
        self.state = copy.deepcopy(snapshot["state"])
        self.log = copy.deepcopy(snapshot["log"])
        self.apply_count = snapshot["apply_count"]
        return self

    def apply(self, call):
        """Apply the scoped operations; may fail *after* a partial effect."""
        self.apply_count += 1
        applied = 0
        for operation in call["arguments"]["effects"]:
            if operation["op"] == "set":
                self.state[operation["key"]] = copy.deepcopy(operation["value"])
            else:  # remove
                self.state.pop(operation["key"], None)
            applied += 1
            self.log.append(copy.deepcopy(operation))
            if applied == self.fail_after:
                raise M04EffectError(
                    f"simulated M04 failure after {applied} applied operation(s)"
                )
        return {
            "operations": applied,
            "keys": sorted(self.state),
            "state_sha256": sha256_hex(canonical_json(self.state)),
        }


# --------------------------------------------------------------------------- #
# The M03 -> M04 gate
# --------------------------------------------------------------------------- #
class ScopedToolGate:
    """Schema-boundary + idempotency + rollback controller for one epoch.

    ``epoch`` mirrors chat.py ``policy.epoch``: rotating it (restart included)
    makes every previously issued authorization stale and fail closed.
    """

    def __init__(self, store, target, *, epoch=1, ttl=300.0, clock=None):
        if type(epoch) is not int or epoch < 0:
            raise ValueError("epoch must be a non-negative int")
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        self.store = store
        self.target = target
        self.epoch = epoch
        self.ttl = float(ttl)
        self.clock = clock or time.time

    # -- refusal recording -------------------------------------------------- #
    @staticmethod
    def _key_of(call):
        if type(call) is dict:
            key = call.get("idempotency_key")
            return key if type(key) is str else None
        return None

    @staticmethod
    def _call_sha(call):
        if type(call) is not dict:
            return None
        try:
            return sha256_hex(canonical_json(call))
        except (TypeError, ValueError):
            return None

    def _record_refusal(self, exc, call):
        """Record exactly one negative receipt per refusal and return it."""
        if getattr(exc, "receipt", None) is not None:
            return exc
        receipt = {
            "schema": SCHEMA_GATE_VERSION,
            "status": type(exc).status,
            "code": type(exc).code,
            "message": str(exc),
            "scope": SCOPE,
            "idempotency_key": self._key_of(call),
            "call_sha256": self._call_sha(call),
        }
        receipt["receipt_sha256"] = sha256_hex(canonical_json(receipt))
        self.store.negative_receipts.append(receipt)
        exc.receipt = receipt
        return exc

    # -- M03 authorization --------------------------------------------------- #
    def authorize(self, call):
        """Validate the schema and durably bind the key.  No M04 effect."""
        try:
            return self._authorize(call)
        except GateRefusal as exc:
            raise self._record_refusal(exc, call) from None

    def _authorize(self, call):
        validate_tool_call(call)
        if call["epoch"] != self.epoch:
            raise StaleAuthorization(
                "call epoch does not match the active authorization epoch"
            )
        key = call["idempotency_key"]
        call_sha = sha256_hex(canonical_json(call))
        existing = self.store.authorizations.get(key)
        if existing is not None and (
            type(existing) is not dict or "call_sha256" not in existing
        ):
            raise AuthorizationTampered(
                "durable authorization record is internally inconsistent"
            )
        if existing is not None and existing["call_sha256"] != call_sha:
            raise DispatchConflict(
                "idempotency key is already bound to a different tool call"
            )
        if existing is None:
            expires_at = self.clock() + self.ttl
            self.store.authorizations[key] = {
                "key": key,
                "call": copy.deepcopy(call),
                "call_sha256": call_sha,
                "epoch": self.epoch,
                "expires_at": expires_at,
                "status": "authorized",
            }
            return Authorization(key, copy.deepcopy(call), self.epoch, expires_at)
        return Authorization(
            key,
            copy.deepcopy(call),
            existing["epoch"],
            existing["expires_at"],
        )

    def authorization(self, key):
        """Rebuild the caller capability from the durable record after restart."""
        try:
            record = self.store.authorizations.get(key)
            if record is None:
                raise StaleAuthorization(
                    "no durable authorization record for this idempotency key"
                )
            call = record.get("call") if type(record) is dict else None
            if type(call) is not dict or self._call_sha(call) != record.get(
                "call_sha256"
            ):
                raise AuthorizationTampered(
                    "durable authorization record is internally inconsistent"
                )
            return Authorization(
                key, copy.deepcopy(call), record["epoch"], record["expires_at"]
            )
        except GateRefusal as exc:
            raise self._record_refusal(exc, None) from None

    # -- M04 dispatch ------------------------------------------------------- #
    def dispatch(self, auth):
        """Execute the M04 effect at most once for ``auth.key`` (fail closed)."""
        call = auth.call if isinstance(auth, Authorization) else None
        try:
            return self._dispatch(auth)
        except GateRefusal as exc:
            raise self._record_refusal(exc, call) from None

    def _dispatch(self, auth):
        if not isinstance(auth, Authorization):
            raise GateRefusal("dispatch requires an Authorization capability")
        if type(auth.key) is not str:
            raise GateRefusal("authorization key must be a string")
        record = self.store.authorizations.get(auth.key)
        if record is None:
            raise StaleAuthorization(
                "no durable authorization record for this idempotency key"
            )
        if type(record) is not dict or "call_sha256" not in record:
            raise AuthorizationTampered(
                "durable authorization record is internally inconsistent"
            )
        call = auth.call
        if type(call) is not dict or self._call_sha(call) != record["call_sha256"]:
            raise AuthorizationTampered(
                "authorization call does not match its durable record"
            )
        validate_tool_call(call)
        prior = self.store.receipts.get(auth.key)
        if prior is not None:
            # Restart replay: the effect already happened exactly once.
            return copy.deepcopy(prior)
        if auth.epoch != self.epoch or record["epoch"] != self.epoch:
            raise StaleAuthorization(
                "authorization epoch no longer matches the active epoch"
            )
        if self.clock() > record["expires_at"]:
            raise StaleAuthorization("authorization expired before M04 execution")
        snapshot = self.target.snapshot()
        try:
            result = self.target.apply(call)
        except Exception as exc:  # fail closed: undo any partial M04 effect
            self.target.restore(snapshot)
            raise DispatchFailed(
                f"M04 effect failed and was rolled back ({type(exc).__name__})"
            ) from exc
        receipt = {
            "schema": SCHEMA_GATE_VERSION,
            "status": "applied",
            "scope": SCOPE,
            "tool": call["tool"],
            "idempotency_key": auth.key,
            "call_sha256": record["call_sha256"],
            "effect_id": "eff-" + sha256_hex(auth.key + ":" + record["call_sha256"])[:16],
            "result": result,
        }
        receipt["receipt_sha256"] = sha256_hex(canonical_json(receipt))
        self.store.effects[auth.key] = {
            "key": auth.key,
            "effect_id": receipt["effect_id"],
            "call_sha256": record["call_sha256"],
            "result": copy.deepcopy(result),
        }
        self.store.receipts[auth.key] = receipt
        record["status"] = "executed"
        return copy.deepcopy(receipt)


# --------------------------------------------------------------------------- #
# Measurable regression checker
# --------------------------------------------------------------------------- #
def trace_from_store(store):
    """Flatten a durable store into an observable dispatch trace."""
    events = []
    for key in sorted(store.effects):
        events.append(
            {
                "event": "effect",
                "idempotency_key": key,
                "effect_id": store.effects[key]["effect_id"],
            }
        )
    for key in sorted(store.receipts):
        events.append(
            {
                "event": "receipt",
                "idempotency_key": key,
                "receipt_sha256": store.receipts[key]["receipt_sha256"],
                "status": store.receipts[key]["status"],
            }
        )
    return events


def dispatch_invariants(trace):
    """Return the violations of the exactly-once / stable-receipt contract.

    Invariants, per idempotency key: at most one effect id (no duplicated side
    effect across restarts), one byte-stable receipt hash (a replay cannot
    mint a different receipt), and no applied receipt without a recorded
    effect.  An empty list means the trace is contract-clean.
    """
    violations = []
    effect_ids = {}
    receipt_hashes = {}
    for event in trace:
        if type(event) is not dict or event.get("event") not in ("effect", "receipt"):
            violations.append("malformed-trace-event")
            continue
        key = event.get("idempotency_key")
        if key is None:
            violations.append("trace-event-without-idempotency-key")
            continue
        if event["event"] == "effect":
            effect_ids.setdefault(key, set()).add(event.get("effect_id"))
        else:
            receipt_hashes.setdefault(key, set()).add(event.get("receipt_sha256"))
    for key, ids in sorted(effect_ids.items(), key=lambda kv: str(kv[0])):
        if len(ids) > 1:
            violations.append(f"duplicate-side-effect:{key}")
    for key, hashes in sorted(receipt_hashes.items(), key=lambda kv: str(kv[0])):
        if len(hashes) > 1:
            violations.append(f"unstable-receipt:{key}")
        if key not in effect_ids:
            violations.append(f"receipt-without-effect:{key}")
    return violations
