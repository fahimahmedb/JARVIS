"""Cockpit rollback safety and schema boundary recovery gate (M05 / F05).

Stdlib-only, pure in-memory engine (plus an optional caller-owned checkpoint
dict that is JSON-safe).  No network, no subprocess, no production mutation, no
secrets: every effect stays inside the gate object the caller constructs.

Nominal scope (SFD V27-AI-M05-M05-COCKPIT-ROLLBACK-SCHEM-bab408a9):

* A cockpit caller applies a **partial update** (:meth:`CockpitRollbackGate.dispatch`):
  only the keys present in the patch change, every other state key is preserved
  deep-equal, and the operation produces exactly one receipt.
* Triggering a rollback (:meth:`CockpitRollbackGate.rollback`) restores the
  prior state byte-for-byte and yields **exactly one rollback receipt** per
  operation; replaying that rollback returns the same receipt instead of a
  duplicate.
* A **restart during rollback** is modelled by :meth:`begin_rollback` writing a
  checkpoint, the caller "crashing", then a new gate being rebuilt through
  :meth:`CockpitRollbackGate.restore` and calling :meth:`resume_rollback`:
  the resume finishes the reversal exactly once, a repeated resume is a no-op,
  replaying the dispatched ``op_id`` does not re-apply the mutation, and
  ``regression_count`` stays ``0``.
* A rollback that cannot restore (hook raises, returns a non-dict, or returns
  anything other than the expected prior state) leaves
  ``QUARANTINE_MARKER`` set; every subsequent :meth:`dispatch` raises
  :class:`RollbackQuarantined` until the caller explicitly recovers.

Negative scope (refused before any state mutation):

* A payload that violates the schema boundary -- unknown key, wrong type,
  out-of-range value, disallowed choice, oversized/empty payload, non-mapping
  payload -- raises :class:`SchemaBoundaryViolation`.  Validation happens
  *before* the first byte of state is touched: the state, the receipt ledger
  and the operation index are provably unchanged after the refusal, and no
  ``op_id`` is consumed.

Safety contract: pure stdlib, no I/O performed by this module.  The checkpoint
produced by :meth:`begin_rollback` is a plain JSON-compatible dict so a caller
may persist it anywhere it already has the right to write; persistence itself
is the caller's concern.  This candidate makes no product/native qualification
claim (DEV candidate only).

References: PRODUCT:F05.
"""
from __future__ import annotations

import copy
from typing import Any, Callable, Mapping, Sequence

__all__ = [
    "SCHEMA_ID",
    "SOURCE_REFS",
    "QUARANTINE_MARKER",
    "COCKPIT_SCHEMA",
    "SchemaBoundaryViolation",
    "RollbackQuarantined",
    "RollbackUnavailable",
    "check_schema_boundary",
    "CockpitRollbackGate",
]

SCHEMA_ID = "jarvis.v27_m05_cockpit_rollback_schema_boundary_gate/1"
SOURCE_REFS = ("PRODUCT:F05",)

#: Marker left in the gate when a rollback could not restore prior state.
QUARANTINE_MARKER = "cockpit_quarantine"

#: Default ceiling on how many keys a single cockpit patch may carry.
DEFAULT_MAX_KEYS = 8

_MISSING = object()

STATUS_APPLIED = "applied"
STATUS_ROLLED_BACK = "rolled_back"
STATUS_ROLLBACK_FAILED = "rollback_failed"
STATUS_ROLLBACK_IN_PROGRESS = "rollback_in_progress"

PHASE_IN_PROGRESS = "rollback_in_progress"
PHASE_COMPLETED = "rollback_completed"
PHASE_FAILED = "rollback_failed"

_ALLOWED_FIELD_TYPES = ("any", "int", "float", "str", "bool", "dict", "list")


class SchemaBoundaryViolation(Exception):
    """Raised when a cockpit payload falls outside the declared schema boundary.

    ``violations`` carries one human-readable reason per broken rule so tests
    and callers can assert precisely which boundary was crossed.
    """

    def __init__(self, violations: "str | Sequence[str]"):
        if isinstance(violations, str):
            violations = [violations]
        self.violations: list[str] = list(violations)
        super().__init__("; ".join(self.violations))


