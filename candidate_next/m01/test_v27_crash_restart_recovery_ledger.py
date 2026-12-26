"""Tests for the V27 crash-restart recovery ledger (M01).

Nominal, boundary and adversarial dimensions, grouped by the four acceptance
criteria:

* D1 nominal    -- fresh store, durable intent, atomic checkpoint publish,
                   restart durability, isolated state copies.
* D2 nominal   (acceptance 1) -- an interrupted update resumes from the
                   durable checkpoint exactly once, without duplicate effects,
                   including a real ``release_inventory`` inventory.
* D3 nominal   (acceptance 2) -- a restart after a partial write preserves the
                   prior committed state byte-for-byte and records the recovery
                   outcome in the durable recovery log.
* D4 negative  (acceptance 3) -- a corrupt checkpoint (garbage, truncation,
                   hash mismatch, tampered-but-rehashed payload, wrong schema,
                   empty file) fails closed: no state advance, no recovery
                   record, ledger unusable.
* D5 negative  (acceptance 4) -- a crash during the checkpoint write leaves
                   only a partial ``.tmp`` file: the committed file is never
                   partially updated and never mixes committed with
                   uncommitted state.
* D6 adversarial -- operation/txn validation, abort-on-reject, duplicate
                   ``txn_id``, missing targets, non-serializable values.
* D7 health      -- telemetry projection honesty (no fake heartbeat) using real
                   ``v27_host_health_telemetry`` snapshots.
* D8 log         -- recovery log integrity, fail-closed corruption, bounding.

Crashes are simulated one-shot (one power loss, then a healthy machine) by
fault-injecting ``stage``/``commit``/``remove`` inside a store subclass.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone
qualification. No network, no production path, no secret.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_crash_restart_recovery_ledger as rl  # noqa: E402
import v27_host_health_telemetry as ht  # noqa: E402


# ---------------------------------------------------------------------------
# Test helpers.
# ---------------------------------------------------------------------------
class _Clock:
    """Deterministic injected clock: every read advances one second."""

    def __init__(self, start: float = 1_700_000_000.0):
        self.t = start

    def __call__(self) -> float:
        self.t += 1.0
        return self.t


def _state() -> dict:
    return {"counters": {"rebuilds": 0}, "note": "clean"}


def _bump(delta: int = 1) -> dict:
    return {"op": "bump", "path": ["counters", "rebuilds"], "delta": delta}


def _set_note(value) -> dict:
    return {"op": "set", "path": ["note"], "value": value}


class _StageCrashStore(rl.MemoryStore):
    """Power loss in the middle of staging ``target`` (partial ``.tmp``)."""

    def __init__(self, files=None, target=rl.CHECKPOINT_NAME):
        super().__init__(files)
        self.target = target
        self.armed = False

    def arm(self) -> None:
        self.armed = True

    def stage(self, name: str, data: bytes) -> None:
        if self.armed and name == self.target:
            self.armed = False
            super().stage(name, data[: max(1, len(data) // 2)])
            raise OSError(f"simulated crash: partial write of {name}")
        return super().stage(name, data)


class _ReplaceCrashStore(rl.MemoryStore):
    """Power loss after the full ``.tmp`` is written, before ``os.replace``."""

    def __init__(self, files=None, target=rl.CHECKPOINT_NAME):
        super().__init__(files)
        self.target = target
        self.armed = False

    def arm(self) -> None:
        self.armed = True

    def commit(self, name: str) -> None:
        if self.armed and name == self.target:
            self.armed = False
            raise OSError(f"simulated crash: before atomic replace of {name}")
        return super().commit(name)


class _IntentClearCrashStore(rl.MemoryStore):
    """Power loss after the checkpoint is published, before intent clear."""

    def __init__(self, files=None):
        super().__init__(files)
        self.armed = False

    def arm(self) -> None:
        self.armed = True

    def remove(self, name: str) -> None:
        if self.armed and name == rl.INTENT_NAME:
            self.armed = False
            raise OSError("simulated crash: before intent clear")
        return super().remove(name)


class _LocalStageCrashStore(rl.LocalStore):
    """Same one-shot partial-write crash, on real files in ``root``."""

    def __init__(self, root):
        super().__init__(root)
        self.armed = False

    def arm(self) -> None:
        self.armed = True

    def stage(self, name: str, data: bytes) -> None:
        if self.armed and name == rl.CHECKPOINT_NAME:
            self.armed = False
            super().stage(name, data[: max(1, len(data) // 2)])
            raise OSError(f"simulated crash: partial write of {name}")
        return super().stage(name, data)


def _manifest(version: str = "9.9.9", extra: str = "alpha") -> dict:
    files = []
    for path, body in (("pkg/a.txt", b"alpha\n"), ("ext/lib.tgz", b"one\n")):
        data = body + extra.encode("utf-8")
        files.append(
            {
                "path": path,
                "sha256": ri.digest(data),
                "size": len(data),
                "containment": "package-contained" if path.startswith("pkg/") else "external-ref",
                "content": data,
            }
        )
    return {"source_version": version, "files": files}


def _readings(**overrides) -> dict:
    readings = {
        ht.MEM_TOTAL_KIB: 100_000,
        ht.MEM_AVAILABLE_KIB: 40_000,
        ht.LOAD1: 0.5,
        ht.LOAD5: 0.4,
        ht.LOAD15: 0.3,
        ht.CPU_COUNT: 4,
        ht.DISK_FREE_BYTES: 500,
        ht.DISK_TOTAL_BYTES: 1_000,
        ht.CGROUP_MEM_USAGE_BYTES: 100,
        ht.CGROUP_MEM_LIMIT_BYTES: 1_000,
        ht.RESTARTS: 0,
    }
    readings.update(overrides)
    return readings


_NOMINAL_SNAPSHOT_NOW = 1_700_000_000.0


def _ok_snapshot() -> dict:
    return ht.build_snapshot(_readings(), now=_NOMINAL_SNAPSHOT_NOW, source="fixture")


def _unknown_snapshot() -> dict:
    readings = _readings()
    del readings[ht.LOAD1]  # missing required probe -> explicit UNKNOWN
    return ht.build_snapshot(readings, now=_NOMINAL_SNAPSHOT_NOW, source="fixture")


# ---------------------------------------------------------------------------
# D1 -- nominal lifecycle.
# ---------------------------------------------------------------------------
class NominalLifecycleTests(unittest.TestCase):
    def test_fresh_open_publishes_the_baseline_and_records_fresh_outcome(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        self.assertEqual(ledger.last_recovery["outcome"], rl.OUTCOME_FRESH)
        self.assertEqual(ledger.seq, 0)
        self.assertEqual(ledger.state, _state())
        # the caller's initial state is durable from the first open onward
        checkpoint = json.loads(store.read(rl.CHECKPOINT_NAME))
        self.assertEqual(checkpoint["seq"], 0)
        self.assertEqual(checkpoint["applied_txns"], [])
        self.assertEqual(checkpoint["state"], _state())
        self.assertEqual(store.temps(), ())
        self.assertIn(rl.RECOVERY_NAME, store.names())

    def test_intent_is_durably_staged_before_any_effect(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        txn = ledger.begin("T1", [_bump(3)])
        self.assertEqual(txn, "T1")
        intent = json.loads(store.read(rl.INTENT_NAME))
        self.assertEqual(intent["schema"], rl.INTENT_SCHEMA)
        self.assertEqual(intent["txn_id"], "T1")
        self.assertEqual(intent["state_seq"], 0)
        # nothing has been applied yet: the durable checkpoint is still the
        # untouched baseline (seq 0, no applied transaction)
        baseline = json.loads(store.read(rl.CHECKPOINT_NAME))
        self.assertEqual(baseline["seq"], 0)
        self.assertEqual(baseline["applied_txns"], [])
        self.assertEqual(baseline["state"], _state())
        self.assertEqual(ledger.state["counters"]["rebuilds"], 0)

    def test_commit_publishes_checkpoint_and_clears_intent(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.begin("T1", [_bump(2), _set_note("after-t1")])
        report = ledger.commit()
        self.assertEqual(report["seq"], 1)
        self.assertEqual(report["effects"], 2)
        checkpoint = json.loads(store.read(rl.CHECKPOINT_NAME))
        self.assertEqual(checkpoint["schema"], rl.SCHEMA)
        self.assertEqual(checkpoint["seq"], 1)
        self.assertEqual(checkpoint["applied_txns"], ["T1"])
        self.assertEqual(checkpoint["state"]["counters"]["rebuilds"], 2)
        # seal verifies against the canonical payload
        seal = checkpoint.pop("payload_sha256")
        self.assertEqual(rl.digest(rl.canonical(checkpoint).encode("utf-8")), seal)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(store.temps(), ())

    def test_committed_state_survives_restart(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_CLEAN)
        self.assertEqual(reopened.seq, 1)
        self.assertEqual(reopened.state, ledger.state)
        self.assertEqual(reopened.applied_txns, ("T1",))

    def test_state_property_returns_isolated_copy(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        snapshot = ledger.state
        snapshot["counters"]["rebuilds"] = 999
        snapshot["note"] = "tampered-view"
        self.assertEqual(ledger.state["counters"]["rebuilds"], 1)
        self.assertEqual(ledger.state["note"], "clean")
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).state["counters"]["rebuilds"], 1)

    def test_update_shortcut_persists_a_single_transaction(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        report = ledger.update("T-short", [_bump(4)])
        self.assertEqual(report["state_sha256"], rl.state_hash(ledger.state))
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).state["counters"]["rebuilds"], 4)

    def test_commit_without_staged_intent_refused(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_UNKNOWN_TXN)
        self.assertEqual(json.loads(store.read(rl.CHECKPOINT_NAME))["seq"], 0)
        self.assertEqual(ledger.state, _state())

    def test_second_begin_while_intent_staged_refused(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.begin("T2", [_bump(1)])
        self.assertEqual(ctx.exception.reason, rl.REASON_INTENT_PENDING)
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.begin("T1", [_bump(1)])
        self.assertEqual(ctx.exception.reason, rl.REASON_DUPLICATE_TXN)

    def test_every_call_requires_a_successful_recover(self):
        ledger = rl.RecoveryLedger(rl.MemoryStore(), now=_Clock())
        for call in (
            lambda: ledger.state,
            lambda: ledger.begin("T1", [_bump(1)]),
            lambda: ledger.commit(),
            lambda: ledger.update("T1", [_bump(1)]),
        ):
            with self.assertRaises(rl.RecoveryError) as ctx:
                call()
            self.assertEqual(ctx.exception.reason, rl.REASON_NOT_RECOVERED)

    def test_initial_state_only_seeds_a_fresh_store(self):
        store = rl.MemoryStore()
        rl.RecoveryLedger.open(store, initial_state={"counters": {"rebuilds": 7}}, now=_Clock()).update(
            "T1", [_bump(1)]
        )
        reopened = rl.RecoveryLedger.open(store, initial_state={"counters": {"rebuilds": 100}}, now=_Clock())
        self.assertEqual(reopened.state["counters"]["rebuilds"], 8)  # committed wins, seed ignored

    def test_duplicate_txn_id_after_commit_refused_without_new_effect(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.begin("T1", [_bump(1)])
        self.assertEqual(ctx.exception.reason, rl.REASON_DUPLICATE_TXN)
        self.assertEqual(ledger.state["counters"]["rebuilds"], 1)
        self.assertEqual(ledger.seq, 1)


# ---------------------------------------------------------------------------
# D2 -- acceptance 1: interrupted update resumes, no duplicate effects.
# ---------------------------------------------------------------------------
class InterruptedResumeTests(unittest.TestCase):
    def test_interrupted_update_resumes_without_duplicate_effects(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.begin("T1", [_bump(1), _set_note("resumed")])
        # the process dies here: no commit, the intent is durable
        resumed = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(resumed.last_recovery["outcome"], rl.OUTCOME_RESUMED)
        self.assertEqual(resumed.last_recovery["txn_id"], "T1")
        self.assertEqual(resumed.state["counters"]["rebuilds"], 1)  # applied once
        self.assertEqual(resumed.state["note"], "resumed")
        self.assertEqual(resumed.seq, 1)
        self.assertEqual(resumed.applied_txns, ("T1",))
        self.assertIsNone(store.read(rl.INTENT_NAME))
        # a further restart must not replay the transaction
        again = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(again.last_recovery["outcome"], rl.OUTCOME_CLEAN)
        self.assertEqual(again.state["counters"]["rebuilds"], 1)

    def test_repeated_restarts_never_replay(self):
        store = rl.MemoryStore()
        rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock()).begin("T1", [_bump(1)])
        for _ in range(3):
            ledger = rl.RecoveryLedger.open(store, now=_Clock())
            self.assertEqual(ledger.state["counters"]["rebuilds"], 1)
            self.assertEqual(ledger.applied_txns, ("T1",))

    def test_resume_applies_on_top_of_last_committed_state(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T0", [_bump(5), _set_note("committed-before-crash")])
        ledger.begin("T1", [_bump(3)])
        resumed = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(resumed.last_recovery["from_seq"], 1)
        self.assertEqual(resumed.last_recovery["to_seq"], 2)
        self.assertEqual(resumed.state["counters"]["rebuilds"], 8)  # 5 committed + 3 resumed
        self.assertEqual(resumed.state["note"], "committed-before-crash")

    def test_crash_after_checkpoint_publish_before_intent_clear_does_not_duplicate(self):
        store = _IntentClearCrashStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.begin("T1", [_bump(1)])
        store.arm()
        with self.assertRaises(OSError):
            ledger.commit()
        # the intent file is still there, but the effects are already durable
        self.assertIsNotNone(store.read(rl.INTENT_NAME))
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_ALREADY)
        self.assertEqual(reopened.last_recovery["txn_id"], "T1")
        self.assertEqual(reopened.state["counters"]["rebuilds"], 1)  # not 2
        self.assertEqual(reopened.seq, 1)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).state["counters"]["rebuilds"], 1)

    def test_crash_during_intent_staging_applies_nothing(self):
        store = _StageCrashStore(target=rl.INTENT_NAME)
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        store.arm()
        with self.assertRaises(OSError):
            ledger.begin("T1", [_bump(1)])
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(reopened.seq, 0)
        self.assertEqual(reopened.state["counters"]["rebuilds"], 0)
        self.assertEqual(reopened.applied_txns, ())
        # the caller simply re-issues the transaction
        reopened.update("T1", [_bump(1)])
        self.assertEqual(reopened.state["counters"]["rebuilds"], 1)

    def test_crash_during_checkpoint_staging_resumes_exactly_once(self):
        store = _StageCrashStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T0", [_bump(5)])
        ledger.begin("T1", [_bump(1)])
        store.arm()
        with self.assertRaises(OSError):
            ledger.commit()
        self.assertEqual(json.loads(store.read(rl.CHECKPOINT_NAME))["seq"], 1)
        resumed = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(resumed.last_recovery["outcome"], rl.OUTCOME_RESUMED)
        self.assertEqual(resumed.last_recovery["discarded_temps"], [rl.CHECKPOINT_NAME])
        self.assertEqual(resumed.state["counters"]["rebuilds"], 6)  # once, not 11
        self.assertEqual(resumed.seq, 2)

    def test_crash_between_begin_and_commit_then_caller_reissues_same_txn(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.begin("T1", [_bump(1)])
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        # the resume already committed it: a re-issue must be refused, not doubled
        with self.assertRaises(rl.RecoveryError) as ctx:
            reopened.update("T1", [_bump(1)])
        self.assertEqual(ctx.exception.reason, rl.REASON_DUPLICATE_TXN)
        self.assertEqual(reopened.state["counters"]["rebuilds"], 1)


# ---------------------------------------------------------------------------
# D3 -- acceptance 2: restart after partial write keeps prior state + outcome.
# ---------------------------------------------------------------------------
class PartialWriteRecoveryTests(unittest.TestCase):
    def test_stray_partial_checkpoint_temp_preserves_state_and_records_outcome(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        # power loss mid-write left only a partial staging file, nothing pending
        store.stage(rl.CHECKPOINT_NAME, committed[: len(committed) // 2])

        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        event = reopened.last_recovery
        self.assertEqual(event["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(event["discarded_temps"], [rl.CHECKPOINT_NAME])
        self.assertEqual(event["from_seq"], 1)
        self.assertEqual(event["to_seq"], 1)
        # prior committed state is preserved byte-for-byte, no mixed state
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        self.assertEqual(reopened.state, ledger.state)
        self.assertEqual(store.temps(), ())
        # ... and the recovery outcome is durably recorded
        log = json.loads(store.read(rl.RECOVERY_NAME))
        recorded = log["events"][-1]
        self.assertEqual(recorded["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(recorded["state_sha256"], event["state_sha256"])
        self.assertEqual(log["schema"], rl.RECOVERY_SCHEMA)

    def test_local_store_crash_mid_write_leaves_final_bytes_untouched(self):
        with tempfile.TemporaryDirectory(prefix="outer-") as outer:
            pathlib.Path(outer, "sentinel.txt").write_text("do-not-touch")
            root = pathlib.Path(outer, "ledger")
            store = _LocalStageCrashStore(root)
            ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
            ledger.update("T1", [_bump(1)])
            committed = (root / rl.CHECKPOINT_NAME).read_bytes()

            store.arm()
            reopened = rl.RecoveryLedger.open(store, now=_Clock())
            reopened.begin("T2", [_bump(1)])
            with self.assertRaises(OSError):
                reopened.commit()

            self.assertEqual((root / rl.CHECKPOINT_NAME).read_bytes(), committed)
            temp = root / (rl.CHECKPOINT_NAME + rl.TEMP_SUFFIX)
            self.assertTrue(temp.is_file())
            self.assertLess(temp.stat().st_size, len(committed))  # partial, not committed

            recovered = rl.RecoveryLedger.open(store, now=_Clock())
            self.assertEqual(recovered.last_recovery["outcome"], rl.OUTCOME_RESUMED)
            self.assertEqual(recovered.last_recovery["discarded_temps"], [rl.CHECKPOINT_NAME])
            self.assertEqual(recovered.state["counters"]["rebuilds"], 2)
            self.assertEqual(recovered.seq, 2)
            self.assertFalse(temp.exists())
            # confinement: only this store's files, nothing outside the root
            self.assertEqual(sorted(p.name for p in root.iterdir()), sorted(store.names()))
            self.assertEqual(
                sorted(p.name for p in pathlib.Path(outer).iterdir()), ["ledger", "sentinel.txt"]
            )

    def test_crash_before_atomic_replace_preserves_prior_committed_state(self):
        store = _ReplaceCrashStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T2", [_bump(1)])
        store.arm()
        with self.assertRaises(OSError):
            ledger.commit()

        temp = store.read(rl.CHECKPOINT_NAME + rl.TEMP_SUFFIX)
        self.assertIsNotNone(temp)  # fully staged new payload...
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)  # ...but never visible
        self.assertEqual(json.loads(temp)["seq"], 2)

        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_RESUMED)
        self.assertEqual(reopened.last_recovery["discarded_temps"], [rl.CHECKPOINT_NAME])
        self.assertEqual(reopened.seq, 2)
        self.assertEqual(reopened.state["counters"]["rebuilds"], 2)

    def test_restart_after_partial_write_accepts_the_next_transaction(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        store.stage(rl.CHECKPOINT_NAME, b"{\"schema\":\"jarvis.recovery_ledger/1\",\"seq\": 9")
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        reopened.update("T2", [_bump(1), _set_note("after-partial")])
        final = json.loads(store.read(rl.CHECKPOINT_NAME))
        self.assertEqual(final["seq"], 2)
        self.assertEqual(final["state"]["note"], "after-partial")
        self.assertEqual(final["applied_txns"], ["T1", "T2"])

    def test_recovery_leaves_no_staging_files_behind(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        store.stage(rl.CHECKPOINT_NAME, b"partial-a")
        store.stage(rl.RECOVERY_NAME, b"partial-b")
        store.stage(rl.INTENT_NAME, b"partial-c")
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["discarded_temps"], sorted(
            [rl.CHECKPOINT_NAME, rl.RECOVERY_NAME, rl.INTENT_NAME]
        ))
        self.assertEqual(store.temps(), ())


# ---------------------------------------------------------------------------
# D4 -- acceptance 3: a corrupt checkpoint fails closed.
# ---------------------------------------------------------------------------
class CorruptCheckpointTests(unittest.TestCase):
    @staticmethod
    def _committed_store() -> tuple:
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1), _set_note("committed")])
        return store, ledger

    def _assert_fail_closed(self, store, original, reason=rl.REASON_CORRUPT_CHECKPOINT):
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, reason)
        # nothing advanced, nothing recorded, evidence untouched
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), original)
        self.assertEqual(json.loads(store.read(rl.RECOVERY_NAME))["events"][-1]["outcome"],
                         rl.OUTCOME_FRESH)
        ledger = rl.RecoveryLedger(store, now=_Clock())
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.begin("T9", [_bump(1)])
        self.assertEqual(ctx.exception.reason, rl.REASON_NOT_RECOVERED)

    def test_garbage_bytes_fail_closed(self):
        store, _ = self._committed_store()
        original = b"this is not json at all \x00\xff"
        store.files[rl.CHECKPOINT_NAME] = original
        self._assert_fail_closed(store, original)

    def test_truncated_checkpoint_fails_closed(self):
        store, _ = self._committed_store()
        original = store.read(rl.CHECKPOINT_NAME)
        store.files[rl.CHECKPOINT_NAME] = original[: len(original) // 2]
        self._assert_fail_closed(store, store.read(rl.CHECKPOINT_NAME))

    def test_empty_checkpoint_file_fails_closed(self):
        store, _ = self._committed_store()
        store.files[rl.CHECKPOINT_NAME] = b""
        self._assert_fail_closed(store, b"")

    def test_altered_state_with_stale_seal_fails_closed(self):
        store, _ = self._committed_store()
        original = store.read(rl.CHECKPOINT_NAME)
        payload = json.loads(original)
        payload["state"]["counters"]["rebuilds"] = 999  # release state "advanced"
        store.files[rl.CHECKPOINT_NAME] = json.dumps(payload).encode("utf-8")
        self._assert_fail_closed(store, store.read(rl.CHECKPOINT_NAME))

    def test_altered_seal_itself_fails_closed(self):
        store, _ = self._committed_store()
        original = store.read(rl.CHECKPOINT_NAME)
        payload = json.loads(original)
        seal = payload["payload_sha256"]
        payload["payload_sha256"] = ("0" if seal[0] != "0" else "1") + seal[1:]
        store.files[rl.CHECKPOINT_NAME] = json.dumps(payload).encode("utf-8")
        self._assert_fail_closed(store, store.read(rl.CHECKPOINT_NAME))

    def test_resealed_payload_with_invalid_seq_still_fails_closed(self):
        # an attacker who can re-hash still cannot smuggle an impossible value
        store, _ = self._committed_store()
        payload = json.loads(store.read(rl.CHECKPOINT_NAME))
        payload.pop("payload_sha256")
        payload["seq"] = -1
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        original = json.dumps(payload).encode("utf-8")
        store.files[rl.CHECKPOINT_NAME] = original
        self._assert_fail_closed(store, original)

    def test_resealed_payload_with_non_object_state_fails_closed(self):
        store, _ = self._committed_store()
        payload = json.loads(store.read(rl.CHECKPOINT_NAME))
        payload.pop("payload_sha256")
        payload["state"] = ["not", "an", "object"]
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        original = json.dumps(payload).encode("utf-8")
        store.files[rl.CHECKPOINT_NAME] = original
        self._assert_fail_closed(store, original)

    def test_wrong_schema_fails_closed(self):
        store, _ = self._committed_store()
        payload = json.loads(store.read(rl.CHECKPOINT_NAME))
        payload.pop("payload_sha256")
        payload["schema"] = "jarvis.recovery_ledger/2"
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        original = json.dumps(payload).encode("utf-8")
        store.files[rl.CHECKPOINT_NAME] = original
        self._assert_fail_closed(store, original)

    def test_corrupt_checkpoint_does_not_advance_release_inventory(self):
        store = rl.MemoryStore()
        inventory = ri.build_inventory(_manifest())
        ledger = rl.RecoveryLedger.open(
            store, initial_state={"inventory": inventory, "counters": {"rebuilds": 0}}, now=_Clock()
        )
        ledger.update("T1", [_bump(1)])
        honest = store.read(rl.CHECKPOINT_NAME)
        committed_state = ledger.state
        # adversarial: forge an "advanced" release state inside the file
        payload = json.loads(honest)
        payload["state"]["inventory"]["source_version"] = "0.0.evil"
        forged = json.dumps(payload).encode("utf-8")
        store.files[rl.CHECKPOINT_NAME] = forged
        log_before = store.read(rl.RECOVERY_NAME)

        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_CHECKPOINT)
        # fail closed: the forged state is refused, never adopted, never rewritten
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), forged)
        self.assertEqual(store.read(rl.RECOVERY_NAME), log_before)
        # the last honest committed state is intact and matches what was committed
        honest_payload = json.loads(honest)
        seal = honest_payload.pop("payload_sha256")
        self.assertEqual(rl.digest(rl.canonical(honest_payload).encode("utf-8")), seal)
        self.assertEqual(honest_payload["state"], committed_state)
        self.assertEqual(honest_payload["state"]["inventory"]["source_version"], "9.9.9")
        self.assertEqual(honest_payload["applied_txns"], ["T1"])

    def test_corrupt_intent_fails_closed(self):
        store, ledger = self._committed_store()
        committed = store.read(rl.CHECKPOINT_NAME)
        store.files[rl.INTENT_NAME] = b"\x00not-an-intent"
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_INTENT)
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)

    def test_structurally_invalid_but_resealed_intent_fails_closed(self):
        store, _ = self._committed_store()
        payload = {
            "schema": rl.INTENT_SCHEMA,
            "txn_id": "T9",
            "state_seq": 1,
            "ops": [{"op": "explode", "path": ["counters"]}],
            "staged_at": 1.0,
        }
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        store.files[rl.INTENT_NAME] = json.dumps(payload).encode("utf-8")
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_INTENT)

    def test_intent_staged_at_wrong_seq_fails_closed(self):
        store, _ = self._committed_store()
        payload = {
            "schema": rl.INTENT_SCHEMA,
            "txn_id": "T9",
            "state_seq": 42,
            "ops": [_bump(1)],
            "staged_at": 1.0,
        }
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        store.files[rl.INTENT_NAME] = json.dumps(payload).encode("utf-8")
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_INTENT)

    def test_unresolved_invalid_resume_fails_closed_without_advancing(self):
        store, _ = self._committed_store()
        # a well-formed intent whose op cannot be replayed (missing target)
        payload = {
            "schema": rl.INTENT_SCHEMA,
            "txn_id": "T9",
            "state_seq": 1,
            "ops": [{"op": "remove", "path": ["counters", "absent"]}],
            "staged_at": 1.0,
        }
        payload["payload_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        store.files[rl.INTENT_NAME] = json.dumps(payload).encode("utf-8")
        original = store.read(rl.CHECKPOINT_NAME)
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), original)
        self.assertEqual(json.loads(store.read(rl.CHECKPOINT_NAME))["seq"], 1)


# ---------------------------------------------------------------------------
# D5 -- acceptance 4: a crash during the checkpoint write never mixes state.
# ---------------------------------------------------------------------------
class NoMixedStateTests(unittest.TestCase):
    def test_stage_crash_never_produces_a_visible_partial_checkpoint(self):
        store = _StageCrashStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T2", [_set_note("uncommitted"), _bump(1)])
        store.arm()
        with self.assertRaises(OSError):
            ledger.commit()

        visible = store.read(rl.CHECKPOINT_NAME)
        # the visible file is still the previous, fully valid committed state
        payload = json.loads(visible)
        seal = payload.pop("payload_sha256")
        self.assertEqual(rl.digest(rl.canonical(payload).encode("utf-8")), seal)
        self.assertEqual(visible, committed)
        self.assertEqual(payload["seq"], 1)
        self.assertNotIn("uncommitted", rl.canonical(payload["state"]))
        # the uncommitted state exists only in a partial, invisible .tmp
        temp = store.read(rl.CHECKPOINT_NAME + rl.TEMP_SUFFIX)
        self.assertIsNotNone(temp)
        self.assertGreater(len(temp), 0)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(temp)

    def test_replace_crash_keeps_old_state_and_new_state_fully_separate(self):
        store = _ReplaceCrashStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T2", [_set_note("uncommitted")])
        store.arm()
        with self.assertRaises(OSError):
            ledger.commit()

        staged = json.loads(store.read(rl.CHECKPOINT_NAME + rl.TEMP_SUFFIX))
        staged_seal = staged.pop("payload_sha256")
        self.assertEqual(rl.digest(rl.canonical(staged).encode("utf-8")), staged_seal)
        self.assertEqual(staged["state"]["note"], "uncommitted")
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        self.assertNotIn("uncommitted", rl.canonical(json.loads(committed)["state"]))

    def test_intent_and_checkpoint_are_consistent_after_any_crash_point(self):
        # crash while staging the intent -> no intent, nothing applied
        store = _StageCrashStore(target=rl.INTENT_NAME)
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        store.arm()
        with self.assertRaises(OSError):
            ledger.begin("T1", [_bump(1)])
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertIsNotNone(store.read(rl.INTENT_NAME + rl.TEMP_SUFFIX))
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.applied_txns, ())
        self.assertEqual(reopened.seq, 0)

        # crash while staging the checkpoint -> intent pending, old state
        store2 = _StageCrashStore()
        ledger2 = rl.RecoveryLedger.open(store2, initial_state=_state(), now=_Clock())
        ledger2.begin("T1", [_bump(1)])
        store2.arm()
        with self.assertRaises(OSError):
            ledger2.commit()
        self.assertIsNotNone(store2.read(rl.INTENT_NAME))
        self.assertEqual(json.loads(store2.read(rl.CHECKPOINT_NAME))["seq"], 0)  # baseline only
        reopened2 = rl.RecoveryLedger.open(store2, now=_Clock())
        self.assertEqual(reopened2.last_recovery["outcome"], rl.OUTCOME_RESUMED)
        self.assertEqual(reopened2.state["counters"]["rebuilds"], 1)

    def test_publish_is_never_called_when_the_candidate_is_invalid(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        ledger.update("T1", [_bump(1)])
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T2", [{"op": "remove", "path": ["counters", "absent"]}])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        self.assertEqual(store.temps(), ())


# ---------------------------------------------------------------------------
# D6 -- adversarial operation / transaction validation.
# ---------------------------------------------------------------------------
class OperationValidationTests(unittest.TestCase):
    def _open(self) -> tuple:
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())
        return store, ledger

    def test_invalid_ops_are_refused_before_anything_is_staged(self):
        bad_ops = [
            [],
            "not-a-list",
            {},
            [{}],
            [123],
            [None],
            [{"op": "explode", "path": ["note"]}],
            [{"op": "set"}],
            [{"op": "set", "path": []}],
            [{"op": "set", "path": ""}],
            [{"op": "set", "path": ["a", ""]}],
            [{"op": "set", "path": ["a"], "value": object()}],
            [{"op": "remove"}],
            [{"op": "remove", "path": []}],
            [{"op": "bump", "path": ["counters", "rebuilds"]}],
            [{"op": "bump", "path": ["counters", "rebuilds"], "delta": True}],
            [{"op": "bump", "path": ["counters", "rebuilds"], "delta": 1.5}],
            [{"op": "bump", "path": ["counters", "rebuilds"], "delta": "2"}],
            [{"op": "bump", "path": ["counters", "rebuilds"], "delta": None}],
        ]
        for ops in bad_ops:
            with self.subTest(ops=repr(ops)):
                store, ledger = self._open()
                with self.assertRaises(rl.RecoveryError) as ctx:
                    ledger.begin("T1", ops)
                self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_OP)
                self.assertIsNone(store.read(rl.INTENT_NAME))
                self.assertEqual(ledger.seq, 0)
                self.assertEqual(ledger.state, _state())

    def test_unknown_extra_key_is_tolerated_only_when_valid(self):
        # an unknown sibling key does not mask a valid op
        store, ledger = self._open()
        ledger.update("T1", [{"op": "bump", "path": ["counters", "rebuilds"], "delta": 2, "note": "x"}])
        self.assertEqual(ledger.state["counters"]["rebuilds"], 2)

    def test_invalid_txn_ids_refused(self):
        for txn in ("", "   ", None, 7, ["T1"]):
            with self.subTest(txn=txn):
                store, ledger = self._open()
                with self.assertRaises(rl.RecoveryError) as ctx:
                    ledger.begin(txn, [_bump(1)])
                self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_TXN)
                self.assertIsNone(store.read(rl.INTENT_NAME))

    def test_remove_missing_target_aborts_and_allows_a_retry(self):
        store, ledger = self._open()
        ledger.begin("T1", [{"op": "remove", "path": ["counters", "absent"]}])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(ledger.seq, 0)
        self.assertEqual(ledger.applied_txns, ())
        # the failed txn left no trace: the same id can be re-issued correctly
        ledger.update("T1", [_bump(1)])
        self.assertEqual(ledger.state["counters"]["rebuilds"], 1)
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).state["counters"]["rebuilds"], 1)

    def test_set_into_a_missing_container_is_refused(self):
        store, ledger = self._open()
        ledger.begin("T1", [{"op": "set", "path": ["absent", "child"], "value": 1}])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertIsNone(store.read(rl.INTENT_NAME))

    def test_set_through_a_non_object_container_is_refused(self):
        store, ledger = self._open()
        ledger.begin("T1", [_set_note("scalar")])
        ledger.commit()
        ledger.begin("T2", [{"op": "set", "path": ["note", "child"], "value": 1}])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertEqual(ledger.state["note"], "scalar")

    def test_bump_on_a_non_integer_counter_is_refused(self):
        store, ledger = self._open()
        ledger.update("T0", [{"op": "set", "path": ["counters", "rebuilds"], "value": "many"}])
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(ledger.state["counters"]["rebuilds"], "many")

    def test_bump_on_a_boolean_counter_is_refused(self):
        store, ledger = self._open()
        ledger.update("T0", [{"op": "set", "path": ["counters", "rebuilds"], "value": True}])
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)

    def test_bump_boundaries_initialize_and_accumulate(self):
        ledger = rl.RecoveryLedger.open(rl.MemoryStore(), initial_state={"counters": {}}, now=_Clock())
        ledger.update("T1", [_bump(0)])
        self.assertEqual(ledger.state["counters"]["rebuilds"], 0)  # missing counter starts at 0
        ledger.update("T2", [_bump(-3)])
        self.assertEqual(ledger.state["counters"]["rebuilds"], -3)
        ledger.update("T3", [_bump(3)])
        self.assertEqual(ledger.state["counters"]["rebuilds"], 0)

    def test_bump_into_a_missing_parent_container_is_refused(self):
        store = rl.MemoryStore()
        ledger = rl.RecoveryLedger.open(store, initial_state={"note": "clean"}, now=_Clock())
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit()
        self.assertEqual(ctx.exception.reason, rl.REASON_MISSING_TARGET)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(ledger.state, {"note": "clean"})

    def test_non_serializable_op_value_is_refused_before_staging(self):
        store, ledger = self._open()
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.begin("T1", [{"op": "set", "path": ["note"], "value": {"k": {1, 2}}}])
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_OP)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(ledger.state, _state())

    def test_non_dict_initial_state_is_refused(self):
        for bad in ([1, 2], "state", 5, ("t",)):
            with self.subTest(initial=bad):
                with self.assertRaises(rl.RecoveryError) as ctx:
                    rl.RecoveryLedger.open(rl.MemoryStore(), initial_state=bad, now=_Clock())
                self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)

    def test_validate_hook_can_reject_and_the_intent_is_cleared(self):
        store, ledger = self._open()
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T1", [_bump(1)])

        def reject(candidate):
            self.assertEqual(candidate["counters"]["rebuilds"], 1)
            candidate["counters"]["rebuilds"] = 999  # mutating the copy is useless
            raise ValueError("policy says no")

        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit(validate=reject)
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)
        self.assertIn("policy", str(ctx.exception))
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        self.assertEqual(ledger.state["counters"]["rebuilds"], 0)
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).seq, 0)

    def test_validate_returning_false_is_refused(self):
        store, ledger = self._open()
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit(validate=lambda candidate: False)
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)
        self.assertIsNone(store.read(rl.INTENT_NAME))

    def test_validate_returning_a_truthy_value_commits(self):
        store, ledger = self._open()
        ledger.begin("T1", [_bump(1)])
        report = ledger.commit(validate=lambda candidate: "accepted")
        self.assertEqual(report["seq"], 1)
        self.assertEqual(ledger.state["counters"]["rebuilds"], 1)

    def test_invalid_health_aborts_before_any_write(self):
        store, ledger = self._open()
        committed = store.read(rl.CHECKPOINT_NAME)
        ledger.begin("T1", [_bump(1)])
        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit(health={"status": "OK", "tier": None})
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_HEALTH)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)


# ---------------------------------------------------------------------------
# D7 -- host-health projection honesty (real telemetry snapshots).
# ---------------------------------------------------------------------------
class HealthProjectionTests(unittest.TestCase):
    def _open(self) -> tuple:
        store = rl.MemoryStore()
        return store, rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())

    def test_ok_snapshot_is_projected_and_persists_across_restart(self):
        snapshot = _ok_snapshot()
        self.assertEqual(snapshot["status"], ht.STATUS_OK)
        store, ledger = self._open()
        ledger.update("T1", [_bump(1)], health=snapshot)
        projected = ledger.health
        self.assertEqual(projected["status"], rl.STATUS_OK)
        self.assertEqual(projected["tier"], snapshot["tier"])
        self.assertEqual(projected["snapshot_sha256"], snapshot["snapshot_sha256"])
        self.assertTrue(rl.heartbeat_ok(projected))

        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.health, projected)
        self.assertEqual(
            json.loads(store.read(rl.CHECKPOINT_NAME))["health"]["tier"], snapshot["tier"]
        )

    def test_unknown_snapshot_carries_no_tier_and_no_heartbeat(self):
        snapshot = _unknown_snapshot()
        self.assertEqual(snapshot["status"], ht.STATUS_UNKNOWN)
        self.assertIsNone(snapshot["tier"])
        store, ledger = self._open()
        ledger.update("T1", [_bump(1)], health=snapshot)
        projected = ledger.health
        self.assertEqual(projected["status"], rl.STATUS_UNKNOWN)
        self.assertIsNone(projected["tier"])
        self.assertFalse(rl.heartbeat_ok(projected))
        self.assertFalse(ht.is_heartbeat_ok(snapshot))
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertIsNone(reopened.health["tier"])

    def test_forged_heartbeat_shapes_are_rejected(self):
        for bad in (
            {"status": "OK", "tier": None},                              # beat without tier
            {"status": "UNKNOWN", "tier": "NOMINAL"},                    # tier on UNKNOWN
            {"status": "STALE", "tier": "NOMINAL"},                       # unknown status
            {"status": "OK"},                                             # no tier at all
            {"status": "OK", "tier": "GREEN"},                           # bogus tier
            {"status": "OK", "tier": "NOMINAL", "snapshot_sha256": "zz"},
            123,
            "OK",
            ["OK", "NOMINAL"],
        ):
            with self.subTest(health=health_repr(bad)):
                store, ledger = self._open()
                ledger.begin("T1", [_bump(1)])
                with self.assertRaises(rl.RecoveryError) as ctx:
                    ledger.commit(health=bad)
                self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_HEALTH)
                self.assertIsNone(store.read(rl.INTENT_NAME))
                self.assertEqual(ledger.seq, 0)

    def test_health_is_carried_forward_when_a_later_commit_omits_it(self):
        store, ledger = self._open()
        ledger.update("T1", [_bump(1)], health=_ok_snapshot())
        ledger.update("T2", [_bump(1)])
        self.assertEqual(ledger.health["status"], rl.STATUS_OK)
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.health, ledger.health)

    def test_heartbeat_helper_matches_telemetry_semantics(self):
        self.assertTrue(rl.heartbeat_ok({"status": "OK", "tier": "CRITICAL"}))
        self.assertFalse(rl.heartbeat_ok({"status": "OK", "tier": None}))
        self.assertFalse(rl.heartbeat_ok({"status": "UNKNOWN", "tier": None}))
        self.assertFalse(rl.heartbeat_ok(None))


# ---------------------------------------------------------------------------
# D7 -- release-inventory integration (read-only reference target).
# ---------------------------------------------------------------------------
class ReleaseInventoryIntegrationTests(unittest.TestCase):
    def _store_with_inventory(self) -> tuple:
        store = rl.MemoryStore()
        inventory = ri.build_inventory(_manifest())
        ledger = rl.RecoveryLedger.open(
            store, initial_state={"inventory": inventory, "counters": {"rebuilds": 0}}, now=_Clock()
        )
        return store, ledger, inventory

    def test_inventory_state_is_published_and_reopens_identical(self):
        store, ledger, inventory = self._store_with_inventory()
        self.assertEqual(ledger.state["inventory"]["inventory_sha256"], inventory["inventory_sha256"])
        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.state["inventory"], inventory)
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_CLEAN)

    def test_interrupted_inventory_update_resumes_without_duplicate_effects(self):
        store, ledger, prior = self._store_with_inventory()
        rebuilt = ri.build_inventory(_manifest(version="9.9.10", extra="beta"))
        ledger.begin(
            "T-rebuild",
            [
                {"op": "set", "path": ["inventory"], "value": rebuilt},
                _bump(1),
            ],
        )
        # crash: the release inventory update is interrupted before publish
        resumed = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(resumed.last_recovery["outcome"], rl.OUTCOME_RESUMED)
        self.assertEqual(resumed.state["inventory"], rebuilt)            # updated once
        self.assertEqual(resumed.state["counters"]["rebuilds"], 1)      # not 2
        self.assertNotEqual(resumed.state["inventory"]["inventory_sha256"], prior["inventory_sha256"])
        # further restarts must not re-run the update
        again = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(again.state["inventory"], rebuilt)
        self.assertEqual(again.state["counters"]["rebuilds"], 1)

    def test_partial_write_preserves_prior_inventory_and_records_outcome(self):
        store, ledger, prior = self._store_with_inventory()
        committed = store.read(rl.CHECKPOINT_NAME)
        # power loss mid-write: only a partial staging file, no pending intent
        store.stage(rl.CHECKPOINT_NAME, committed[:10])

        reopened = rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(reopened.last_recovery["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(reopened.state["inventory"], prior)
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        recorded = json.loads(store.read(rl.RECOVERY_NAME))["events"][-1]
        self.assertEqual(recorded["outcome"], rl.OUTCOME_PARTIAL)
        self.assertEqual(recorded["state_sha256"], reopened.last_recovery["state_sha256"])

    def test_validate_hook_can_refuse_an_inconsistent_inventory(self):
        store, ledger, prior = self._store_with_inventory()
        ledger.begin("T-bad", [{"op": "set", "path": ["inventory", "source_version"], "value": ""}])
        committed = store.read(rl.CHECKPOINT_NAME)

        def require_consistent(candidate):
            inventory = candidate["inventory"]
            if not inventory["source_version"]:
                raise ValueError("inventory source_version must stay pinned")

        with self.assertRaises(rl.RecoveryError) as ctx:
            ledger.commit(validate=require_consistent)
        self.assertEqual(ctx.exception.reason, rl.REASON_INVALID_STATE)
        self.assertIsNone(store.read(rl.INTENT_NAME))
        self.assertEqual(store.read(rl.CHECKPOINT_NAME), committed)
        self.assertEqual(rl.RecoveryLedger.open(store, now=_Clock()).state["inventory"], prior)


# ---------------------------------------------------------------------------
# D8 -- recovery log integrity, fail-closed corruption, bounding.
# ---------------------------------------------------------------------------
class RecoveryLogTests(unittest.TestCase):
    def _opened(self) -> tuple:
        store = rl.MemoryStore()
        return store, rl.RecoveryLedger.open(store, initial_state=_state(), now=_Clock())

    def test_every_restart_appends_a_hash_bound_event(self):
        store, ledger = self._opened()
        ledger.update("T1", [_bump(1)])
        rl.RecoveryLedger.open(store, now=_Clock())
        log = json.loads(store.read(rl.RECOVERY_NAME))
        self.assertEqual(len(log["events"]), 2)  # fresh + clean
        seal = log.pop("log_sha256")
        self.assertEqual(rl.digest(rl.canonical(log).encode("utf-8")), seal)
        self.assertEqual([e["outcome"] for e in log["events"]],
                         [rl.OUTCOME_FRESH, rl.OUTCOME_CLEAN])

    def test_tampered_log_event_fails_closed(self):
        store, ledger = self._opened()
        ledger.update("T1", [_bump(1)])
        log = json.loads(store.read(rl.RECOVERY_NAME))
        log["events"][-1]["outcome"] = "CLEAN_WHEN_IT_WAS_NOT"
        store.files[rl.RECOVERY_NAME] = json.dumps(log).encode("utf-8")
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_RECOVERY)

    def test_garbage_log_fails_closed_and_preserves_evidence(self):
        store, ledger = self._opened()
        ledger.update("T1", [_bump(1)])
        store.stage(rl.CHECKPOINT_NAME, b"partial-evidence")
        original_log = store.read(rl.RECOVERY_NAME)
        store.files[rl.RECOVERY_NAME] = b"\x00garbage"
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_RECOVERY)
        self.assertEqual(store.read(rl.RECOVERY_NAME), b"\x00garbage")
        # evidence is not waived: the stray staging file survives the refusal
        self.assertIn(rl.CHECKPOINT_NAME, store.temps())
        self.assertEqual(json.loads(store.read(rl.CHECKPOINT_NAME))["seq"], 1)

    def test_log_is_bounded_to_the_last_events(self):
        store = rl.MemoryStore()
        for index in range(rl.KEEP_RECOVERY_EVENTS + 5):
            rl.RecoveryLedger.open(store, initial_state=_state() if index == 0 else None, now=_Clock())
        log = json.loads(store.read(rl.RECOVERY_NAME))
        self.assertEqual(len(log["events"]), rl.KEEP_RECOVERY_EVENTS)
        self.assertEqual(log["events"][-1]["outcome"], rl.OUTCOME_CLEAN)
        self.assertNotIn(rl.OUTCOME_FRESH, [e["outcome"] for e in log["events"][1:]])

    def test_non_object_log_events_fail_closed(self):
        store, ledger = self._opened()
        payload = {"schema": rl.RECOVERY_SCHEMA, "events": ["not-an-event"]}
        payload["log_sha256"] = rl.digest(rl.canonical(payload).encode("utf-8"))
        store.files[rl.RECOVERY_NAME] = json.dumps(payload).encode("utf-8")
        with self.assertRaises(rl.RecoveryError) as ctx:
            rl.RecoveryLedger.open(store, now=_Clock())
        self.assertEqual(ctx.exception.reason, rl.REASON_CORRUPT_RECOVERY)


def health_repr(value) -> str:
    return repr(value)[:60]


if __name__ == "__main__":
    unittest.main()
