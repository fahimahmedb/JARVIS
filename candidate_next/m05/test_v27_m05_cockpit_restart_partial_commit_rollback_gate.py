"""Tests: M05 cockpit restart partial-commit rollback and stale replay gate.

Nominal (N), negative (X), boundary (B) and determinism (C) coverage for
``v27_m05_cockpit_restart_partial_commit_rollback_gate.py``.  No skipped tests.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_cockpit_restart_partial_commit_rollback_gate import (
    PHASES,
    PHASE_APPLY,
    PHASE_FINALIZE,
    PHASE_PREPARE,
    PHASE_RECEIPT_WRITE,
    PHASE_STATE_INTENT,
    PHASE_STATE_WRITE,
    REASON_ACTION_FINALIZED,
    REASON_ACTION_ID_INVALID,
    REASON_ACTION_INVALID,
    REASON_ACTION_NOT_COMMITTED,
    REASON_ACTION_STATE_INVALID,
    REASON_EPOCH_AHEAD,
    REASON_EPOCH_INVALID,
    REASON_JOURNAL_INVALID,
    RECEIPT_SCHEMA,
    REASON_MISSING_RECEIPT,
    REASON_ORPHAN_RECEIPT,
    REASON_PHASE_UNKNOWN,
    REASON_RECEIPT_MISMATCH,
    REASON_RECEIPT_SEAL_MISMATCH,
    REASON_RECEIPT_STATE_MISMATCH,
    REASON_RECOVERY_CONFLICT,
    REASON_RUNTIME_INTERRUPTED,
    REASON_SEQUENCE_INVALID,
    REASON_STALE_EPOCH,
    REASON_STALE_SEQUENCE,
    STATUS_COMMITTED,
    STATUS_PREPARED,
    STATUS_ROLLED_BACK,
    CockpitInterruption,
    CockpitRestartGate,
    CockpitRestartRefusal,
    CockpitStateStore,
    build_receipt,
    receipt_digest,
    state_digest,
)

BASE_STATE = {"applied": 0}
AFTER_STATE = {"applied": 1, "last": "go"}


def ok_action(calls):
    """Nominal cockpit action: counts executions, returns a dict state."""

    def action(state, payload):
        calls.append(copy.deepcopy(payload))
        new = dict(state)
        new["applied"] = new.get("applied", 0) + 1
        new["last"] = (payload or {}).get("message")
        return new

    return action


def raising_action(calls):
    def action(state, payload):
        calls.append(copy.deepcopy(payload))
        raise RuntimeError("downstream cockpit failure")

    return action


def nondict_action(calls):
    def action(state, payload):
        calls.append(copy.deepcopy(payload))
        return ["not", "a", "dict"]

    return action


def new_store(state=None, epoch=0):
    store = CockpitStateStore(epoch=epoch)
    store.set_state(dict(state if state is not None else BASE_STATE))
    return store


class TestInterruptedCommitRecovery(unittest.TestCase):
    """N: acceptance 1 -- one committed or one rolled-back state after restart."""

    def test_interrupted_before_any_durable_record_leaves_store_untouched(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_PREPARE])
        with self.assertRaises(CockpitInterruption) as ctx:
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))
        self.assertEqual(ctx.exception.phase, PHASE_PREPARE)
        self.assertTrue(gate.interrupted)
        restarted = CockpitRestartGate(store)
        self.assertEqual(restarted.recovery["rolled_back"], [])
        self.assertEqual(restarted.recovery["committed"], [])
        self.assertEqual(store.state, BASE_STATE)
        self.assertIsNone(store.journal("act-1"))
        # the sequence was never consumed: the client may retry it verbatim
        self.assertEqual(store.last_sequence, 0)
        self.assertEqual(calls, [])

    def test_interrupted_before_commit_intent_rolls_back_quietly(self):
        for phase in (PHASE_APPLY, PHASE_STATE_INTENT):
            with self.subTest(phase=phase):
                store = new_store()
                calls = []
                gate = CockpitRestartGate(store, faults=[phase])
                with self.assertRaises(CockpitInterruption) as ctx:
                    gate.submit(
                        "act-1",
                        {"message": "go"},
                        epoch=0,
                        sequence=1,
                        action=ok_action(calls),
                    )
                self.assertEqual(ctx.exception.phase, phase)
                self.assertTrue(gate.interrupted)

                restarted = CockpitRestartGate(store)
                report = restarted.recovery
                self.assertEqual(report["rolled_back"], ["act-1"])
                self.assertEqual(report["committed"], [])
                self.assertEqual(report["failures"], [])
                self.assertEqual(store.state, BASE_STATE)
                record = store.journal("act-1")
                self.assertEqual(record["status"], STATUS_ROLLED_BACK)
                # PHASE_APPLY fires before the action runs, STATE_INTENT after it
                self.assertEqual(len(calls), 1 if phase == PHASE_STATE_INTENT else 0)
                self.assertEqual(store.last_sequence, 1)

    def test_interrupted_after_commit_intent_rolls_back(self):
        # State write interrupted: the commit intent is durable, so recovery
        # surfaces the attempt -- but the pre-state is restored.
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_STATE_WRITE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))
        restarted = CockpitRestartGate(store)
        self.assertEqual(restarted.recovery["rolled_back"], ["act-1"])
        self.assertEqual(store.state, BASE_STATE)
        self.assertEqual(len(restarted.recovery["failures"]), 1)

    def test_interrupted_after_receipt_recovers_committed(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_FINALIZE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))

        restarted = CockpitRestartGate(store)
        self.assertEqual(restarted.recovery["committed"], ["act-1"])
        self.assertEqual(restarted.recovery["rolled_back"], [])
        self.assertEqual(restarted.recovery["failures"], [])
        self.assertEqual(store.state, AFTER_STATE)
        self.assertEqual(store.journal("act-1")["status"], STATUS_COMMITTED)
        self.assertEqual(store.receipt("act-1")["state"], AFTER_STATE)
        self.assertEqual(len(calls), 1)

    def test_every_phase_recovers_to_a_single_final_state(self):
        """N: after recovery each action is committed xor rolled back, state exact."""
        for phase in PHASES:
            with self.subTest(phase=phase):
                store = new_store()
                calls = []
                gate = CockpitRestartGate(store, faults=[phase])
                with self.assertRaises(CockpitInterruption):
                    gate.submit(
                        "act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls)
                    )
                restarted = CockpitRestartGate(store)
                records = store.journal_records()
                self.assertLessEqual(len(records), 1)
                if records:
                    self.assertIn(
                        records[0]["status"], (STATUS_COMMITTED, STATUS_ROLLED_BACK)
                    )
                self.assertIn(store.state, (BASE_STATE, AFTER_STATE))
                # recovery never re-executes the action
                executions = len(calls)
                CockpitRestartGate(store)
                self.assertEqual(len(calls), executions)
                # recovery is idempotent: a third restart changes nothing
                before = store.state
                CockpitRestartGate(store)
                self.assertEqual(store.state, before)


class TestResumeViewNoDuplicateExecution(unittest.TestCase):
    """N: acceptance 2 -- same action id and sequence, no second execution."""

    def test_resume_view_reports_same_action_and_sequence(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_FINALIZE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))

        restarted = CockpitRestartGate(store)
        view = restarted.resume_view()
        self.assertEqual(view["action_id"], "act-1")
        self.assertEqual(view["sequence"], 1)
        self.assertEqual(view["epoch"], 0)
        self.assertEqual(view["status"], STATUS_COMMITTED)
        self.assertEqual(view["explicit_failure"], None)
        self.assertEqual(view["state_digest"], state_digest(AFTER_STATE))

        receipt = restarted.replay("act-1")
        self.assertEqual(receipt["state"], AFTER_STATE)
        self.assertEqual(receipt["receipt_sha256"], receipt_digest(receipt))
        self.assertEqual(view["receipt"], receipt)
        self.assertEqual(len(calls), 1)

    def test_idempotent_resubmit_returns_receipt_without_executing(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store)
        first = gate.submit(
            "act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls)
        )
        self.assertEqual(first["replayed"], False)
        self.assertEqual(first["status"], STATUS_COMMITTED)

        restarted = CockpitRestartGate(store)
        again = restarted.submit(
            "act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls)
        )
        self.assertTrue(again["replayed"])
        self.assertEqual(again["receipt"], first["receipt"])
        self.assertEqual(again["sequence"], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(store.state, AFTER_STATE)

        # A fresh, higher sequence on the same action id is also idempotent:
        # it returns the stored receipt and consumes nothing.
        third = restarted.submit(
            "act-1", {"message": "go"}, epoch=0, sequence=99, action=ok_action(calls)
        )
        self.assertTrue(third["replayed"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(store.last_sequence, 1)

    def test_two_actions_resume_view_reports_the_latest(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store)
        gate.submit("act-1", {"message": "a"}, epoch=0, sequence=1, action=ok_action(calls))
        gate.submit("act-2", {"message": "b"}, epoch=0, sequence=2, action=ok_action(calls))
        restarted = CockpitRestartGate(store)
        view = restarted.resume_view()
        self.assertEqual(view["action_id"], "act-2")
        self.assertEqual(view["sequence"], 2)
        self.assertEqual(view["status"], STATUS_COMMITTED)
        self.assertEqual(len(calls), 2)

    def test_resume_view_on_a_fresh_store_is_empty(self):
        store = new_store()
        view = CockpitRestartGate(store).resume_view()
        self.assertIsNone(view["action_id"])
        self.assertIsNone(view["sequence"])
        self.assertIsNone(view["status"])
        self.assertIsNone(view["explicit_failure"])
        self.assertEqual(view["recovery"]["committed"], [])
        self.assertEqual(view["recovery"]["rolled_back"], [])
        self.assertEqual(view["state_digest"], state_digest(BASE_STATE))


class TestStaleReplayRejected(unittest.TestCase):
    """X: acceptance 3 -- stale epoch/sequence replay cannot mutate state."""

    def setUp(self):
        self.store = new_store()
        self.calls = []
        self.gate = CockpitRestartGate(self.store)
        self.gate.submit(
            "act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(self.calls)
        )
        self.digest = state_digest(AFTER_STATE)
        self.store.set_epoch(1)
        self.gate = CockpitRestartGate(self.store)

    def test_stale_epoch_is_refused_without_mutation(self):
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.gate.submit(
                "act-2", {"message": "stale"}, epoch=0, sequence=2, action=ok_action(self.calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_STALE_EPOCH)
        self.assertEqual(state_digest(self.store.state), self.digest)
        self.assertEqual(len(self.calls), 1)
        self.assertIsNone(self.store.journal("act-2"))

    def test_stale_epoch_replay_of_a_known_action_id_is_refused(self):
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.gate.submit(
                "act-1", {"message": "stale"}, epoch=0, sequence=2, action=ok_action(self.calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_STALE_EPOCH)
        self.assertEqual(state_digest(self.store.state), self.digest)
        self.assertEqual(len(self.calls), 1)

    def test_epoch_ahead_of_store_is_refused(self):
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.gate.submit(
                "act-2", {"message": "x"}, epoch=7, sequence=2, action=ok_action(self.calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_AHEAD)
        self.assertEqual(state_digest(self.store.state), self.digest)

    def test_stale_sequence_is_refused_without_mutation(self):
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.gate.submit(
                "act-2", {"message": "x"}, epoch=1, sequence=1, action=ok_action(self.calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_STALE_SEQUENCE)
        self.assertEqual(state_digest(self.store.state), self.digest)
        self.assertEqual(len(self.calls), 1)
        self.assertIsNone(self.store.journal("act-2"))

    def test_sequence_boundaries(self):
        for bad in (0, -1, True, 1.0, "2", None):
            with self.subTest(sequence=bad):
                with self.assertRaises(CockpitRestartRefusal) as ctx:
                    self.gate.submit(
                        "act-2", {"message": "x"}, epoch=1, sequence=bad, action=ok_action(self.calls)
                    )
                self.assertEqual(ctx.exception.reason, REASON_SEQUENCE_INVALID)
        self.assertEqual(state_digest(self.store.state), self.digest)
        # boundary: last_sequence + 1 is admitted, one below is stale
        ok = self.gate.submit(
            "act-2", {"message": "x"}, epoch=1, sequence=2, action=ok_action(self.calls)
        )
        self.assertEqual(ok["status"], STATUS_COMMITTED)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.gate.submit(
                "act-3", {"message": "y"}, epoch=1, sequence=2, action=ok_action(self.calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_STALE_SEQUENCE)

    def test_invalid_epoch_values(self):
        for bad in (True, "1", -1, 0.5):
            with self.subTest(epoch=bad):
                with self.assertRaises(CockpitRestartRefusal) as ctx:
                    self.gate.submit(
                        "act-2", {"message": "x"}, epoch=bad, sequence=2, action=ok_action(self.calls)
                    )
                self.assertEqual(ctx.exception.reason, REASON_EPOCH_INVALID)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitStateStore(epoch=-1)
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_INVALID)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.store.set_epoch(0)  # epochs never move backwards
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_INVALID)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            self.store.set_epoch(True)
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_INVALID)


class TestPartialCommitExplicitFailure(unittest.TestCase):
    """X: acceptance 4 -- partial commit rolled back and surfaced explicitly."""

    def make_partial(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_RECEIPT_WRITE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))
        # mid-crash: the state was persisted, the receipt was not
        self.assertEqual(store.state, AFTER_STATE)
        self.assertIsNone(store.receipt("act-1"))
        self.assertEqual(store.journal("act-1")["status"], "state_written")
        restarted = CockpitRestartGate(store)
        return store, calls, restarted

    def test_partial_commit_rolled_back_with_explicit_failure(self):
        store, calls, restarted = self.make_partial()
        self.assertEqual(store.state, BASE_STATE)
        self.assertEqual(restarted.recovery["rolled_back"], ["act-1"])
        self.assertEqual(restarted.recovery["committed"], [])
        failures = restarted.recovery["failures"]
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["reason"], REASON_MISSING_RECEIPT)
        self.assertTrue(failures[0]["explicit"])
        self.assertEqual(failures[0]["action_id"], "act-1")
        self.assertEqual(failures[0]["sequence"], 1)
        self.assertEqual(store.journal("act-1")["status"], STATUS_ROLLED_BACK)
        self.assertEqual(store.journal("act-1")["rollback_reason"], REASON_MISSING_RECEIPT)
        self.assertIsNone(store.receipt("act-1"))
        self.assertEqual(len(calls), 1)

    def test_explicit_failure_surfaced_by_view_and_raise(self):
        store, calls, restarted = self.make_partial()
        view = restarted.resume_view()
        failure = view["explicit_failure"]
        self.assertIsNotNone(failure)
        self.assertEqual(failure["reason"], REASON_MISSING_RECEIPT)
        self.assertEqual(failure["action_id"], "act-1")
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            restarted.raise_if_failed()
        self.assertEqual(ctx.exception.reason, REASON_MISSING_RECEIPT)
        self.assertIn("receipt is missing", str(ctx.exception))

    def test_explicit_failure_not_duplicated_across_restarts(self):
        store, calls, restarted = self.make_partial()
        again = CockpitRestartGate(store)
        self.assertEqual(again.recovery["failures"], [])
        self.assertEqual(len(store.failures), 1)
        view = again.resume_view()
        self.assertEqual(view["explicit_failure"]["reason"], REASON_MISSING_RECEIPT)
        self.assertEqual(store.state, BASE_STATE)

    def test_rolled_back_action_id_cannot_be_resubmitted(self):
        store, calls, restarted = self.make_partial()
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            restarted.submit(
                "act-1", {"message": "retry"}, epoch=0, sequence=2, action=ok_action(calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_ACTION_FINALIZED)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            restarted.submit(
                "act-1", {"message": "retry"}, epoch=0, sequence=1, action=ok_action(calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_STALE_SEQUENCE)
        self.assertEqual(len(calls), 1)
        self.assertEqual(store.state, BASE_STATE)

    def test_new_action_id_after_failure_commits_normally(self):
        store, calls, restarted = self.make_partial()
        result = restarted.submit(
            "act-2", {"message": "retry"}, epoch=0, sequence=2, action=ok_action(calls)
        )
        self.assertEqual(result["status"], STATUS_COMMITTED)
        self.assertEqual(store.state, {"applied": 1, "last": "retry"})
        # the earlier explicit failure stays visible: negative evidence is not waived
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            restarted.raise_if_failed()
        self.assertEqual(ctx.exception.reason, REASON_MISSING_RECEIPT)

    def test_interrupted_commit_then_restart_then_restart_again_is_stable(self):
        store, calls, restarted = self.make_partial()
        snapshot = {
            "state": store.state,
            "journal": store.journal_records(),
            "failures": store.failures,
        }
        third = CockpitRestartGate(store)
        self.assertEqual(store.state, snapshot["state"])
        self.assertEqual(store.journal_records(), snapshot["journal"])
        self.assertEqual(store.failures, snapshot["failures"])
        self.assertEqual(third.recovery["failures"], [])


class TestActionFailures(unittest.TestCase):
    """X: a failing or misbehaving action rolls back and is explicit."""

    def test_action_exception_rolls_back_explicitly(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.submit(
                "act-1", {"message": "go"}, epoch=0, sequence=1, action=raising_action(calls)
            )
        self.assertEqual(ctx.exception.reason, "ACTION_FAILED")
        self.assertIsNotNone(ctx.exception.__cause__)
        self.assertEqual(store.state, BASE_STATE)
        self.assertEqual(store.journal("act-1")["status"], STATUS_ROLLED_BACK)
        self.assertEqual(store.failures[0]["reason"], "ACTION_FAILED")
        self.assertTrue(store.failures[0]["explicit"])
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.raise_if_failed()
        self.assertEqual(ctx.exception.reason, "ACTION_FAILED")
        # restart keeps the rollback and does not add a missing-receipt failure:
        # the record was already final, so recovery reconciles nothing new
        restarted = CockpitRestartGate(store)
        self.assertEqual(restarted.recovery["rolled_back"], [])
        self.assertEqual(restarted.recovery["committed"], [])
        self.assertEqual(store.journal("act-1")["status"], STATUS_ROLLED_BACK)
        self.assertEqual(len(store.failures), 1)
        self.assertEqual(store.state, BASE_STATE)

    def test_action_returning_non_dict_rolls_back(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.submit(
                "act-1", {"message": "go"}, epoch=0, sequence=1, action=nondict_action(calls)
            )
        self.assertEqual(ctx.exception.reason, REASON_ACTION_STATE_INVALID)
        self.assertEqual(store.state, BASE_STATE)
        self.assertEqual(store.journal("act-1")["status"], STATUS_ROLLED_BACK)
        restarted = CockpitRestartGate(store)
        self.assertEqual(restarted.recovery["failures"], [])

    def test_invalid_action_ids_payload_and_action(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store)
        for bad in ("", "has space", " leading", "a" * 129, 7, None, "ä"):
            with self.subTest(action_id=bad):
                with self.assertRaises(CockpitRestartRefusal) as ctx:
                    gate.submit(
                        bad, {"message": "x"}, epoch=0, sequence=1, action=ok_action(calls)
                    )
                self.assertEqual(ctx.exception.reason, REASON_ACTION_ID_INVALID)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.submit(
                "act-1", "not-a-mapping", epoch=0, sequence=1, action=ok_action(calls)
            )
        self.assertEqual(ctx.exception.reason, "PAYLOAD_INVALID")
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.submit("act-1", {"message": "x"}, epoch=0, sequence=1, action="nope")
        self.assertEqual(ctx.exception.reason, REASON_ACTION_INVALID)
        self.assertEqual(store.state, BASE_STATE)
        self.assertEqual(calls, [])
        self.assertEqual(store.journal_records(), [])

    def test_replay_of_unknown_or_invalid_action_id(self):
        gate = CockpitRestartGate(new_store())
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.replay("act-1")
        self.assertEqual(ctx.exception.reason, REASON_ACTION_NOT_COMMITTED)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.replay("bad id")
        self.assertEqual(ctx.exception.reason, REASON_ACTION_ID_INVALID)

    def test_submit_after_interruption_is_refused(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_RECEIPT_WRITE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))
        self.assertTrue(gate.interrupted)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            gate.submit("act-2", {"message": "x"}, epoch=0, sequence=2, action=ok_action(calls))
        self.assertEqual(ctx.exception.reason, REASON_RUNTIME_INTERRUPTED)
        # reads stay available on the interrupted instance
        self.assertEqual(gate.state, store.state)
        self.assertIsNone(gate.resume_view()["explicit_failure"])

    def test_unknown_fault_phase_is_refused(self):
        store = new_store()
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store, faults=["bogus"])
        self.assertEqual(ctx.exception.reason, REASON_PHASE_UNKNOWN)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store, faults=[PHASE_RECEIPT_WRITE, "typo"])
        self.assertEqual(ctx.exception.reason, REASON_PHASE_UNKNOWN)
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate("not a store")
        self.assertEqual(ctx.exception.reason, REASON_JOURNAL_INVALID)


class TestTornStoreAdversarial(unittest.TestCase):
    """X/B: a torn or tampered durable store fails closed at restart.

    Fixture tampering below simulates torn writes an interrupted process or a
    corrupt state file could leave behind; it never touches the filesystem.
    """

    def commit(self, store, action_id="act-1", sequence=1):
        calls = []
        CockpitRestartGate(store).submit(
            action_id, {"message": "go"}, epoch=store.epoch, sequence=sequence,
            action=ok_action(calls),
        )
        return calls

    def test_forged_receipt_seal_is_refused(self):
        store = new_store()
        self.commit(store)
        store._receipts["act-1"]["receipt_sha256"] = "0" * 64
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_SEAL_MISMATCH)

    def test_state_drift_from_receipt_is_refused(self):
        store = new_store()
        self.commit(store)
        store.set_state({"applied": 99})
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_STATE_MISMATCH)

    def test_orphan_receipt_is_refused(self):
        store = new_store()
        self.commit(store)
        store.put_receipt("ghost", build_receipt("ghost", 0, 9, BASE_STATE))
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_ORPHAN_RECEIPT)

    def test_journal_record_missing_field_is_refused(self):
        store = new_store()
        self.commit(store)
        store._journal["act-1"].pop("before")
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_JOURNAL_INVALID)

    def test_journal_record_with_impossible_epoch_is_refused(self):
        store = new_store()
        self.commit(store)
        store._journal["act-1"]["epoch"] = 99
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_JOURNAL_INVALID)

    def test_journal_record_with_unknown_status_is_refused(self):
        store = new_store()
        self.commit(store)
        store._journal["act-1"]["status"] = "half_done"
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_JOURNAL_INVALID)

    def test_rolled_back_record_suddenly_carrying_a_receipt_is_refused(self):
        store = new_store()
        calls = []
        gate = CockpitRestartGate(store, faults=[PHASE_RECEIPT_WRITE])
        with self.assertRaises(CockpitInterruption):
            gate.submit("act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action(calls))
        CockpitRestartGate(store)  # rolls act-1 back
        store.put_receipt("act-1", build_receipt("act-1", 0, 1, AFTER_STATE))
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_RECOVERY_CONFLICT)

    def test_in_flight_record_shadowed_by_later_commit_is_refused(self):
        store = new_store()
        self.commit(store, "act-1", 1)
        self.commit(store, "act-2", 2)
        # a torn in-flight record must never roll back a later committed one
        store.put_journal(
            {
                "action_id": "act-0",
                "epoch": 0,
                "sequence": 1,
                "status": STATUS_PREPARED,
                "before": dict(BASE_STATE),
            }
        )
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_RECOVERY_CONFLICT)
        self.assertIn("act-0", ctx.exception.detail)

    def test_receipt_identity_mismatch_is_refused(self):
        store = new_store()
        self.commit(store, "act-1", 1)
        self.commit(store, "act-2", 2)
        # act-2's journal record no longer agrees with its sealed receipt
        store._journal["act-2"]["sequence"] = 1
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            CockpitRestartGate(store)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_MISMATCH)


class TestDeterminism(unittest.TestCase):
    """C: canonical digests are byte-stable; receipts verify standalone."""

    def test_state_digest_is_deterministic(self):
        self.assertEqual(state_digest({"a": 1, "b": 2}), state_digest({"b": 2, "a": 1}))
        self.assertNotEqual(state_digest({"a": 1}), state_digest({"a": 2}))

    def test_receipt_seal_roundtrip_and_tamper(self):
        receipt = build_receipt("act-1", 0, 1, AFTER_STATE)
        self.assertEqual(receipt["schema"], RECEIPT_SCHEMA)
        self.assertEqual(receipt["receipt_sha256"], receipt_digest(receipt))
        tampered = copy.deepcopy(receipt)
        tampered["state"]["applied"] = 999
        self.assertNotEqual(receipt_digest(tampered), tampered["receipt_sha256"])

    def test_same_inputs_replay_same_receipt_bytes(self):
        store_a, store_b = new_store(), new_store()
        for store in (store_a, store_b):
            CockpitRestartGate(store).submit(
                "act-1", {"message": "go"}, epoch=0, sequence=1, action=ok_action([])
            )
        self.assertEqual(
            store_a.receipt("act-1"), store_b.receipt("act-1")
        )
        self.assertEqual(
            CockpitRestartGate(store_a).resume_view()["state_digest"],
            CockpitRestartGate(store_b).resume_view()["state_digest"],
        )

    def test_store_rejects_non_mapping_state(self):
        store = new_store()
        with self.assertRaises(CockpitRestartRefusal) as ctx:
            store.set_state(["nope"])
        self.assertEqual(ctx.exception.reason, REASON_ACTION_STATE_INVALID)


if __name__ == "__main__":
    unittest.main()
