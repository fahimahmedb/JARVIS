"""M05 cockpit restart: partial-commit rollback and stale replay gate (PRODUCT:F05, PRODUCT:F06).

Local, DEV-candidate-only contract for a cockpit action that is interrupted
**mid-commit** while the cockpit process restarts, plus the replay gate that
keeps a stale client from mutating the resumed cockpit state.

What this module states
-----------------------
* :class:`CockpitStateStore` -- the durable cockpit store contract (state,
  action journal, receipts, explicit-failure ledger, ``epoch``,
  ``last_sequence``).  In-memory stand-in for the integration targets named by
  the SFD (``deploy/cockpit/server.py``, ``deploy/cockpit/state_store.py``);
  those files are **absent** at base ``66f67dd6`` -- inspected read-only in
  this checkout and in the JARVIS-recette copy -- so this module defines the
  interface they must satisfy.  Values are deep-copied in and out: a caller
  can never mutate durable state by aliasing.
* :meth:`CockpitRestartGate.submit` -- a two-phase commit with a durable
  write-ahead journal record (``prepared`` -> ``state_written`` intent ->
  state persisted -> receipt persisted -> ``committed``).  Every interruption
  point is reachable through deterministic, injected faults (``faults=[...]``,
  no wall clock, no threads): after a crash the store holds either one
  **committed** action or one **rolled-back** action, never a mixture.
* :meth:`CockpitRestartGate.__init__` (the restart path) -- recovery inspects
  the journal and receipts: a receipt present => finalize ``committed``; no
  receipt => roll back to the journaled pre-state.  A record whose commit
  intent (``state_written``) is durable but whose receipt is missing is a
  **partial commit**: it is rolled back *and* surfaced as an explicit failure
  (``MISSING_RECEIPT``) in the failure ledger -- never a silent pass.
* :meth:`CockpitRestartGate.resume_view` / :meth:`CockpitRestartGate.replay`
  -- the resumed view reports the same ``action_id`` and ``sequence`` as the
  pre-crash run and returns the stored receipt **without re-executing** the
  action (no duplicate execution).
* Stale replay gate -- ``epoch`` must equal the store epoch (older =>
  ``STALE_EPOCH``, newer => ``EPOCH_AHEAD``) and ``sequence`` must be a fresh,
  strictly increasing integer (``<= last_sequence`` => ``STALE_SEQUENCE``).
  Every refusal happens before any durable write, so a rejected stale replay
  **cannot mutate cockpit state**.  An idempotent re-submit of an already
  committed action id returns the stored receipt (equality with the recorded
  sequence is admitted; an older sequence is still refused as stale).

Recovery guards (adversarial): forged receipt seal, receipt/state drift,
receipt without a journal record, journal record missing fields or carrying an
impossible epoch, and a receiptless in-flight record shadowed by a later
committed record all fail closed with :class:`CockpitRestartRefusal`.

Acceptance mapping
------------------
* N nominal -- (1) an action interrupted mid-commit recovers to a single
  committed **or** rolled-back state; (2) the resumed view reports the same
  action id and sequence and replays never re-execute the action.
* X negative -- (3) stale epoch/sequence replay is refused without mutating
  state; (4) a partial commit whose receipt is missing is rolled back and
  surfaced as an explicit failure.
* B boundary -- sequence ``>= 1`` and strictly increasing, epoch/action-id
  type and shape bounds, unknown fault phase, action returning a non-dict.
* C determinism -- canonical JSON digests: same state => same digest, receipt
  seal recomputes byte-for-byte.  No wall clock anywhere.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock, no
production mutation, no secrets, no receipt/log/metadata files written.
Local regression evidence only -- not product qualification.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

# --- Contract identifiers ---------------------------------------------------

SCHEMA = "jarvis.m05-cockpit-restart-partial-commit-rollback-gate.v1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")
RECEIPT_SCHEMA = "jarvis.m05-cockpit-action-receipt.v1"
FAILURE_SCHEMA = "jarvis.m05-cockpit-explicit-failure.v1"
RECOVERY_SCHEMA = "jarvis.m05-cockpit-recovery-report.v1"

# Journal record lifecycle.
STATUS_PREPARED = "prepared"
#: Commit intent durable: the state *may* have been persisted; receipt not yet.
STATUS_STATE_WRITTEN = "state_written"
STATUS_COMMITTED = "committed"
STATUS_ROLLED_BACK = "rolled_back"
STATUSES = (
    STATUS_PREPARED,
    STATUS_STATE_WRITTEN,
    STATUS_COMMITTED,
    STATUS_ROLLED_BACK,
)
#: Exactly the fields every durable journal record must carry.
JOURNAL_FIELDS = ("action_id", "epoch", "sequence", "status", "before")
#: Records still deciding between commit and rollback at recovery time.
IN_FLIGHT_STATUSES = (STATUS_PREPARED, STATUS_STATE_WRITTEN)

# Deterministic fault-injection points (submit order).
PHASE_PREPARE = "prepare"
PHASE_APPLY = "apply"
PHASE_STATE_INTENT = "state_intent"
PHASE_STATE_WRITE = "state_write"
PHASE_RECEIPT_WRITE = "receipt_write"
PHASE_FINALIZE = "finalize"
PHASES = (
    PHASE_PREPARE,
    PHASE_APPLY,
    PHASE_STATE_INTENT,
    PHASE_STATE_WRITE,
    PHASE_RECEIPT_WRITE,
    PHASE_FINALIZE,
)

# --- Stable refusal reasons -------------------------------------------------

REASON_STALE_EPOCH = "STALE_EPOCH"
REASON_EPOCH_AHEAD = "EPOCH_AHEAD"
REASON_EPOCH_INVALID = "EPOCH_INVALID"
REASON_SEQUENCE_INVALID = "SEQUENCE_INVALID"
REASON_STALE_SEQUENCE = "STALE_SEQUENCE"
REASON_ACTION_ID_INVALID = "ACTION_ID_INVALID"
REASON_ACTION_FINALIZED = "ACTION_FINALIZED"
REASON_PAYLOAD_INVALID = "PAYLOAD_INVALID"
REASON_ACTION_INVALID = "ACTION_INVALID"
REASON_ACTION_FAILED = "ACTION_FAILED"
REASON_ACTION_STATE_INVALID = "ACTION_STATE_INVALID"
REASON_RUNTIME_INTERRUPTED = "RUNTIME_INTERRUPTED"
REASON_PHASE_UNKNOWN = "PHASE_UNKNOWN"
REASON_MISSING_RECEIPT = "MISSING_RECEIPT"
REASON_ACTION_NOT_COMMITTED = "ACTION_NOT_COMMITTED"
REASON_JOURNAL_INVALID = "JOURNAL_INVALID"
REASON_RECEIPT_SEAL_MISMATCH = "RECEIPT_SEAL_MISMATCH"
REASON_RECEIPT_MISMATCH = "RECEIPT_MISMATCH"
REASON_RECEIPT_STATE_MISMATCH = "RECEIPT_STATE_MISMATCH"
REASON_ORPHAN_RECEIPT = "ORPHAN_RECEIPT"
REASON_RECOVERY_CONFLICT = "RECOVERY_CONFLICT"

_ACTION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,127}\Z")


class CockpitRestartRefusal(RuntimeError):
    """Typed refusal with a stable ``reason``; raised before/without mutation."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class CockpitInterruption(RuntimeError):
    """Injected crash at ``phase``: durable state is left for recovery."""

    def __init__(self, phase: str, detail: str = "") -> None:
        super().__init__(f"interrupted at phase {phase}: {detail}" if detail else f"interrupted at phase {phase}")
        self.phase = phase
        self.detail = detail


