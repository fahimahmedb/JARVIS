"""M03 scoped-tool crash-safe rollback and idempotent replay gate.

Acceptance mapping (SFD ``V27-AI-M03-M03-SCOPED-TOOL-CRASH-ROLL``):

* Nominal 1 -- the existing M01/M03 rollback receipt replay gate
  (:mod:`v27_m01_m03_rollback_receipt_replay_gate`) observes a durable
  rollback receipt produced by the **real** M03 scoped-tool caller
  (:mod:`v27_m03_m04_scoped_tool_restart_rollback_schema_gate`) after a
  partial side effect was rolled back (PRODUCT:F03, PRODUCT:F04).
* Nominal 2 -- replaying the same request id (idempotency key) after a
  restart is idempotent and produces no duplicate side effect, with a
  measurable regression assertion: the ungated "current candidate"
  re-dispatch violates ``dispatch_invariants`` while this gate does not
  (PRODUCT:F04).
* Negative 1 -- a missing or malformed scope receipt is rejected before any
  tool side effect and no rollback receipt is fabricated (PRODUCT:F03).
* Negative 2 -- reusing an idempotency key with a changed payload is
  rejected at the schema boundary with no state mutation (PRODUCT:F04).

Contracts
---------
* :func:`issue_scope_receipt` / :func:`validate_scope_receipt` -- a scope
  receipt binds one exact tool call (call SHA-256, scope, epoch) before the
  M04 dispatch.  Validation is total and side-effect free: a missing or
  malformed receipt raises :class:`ScopeReceiptRefusal` before the real gate
  ever binds the key, so no tool effect and no rollback receipt can exist.
* :class:`ScopedToolCaller` -- crash-safe orchestration **on top of the real
  M03 scoped-tool caller**: schema boundary first, scope receipt second,
  then the real ``authorize``/``dispatch``.  A partial M04 effect is rolled
  back by the real gate; this layer then mints a durable, hash-bound
  rollback receipt (via the real M01 ``make_receipt``) and observes it
  through the real M01 ``bind_replay_gate``.
* **Restart idempotency** -- :meth:`ScopedToolCaller.snapshot` /
  :meth:`ScopedToolCaller.from_snapshot` rebuild authorizations, effects,
  receipts, scope records and rollback receipts; re-dispatching the same
  request id returns the byte-identical prior receipt and performs no second
  effect.  A changed payload under the same key is an explicit
  ``DUPLICATE_KEY_CONFLICT`` from the real gate, never a silent absorb.
* :func:`replay_invariants` / :func:`current_candidate_naive_replay` /
  :func:`naive_trace` -- the measurable regression pair: the gated trace is
  contract-clean, the ungated candidate duplicates the side effect and mints
  an unstable receipt.

Local, stdlib-only, no network, no I/O, no production mutation, no secrets.
DEV_CANDIDATE_ONLY: fixture tests, not product qualification.
"""

from __future__ import annotations

import copy
import pathlib
import re
import sys