class RollbackQuarantined(Exception):
    """Raised when cockpit dispatch is blocked by a quarantine marker."""


class RollbackUnavailable(Exception):
    """Raised when a rollback/resume is requested without the needed history."""


def _type_ok(kind: str, value: Any) -> bool:
    """Structural type check; ``bool`` never satisfies ``int``/``float``."""
    if kind == "any":
        return True
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "str":
        return isinstance(value, str)
    if kind == "dict":
        return isinstance(value, dict)
    if kind == "list":
        return isinstance(value, list)
    return False


def _check_field(name: str, spec: Mapping[str, Any], value: Any, out: list[str]) -> None:
    """Append every rule violation of ``value`` against ``spec`` to ``out``."""
    kind = spec.get("type", "any")
    if kind not in _ALLOWED_FIELD_TYPES:
        out.append(f"{name}: unsupported schema type {kind!r}")
        return
    if not _type_ok(kind, value):
        out.append(f"{name}: expected {kind}, got {type(value).__name__}")
        return
    if kind in ("int", "float"):
        if "min" in spec and value < spec["min"]:
            out.append(f"{name}: {value!r} below minimum {spec['min']!r}")
        if "max" in spec and value > spec["max"]:
            out.append(f"{name}: {value!r} above maximum {spec['max']!r}")
    if kind in ("str", "dict", "list"):
        size = len(value)
        if "min_len" in spec and size < spec["min_len"]:
            out.append(f"{name}: length {size} below minimum {spec['min_len']!r}")
        if "max_len" in spec and size > spec["max_len"]:
            out.append(f"{name}: length {size} above maximum {spec['max_len']!r}")
    if "choices" in spec and value not in spec["choices"]:
        out.append(f"{name}: {value!r} not in allowed choices {tuple(spec['choices'])!r}")


def check_schema_boundary(
    schema: Mapping[str, Any],
    payload: Any,
    *,
    where: str = "payload",
) -> None:
    """Validate ``payload`` against the declared cockpit schema boundary.

    Raises :class:`SchemaBoundaryViolation` listing *all* broken rules; returns
    ``None`` when the payload is admissible.  This function performs no state
    mutation of its own, which is what lets :meth:`CockpitRollbackGate.dispatch`
    refuse a bad payload before touching state.
    """
    if not isinstance(schema, Mapping) or not isinstance(schema.get("fields"), Mapping):
        raise ValueError("schema must declare a 'fields' mapping")
    fields: Mapping[str, Any] = schema["fields"]
    if not isinstance(payload, Mapping):
        raise SchemaBoundaryViolation(
            f"{where} must be a mapping of cockpit field names, "
            f"got {type(payload).__name__}"
        )
    violations: list[str] = []
    if not payload:
        violations.append(f"{where} must carry at least one cockpit field")
    max_keys = schema.get("max_keys", DEFAULT_MAX_KEYS)
    if isinstance(max_keys, int) and max_keys > 0 and len(payload) > max_keys:
        violations.append(
            f"{where} carries {len(payload)} keys, above the boundary of {max_keys}"
        )
    if schema.get("additional", False) is False:
        for key in payload:
            if not isinstance(key, str):
                violations.append(f"{where} key {key!r} is not a string")
            elif key not in fields:
                violations.append(f"{where} key {key!r} is outside the schema boundary")
    for key, value in payload.items():
        spec = fields.get(key)
        if spec is None:
            continue
        if not isinstance(spec, Mapping):
            raise ValueError(f"schema field {key!r} must declare a mapping spec")
        _check_field(key, spec, value, violations)
    if violations:
        raise SchemaBoundaryViolation(violations)