# --- Canonical helpers (jarvis.core conventions) ----------------------------


def canonical(value: Any) -> str:
    """Canonical JSON: sorted keys, no NaN, byte-stable for hashing."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def sha(text: str) -> str:
    """SHA-256 hex digest of a str, exactly like chat.py's ``sha``."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def state_digest(state: Any) -> str:
    """Deterministic digest of a cockpit state (same state => same digest)."""
    return sha(canonical(state))


def receipt_core(receipt: Mapping[str, Any]) -> dict:
    """The canonical core the receipt seal covers (every field but the seal)."""
    return {k: receipt[k] for k in ("schema", "action_id", "epoch", "sequence", "state")}


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Recompute the ``receipt_sha256`` seal over a receipt's core fields."""
    return sha(canonical(receipt_core(receipt)))


def build_receipt(action_id: str, epoch: int, sequence: int, state: Mapping) -> dict:
    """Seal one committed action: identity + resulting state, no wall clock."""
    core = {
        "schema": RECEIPT_SCHEMA,
        "action_id": action_id,
        "epoch": epoch,
        "sequence": sequence,
        "state": copy.deepcopy(dict(state)),
    }
    receipt = dict(core)
    receipt["receipt_sha256"] = sha(canonical(core))
    return receipt


# --- Durable store -----------------------------------------------------------