_HERE = pathlib.Path(__file__).resolve().parent
for _path in (str(_HERE), str(_HERE.parent / "m01")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# The real M03 scoped-tool caller (reference integration target, read-only).
import v27_m03_m04_scoped_tool_restart_rollback_schema_gate as caller  # noqa: E402
# The existing M01/M03 rollback receipt replay gate (read-only reference).
import v27_m01_m03_rollback_receipt_replay_gate as m01_gate  # noqa: E402

__all__ = [
    "SCHEMA",
    "SCOPE_RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "STATUS_APPLIED",
    "STATUS_REPLAYED",
    "STATUS_ROLLED_BACK",
    "REASON_MISSING_SCOPE_RECEIPT",
    "REASON_MALFORMED_SCOPE_RECEIPT",
    "REASON_SCOPE_RECEIPT_HASH",
    "REASON_SCOPE_RECEIPT_STALE",
    "REASON_SCOPE_RECEIPT_CALL_MISMATCH",
    "REASON_MISSING_SCOPE_RECORD",
    "ScopeReceiptRefusal",
    "RollbackObserved",
    "ScopedToolCaller",
    "build_call",
    "issue_scope_receipt",
    "validate_scope_receipt",
    "observe_rollback_receipt",
    "replay_rollback_receipts",
    "replay_invariants",
    "current_candidate_naive_replay",
    "naive_trace",
    "partial_effect_scenario",
    "caller",
    "m01_gate",
]

SCHEMA = "v27.m03.scoped_tool_crash_rollback_replay_gate.v1"
SCOPE_RECEIPT_SCHEMA = "v27.m03.scoped_tool_scope_receipt.v1"
SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F04")

STATUS_APPLIED = "applied"
STATUS_REPLAYED = "replayed"
STATUS_ROLLED_BACK = "rolled_back"

REASON_MISSING_SCOPE_RECEIPT = "MISSING_SCOPE_RECEIPT"
REASON_MALFORMED_SCOPE_RECEIPT = "MALFORMED_SCOPE_RECEIPT"
REASON_SCOPE_RECEIPT_HASH = "SCOPE_RECEIPT_HASH_MISMATCH"
REASON_SCOPE_RECEIPT_STALE = "SCOPE_RECEIPT_STALE"
REASON_SCOPE_RECEIPT_CALL_MISMATCH = "SCOPE_RECEIPT_CALL_MISMATCH"
REASON_MISSING_SCOPE_RECORD = "MISSING_SCOPE_RECORD"

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


# --------------------------------------------------------------------------- #
# Fail-closed refusals
# --------------------------------------------------------------------------- #
class ScopeReceiptRefusal(caller.GateRefusal):
    """Missing/malformed scope receipt: refused before any tool side effect."""

    code = "SCOPE_RECEIPT_INVALID"
    status = "rejected"

    def __init__(self, reason: str, message: str):
        super().__init__(f"{reason}: {message}")
        self.reason = reason


class RollbackObserved(caller.DispatchFailed):
    """A partial M04 effect was rolled back; a durable rollback receipt exists.

    Subclasses the real caller's ``DispatchFailed`` so an integration can
    keep matching ``isinstance(exc, caller.DispatchFailed)`` while receiving
    the rollback evidence.
    """

    def __init__(self, message: str, rollback_receipt: dict, observation: dict):
        super().__init__(message)
        self.rollback_receipt = rollback_receipt
        self.observation = observation


# --------------------------------------------------------------------------- #
# Scope receipt: issue / validate (pure, side-effect free)
# --------------------------------------------------------------------------- #
def build_call(idempotency_key, epoch, *, tool="m04_write_state", effects=None):
    """Build a real-caller-shaped tool call (exact ``TOOL_CALL_FIELDS``)."""
    if effects is None:
        effects = [{"op": "set", "key": "alpha", "value": 1}]
    return {
        "scope": caller.SCOPE,
        "tool": tool,
        "arguments": {"effects": effects},
        "idempotency_key": idempotency_key,
        "epoch": epoch,
    }


def issue_scope_receipt(call, *, epoch):
    """Issue a hash-bound scope receipt for exactly one validated tool call.

    The real schema boundary runs first (:func:`caller.validate_tool_call`),
    so an ill-shaped call can never be scoped.  Refuses (fail closed) when
    the issuing epoch is not a non-negative int or differs from the call.
    """
    caller.validate_tool_call(call)
    if type(epoch) is not int or epoch < 0:
        raise ScopeReceiptRefusal(
            REASON_MALFORMED_SCOPE_RECEIPT, "issuing epoch must be a non-negative int"
        )
    if call["epoch"] != epoch:
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_STALE, "call epoch differs from the issuing epoch"
        )
    body = {
        "schema": SCOPE_RECEIPT_SCHEMA,
        "scope": call["scope"],
        "tool": call["tool"],
        "idempotency_key": call["idempotency_key"],
        "epoch": call["epoch"],
        "call_sha256": caller.sha256_hex(caller.canonical_json(call)),
    }
    body["scope_receipt_sha256"] = caller.sha256_hex(caller.canonical_json(body))
    return body


