"""M03 -> M04 scoped tool dispatch: exact schema boundary and idempotency collision gate.

Scope
-----
DEV candidate for the contract between the M03 chat tool-dispatch caller
inspected read-only at ``deploy/conversation/chat.py`` and the M04 scoped-tool
executor.  The M04 tool surface is not present at base SHA ``d85e58344388``, so
-- exactly like the sibling
``v27_m03_m04_scoped_tool_restart_rollback_schema_gate`` module does -- this
module states the contract the M03 -> M04 boundary must satisfy and provides an
in-memory DEV fixture for it.  stdlib-only pure Python: no network, no
file/process I/O, no production mutation, no secrets.
DEV_CANDIDATE_ONLY: fixture behaviour, not product qualification
(PRODUCT:F07, PRODUCT:F08).

What the current candidate does **not** provide
------------------------------------------------
``chat.py`` acknowledges a lost-ack resend of a turn id as-is
(``Identifiant déjà utilisé`` semantics over the unique ``tid``), and
``reconcile_interrupted`` only completes the bookkeeping of output that already
exists.  Nothing in the naive M03 -> M04 tool path, however, binds a scoped tool
call to (a) an exact argument **schema boundary** validated *before* the M04
acceptance, (b) a **duplicate idempotency key** that replays the *original*
receipt instead of running the side effect again, or (c) a **collision rule**
for a key rebound to a different payload.  A caller that simply re-dispatches
after a restart re-executes the M04 effect and overwrites the first receipt; a
caller that dispatches before validating lets missing or extra tool fields
reach M04.  :class:`UngatedDispatcher` models exactly that current-candidate
behaviour so the regression test can measure it against the gated path.

Contracts
---------
* :func:`validate_tool_call` -- fail-closed schema boundary.  The call must be
  a JSON object whose key set is **exactly** ``{scope, tool, arguments,
  idempotency_key, epoch}``: a missing *or* extra field, a foreign scope, a
  non chat.py-shaped idempotency key (``[a-f0-9]{32}``, mirroring chat.py
  ``valid_id``), a non-int epoch (``bool`` included) or malformed arguments
  (:func:`_validate_arguments`: exactly ``{"effects}``, 1..16 operations, exact
  ``{op, key, value}`` per operation, JSON-round-trippable values) is refused
  **before any M04 acceptance**.  Validation is total and side-effect free.
* :class:`ScopedToolIdempotencyGate` -- the boundary controller.  ``dispatch``
  is the single entry point and runs, in order: schema boundary, durable
  dispatch checkpoint, M04 effect, receipt commit.  The receipt commit writes
  receipt, effect ledger and checkpoint phase in one transition, so there is no
  state in which an acceptance is half recorded.
* **Restart idempotency** -- a duplicate idempotency key whose payload hashes to
  the stored ``call_sha256`` returns the *byte-identical original receipt* from
  :class:`GateStore` and performs **no second effect** (the M04 target is not
  invoked at all).  :class:`GateStore` and :class:`M04Target` are
  snapshot-transparent: rebuilding them after a "restart" and re-dispatching the
  same call keeps the receipt stable.
* **Collision quarantine** -- the same key bound to a *different* payload is
  refused with :class:`PayloadCollision` and recorded in
  ``GateStore.quarantine`` plus a deterministic ``IDEMPOTENCY_COLLISION``
  negative receipt; the prior receipt and the prior effect are **never
  overwritten** or re-executed, and the same collision never mints a second
  record (content-addressed recording).
* **Crash between dispatch and commit** -- :class:`SimulatedCrash` at
  ``after_dispatch``, ``during_apply`` or ``before_receipt`` leaves **no partial
  acceptance**: no receipt, no effect-ledger entry and no negative receipt,
  only the durable ``phase="dispatched"`` checkpoint.  The next dispatch of the
  same call resumes from that checkpoint: the M04 effect is applied exactly
  once overall (skipped when it was already durably committed before the
  crash) and the committed receipt is byte-identical to the receipt of an
  uninterrupted run.
* **Negative receipts are deterministic** --
  :func:`make_negative_receipt` embeds no timestamp, counter or random value,
  so the same refusal yields the same ``receipt_sha256`` on every gate
  instance, and an identical refusal is recorded only once (content-addressed
  dedupe).
* :func:`trace_from_store` / :func:`trace_from_ungated` /
  :func:`dispatch_invariants` -- the measurable regression checker: at most
  one effect per idempotency key, byte-stable receipts, no receipt without an
  effect.  The regression test proves the ungated current candidate violates
  these invariants (re-executed effect, overwritten receipt) while the gated
  path stays clean.

Verdicts carried by receipts: ``applied`` (effect committed once, stable
receipt).  Every refusal is recorded once as a deterministic negative receipt
(``rejected`` for the schema boundary, ``quarantined`` for a collision,
``failed`` for an M04 effect that never became durable) without touching the
M04 target or the effect ledger; a simulated crash records nothing at all, only
the durable checkpoint.

Acceptance mapping
------------------
* A1 nominal -- a duplicate idempotency key after restart returns the original
  receipt and does not re-execute side effects (PRODUCT:F07).
* A2 nominal -- the schema boundary rejects missing or extra fields before M04
  acceptance and records a deterministic negative receipt (PRODUCT:F07).
* A3 nominal (regression) -- the ungated current candidate re-executes or
  overwrites on a duplicate key while the gated path preserves the original
  receipt (PRODUCT:F08).
* N1 negative -- a colliding idempotency key with a different payload is
  rejected and quarantined, never overwriting the prior receipt (PRODUCT:F08).
* N2 negative -- a crash between M03 dispatch and M04 commit leaves no partial
  acceptance and resumes from the last durable checkpoint (PRODUCT:F07).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re

__all__ = [
    "GATE_VERSION",
    "SCOPE",
    "TOOL_CALL_FIELDS",
    "ARGUMENTS_FIELDS",
    "EFFECT_FIELDS",
    "EFFECT_OPS",
    "EFFECTS_PER_CALL_MAX",
    "CRASH_POINTS",
    "GateRefusal",
    "SchemaRefusal",
    "SchemaRejected",
    "MalformedArguments",
    "PayloadCollision",
    "EffectFailed",
    "TargetError",
    "SimulatedCrash",
    "canonical_json",
    "sha256_hex",
    "call_sha256",
    "make_receipt",
    "make_negative_receipt",
    "validate_tool_call",
    "GateStore",
    "M04Target",
    "ScopedToolIdempotencyGate",
    "UngatedDispatcher",
    "trace_from_store",
    "trace_from_ungated",
    "dispatch_invariants",
]

GATE_VERSION = "v27.m03.m04.scoped-tool-schema-idempotency.v1"
SCOPE = "M03->M04"
TOOL_CALL_FIELDS = ("scope", "tool", "arguments", "idempotency_key", "epoch")
ARGUMENTS_FIELDS = ("effects",)
EFFECT_FIELDS = ("op", "key", "value")
EFFECT_OPS = ("set", "remove")
EFFECTS_PER_CALL_MAX = 16
# Where :class:`ScopedToolIdempotencyGate` may simulate a process death.
CRASH_POINTS = ("after_dispatch", "during_apply", "before_receipt")

# chat.py valid_id: [a-f0-9]{32} -- the idempotency key reuses the caller shape.
_KEY_RE = re.compile(r"[a-f0-9]{32}")
_TOOL_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MAX_EFFECT_KEY_LEN = 128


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


def call_sha256(call):
    """Canonical fingerprint of a tool call, or ``None`` if it has no one."""
    if type(call) is not dict:
        return None
    try:
        return sha256_hex(canonical_json(call))
    except (TypeError, ValueError):
        return None


def _key_of(call):
    if type(call) is not dict:
        return None
    key = call.get("idempotency_key")
    return key if type(key) is str else None


# --------------------------------------------------------------------------- #
# Fail-closed refusals
# --------------------------------------------------------------------------- #
class GateRefusal(Exception):
    """Base refusal.  ``receipt`` holds the recorded deterministic negative receipt."""

    code = "GATE_REFUSAL"
    status = "rejected"

    def __init__(self, message="", receipt=None):
        super().__init__(message)
        self.receipt = receipt


class SchemaRefusal(GateRefusal):
    """The tool call does not match the exact M03 -> M04 schema boundary."""

    code = "SCHEMA_INVALID"
    status = "rejected"


class SchemaRejected(SchemaRefusal):
    """Required tool field missing/extra, bad scope, tool, key or epoch shape."""

    code = "SCHEMA_INVALID"
    status = "rejected"


class MalformedArguments(SchemaRefusal):
    """The tool ``arguments`` payload does not match the M04 schema."""

    code = "ARGUMENTS_MALFORMED"
    status = "rejected"


class PayloadCollision(GateRefusal):
    """Idempotency key rebound to a different payload: quarantined, never absorbed."""

    code = "IDEMPOTENCY_COLLISION"
    status = "quarantined"


class EffectFailed(GateRefusal):
    """The M04 effect failed before its durable commit; no acceptance was recorded."""

    code = "EFFECT_FAILED"
    status = "failed"


class TargetError(Exception):
    """Simulated M04-side refusal raised before any durable effect."""


class SimulatedCrash(RuntimeError):
    """Process death between M03 dispatch and M04 commit (DEV fixture)."""


# --------------------------------------------------------------------------- #
# Receipts (deterministic, content-addressed)
# --------------------------------------------------------------------------- #
def make_receipt(key, call, result):
    """Build the applied receipt for ``call``; depends only on its inputs."""
    fingerprint = call_sha256(call)
    receipt = {
        "schema": GATE_VERSION,
        "kind": "applied",
        "status": "applied",
        "scope": SCOPE,
        "tool": call["tool"],
        "epoch": call["epoch"],
        "idempotency_key": key,
        "call_sha256": fingerprint,
        "effect_id": "eff-" + sha256_hex(key + ":" + fingerprint)[:16],
        "result": copy.deepcopy(result),
    }
    receipt["receipt_sha256"] = sha256_hex(canonical_json(receipt))
    return receipt


def make_negative_receipt(code, status, message, key=None, call_sha=None):
    """Build a negative receipt that carries no time, counter or randomness."""
    receipt = {
        "schema": GATE_VERSION,
        "kind": "negative",
        "status": status,
        "code": code,
        "message": message,
        "scope": SCOPE,
        "idempotency_key": key,
        "call_sha256": call_sha,
    }
    receipt["receipt_sha256"] = sha256_hex(canonical_json(receipt))
    return receipt


# --------------------------------------------------------------------------- #
# Schema boundary (side-effect free)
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
        extra_fields = sorted(set(effect) - set(EFFECT_FIELDS), key=str)
        if missing or extra_fields:
            raise MalformedArguments(
                f"effect #{index} fields differ from {list(EFFECT_FIELDS)!r} "
                f"(missing={missing!r}, extra={extra_fields!r})"
            )
        if type(effect["op"]) is not str or effect["op"] not in EFFECT_OPS:
            raise MalformedArguments(
                f"effect #{index} op must be one of {list(EFFECT_OPS)!r}"
            )
        key = effect["key"]
        if type(key) is not str or not key or len(key.encode()) > _MAX_EFFECT_KEY_LEN:
            raise MalformedArguments(
                f"effect #{index} key must be a non-empty string of at most "
                f"{_MAX_EFFECT_KEY_LEN} bytes"
            )
        try:
            decoded = json.loads(canonical_json(effect["value"]))
        except (TypeError, ValueError) as exc:
            raise MalformedArguments(
                f"effect #{index} value is not JSON-serializable"
            ) from exc
        if decoded != effect["value"]:
            # e.g. non-string dict keys or a non-round-trippable container.
            raise MalformedArguments(
                f"effect #{index} value does not survive canonical JSON round-trip"
            )
    return arguments


def validate_tool_call(call):
    """Exact schema boundary; raises :class:`SchemaRefusal`.

    Validation is total and side-effect free: it never reads the ledger and
    never touches the M04 target, so a refusal cannot accept or mutate
    anything.  The check order is fixed (type -> missing/extra -> scope ->
    tool -> key -> epoch -> arguments), which keeps every refusal message, and
    therefore every negative receipt, deterministic.
    """
    if type(call) is not dict:
        raise SchemaRejected("tool call must be a JSON object")
    missing = [f for f in TOOL_CALL_FIELDS if f not in call]
    extra = sorted(set(call) - set(TOOL_CALL_FIELDS), key=str)
    if missing or extra:
        raise SchemaRejected(
            f"tool fields differ from {list(TOOL_CALL_FIELDS)!r} "
            f"(missing={missing!r}, extra={extra!r})"
        )
    if call["scope"] != SCOPE:
        raise SchemaRejected(f"scope must be {SCOPE!r}")
    if type(call["tool"]) is not str or not _TOOL_RE.fullmatch(call["tool"]):
        raise SchemaRejected("tool must match [a-z][a-z0-9_]{0,63}")
    if type(call["idempotency_key"]) is not str or not _KEY_RE.fullmatch(
        call["idempotency_key"]
    ):
        raise SchemaRejected("idempotency_key must match [a-f0-9]{32}")
    epoch = call["epoch"]
    if type(epoch) is not int or epoch < 0:
        # type(...) is not int deliberately rejects bool epochs.
        raise SchemaRejected("epoch must be a non-negative int")
    _validate_arguments(call["arguments"])
    return call


# --------------------------------------------------------------------------- #
# Durable state (restart-transparent)
# --------------------------------------------------------------------------- #
class GateStore:
    """Durable M03/M04 boundary ledger: receipts, effects, negatives, quarantine.

    ``snapshot`` / ``from_snapshot`` expose exactly the durable part: a
    "restart" keeps every acceptance, every refusal, every quarantine record
    and every dispatch checkpoint.
    """

    def __init__(self, receipts=None, effects=None, negative_receipts=None,
                 quarantine=None, checkpoints=None):
        self.receipts = dict(receipts or {})
        self.effects = dict(effects or {})
        self.negative_receipts = list(negative_receipts or [])
        self.quarantine = list(quarantine or [])
        self.checkpoints = dict(checkpoints or {})

    def snapshot(self):
        return {
            "receipts": copy.deepcopy(self.receipts),
            "effects": copy.deepcopy(self.effects),
            "negative_receipts": copy.deepcopy(self.negative_receipts),
            "quarantine": copy.deepcopy(self.quarantine),
            "checkpoints": copy.deepcopy(self.checkpoints),
        }

    @classmethod
    def from_snapshot(cls, snapshot):
        return cls(
            receipts=copy.deepcopy(snapshot.get("receipts")),
            effects=copy.deepcopy(snapshot.get("effects")),
            negative_receipts=copy.deepcopy(snapshot.get("negative_receipts")),
            quarantine=copy.deepcopy(snapshot.get("quarantine")),
            checkpoints=copy.deepcopy(snapshot.get("checkpoints")),
        )


class M04Target:
    """Durable in-memory M04 commit surface (DEV fixture, no I/O).

    ``apply`` stages the operations and commits them in a single step: ``state``
    and ``effect_log`` change together or not at all.  ``crash=True`` raises
    :class:`SimulatedCrash` *after* staging and *before* the durable commit,
    modelling a process death between M03 dispatch and M04 commit; the staged
    work is lost with the process, so the durable snapshot still shows the
    pre-effect state.  ``snapshot`` / ``from_snapshot`` only carry the durable
    part (``state`` + ``effect_log``); ``apply_count`` is volatile
    observability of every invocation, crashed ones included.
    """

    def __init__(self, state=None, *, fail=False):
        self.state = copy.deepcopy(dict(state)) if state else {}
        self.effect_log = []
        self.fail = fail
        self.apply_count = 0

    def snapshot(self):
        return {
            "state": copy.deepcopy(self.state),
            "effect_log": copy.deepcopy(self.effect_log),
        }

    @classmethod
    def from_snapshot(cls, snapshot):
        target = cls(state=snapshot.get("state"))
        target.effect_log = copy.deepcopy(snapshot.get("effect_log"))
        return target

    def effect_record(self, fingerprint):
        for record in self.effect_log:
            if record["fingerprint"] == fingerprint:
                return record
        return None

    def result_for(self, call):
        """Rebuild the exact apply() result from the durable effect record."""
        record = self.effect_record(call_sha256(call))
        if record is None:
            raise KeyError("no committed M04 effect for this tool call")
        return copy.deepcopy(record["result"])

    def apply(self, call, *, crash=False):
        """Stage then commit the scoped operations exactly once per call."""
        self.apply_count += 1
        if self.fail:
            raise TargetError("M04 target refused the effect")
        fingerprint = call_sha256(call)
        operations = call["arguments"]["effects"]
        staged = copy.deepcopy(self.state)
        for operation in operations:
            if operation["op"] == "set":
                staged[operation["key"]] = copy.deepcopy(operation["value"])
            else:  # remove
                staged.pop(operation["key"], None)
        if crash:
            raise SimulatedCrash(
                "simulated crash: M04 operations staged but not committed"
            )
        result = {
            "operations": len(operations),
            "keys": sorted(staged),
            "state_sha256": sha256_hex(canonical_json(staged)),
        }
        record = {
            "fingerprint": fingerprint,
            "effect_id": "m04-" + sha256_hex(fingerprint)[:16],
            "operations": len(operations),
            "result": copy.deepcopy(result),
        }
        self.state = staged
        self.effect_log.append(record)
        return copy.deepcopy(result)


# --------------------------------------------------------------------------- #
# The M03 -> M04 schema + idempotency gate
# --------------------------------------------------------------------------- #
class ScopedToolIdempotencyGate:
    """Exact schema boundary, duplicate-key replay and collision quarantine.

    ``dispatch`` is the only entry point:

    1. :func:`validate_tool_call` -- a missing/extra field never reaches M04;
    2. a stored receipt for the same key + payload is replayed byte-identically
       with **no** M04 invocation, a different payload is quarantined;
    3. a durable ``phase="dispatched"`` checkpoint is written first, then the
       M04 effect runs, then receipt + effect ledger + checkpoint phase are
       committed in one transition;
    4. after a crash the next dispatch of the same call resumes from that
       checkpoint -- the effect is applied only if it was not already durable.

    ``crash_at`` (DEV fixture only) injects a one-shot :class:`SimulatedCrash`
    at ``after_dispatch``, ``during_apply`` or ``before_receipt``; a crash
    records no acceptance and no refusal, only the durable checkpoint.
    """

    def __init__(self, store, target, *, crash_at=None):
        if crash_at is not None and crash_at not in CRASH_POINTS:
            raise ValueError(f"crash_at must be one of {CRASH_POINTS!r} or None")
        self.store = store
        self.target = target
        self.crash_at = crash_at
        self._crash_fired = False

    # -- crash injection (one-shot) ----------------------------------------- #
    def _consume_crash(self, point):
        if self.crash_at == point and not self._crash_fired:
            self._crash_fired = True
            self.crash_at = None
            return True
        return False

    def _fire(self, point):
        if self._consume_crash(point):
            raise SimulatedCrash(f"simulated crash at {point}")

    # -- durable refusal recording ----------------------------------------- #
    def _record_negative(self, exc, call):
        """Record one deterministic negative receipt; identical refusals dedupe."""
        receipt = make_negative_receipt(
            exc.code, type(exc).status, str(exc), _key_of(call), call_sha256(call)
        )
        for existing in self.store.negative_receipts:
            if existing == receipt:
                exc.receipt = existing
                return existing
        self.store.negative_receipts.append(receipt)
        exc.receipt = receipt
        return receipt

    def _quarantine(self, key, stored_sha, incoming_sha, call):
        """Record the collision once and refuse it without touching the receipt."""
        record = {
            "schema": GATE_VERSION,
            "kind": "quarantine",
            "status": "quarantined",
            "code": PayloadCollision.code,
            "scope": SCOPE,
            "idempotency_key": key,
            "stored_call_sha256": stored_sha,
            "incoming_call_sha256": incoming_sha,
        }
        record["record_sha256"] = sha256_hex(canonical_json(record))
        if not any(
            entry.get("record_sha256") == record["record_sha256"]
            for entry in self.store.quarantine
        ):
            self.store.quarantine.append(record)
        exc = PayloadCollision(
            f"idempotency key {key} is bound to call {stored_sha}; a different "
            f"payload {incoming_sha} is quarantined and the prior receipt is preserved"
        )
        self._record_negative(exc, call)
        raise exc

    # -- dispatch ------------------------------------------------------------ #
    def dispatch(self, call):
        """Validate, replay-or-execute and commit; fail closed on every refusal."""
        try:
            return self._dispatch(call)
        except SimulatedCrash:
            # Fail closed: a crash records neither an acceptance nor a refusal.
            raise
        except GateRefusal as exc:
            if getattr(exc, "receipt", None) is None:
                self._record_negative(exc, call)
            raise

    def _dispatch(self, call):
        # 1. schema boundary -- before any M04 acceptance.
        validate_tool_call(call)
        key = call["idempotency_key"]
        fingerprint = call_sha256(call)

        # 2. duplicate idempotency key: replay the original receipt, or quarantine.
        stored = self.store.receipts.get(key)
        if stored is not None:
            if stored.get("call_sha256") == fingerprint:
                return copy.deepcopy(stored)
            self._quarantine(key, stored.get("call_sha256"), fingerprint, call)

        checkpoint = self.store.checkpoints.get(key)
        if checkpoint is not None and checkpoint.get("call_sha256") != fingerprint:
            # A crash left an in-flight dispatch bound to a different payload.
            self._quarantine(key, checkpoint.get("call_sha256"), fingerprint, call)

        # 3. durable dispatch checkpoint (phase "dispatched") -- written first,
        #    so a crash between here and the receipt commit resumes from it.
        self.store.checkpoints[key] = {
            "schema": GATE_VERSION,
            "kind": "checkpoint",
            "scope": SCOPE,
            "idempotency_key": key,
            "call": copy.deepcopy(call),
            "call_sha256": fingerprint,
            "phase": "dispatched",
        }
        self._fire("after_dispatch")

        # 4. M04 effect -- only if this call has no durable effect yet.
        if self.target.effect_record(fingerprint) is not None:
            result = self.target.result_for(call)
        else:
            crash = self._consume_crash("during_apply")
            try:
                result = self.target.apply(call, crash=crash)
            except SimulatedCrash:
                raise
            except TargetError as exc:
                raise EffectFailed(
                    f"M04 effect failed before its durable commit ({type(exc).__name__})"
                ) from exc

        self._fire("before_receipt")

        # 5. commit receipt + effect ledger + checkpoint phase in one transition.
        receipt = make_receipt(key, call, result)
        self.store.effects[key] = {
            "key": key,
            "effect_id": receipt["effect_id"],
            "call_sha256": fingerprint,
        }
        self.store.receipts[key] = receipt
        self.store.checkpoints[key]["phase"] = "committed"
        self.store.checkpoints[key]["effect_id"] = receipt["effect_id"]
        return copy.deepcopy(receipt)


# --------------------------------------------------------------------------- #
# Regression baseline: the current (ungated) candidate
# --------------------------------------------------------------------------- #
class UngatedDispatcher:
    """The current candidate's naive M03 -> M04 path, for regression only.

    It performs no schema boundary check (anything shaped like a tool call is
    forwarded to the M04 target) and keeps no idempotency ledger: a duplicate
    idempotency key **re-executes** the side effect and **overwrites** the
    previously stored receipt.  The naive receipt carries a per-dispatch
    ``sequence`` (what a real caller would carry as a timestamp or request id),
    which is what makes the overwrite observable: the first receipt is lost.
    It exists so :func:`dispatch_invariants` can demonstrate the difference
    against :class:`ScopedToolIdempotencyGate`; it is never a supported path.
    """

    def __init__(self, target):
        self.target = target
        self.receipts = {}
        self.effect_log = []
        self.history = []
        self._sequence = 0

    def dispatch(self, call):
        self._sequence += 1
        key = _key_of(call)
        result = self.target.apply(call)
        receipt = {
            "schema": "ungated-current-candidate",
            "kind": "applied",
            "status": "applied",
            "scope": call.get("scope") if type(call) is dict else None,
            "idempotency_key": key,
            "call_sha256": call_sha256(call),
            "sequence": self._sequence,
            "result": copy.deepcopy(result),
        }
        receipt["receipt_sha256"] = sha256_hex(canonical_json(receipt))
        if key is not None:
            self.effect_log.append(
                {
                    "idempotency_key": key,
                    "effect_id": f"ungated-eff-{self._sequence}",
                }
            )
            self.receipts[key] = receipt  # overwrite: the first receipt is lost
        self.history.append(receipt)
        return copy.deepcopy(receipt)


# --------------------------------------------------------------------------- #
# Measurable regression checker
# --------------------------------------------------------------------------- #
def trace_from_store(store):
    """Flatten a durable :class:`GateStore` into an observable dispatch trace."""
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


def trace_from_ungated(dispatcher):
    """Flatten the regression baseline's execution history into a trace."""
    events = []
    for record in dispatcher.effect_log:
        events.append(
            {
                "event": "effect",
                "idempotency_key": record["idempotency_key"],
                "effect_id": record["effect_id"],
            }
        )
    for receipt in dispatcher.history:
        events.append(
            {
                "event": "receipt",
                "idempotency_key": receipt["idempotency_key"],
                "receipt_sha256": receipt["receipt_sha256"],
                "status": receipt["status"],
            }
        )
    return events


def dispatch_invariants(trace):
    """Return the violations of the exactly-once / stable-receipt contract.

    Invariants, per idempotency key: at most one effect execution (no
    duplicated side effect across restarts or retries), one byte-stable
    receipt hash (a replay cannot mint a different receipt, an overwrite
    cannot lose one), and no receipt without a recorded effect.  An empty
    list means the trace is contract-clean.
    """
    violations = []
    effect_counts = {}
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
            effect_counts[key] = effect_counts.get(key, 0) + 1
            effect_ids.setdefault(key, set()).add(event.get("effect_id"))
        else:
            receipt_hashes.setdefault(key, set()).add(event.get("receipt_sha256"))
    for key in sorted(effect_counts, key=str):
        if effect_counts[key] > 1:
            violations.append(f"duplicate-side-effect:{key}")
        if len(effect_ids[key]) > 1:
            violations.append(f"reissued-effect-id:{key}")
    for key in sorted(receipt_hashes, key=str):
        if len(receipt_hashes[key]) > 1:
            violations.append(f"unstable-receipt:{key}")
        if key not in effect_counts:
            violations.append(f"receipt-without-effect:{key}")
    return violations