class CockpitStateStore:
    """Durable cockpit store: state + action journal + receipts + failures.

    Stands in for ``deploy/cockpit/state_store.py`` (absent at base SHA) and
    pins the interface the gate relies on: deep-copied reads/writes, one
    journal record per ``action_id``, one receipt per ``action_id``, an
    append-only explicit-failure ledger, a monotonically increasing ``epoch``
    and ``last_sequence``.  Pure in-memory, no filesystem access.
    """

    def __init__(self, *, epoch: int = 0) -> None:
        if type(epoch) is not int or epoch < 0:
            raise CockpitRestartRefusal(REASON_EPOCH_INVALID, repr(epoch)[:64])
        self.epoch = epoch
        self.last_sequence = 0
        self._state: dict = {}
        self._journal: dict = {}
        self._receipts: dict = {}
        self._failures: list = []

    # -- state ---------------------------------------------------------------
    @property
    def state(self) -> dict:
        return copy.deepcopy(self._state)

    def set_state(self, value: Any) -> None:
        if not isinstance(value, Mapping):
            raise CockpitRestartRefusal(
                REASON_ACTION_STATE_INVALID, f"state must be a mapping, got {type(value).__name__}"
            )
        self._state = copy.deepcopy(dict(value))

    # -- epoch ---------------------------------------------------------------
    def set_epoch(self, epoch: int) -> None:
        """Open a new epoch; epochs only move forward (no epoch rollback)."""
        if type(epoch) is not int or epoch < 0:
            raise CockpitRestartRefusal(REASON_EPOCH_INVALID, repr(epoch)[:64])
        if epoch < self.epoch:
            raise CockpitRestartRefusal(REASON_EPOCH_INVALID, f"epoch {epoch} < current {self.epoch}")
        self.epoch = epoch

    # -- journal -------------------------------------------------------------
    def put_journal(self, record: Any) -> None:
        if not isinstance(record, Mapping):
            raise CockpitRestartRefusal(REASON_JOURNAL_INVALID, type(record).__name__)
        missing = [f for f in JOURNAL_FIELDS if f not in record]
        if missing:
            raise CockpitRestartRefusal(REASON_JOURNAL_INVALID, "missing " + ",".join(missing))
        self._journal[str(record["action_id"])] = copy.deepcopy(dict(record))

    def journal(self, action_id: str) -> dict | None:
        record = self._journal.get(action_id)
        return copy.deepcopy(record) if record is not None else None

    def journal_records(self) -> list:
        """All journal records, deterministically ordered by sequence."""
        ordered = sorted(
            self._journal.values(), key=lambda r: (r["sequence"], r["action_id"])
        )
        return copy.deepcopy(ordered)

    def journal_action_ids(self) -> list:
        return [r["action_id"] for r in self.journal_records()]

    # -- receipts ------------------------------------------------------------
    def put_receipt(self, action_id: str, receipt: Any) -> None:
        if not isinstance(receipt, Mapping):
            raise CockpitRestartRefusal(REASON_RECEIPT_MISMATCH, type(receipt).__name__)
        self._receipts[str(action_id)] = copy.deepcopy(dict(receipt))

    def receipt(self, action_id: str) -> dict | None:
        receipt = self._receipts.get(action_id)
        return copy.deepcopy(receipt) if receipt is not None else None

    def receipt_action_ids(self) -> list:
        return sorted(self._receipts)

    # -- explicit failures ---------------------------------------------------
    def append_failure(self, failure: Any) -> None:
        if not isinstance(failure, Mapping):
            raise CockpitRestartRefusal(REASON_JOURNAL_INVALID, type(failure).__name__)
        self._failures.append(copy.deepcopy(dict(failure)))

    @property
    def failures(self) -> list:
        return copy.deepcopy(self._failures)