def validate_scope_receipt(scope_receipt, call, *, epoch):
    """Validate a scope receipt against the exact call and active epoch.

    Total and side-effect free: raises :class:`ScopeReceiptRefusal` and
    never touches the ledger, the gate store, or the M04 target.
    """
    if scope_receipt is None:
        raise ScopeReceiptRefusal(
            REASON_MISSING_SCOPE_RECEIPT, "a scope receipt is mandatory"
        )
    if type(scope_receipt) is not dict:
        raise ScopeReceiptRefusal(
            REASON_MALFORMED_SCOPE_RECEIPT, "scope receipt must be a JSON object"
        )
    claimed = scope_receipt.get("scope_receipt_sha256")
    if type(claimed) is not str:
        raise ScopeReceiptRefusal(
            REASON_MALFORMED_SCOPE_RECEIPT, "scope_receipt_sha256 is missing"
        )
    body = {k: v for k, v in scope_receipt.items() if k != "scope_receipt_sha256"}
    if body.get("schema") != SCOPE_RECEIPT_SCHEMA:
        raise ScopeReceiptRefusal(
            REASON_MALFORMED_SCOPE_RECEIPT,
            f"unexpected scope receipt schema: {body.get('schema')!r}",
        )
    try:
        body_sha = caller.sha256_hex(caller.canonical_json(body))
    except (TypeError, ValueError) as err:
        raise ScopeReceiptRefusal(
            REASON_MALFORMED_SCOPE_RECEIPT,
            f"scope receipt is not canonically representable: {err}",
        ) from None
    if body_sha != claimed:
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_HASH, "scope_receipt_sha256 does not match its content"
        )
    receipt_epoch = body.get("epoch")
    if type(receipt_epoch) is not int or receipt_epoch < 0 or receipt_epoch != epoch:
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_STALE,
            f"scope receipt epoch {receipt_epoch!r} is not the active epoch {epoch!r}",
        )
    if type(call) is not dict:
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_CALL_MISMATCH, "call is not a JSON object"
        )
    try:
        call_sha = caller.sha256_hex(caller.canonical_json(call))
    except (TypeError, ValueError):
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_CALL_MISMATCH,
            "call is not canonically representable",
        ) from None
    if body.get("call_sha256") != call_sha:
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_CALL_MISMATCH,
            "scope receipt was issued for a different tool call",
        )
    if body.get("scope") != caller.SCOPE or body.get("idempotency_key") != call.get(
        "idempotency_key"
    ):
        raise ScopeReceiptRefusal(
            REASON_SCOPE_RECEIPT_CALL_MISMATCH,
            "scope receipt bindings disagree with the tool call",
        )
    return scope_receipt