#: Reference cockpit schema for the F05 flight/cockpit subset.  Tests and
#: callers may pass any mapping with the same shape instead.
COCKPIT_SCHEMA: dict[str, Any] = {
    "fields": {
        "throttle": {"type": "int", "min": 0, "max": 100},
        "ratio": {"type": "float", "min": 0.0, "max": 1.0},
        "mode": {"type": "str", "choices": ("auto", "manual", "hold")},
        "label": {"type": "str", "min_len": 1, "max_len": 32},
        "armed": {"type": "bool"},
        "flags": {"type": "dict", "max_len": 8},
        "waypoints": {"type": "list", "max_len": 16},
    },
    "additional": False,
    "max_keys": DEFAULT_MAX_KEYS,
}


class CockpitRollbackGate:
    """Schema-checked partial updates with checkpointed, idempotent rollback.

    Lifecycle::

        gate = CockpitRollbackGate(COCKPIT_SCHEMA, initial_state)
        receipt = gate.dispatch({"throttle": 70}, op_id="op-1")   # partial update
        gate.begin_rollback("op-1", reason="caller abort")        # checkpoint
        # ... caller crashes here; restart: gate = CockpitRollbackGate.restore(...)
        receipt = gate.resume_rollback()                          # finishes once

    ``regression_count`` counts *anomalies observed while restoring*: a live
    state that no longer matches the checkpoint, or a restore that failed.  It
    stays ``0`` for a clean resume, which is what the SFD asks to prove.
    ``op_id`` is a caller idempotency key: replaying the same ``op_id`` never
    mutates state twice and never appends a second receipt.
    """

    def __init__(
        self,
        schema: Mapping[str, Any],
        initial_state: Mapping[str, Any] | None = None,
        *,
        rollback_hook: Callable[[dict], Any] | None = None,
    ):
        if not isinstance(schema, Mapping) or not isinstance(schema.get("fields"), Mapping):
            raise ValueError("schema must declare a 'fields' mapping")
        if initial_state is None:
            initial_state = {}
        if not isinstance(initial_state, Mapping):
            raise ValueError("initial state must be a mapping")
        self._schema = copy.deepcopy(dict(schema))
        self._rollback_hook: Callable[[dict], Any] = rollback_hook or (
            lambda state: copy.deepcopy(state)
        )
        self.state: dict[str, Any] = copy.deepcopy(dict(initial_state))
        self.receipts: list[dict[str, Any]] = []
        self.quarantine: str | None = None
        self.regression_count: int = 0
        self.checkpoint: dict[str, Any] | None = None
        self._op_index: dict[str, dict[str, Any]] = {}
        self._prior_states: dict[str, dict[str, Any]] = {}
        self._rolled_back: set[str] = set()
        self._last_op: str | None = None
        self._counter: int = 0

    # ---- restart support -------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """JSON-safe picture of the gate, checkpoint included."""
        snap: dict[str, Any] = {
            "schema_id": SCHEMA_ID,
            "state": copy.deepcopy(self.state),
            "receipts": copy.deepcopy(self.receipts),
            "op_index": copy.deepcopy(self._op_index),
            "prior_states": copy.deepcopy(self._prior_states),
            "rolled_back": sorted(self._rolled_back),
            "last_op": self._last_op,
            "counter": self._counter,
            "quarantine": self.quarantine,
            "regression_count": self.regression_count,
            "checkpoint": copy.deepcopy(self.checkpoint),
        }
        return snap

    @classmethod
    def restore(
        cls,
        schema: Mapping[str, Any],
        snap: Mapping[str, Any],
        *,
        rollback_hook: Callable[[dict], Any] | None = None,
    ) -> "CockpitRollbackGate":
        """Rebuild a gate from a snapshot **or** from a rollback checkpoint.

        A checkpoint written by :meth:`begin_rollback` is a superset snapshot,
        so persisting it (e.g. as JSON) and passing it here reproduces the gate
        mid-rollback; the next :meth:`resume_rollback` finishes the reversal.
        """
        if not isinstance(snap, Mapping):
            raise ValueError("snapshot must be a mapping")
        gate = cls(schema, snap.get("state") or {}, rollback_hook=rollback_hook)
        gate.receipts = copy.deepcopy(snap.get("receipts") or [])
        gate._op_index = copy.deepcopy(snap.get("op_index") or {})
        gate._prior_states = copy.deepcopy(snap.get("prior_states") or {})
        gate._rolled_back = set(snap.get("rolled_back") or ())
        gate._last_op = snap.get("last_op")
        gate._counter = int(snap.get("counter") or 0)
        gate.quarantine = snap.get("quarantine")
        gate.regression_count = int(snap.get("regression_count") or 0)
        # a bare rollback checkpoint is itself a full snapshot and wins over
        # any nested predecessor embedded by snapshot()
        if snap.get("phase") in (PHASE_IN_PROGRESS, PHASE_COMPLETED, PHASE_FAILED):
            checkpoint = dict(snap)
        else:
            checkpoint = snap.get("checkpoint")
        gate.checkpoint = copy.deepcopy(checkpoint)
        # Defensive: a FAILED rollback checkpoint always implies the
        # quarantine, even when restoring a legacy/partial payload that only
        # carries phase/receipt.  Losing the marker here would let dispatch()
        # through after a restart, breaking the blocking contract.
        if gate.checkpoint is not None and gate.checkpoint.get("phase") == PHASE_FAILED:
            if gate.quarantine is None:
                gate.quarantine = gate.checkpoint.get("quarantine") or QUARANTINE_MARKER
            if not gate.regression_count:
                gate.regression_count = int(
                    gate.checkpoint.get("regression_count") or 1
                )
            ck_receipt = gate.checkpoint.get("receipt")
            if ck_receipt and not any(
                r.get("op_id") == ck_receipt.get("op_id")
                and r.get("status") == ck_receipt.get("status")
                and r.get("error") == ck_receipt.get("error")
                for r in gate.receipts
            ):
                gate.receipts.append(copy.deepcopy(ck_receipt))
        return gate

    # ---- dispatch --------------------------------------------------------
    def dispatch(self, patch: Mapping[str, Any], op_id: str | None = None) -> dict[str, Any]:
        """Apply a schema-valid partial update atomically.

        Order of guarantees: quarantine block, then schema-boundary validation,
        then idempotency replay, and only then mutation.  A refusal raises
        without changing ``state``, ``receipts`` or the operation index.
        """
        if self.quarantine is not None:
            raise RollbackQuarantined(
                f"cockpit dispatch blocked: {self.quarantine} marker present"
            )
        check_schema_boundary(self._schema, patch)
        if op_id is None:
            self._counter += 1
            op_id = f"auto-{self._counter}"
        elif not isinstance(op_id, str) or not op_id:
            raise SchemaBoundaryViolation("op_id must be a non-empty string")
        if op_id in self._op_index:
            replay = copy.deepcopy(self._op_index[op_id])
            replay["replayed"] = True
            return replay
        prior = copy.deepcopy(self.state)
        merged = copy.deepcopy(prior)
        for key, value in patch.items():
            merged[key] = copy.deepcopy(value)
        self.state = merged
        receipt = {
            "schema_id": SCHEMA_ID,
            "op_id": op_id,
            "status": STATUS_APPLIED,
            "changed_keys": sorted(str(k) for k in patch),
            "prior_state": prior,
            "state": copy.deepcopy(merged),
            "regression_count": self.regression_count,
            "quarantine": None,
        }
        self.receipts.append(receipt)
        self._op_index[op_id] = receipt
        self._prior_states[op_id] = prior
        self._last_op = op_id
        return copy.deepcopy(receipt)

    # ---- rollback --------------------------------------------------------
    def _rollback_receipts(self, op_id: str) -> list[dict[str, Any]]:
        return [
            r
            for r in self.receipts
            if r.get("op_id") == op_id
            and r.get("status") in (STATUS_ROLLED_BACK, STATUS_ROLLBACK_FAILED)
        ]

    def rollback_receipts(self, op_id: str) -> list[dict[str, Any]]:
        """Rollback receipts recorded for ``op_id`` (0 or 1, never duplicates)."""
        return copy.deepcopy(self._rollback_receipts(op_id))

    def _fail_rollback(self, op_id: str, error: str, prior: dict) -> dict[str, Any]:
        """Mark quarantine and record the single failed-rollback receipt."""
        self.quarantine = QUARANTINE_MARKER
        self.regression_count += 1
        receipt = {
            "schema_id": SCHEMA_ID,
            "op_id": op_id,
            "status": STATUS_ROLLBACK_FAILED,
            "error": error,
            "expected_state": copy.deepcopy(prior),
            "state": copy.deepcopy(self.state),
            "regression_count": self.regression_count,
            "quarantine": QUARANTINE_MARKER,
        }
        self.receipts.append(receipt)
        if self.checkpoint is not None:
            # The checkpoint is the persisted restart payload: it must carry
            # the very same safety state as the live gate, otherwise a
            # restore() from it would rebuild a gate without the quarantine
            # marker and would accept dispatch() after a failed rollback.
            self.checkpoint["phase"] = PHASE_FAILED
            self.checkpoint["receipt"] = copy.deepcopy(receipt)
            self.checkpoint["quarantine"] = self.quarantine
            self.checkpoint["regression_count"] = self.regression_count
            self.checkpoint["receipts"] = copy.deepcopy(self.receipts)
            self.checkpoint["state"] = copy.deepcopy(self.state)
        return copy.deepcopy(receipt)

    def _complete_rollback(
        self,
        op_id: str,
        prior: dict[str, Any],
        reason: str,
        *,
        diverged: bool,
    ) -> dict[str, Any]:
        """Restore ``prior`` and record the one and only rollback receipt."""
        self.state = copy.deepcopy(prior)
        self._rolled_back.add(op_id)
        receipt = {
            "schema_id": SCHEMA_ID,
            "op_id": op_id,
            "status": STATUS_ROLLED_BACK,
            "restored_keys": sorted(str(k) for k in prior),
            "prior_state": copy.deepcopy(prior),
            "state": copy.deepcopy(self.state),
            "reason": reason,
            "diverged": diverged,
            "regression_count": self.regression_count,
            "quarantine": None,
        }
        self.receipts.append(receipt)
        return copy.deepcopy(receipt)

    def begin_rollback(self, op_id: str | None = None, reason: str = "") -> dict[str, Any]:
        """Write the restart checkpoint for a rollback *before* reversing state.

        The returned payload (and ``self.checkpoint``) is JSON-safe: persisting
        it and rebuilding the gate with :meth:`restore` is exactly the "restart
        during rollback" scenario the recovery gate must survive.
        """
        if self.quarantine is not None:
            raise RollbackQuarantined(
                f"rollback blocked: {self.quarantine} marker present"
            )
        if self.checkpoint is not None and self.checkpoint.get("phase") == PHASE_IN_PROGRESS:
            raise RollbackUnavailable("a rollback checkpoint is already open")
        op_id = op_id or self._last_op
        if op_id is None or op_id not in self._prior_states:
            raise RollbackUnavailable("no applied operation to roll back")
        if op_id in self._rolled_back:
            raise RollbackUnavailable(f"operation {op_id!r} was already rolled back")
        checkpoint = self.snapshot()
        checkpoint.update(
            {
                "phase": PHASE_IN_PROGRESS,
                "op_id": op_id,
                "prior_state": copy.deepcopy(self._prior_states[op_id]),
                "mutated_state": copy.deepcopy(self.state),
                "reason": reason,
                # one open checkpoint at a time: it supersedes any predecessor
                "checkpoint": None,
            }
        )
        self.checkpoint = checkpoint
        return copy.deepcopy(checkpoint)

    def resume_rollback(self) -> dict[str, Any]:
        """Finish a checkpointed rollback exactly once; idempotent afterwards.

        Clean resume restores the checkpointed prior state, appends one receipt
        and leaves ``regression_count`` at ``0``.  A live state that no longer
        matches the checkpoint (tampered/corrupt restart) or a failing restore
        hook bumps ``regression_count``; a failing restore also quarantines.
        """
        if self.quarantine is not None:
            raise RollbackQuarantined(
                f"rollback resume blocked: {self.quarantine} marker present"
            )
        ck = self.checkpoint
        if ck is None:
            raise RollbackUnavailable("no rollback checkpoint to resume")
        phase = ck.get("phase")
        if phase == PHASE_COMPLETED:
            return copy.deepcopy(ck["receipt"])
        if phase == PHASE_FAILED:
            if self.quarantine is None:
                # a failed checkpoint implies the marker: never report "None"
                self.quarantine = (
                    self.checkpoint.get("quarantine") or QUARANTINE_MARKER
                )
            raise RollbackQuarantined(
                f"rollback resume blocked: {self.quarantine} marker present"
            )
        if phase != PHASE_IN_PROGRESS:
            raise RollbackUnavailable(f"unknown checkpoint phase {phase!r}")
        op_id = ck["op_id"]
        prior = copy.deepcopy(ck["prior_state"])
        mutated = ck.get("mutated_state", {})
        diverged = self.state != mutated
        if diverged:
            self.regression_count += 1
        try:
            restored = self._rollback_hook(copy.deepcopy(prior))
            if not isinstance(restored, dict) or restored != prior:
                raise ValueError("rollback hook returned a divergent state")
        except Exception as exc:  # noqa: BLE001 - any hook failure quarantines
            return self._fail_rollback(op_id, str(exc), prior)
        self.state = copy.deepcopy(restored)
        receipt = self._complete_rollback(
            op_id, prior, str(ck.get("reason") or ""), diverged=diverged
        )
        ck["phase"] = PHASE_COMPLETED
        ck["receipt"] = copy.deepcopy(receipt)
        return receipt

    def rollback(self, op_id: str | None = None, reason: str = "") -> dict[str, Any]:
        """Reverse an applied update now (or finish an open checkpoint).

        Replaying a rollback that already completed returns the stored receipt
        without appending a second one, so an operation ever yields exactly one
        rollback receipt.  A failing restore hook quarantines the gate.
        """
        op_id = op_id or self._last_op
        if op_id is None or op_id not in self._prior_states:
            raise RollbackUnavailable("no applied operation to roll back")
        if self.checkpoint is not None and self.checkpoint.get("op_id") == op_id:
            if self.checkpoint.get("phase") == PHASE_IN_PROGRESS:
                return self.resume_rollback()
            if self.checkpoint.get("phase") == PHASE_COMPLETED:
                return copy.deepcopy(self.checkpoint["receipt"])
        if op_id in self._rolled_back:
            for receipt in self._rollback_receipts(op_id):
                if receipt["status"] == STATUS_ROLLED_BACK:
                    return copy.deepcopy(receipt)
            raise RollbackUnavailable(f"no rollback receipt for {op_id!r}")
        if self.quarantine is not None:
            raise RollbackQuarantined(
                f"rollback blocked: {self.quarantine} marker present"
            )
        prior = copy.deepcopy(self._prior_states[op_id])
        try:
            restored = self._rollback_hook(copy.deepcopy(prior))
            if not isinstance(restored, dict) or restored != prior:
                raise ValueError("rollback hook returned a divergent state")
        except Exception as exc:  # noqa: BLE001 - any hook failure quarantines
            return self._fail_rollback(op_id, str(exc), prior)
        self._complete_rollback(op_id, prior, reason, diverged=False)
        for receipt in self._rollback_receipts(op_id):
            if receipt["status"] == STATUS_ROLLED_BACK:
                return copy.deepcopy(receipt)
        raise RollbackUnavailable(f"rollback for {op_id!r} did not record a receipt")

    # ---- introspection ---------------------------------------------------
    @property
    def last_op(self) -> str | None:
        """``op_id`` of the most recent dispatch (or ``None``)."""
        return self._last_op

    @property
    def quarantined(self) -> bool:
        """Whether a quarantine marker blocks further cockpit dispatch."""
        return self.quarantine is not None