# --- Gate --------------------------------------------------------------------


class CockpitRestartGate:
    """Restart-safe cockpit action gate: two-phase commit + replay gate.

    ``store`` is the durable :class:`CockpitStateStore`.  ``faults`` is a list
    of :data:`PHASES` names; each fires **once** as a :class:`CockpitInterruption`
    at that point of :meth:`submit`, which models a crash mid-commit.  A new
    gate over the same store models the restart: ``__init__`` runs recovery
    before anything else can execute.

    Contract: :meth:`submit` is the only writer of durable state; recovery
    never re-executes an action; every refusal raises
    :class:`CockpitRestartRefusal` with a stable ``reason`` **before** any
    durable mutation, so a rejected stale replay cannot change cockpit state.
    """

    def __init__(self, store: CockpitStateStore, *, faults: Any = None) -> None:
        if not isinstance(store, CockpitStateStore):
            raise CockpitRestartRefusal(
                REASON_JOURNAL_INVALID, f"store must be a CockpitStateStore, got {type(store).__name__}"
            )
        unknown = [p for p in (faults or []) if p not in PHASES]
        if unknown:
            raise CockpitRestartRefusal(REASON_PHASE_UNKNOWN, ",".join(str(u) for u in unknown))
        self._store = store
        self._faults = list(faults or [])
        self._interrupted = False
        self.recovery = self._recover()

    # -- introspection --------------------------------------------------------
    @property
    def interrupted(self) -> bool:
        """True once an injected interruption fired on this gate instance."""
        return self._interrupted

    @property
    def state(self) -> dict:
        return self._store.state

    @property
    def state_digest(self) -> str:
        return state_digest(self._store.state)

    @property
    def epoch(self) -> int:
        return self._store.epoch

    @property
    def last_sequence(self) -> int:
        return self._store.last_sequence

    # -- restart recovery ----------------------------------------------------
    def _recover(self) -> dict:
        """Reconcile the durable journal to exactly one state per action.

        Runs on every gate construction (the restart).  Never executes an
        action.  Order: structural validation of every record, orphan and
        shadow checks (fail closed), then per record: receipt present =>
        verify seal and finalize ``committed``; no receipt => roll back to the
        journaled pre-state, and if the commit intent was durable
        (``state_written``) surface an explicit ``MISSING_RECEIPT`` failure.
        """
        store = self._store
        records = store.journal_records()

        # 1. structural validation + sealed-receipt pairing.
        for record in records:
            missing = [f for f in JOURNAL_FIELDS if f not in record]
            if missing:
                raise CockpitRestartRefusal(
                    REASON_JOURNAL_INVALID, "missing " + ",".join(missing)
                )
            if (
                type(record["sequence"]) is not int
                or record["sequence"] < 1
                or type(record["epoch"]) is not int
                or record["epoch"] < 0
                or record["epoch"] > store.epoch
            ):
                raise CockpitRestartRefusal(
                    REASON_JOURNAL_INVALID,
                    f"record {record['action_id']} epoch/sequence out of range",
                )
            if record["status"] not in STATUSES:
                raise CockpitRestartRefusal(
                    REASON_JOURNAL_INVALID, f"status={record['status']!r}"
                )
            if not isinstance(record["before"], Mapping):
                raise CockpitRestartRefusal(
                    REASON_JOURNAL_INVALID, f"record {record['action_id']} has no pre-state"
                )
            receipt = store.receipt(record["action_id"])
            if receipt is None:
                continue
            if record["status"] == STATUS_ROLLED_BACK:
                raise CockpitRestartRefusal(
                    REASON_RECOVERY_CONFLICT,
                    f"rolled-back record {record['action_id']} carries a receipt",
                )
            if (
                not isinstance(receipt, Mapping)
                or receipt.get("schema") != RECEIPT_SCHEMA
                or receipt.get("action_id") != record["action_id"]
                or receipt.get("epoch") != record["epoch"]
                or receipt.get("sequence") != record["sequence"]
                or "receipt_sha256" not in receipt
            ):
                raise CockpitRestartRefusal(
                    REASON_RECEIPT_MISMATCH, f"receipt of {record['action_id']} is inconsistent"
                )
            if receipt_digest(receipt) != receipt["receipt_sha256"]:
                raise CockpitRestartRefusal(
                    REASON_RECEIPT_SEAL_MISMATCH, str(receipt["receipt_sha256"])[:16]
                )

        # 2. orphan receipts (a receipt without a journal record = torn write).
        known = {r["action_id"] for r in records}
        orphans = [rid for rid in store.receipt_action_ids() if rid not in known]
        if orphans:
            raise CockpitRestartRefusal(REASON_ORPHAN_RECEIPT, ",".join(sorted(orphans)))

        # 3. a receiptless in-flight record shadowed by a later committed one:
        #    rolling it back would revert a committed action -> fail closed.
        for record in records:
            if record["status"] not in IN_FLIGHT_STATUSES:
                continue
            if store.receipt(record["action_id"]) is not None:
                continue
            later_committed = [
                r["action_id"]
                for r in records
                if r["sequence"] > record["sequence"]
                and store.receipt(r["action_id"]) is not None
            ]
            if later_committed:
                raise CockpitRestartRefusal(
                    REASON_RECOVERY_CONFLICT,
                    f"in-flight {record['action_id']} shadowed by {','.join(later_committed)}",
                )

        # 4. reconcile each record.
        report = {
            "schema": RECOVERY_SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "epoch": store.epoch,
            "committed": [],
            "rolled_back": [],
            "failures": [],
            "state_digest": None,
        }
        for record in records:
            action_id = record["action_id"]
            receipt = store.receipt(action_id)
            if receipt is not None:
                if record["status"] != STATUS_COMMITTED:
                    record["status"] = STATUS_COMMITTED
                    store.put_journal(record)
                report["committed"].append(action_id)
                store.last_sequence = max(store.last_sequence, record["sequence"])
                continue
            if record["status"] == STATUS_ROLLED_BACK:
                # Already reconciled by an earlier restart; keep it final.
                store.last_sequence = max(store.last_sequence, record["sequence"])
                continue
            was_partial = record["status"] == STATUS_STATE_WRITTEN
            if was_partial:
                # Commit intent durable, receipt missing: partial commit.
                failure = {
                    "schema": FAILURE_SCHEMA,
                    "action_id": action_id,
                    "epoch": record["epoch"],
                    "sequence": record["sequence"],
                    "reason": REASON_MISSING_RECEIPT,
                    "explicit": True,
                    "detail": "state commit intent is durable but the action receipt is missing",
                }
                store.append_failure(failure)
                report["failures"].append(copy.deepcopy(failure))
            store.set_state(record["before"])
            record["status"] = STATUS_ROLLED_BACK
            record["rollback_reason"] = (
                REASON_MISSING_RECEIPT if was_partial else STATUS_PREPARED
            )
            store.put_journal(record)
            report["rolled_back"].append(action_id)
            store.last_sequence = max(store.last_sequence, record["sequence"])

        # 5. the newest committed receipt must still bind the live state.
        committed_records = [
            r for r in records if store.receipt(r["action_id"]) is not None
        ]
        if committed_records:
            newest = committed_records[-1]
            receipt = store.receipt(newest["action_id"])
            if receipt["state"] != store.state:
                raise CockpitRestartRefusal(
                    REASON_RECEIPT_STATE_MISMATCH,
                    f"live state drifted from receipt of {newest['action_id']}",
                )
        report["state_digest"] = state_digest(store.state)
        return report

    # -- replay / resume view -------------------------------------------------
    def resume_view(self) -> dict:
        """The resumed cockpit view: latest action identity and receipt.

        Reports the same ``action_id`` / ``sequence`` the pre-crash run used,
        plus the latest explicit failure (if any) -- the operator-visible
        surfacing of a rolled-back partial commit.
        """
        store = self._store
        records = store.journal_records()
        latest = records[-1] if records else None
        receipt = store.receipt(latest["action_id"]) if latest else None
        failures = [f for f in store.failures if f.get("explicit")]
        return {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "action_id": latest["action_id"] if latest else None,
            "sequence": latest["sequence"] if latest else None,
            "epoch": store.epoch,
            "status": latest["status"] if latest else None,
            "receipt": copy.deepcopy(receipt),
            "explicit_failure": copy.deepcopy(failures[-1]) if failures else None,
            "state_digest": state_digest(store.state),
            "recovery": copy.deepcopy(self.recovery),
        }

    def replay(self, action_id: str) -> dict:
        """Return the stored receipt for a committed action; never executes.

        The no-duplicate-execution read path behind the resumed view.
        """
        if not isinstance(action_id, str) or _ACTION_ID_RE.match(action_id) is None:
            raise CockpitRestartRefusal(REASON_ACTION_ID_INVALID, repr(action_id)[:64])
        receipt = self._store.receipt(action_id)
        if receipt is None:
            raise CockpitRestartRefusal(
                REASON_ACTION_NOT_COMMITTED, f"no committed receipt for {action_id}"
            )
        return copy.deepcopy(receipt)

    def raise_if_failed(self) -> None:
        """Surface the latest explicit failure as an exception (never waived)."""
        explicit = [f for f in self._store.failures if f.get("explicit")]
        if explicit:
            failure = explicit[-1]
            raise CockpitRestartRefusal(failure["reason"], failure.get("detail", ""))

    # -- commit path ---------------------------------------------------------
    def _fire(self, phase: str) -> None:
        if phase in self._faults:
            self._faults.remove(phase)
            self._interrupted = True
            raise CockpitInterruption(phase, "injected crash before progress")

    @staticmethod
    def _check_action_id(action_id: Any) -> str:
        if not isinstance(action_id, str) or _ACTION_ID_RE.match(action_id) is None:
            raise CockpitRestartRefusal(REASON_ACTION_ID_INVALID, repr(action_id)[:64])
        return action_id

    @staticmethod
    def _check_sequence(sequence: Any) -> int:
        if type(sequence) is not int or sequence < 1:
            raise CockpitRestartRefusal(REASON_SEQUENCE_INVALID, repr(sequence)[:64])
        return sequence

    @staticmethod
    def _check_epoch(epoch: Any) -> int:
        if type(epoch) is not int or epoch < 0:
            raise CockpitRestartRefusal(REASON_EPOCH_INVALID, repr(epoch)[:64])
        return epoch

    def _explicit_failure(self, record: Mapping, reason: str, detail: str) -> dict:
        return {
            "schema": FAILURE_SCHEMA,
            "action_id": record["action_id"],
            "epoch": record["epoch"],
            "sequence": record["sequence"],
            "reason": reason,
            "explicit": True,
            "detail": detail,
        }

    def submit(
        self,
        action_id: str,
        payload: Any = None,
        *,
        epoch: int,
        sequence: int,
        action: Any = None,
    ) -> dict:
        """Validate then commit one cockpit action (two-phase, restart-safe).

        Fixed order; every refusal raises before any durable write:

        1. gate not interrupted, action id well-formed;
        2. ``epoch`` == store epoch (older => ``STALE_EPOCH``, newer =>
           ``EPOCH_AHEAD``) -- checked *before* the idempotent path, so a
           stale client replaying a known action id is still refused;
        3. idempotent re-submit: a committed action id returns its stored
           receipt without executing (an older sequence than the recorded one
           is a stale replay and is refused); a rolled-back action id is
           refused ``ACTION_FINALIZED`` -- its explicit failure must stay
           visible, retry needs a new action id;
        4. ``sequence`` fresh and strictly increasing (``<= last_sequence``
           => ``STALE_SEQUENCE``);
        5. payload/action shapes;
        6. two-phase commit with injected fault points.
        """
        store = self._store
        if self._interrupted:
            raise CockpitRestartRefusal(REASON_RUNTIME_INTERRUPTED, "gate already interrupted")
        action_id = self._check_action_id(action_id)
        self._check_epoch(epoch)
        if epoch < store.epoch:
            raise CockpitRestartRefusal(
                REASON_STALE_EPOCH, f"client epoch {epoch} < store epoch {store.epoch}"
            )
        if epoch > store.epoch:
            raise CockpitRestartRefusal(
                REASON_EPOCH_AHEAD, f"client epoch {epoch} > store epoch {store.epoch}"
            )
        self._check_sequence(sequence)

        # 3. idempotent re-submit / finalized action id.
        committed_receipt = store.receipt(action_id)
        if committed_receipt is not None:
            if sequence < committed_receipt["sequence"]:
                raise CockpitRestartRefusal(
                    REASON_STALE_SEQUENCE,
                    f"replay sequence {sequence} < recorded {committed_receipt['sequence']}",
                )
            return {
                "schema": SCHEMA,
                "action_id": action_id,
                "sequence": committed_receipt["sequence"],
                "status": STATUS_COMMITTED,
                "replayed": True,
                "receipt": copy.deepcopy(committed_receipt),
            }
        if store.journal(action_id) is not None:
            if sequence <= store.last_sequence:
                raise CockpitRestartRefusal(
                    REASON_STALE_SEQUENCE,
                    f"sequence {sequence} <= last {store.last_sequence}",
                )
            raise CockpitRestartRefusal(
                REASON_ACTION_FINALIZED, f"{action_id} was finalized (see explicit failure ledger)"
            )

        # 4. fresh sequence.
        if sequence <= store.last_sequence:
            raise CockpitRestartRefusal(
                REASON_STALE_SEQUENCE,
                f"sequence {sequence} <= last {store.last_sequence}",
            )
        # 5. payload / action shapes.
        if payload is not None and not isinstance(payload, Mapping):
            raise CockpitRestartRefusal(
                REASON_PAYLOAD_INVALID, f"payload must be a mapping, got {type(payload).__name__}"
            )
        if not callable(action):
            raise CockpitRestartRefusal(
                REASON_ACTION_INVALID, f"action must be callable, got {type(action).__name__}"
            )

        # 6. two-phase commit.
        before = store.state
        record = {
            "action_id": action_id,
            "epoch": epoch,
            "sequence": sequence,
            "status": STATUS_PREPARED,
            "before": copy.deepcopy(before),
        }
        self._fire(PHASE_PREPARE)
        store.put_journal(record)

        self._fire(PHASE_APPLY)
        try:
            new_state = action(copy.deepcopy(before), copy.deepcopy(dict(payload or {})))
        except CockpitInterruption:
            raise
        except Exception as exc:  # downstream failure -> rollback, explicit
            record["status"] = STATUS_ROLLED_BACK
            record["rollback_reason"] = REASON_ACTION_FAILED
            store.put_journal(record)
            store.last_sequence = max(store.last_sequence, sequence)
            failure = self._explicit_failure(
                record, REASON_ACTION_FAILED, f"{type(exc).__name__}: {exc}"
            )
            store.append_failure(failure)
            store.set_state(record["before"])
            raise CockpitRestartRefusal(
                REASON_ACTION_FAILED, f"{type(exc).__name__}: {exc}"
            ) from exc
        if not isinstance(new_state, dict):
            record["status"] = STATUS_ROLLED_BACK
            record["rollback_reason"] = REASON_ACTION_STATE_INVALID
            store.put_journal(record)
            store.last_sequence = max(store.last_sequence, sequence)
            store.append_failure(
                self._explicit_failure(
                    record,
                    REASON_ACTION_STATE_INVALID,
                    f"action returned {type(new_state).__name__}",
                )
            )
            store.set_state(record["before"])
            raise CockpitRestartRefusal(
                REASON_ACTION_STATE_INVALID, f"action returned {type(new_state).__name__}"
            )

        # Durable commit intent BEFORE persisting state: there is then no
        # window in which state is persisted while the journal says only
        # ``prepared`` -- every partial commit is detectable at recovery.
        self._fire(PHASE_STATE_INTENT)
        record["status"] = STATUS_STATE_WRITTEN
        store.put_journal(record)

        self._fire(PHASE_STATE_WRITE)
        store.set_state(new_state)

        # Interruption here = the partial commit: state persisted, receipt
        # missing -> recovery rolls back and surfaces MISSING_RECEIPT.
        self._fire(PHASE_RECEIPT_WRITE)
        receipt = build_receipt(action_id, epoch, sequence, new_state)
        store.put_receipt(action_id, receipt)

        self._fire(PHASE_FINALIZE)
        record["status"] = STATUS_COMMITTED
        store.put_journal(record)
        store.last_sequence = max(store.last_sequence, sequence)
        return {
            "schema": SCHEMA,
            "action_id": action_id,
            "sequence": sequence,
            "status": STATUS_COMMITTED,
            "replayed": False,
            "receipt": copy.deepcopy(receipt),
        }


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "RECEIPT_SCHEMA",
    "FAILURE_SCHEMA",
    "RECOVERY_SCHEMA",
    "STATUS_PREPARED",
    "STATUS_STATE_WRITTEN",
    "STATUS_COMMITTED",
    "STATUS_ROLLED_BACK",
    "STATUSES",
    "JOURNAL_FIELDS",
    "IN_FLIGHT_STATUSES",
    "PHASE_PREPARE",
    "PHASE_APPLY",
    "PHASE_STATE_INTENT",
    "PHASE_STATE_WRITE",
    "PHASE_RECEIPT_WRITE",
    "PHASE_FINALIZE",
    "PHASES",
    "REASON_STALE_EPOCH",
    "REASON_EPOCH_AHEAD",
    "REASON_EPOCH_INVALID",
    "REASON_SEQUENCE_INVALID",
    "REASON_STALE_SEQUENCE",
    "REASON_ACTION_ID_INVALID",
    "REASON_ACTION_FINALIZED",
    "REASON_PAYLOAD_INVALID",
    "REASON_ACTION_INVALID",
    "REASON_ACTION_FAILED",
    "REASON_ACTION_STATE_INVALID",
    "REASON_RUNTIME_INTERRUPTED",
    "REASON_PHASE_UNKNOWN",
    "REASON_MISSING_RECEIPT",
    "REASON_ACTION_NOT_COMMITTED",
    "REASON_JOURNAL_INVALID",
    "REASON_RECEIPT_SEAL_MISMATCH",
    "REASON_RECEIPT_MISMATCH",
    "REASON_RECEIPT_STATE_MISMATCH",
    "REASON_ORPHAN_RECEIPT",
    "REASON_RECOVERY_CONFLICT",
    "CockpitRestartRefusal",
    "CockpitInterruption",
    "CockpitStateStore",
    "CockpitRestartGate",
    "canonical",
    "sha",
    "state_digest",
    "receipt_core",
    "receipt_digest",
    "build_receipt",
]