# --------------------------------------------------------------------------- #
# The crash-safe, idempotent-replay caller
# --------------------------------------------------------------------------- #
class ScopedToolCaller:
    """Crash-safe orchestration on top of the real M03 scoped-tool caller.

    Ordering, always fail-closed and before any M04 effect:

    1. real schema boundary (``caller.validate_tool_call``),
    2. scope receipt validation (missing/malformed -> typed refusal, and no
       rollback receipt is ever fabricated),
    3. the real gate's ``authorize`` (duplicate key + changed payload ->
       ``DUPLICATE_KEY_CONFLICT``, no state mutation),
    4. the real gate's ``dispatch``; a partial M04 effect is rolled back by
       the real gate and this layer mints and observes a durable rollback
       receipt through the existing M01/M03 replay gate.
    """

    def __init__(
        self,
        *,
        inventory_sha256,
        epoch=1,
        rollback_epoch=None,
        ttl=300.0,
        clock=None,
        store=None,
        target=None,
    ):
        if (
            type(inventory_sha256) is not str
            or _HEX64.fullmatch(inventory_sha256) is None
        ):
            raise ValueError(
                "inventory_sha256 must be a lowercase 64-char SHA-256 hex digest"
            )
        if type(epoch) is not int or epoch < 0:
            raise ValueError("epoch must be a non-negative int")
        if rollback_epoch is None:
            rollback_epoch = epoch
        if type(rollback_epoch) is not int or rollback_epoch < 0:
            raise ValueError("rollback_epoch must be a non-negative int")
        self.inventory_sha256 = inventory_sha256
        self.epoch = epoch
        self.rollback_epoch = rollback_epoch
        self.store = store if store is not None else caller.GateStore()
        self.target = (
            target if target is not None else caller.M04EffectTarget()
        )
        self.gate = caller.ScopedToolGate(
            self.store, self.target, epoch=epoch, ttl=ttl, clock=clock
        )
        self.scope_records: dict[str, dict] = {}
        self.rollback_receipts: dict[str, dict] = {}
        self.refusals: list[dict] = []

    # -- refusal recording -------------------------------------------------- #
    @staticmethod
    def _call_sha(call):
        if type(call) is not dict:
            return None
        try:
            return caller.sha256_hex(caller.canonical_json(call))
        except (TypeError, ValueError):
            return None

    def _record_refusal(self, exc, call):
        """Record exactly one durable refusal record and return the exception."""
        record = {
            "schema": SCHEMA,
            "status": type(exc).status,
            "code": type(exc).code,
            "reason": getattr(exc, "reason", None),
            "message": str(exc),
            "idempotency_key": (
                call.get("idempotency_key") if type(call) is dict else None
            ),
            "call_sha256": self._call_sha(call),
        }
        self.refusals.append(record)
        if getattr(exc, "receipt", None) is None:
            exc.receipt = record
        return exc

    # -- authorization ------------------------------------------------------ #
    def authorize(self, call, scope_receipt):
        """Validate schema + scope receipt, then bind the key.  No M04 effect."""
        try:
            caller.validate_tool_call(call)
            validate_scope_receipt(scope_receipt, call, epoch=self.epoch)
            auth = self.gate.authorize(call)
        except ScopeReceiptRefusal as exc:
            raise self._record_refusal(exc, call) from None
        if auth.key not in self.scope_records:
            self.scope_records[auth.key] = {
                "receipt": copy.deepcopy(scope_receipt),
                "call_sha256": self._call_sha(call),
            }
        return auth

    def invoke(self, call, scope_receipt):
        """Authorize and dispatch in one call (convenience wrapper)."""
        return self.dispatch(self.authorize(call, scope_receipt))

    def authorization(self, key):
        """Rebuild the caller capability from the durable record after restart."""
        return self.gate.authorization(key)

    # -- dispatch ----------------------------------------------------------- #
    def dispatch(self, auth):
        """Execute the M04 effect at most once for ``auth.key`` (fail closed).

        A partial M04 failure is rolled back by the real gate; this layer
        then mints the durable rollback receipt and observes it through the
        existing M01/M03 replay gate before re-raising
        :class:`RollbackObserved`.
        """
        if not isinstance(auth, caller.Authorization):
            # The real gate records its own typed refusal for bogus inputs.
            return self.gate.dispatch(auth)
        try:
            record = self.scope_records.get(auth.key)
            if record is None:
                raise ScopeReceiptRefusal(
                    REASON_MISSING_SCOPE_RECORD,
                    "no durable scope receipt for this idempotency key",
                )
            validate_scope_receipt(record.get("receipt"), auth.call, epoch=self.epoch)
            prior = auth.key in self.store.receipts
            receipt = self.gate.dispatch(auth)
        except ScopeReceiptRefusal as exc:
            raise self._record_refusal(exc, auth.call) from None
        except caller.DispatchFailed as exc:
            rollback_receipt, observation = self._durable_rollback(auth)
            raise RollbackObserved(str(exc), rollback_receipt, observation) from exc
        return {
            "schema": SCHEMA,
            "status": STATUS_REPLAYED if prior else STATUS_APPLIED,
            "idempotency_key": auth.key,
            "receipt": copy.deepcopy(receipt),
            "effect_count": len(self.store.effects),
            "source_refs": list(SOURCE_REFS),
        }

    # -- durable rollback receipt ------------------------------------------- #
    def _durable_rollback(self, auth):
        """Mint (via the real M01 receipt maker) and observe a rollback receipt."""
        rollback_receipt = m01_gate.make_receipt(
            self.rollback_epoch,
            self.inventory_sha256,
            schema=SCHEMA,
            status=STATUS_ROLLED_BACK,
            idempotency_key=auth.key,
            call_sha256=self._call_sha(auth.call),
            gate_code=caller.DispatchFailed.code,
        )
        self.rollback_receipts[auth.key] = copy.deepcopy(rollback_receipt)
        observation = self.observe_rollback(auth.key)
        return rollback_receipt, observation

    def observe_rollback(self, key):
        """Observe the durable rollback receipt through the M01/M03 gate."""
        rollback_receipt = self.rollback_receipts.get(key)
        if rollback_receipt is None:
            return None
        return m01_gate.bind_replay_gate(
            copy.deepcopy(rollback_receipt),
            self.inventory_sha256,
            self.rollback_epoch,
        )

    # -- restart transparency ------------------------------------------------ #
    def snapshot(self):
        """Durably serialisable snapshot: no clock, no live objects."""
        return {
            "schema": SCHEMA,
            "inventory_sha256": self.inventory_sha256,
            "epoch": self.epoch,
            "rollback_epoch": self.rollback_epoch,
            "gate_store": self.store.snapshot(),
            "target": self.target.snapshot(),
            "scope_records": copy.deepcopy(self.scope_records),
            "rollback_receipts": copy.deepcopy(self.rollback_receipts),
            "refusals": copy.deepcopy(self.refusals),
        }

    @classmethod
    def from_snapshot(cls, snapshot, *, ttl=300.0, clock=None):
        """Rebuild after a "process restart" with every durable record intact."""
        instance = cls(
            inventory_sha256=snapshot["inventory_sha256"],
            epoch=snapshot["epoch"],
            rollback_epoch=snapshot["rollback_epoch"],
            ttl=ttl,
            clock=clock,
            store=caller.GateStore.from_snapshot(snapshot["gate_store"]),
            target=caller.M04EffectTarget.from_snapshot(snapshot["target"]),
        )
        instance.scope_records = copy.deepcopy(snapshot.get("scope_records") or {})
        instance.rollback_receipts = copy.deepcopy(
            snapshot.get("rollback_receipts") or {}
        )
        instance.refusals = copy.deepcopy(snapshot.get("refusals") or [])
        return instance


# --------------------------------------------------------------------------- #
# M01/M03 replay-gate observations (the existing gate drives this caller)
# --------------------------------------------------------------------------- #
def observe_rollback_receipt(receipt, inventory_sha256, rollback_epoch):
    """Feed one durable rollback receipt through the existing M01/M03 gate."""
    return m01_gate.bind_replay_gate(receipt, inventory_sha256, rollback_epoch)


def replay_rollback_receipts(receipts, inventory_sha256, rollback_epoch):
    """Replay one-or-many durable rollback receipts through the M01/M03 gate."""
    return m01_gate.replay_after_rollback(
        receipts, inventory_sha256, rollback_epoch
    )


def partial_effect_scenario(
    inventory_sha256,
    call=None,
    *,
    epoch=1,
    rollback_epoch=0,
    state=None,
    fail_after=2,
    ttl=300.0,
    clock=None,
):
    """The M01/M03 replay gate scenario over the real M03 scoped-tool caller.

    Drives one scoped tool call whose M04 effect fails after a partial
    application and returns the durable rollback receipt together with the
    M01/M03 replay-gate observation.  ``observed`` is True only when a real
    rollback receipt was minted -- never fabricated otherwise.
    """
    if call is None:
        call = build_call("0" * 32, epoch)
    instance = ScopedToolCaller(
        inventory_sha256=inventory_sha256,
        epoch=epoch,
        rollback_epoch=rollback_epoch,
        ttl=ttl,
        clock=clock,
        target=caller.M04EffectTarget(state=state, fail_after=fail_after),
    )
    scope_receipt = issue_scope_receipt(call, epoch=epoch)
    outcome = {
        "schema": SCHEMA,
        "observed": False,
        "rollback_receipt": None,
        "observation": None,
        "result": None,
        "caller": instance,
    }
    try:
        outcome["result"] = instance.invoke(call, scope_receipt)
    except RollbackObserved as exc:
        outcome["observed"] = True
        outcome["rollback_receipt"] = exc.rollback_receipt
        outcome["observation"] = exc.observation
    return outcome


# --------------------------------------------------------------------------- #
# Measurable regression pair: gated gate vs. the ungated current candidate
# --------------------------------------------------------------------------- #
def replay_invariants(store):
    """Violations of the exactly-once/stable-receipt contract for a store.

    An empty list is the measurable regression assertion that replay after
    restart produced no duplicate side effect.
    """
    return caller.dispatch_invariants(caller.trace_from_store(store))


def current_candidate_naive_replay(target, call):
    """The ungated current candidate: re-runs the effect on every replay."""
    result = target.apply(call)
    return {
        "status": "applied",
        "idempotency_key": call["idempotency_key"],
        "effect_id": f"eff-naive-{target.apply_count}",
        "result": result,
        "receipt_sha256": caller.sha256_hex(
            caller.canonical_json({"n": target.apply_count})
        ),
    }


def naive_trace(naive_receipts):
    """Flatten ungated candidate receipts into a dispatch trace."""
    events = []
    for receipt in naive_receipts:
        events.append(
            {
                "event": "effect",
                "idempotency_key": receipt["idempotency_key"],
                "effect_id": receipt["effect_id"],
            }
        )
        events.append(
            {
                "event": "receipt",
                "idempotency_key": receipt["idempotency_key"],
                "receipt_sha256": receipt["receipt_sha256"],
                "status": receipt["status"],
            }
        )
    return events
