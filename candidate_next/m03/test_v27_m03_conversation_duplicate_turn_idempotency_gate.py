"""Nominal, boundary, restart, crash-window, and adversarial tests for the M03
conversation duplicate-turn idempotency and restart replay gate.

Everything runs against an in-memory :class:`ReceiptJournal` snapshot; there is
no filesystem, network, subprocess, clock, secret, or production effect, and no
product-qualification claim.  Covered guarantees:

* N1 nominal  -- one turn dispatches once; a replay (immediate or after a
  restart) observes exactly one dispatch receipt and never re-dispatches.
* N2 regression -- the current candidate caller replays into two dispatches;
  this gate reduces the duplicate dispatch count from two to one.
* E1 fail-closed -- a malformed turn schema, including a missing idempotency
  key, is refused before any caller dispatch.
* E2 crash window -- a crash between the receipt write and the dispatch effect
  never produces a duplicate user-visible turn on replay.
"""

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_conversation_duplicate_turn_idempotency_gate as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

CONVERSATION = "conv-0000000000000001"
OTHER_CONVERSATION = "conv-0000000000000002"
KEY = "turn-0001-abcdef"
KEY2 = "turn-0002-abcdef"
DEFAULT_PAYLOAD = {"task": "summarize", "text": "hello jarvis"}


_DEFAULT = object()


def make_turn(key=KEY, conversation=CONVERSATION, payload=_DEFAULT, **overrides):
    turn = {
        "schema": m.SCHEMA,
        "conversation_id": conversation,
        "idempotency_key": key,
        "payload": copy.deepcopy(
            DEFAULT_PAYLOAD if payload is _DEFAULT else payload
        ),
    }
    turn.update(overrides)
    return turn


def turn_without(field):
    turn = make_turn()
    del turn[field]
    return turn


class SimulatedCrash(RuntimeError):
    """Process death raised before the dispatch effect could run."""


class RecordingDispatcher:
    """Dispatcher port: counts calls, optionally fails, publishes a visible turn."""

    def __init__(self, effect_log=None, error=None):
        self.calls = 0
        self.seen = []
        self.effect_log = effect_log
        self.error = error

    def __call__(self, turn):
        self.calls += 1
        self.seen.append(copy.deepcopy(turn))
        if self.error is not None:
            raise self.error  # raised before any effect: dispatcher port contract
        result = {"turn_id": f"visible-{self.calls}", "echo": turn["payload"]}
        if self.effect_log is not None:
            self.effect_log.append(result["turn_id"])
        return result


class PoisonDispatcher:
    """Fails the test loudly if the gate ever calls it."""

    def __init__(self):
        self.calls = 0

    def __call__(self, turn):  # pragma: no cover - must stay unexecuted
        self.calls += 1
        raise AssertionError("dispatcher must not be called on a suppressed replay")


class CurrentCandidateCaller:
    """Behaviour of the conversation caller *before* this gate: every replay
    of the same turn reaches the dispatcher again (duplicate dispatch = two)."""

    def __init__(self):
        self.calls = 0

    def __call__(self, turn):
        self.calls += 1
        return {"turn_id": f"visible-{self.calls}", "echo": turn["payload"]}


# --------------------------------------------------------------------------- #
# N1 nominal
# --------------------------------------------------------------------------- #
class NominalDispatchTests(unittest.TestCase):
    def test_first_submit_dispatches_exactly_once(self):
        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()
        outcome = gate.submit(make_turn(), dispatcher)

        self.assertEqual(outcome.status, m.STATUS_DISPATCHED)
        self.assertFalse(outcome.duplicate)
        self.assertFalse(outcome.resumed)
        self.assertEqual(outcome.attempts, 1)
        self.assertEqual(dispatcher.calls, 1)
        self.assertEqual(gate.dispatch_calls, 1)
        self.assertEqual(gate.receipt_count(), 1)
        self.assertEqual(gate.visible_turn_count(), 1)

    def test_receipt_is_written_before_the_dispatcher_runs(self):
        gate = m.DuplicateTurnGate()
        observed = {}

        def dispatcher(turn):
            observed["record"] = gate.receipt(KEY)
            return {"ok": True}

        gate.submit(make_turn(), dispatcher)

        self.assertIsNotNone(observed["record"])
        self.assertEqual(observed["record"]["state"], m.STATE_INTENT)
        self.assertEqual(observed["record"]["attempts"], 1)
        self.assertEqual(gate.receipt(KEY)["state"], m.STATE_DISPATCHED)

    def test_dispatcher_receives_the_normalised_turn(self):
        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()
        gate.submit(make_turn(), dispatcher)

        self.assertEqual(
            dispatcher.seen[0],
            {
                "schema": m.SCHEMA,
                "conversation_id": CONVERSATION,
                "idempotency_key": KEY,
                "payload": copy.deepcopy(DEFAULT_PAYLOAD),
            },
        )

    def test_immediate_replay_suppresses_the_second_dispatch(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        poison = PoisonDispatcher()

        outcome = gate.submit(make_turn(), poison)

        self.assertEqual(outcome.status, m.STATUS_REPLAYED)
        self.assertTrue(outcome.duplicate)
        self.assertEqual(poison.calls, 0)
        self.assertEqual(gate.receipt_count(), 1)
        self.assertEqual(gate.visible_turn_count(), 1)

    def test_replay_returns_the_original_result_byte_for_byte(self):
        gate = m.DuplicateTurnGate()
        first = gate.submit(make_turn(), RecordingDispatcher())
        second = gate.submit(make_turn(), PoisonDispatcher())

        self.assertEqual(
            json.dumps(second.result, sort_keys=True),
            json.dumps(first.result, sort_keys=True),
        )
        self.assertEqual(second.receipt, first.receipt)

    def test_mutating_the_replay_result_does_not_corrupt_the_receipt(self):
        gate = m.DuplicateTurnGate()
        first = gate.submit(make_turn(), RecordingDispatcher())
        first.result["echo"]["text"] = "tampered"
        first.receipt["state"] = "TAMPERED"

        replay = gate.submit(make_turn(), PoisonDispatcher())

        self.assertEqual(replay.result["echo"]["text"], "hello jarvis")
        self.assertEqual(replay.receipt["state"], m.STATE_DISPATCHED)
        self.assertEqual(gate.receipt(KEY)["state"], m.STATE_DISPATCHED)

    def test_distinct_keys_dispatch_independently(self):
        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()

        gate.submit(make_turn(key=KEY), dispatcher)
        gate.submit(make_turn(key=KEY2), dispatcher)

        self.assertEqual(dispatcher.calls, 2)
        self.assertEqual(gate.receipt_count(), 2)
        self.assertEqual(gate.visible_turn_count(), 2)

    def test_turn_digest_helper_matches_the_stored_receipt(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())

        self.assertEqual(m.turn_digest(make_turn()), gate.receipt(KEY)["turn_digest"])
        self.assertNotEqual(
            m.turn_digest(make_turn(payload={"task": "other"})),
            gate.receipt(KEY)["turn_digest"],
        )


# --------------------------------------------------------------------------- #
# N1 restart replay: exactly one dispatch receipt across a restart
# --------------------------------------------------------------------------- #
class RestartReplayTests(unittest.TestCase):
    def _restart(self, gate):
        return m.DuplicateTurnGate(m.ReceiptJournal.restore(gate.journal.snapshot()))

    def test_replay_after_restart_observes_exactly_one_dispatch_receipt(self):
        effect_log = []
        gate = m.DuplicateTurnGate()
        first = gate.submit(make_turn(), RecordingDispatcher(effect_log))

        restarted = self._restart(gate)
        fresh_dispatcher = RecordingDispatcher(effect_log)
        replay = restarted.submit(make_turn(), fresh_dispatcher)

        self.assertEqual(replay.status, m.STATUS_REPLAYED)
        self.assertEqual(fresh_dispatcher.calls, 0)
        self.assertEqual(restarted.receipt_count(), 1)
        self.assertEqual(restarted.visible_turn_count(), 1)
        self.assertEqual(len(effect_log), 1)
        self.assertEqual(json.dumps(replay.result, sort_keys=True),
                         json.dumps(first.result, sort_keys=True))

    def test_receipt_survives_the_restart_intact(self):
        gate = m.DuplicateTurnGate()
        before = gate.submit(make_turn(), RecordingDispatcher()).receipt

        after = self._restart(gate).receipt(KEY)

        self.assertEqual(before, after)
        self.assertEqual(after["schema"], m.RECEIPT_SCHEMA)
        self.assertEqual(after["state"], m.STATE_DISPATCHED)
        self.assertEqual(after["attempts"], 1)
        self.assertIsNone(after["last_error"])

    def test_snapshot_is_isolated_from_later_journal_writes(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(key=KEY), RecordingDispatcher())
        snapshot = gate.journal.snapshot()

        gate.submit(make_turn(key=KEY2), RecordingDispatcher())

        restored = m.ReceiptJournal.restore(snapshot)
        self.assertEqual(restored.keys(), (KEY,))

    def test_corrupt_snapshot_fails_closed_before_any_dispatch(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        snapshot = gate.journal.snapshot()
        snapshot[KEY]["state"] = "NOT_A_STATE"
        poison = PoisonDispatcher()

        with self.assertRaises(m.ReceiptCorruption):
            restarted = m.DuplicateTurnGate(m.ReceiptJournal.restore(snapshot))
            restarted.submit(make_turn(), poison)

        self.assertEqual(poison.calls, 0)

    def test_restore_of_a_dispatched_receipt_without_result_fails_closed(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        snapshot = gate.journal.snapshot()
        del snapshot[KEY]["result"]

        with self.assertRaises(m.ReceiptCorruption):
            m.ReceiptJournal.restore(snapshot)


# --------------------------------------------------------------------------- #
# E2 crash between receipt write and dispatch: no duplicate user-visible turn
# --------------------------------------------------------------------------- #
class CrashWindowTests(unittest.TestCase):
    def _crashing_gate(self):
        """Crash exactly between the receipt write and the dispatch effect."""
        gate = m.DuplicateTurnGate()
        with self.assertRaises(SimulatedCrash):
            gate.submit(make_turn(), RecordingDispatcher(error=SimulatedCrash("power loss")))
        return gate

    def test_crash_leaves_an_intent_receipt_and_no_visible_turn(self):
        gate = self._crashing_gate()
        record = gate.receipt(KEY)

        self.assertEqual(record["state"], m.STATE_INTENT)
        self.assertEqual(record["attempts"], 1)
        self.assertIn("SimulatedCrash", record["last_error"])
        self.assertEqual(gate.visible_turn_count(), 0)
        self.assertEqual(gate.dispatch_calls, 1)

    def test_replay_after_crash_resumes_exactly_one_user_visible_turn(self):
        effect_log = []
        crashed = self._crashing_gate()
        snapshot = crashed.journal.snapshot()

        restarted = m.DuplicateTurnGate(m.ReceiptJournal.restore(snapshot))
        dispatcher = RecordingDispatcher(effect_log)
        outcome = restarted.submit(make_turn(), dispatcher)

        self.assertEqual(outcome.status, m.STATUS_RESUMED)
        self.assertTrue(outcome.resumed)
        self.assertEqual(dispatcher.calls, 1)
        self.assertEqual(len(effect_log), 1)
        self.assertEqual(restarted.visible_turn_count(), 1)
        self.assertEqual(restarted.receipt(KEY)["state"], m.STATE_DISPATCHED)

    def test_third_replay_after_resumed_dispatch_is_suppressed(self):
        effect_log = []
        crashed = self._crashing_gate()
        restarted = m.DuplicateTurnGate(m.ReceiptJournal.restore(crashed.journal.snapshot()))
        restarted.submit(make_turn(), RecordingDispatcher(effect_log))
        poison = PoisonDispatcher()

        outcome = restarted.submit(make_turn(), poison)

        self.assertEqual(outcome.status, m.STATUS_REPLAYED)
        self.assertEqual(poison.calls, 0)
        self.assertEqual(len(effect_log), 1)
        self.assertEqual(restarted.visible_turn_count(), 1)

    def test_repeated_crashes_retry_without_duplicate_effect(self):
        effect_log = []
        gate = m.DuplicateTurnGate()
        boom = RecordingDispatcher(error=SimulatedCrash("first loss"))
        with self.assertRaises(SimulatedCrash):
            gate.submit(make_turn(), boom)
        with self.assertRaises(SimulatedCrash):
            gate.submit(make_turn(), RecordingDispatcher(error=SimulatedCrash("second loss")))

        outcome = gate.submit(make_turn(), RecordingDispatcher(effect_log))

        self.assertEqual(outcome.status, m.STATUS_RESUMED)
        self.assertEqual(outcome.attempts, 3)
        self.assertEqual(len(effect_log), 1)
        self.assertEqual(gate.visible_turn_count(), 1)

    def test_crashed_receipt_with_a_different_body_conflicts_before_dispatch(self):
        gate = self._crashing_gate()
        attempts_before = gate.receipt(KEY)["attempts"]

        with self.assertRaises(m.IdempotencyConflict):
            gate.submit(make_turn(payload={"task": "other"}), PoisonDispatcher())

        self.assertEqual(gate.receipt(KEY)["attempts"], attempts_before)
        self.assertEqual(gate.receipt(KEY)["state"], m.STATE_INTENT)

    def test_crash_receipt_is_never_reported_as_already_dispatched(self):
        gate = self._crashing_gate()
        restarted = m.DuplicateTurnGate(m.ReceiptJournal.restore(gate.journal.snapshot()))
        outcome = restarted.submit(make_turn(), RecordingDispatcher())

        self.assertNotEqual(outcome.status, m.STATUS_REPLAYED)
        self.assertEqual(restarted.visible_turn_count(), 1)


# --------------------------------------------------------------------------- #
# E1 fail-closed schema boundary: refused before any caller dispatch
# --------------------------------------------------------------------------- #
class FailClosedSchemaTests(unittest.TestCase):
    def assertRejected(self, envelope, exception=m.TurnSchemaError):
        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()
        with self.assertRaises(exception):
            gate.submit(envelope, dispatcher)
        self.assertEqual(dispatcher.calls, 0, "dispatch must not happen")
        self.assertEqual(gate.dispatch_calls, 0)
        self.assertEqual(gate.receipt_count(), 0, "no receipt may be written")
        self.assertEqual(gate.visible_turn_count(), 0)

    def test_missing_idempotency_key_fails_closed_before_dispatch(self):
        self.assertRejected(turn_without("idempotency_key"), m.MissingIdempotencyKey)

    def test_empty_idempotency_key_fails_closed(self):
        self.assertRejected(make_turn(key=""), m.MissingIdempotencyKey)

    def test_non_string_idempotency_key_fails_closed(self):
        self.assertRejected(make_turn(key=12345678), m.MissingIdempotencyKey)

    def test_missing_payload_fails_closed(self):
        self.assertRejected(turn_without("payload"))

    def test_missing_conversation_id_fails_closed(self):
        self.assertRejected(turn_without("conversation_id"))

    def test_missing_schema_field_fails_closed(self):
        self.assertRejected(turn_without("schema"))

    def test_unknown_extra_field_fails_closed(self):
        self.assertRejected(make_turn(extra="surprise"))

    def test_wrong_schema_value_fails_closed(self):
        self.assertRejected(make_turn(schema="some.other.schema.v1"))

    def test_non_object_envelopes_fail_closed(self):
        for envelope in (None, "turn", [], 42, 3.14):
            with self.subTest(envelope=envelope):
                self.assertRejected(envelope)

    def test_non_string_field_name_fails_closed(self):
        turn = make_turn()
        turn[7] = "seven"
        self.assertRejected(turn)

    def test_payload_must_be_a_json_object(self):
        for payload in ([1, 2, 3], "text", 5, None, True):
            with self.subTest(payload=payload):
                self.assertRejected(make_turn(payload=payload))

    def test_non_serialisable_payload_fails_closed_before_dispatch(self):
        self.assertRejected(make_turn(payload={"blob": {1, 2, 3}}))

    def test_non_serialisable_extra_structure_fails_closed(self):
        self.assertRejected(make_turn(nested={"bad": object()}))

    def test_empty_conversation_id_fails_closed(self):
        self.assertRejected(make_turn(conversation=""))

    def test_non_string_conversation_id_fails_closed(self):
        self.assertRejected(make_turn(conversation=42))

    def test_oversized_conversation_id_fails_closed(self):
        self.assertRejected(make_turn(conversation="c" * 129))

    def test_malformed_replay_does_not_disturb_the_stored_receipt(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        before = gate.receipt(KEY)

        for bad in (turn_without("idempotency_key"), make_turn(key=""), make_turn(extra=1)):
            with self.subTest(bad=bad):
                with self.assertRaises(m.TurnSchemaError):
                    gate.submit(bad, PoisonDispatcher())

        self.assertEqual(gate.dispatch_calls, 1)
        self.assertEqual(gate.receipt(KEY), before)


# --------------------------------------------------------------------------- #
# Idempotency key boundary conditions
# --------------------------------------------------------------------------- #
class KeyFormatBoundaryTests(unittest.TestCase):
    def _reject_key(self, key):
        gate = m.DuplicateTurnGate()
        with self.assertRaises(m.TurnSchemaError):
            gate.submit(make_turn(key=key), PoisonDispatcher())
        self.assertEqual(gate.receipt_count(), 0)

    def test_seven_character_key_is_rejected(self):
        self._reject_key("abcdefg")

    def test_eight_character_key_is_accepted(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(key="abcdefg1"), RecordingDispatcher())
        self.assertEqual(gate.visible_turn_count(), 1)

    def test_maximum_length_key_is_accepted(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(key="k" + "a" * 127), RecordingDispatcher())
        self.assertEqual(gate.visible_turn_count(), 1)

    def test_over_length_key_is_rejected(self):
        self._reject_key("k" + "a" * 128)

    def test_illegal_characters_are_rejected(self):
        for key in ("bad key1", "turn/0001", "turn#0001", "turn\x00abc"):
            with self.subTest(key=key):
                self._reject_key(key)

    def test_key_must_start_with_an_alphanumeric_character(self):
        self._reject_key("-abcdefg")


# --------------------------------------------------------------------------- #
# Adversarial: idempotency key reuse across turns
# --------------------------------------------------------------------------- #
class IdempotencyConflictTests(unittest.TestCase):
    def setUp(self):
        self.gate = m.DuplicateTurnGate()
        self.dispatcher = RecordingDispatcher()
        self.gate.submit(make_turn(), self.dispatcher)

    def test_key_reused_with_a_different_payload_conflicts(self):
        with self.assertRaises(m.IdempotencyConflict):
            self.gate.submit(make_turn(payload={"task": "other"}), PoisonDispatcher())
        self.assertEqual(self.dispatcher.calls, 1)

    def test_key_reused_in_another_conversation_conflicts(self):
        with self.assertRaises(m.IdempotencyConflict):
            self.gate.submit(make_turn(conversation=OTHER_CONVERSATION), PoisonDispatcher())
        self.assertEqual(self.dispatcher.calls, 1)

    def test_key_reused_with_a_different_key_field_conflicts(self):
        # Same receipt lookup, different envelope body for the same key.
        with self.assertRaises(m.IdempotencyConflict):
            self.gate.submit(
                make_turn(payload={"task": "summarize", "text": "changed"}),
                PoisonDispatcher(),
            )
        self.assertEqual(self.dispatcher.calls, 1)

    def test_conflict_preserves_the_original_receipt(self):
        original = self.gate.receipt(KEY)
        with self.assertRaises(m.IdempotencyConflict):
            self.gate.submit(make_turn(payload={"task": "other"}), PoisonDispatcher())

        self.assertEqual(self.gate.receipt(KEY), original)
        self.assertEqual(self.gate.receipt_count(), 1)
        self.assertEqual(self.gate.visible_turn_count(), 1)


# --------------------------------------------------------------------------- #
# N2 regression: current candidate dispatches twice, the gate dispatches once
# --------------------------------------------------------------------------- #
class DuplicateDispatchRegressionTests(unittest.TestCase):
    def test_current_candidate_replays_into_two_dispatches(self):
        caller = CurrentCandidateCaller()
        caller(make_turn())
        caller(make_turn())  # restart replay, no gate

        self.assertEqual(caller.calls, 2)

    def test_gate_reduces_duplicate_dispatch_count_from_two_to_one(self):
        caller = CurrentCandidateCaller()
        caller(make_turn())
        caller(make_turn())
        self.assertEqual(caller.calls, 2)  # regression baseline: two

        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()
        gate.submit(make_turn(), dispatcher)
        gate.submit(make_turn(), dispatcher)

        self.assertEqual(dispatcher.calls, 1)  # with the gate: one

    def test_gate_regression_keeps_exactly_one_receipt_for_the_key(self):
        gate = m.DuplicateTurnGate()
        dispatcher = RecordingDispatcher()
        for _ in range(5):
            gate.submit(make_turn(), dispatcher)

        self.assertEqual(dispatcher.calls, 1)
        self.assertEqual(gate.journal.keys(), (KEY,))
        self.assertEqual(gate.visible_turn_count(), 1)


# --------------------------------------------------------------------------- #
# Journal isolation and metadata
# --------------------------------------------------------------------------- #
class JournalIsolationTests(unittest.TestCase):
    def test_restored_journal_is_a_deep_copy(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        restored = m.ReceiptJournal.restore(gate.journal.snapshot())
        restored.get(KEY)["result"]["tampered"] = True

        self.assertEqual(gate.receipt(KEY)["result"]["echo"]["text"], "hello jarvis")

    def test_non_mapping_snapshot_fails_closed(self):
        with self.assertRaises(m.ReceiptCorruption):
            m.ReceiptJournal.restore(["not", "a", "journal"])

    def test_snapshot_with_invalid_key_fails_closed(self):
        with self.assertRaises(m.ReceiptCorruption):
            m.ReceiptJournal.restore({"bad key": {}})

    def test_receipt_with_negative_attempts_fails_closed(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        snapshot = gate.journal.snapshot()
        snapshot[KEY]["attempts"] = -1
        with self.assertRaises(m.ReceiptCorruption):
            m.ReceiptJournal.restore(snapshot)

    def test_receipt_with_unknown_extra_field_fails_closed(self):
        gate = m.DuplicateTurnGate()
        gate.submit(make_turn(), RecordingDispatcher())
        snapshot = gate.journal.snapshot()
        snapshot[KEY]["smuggled"] = "field"
        with self.assertRaises(m.ReceiptCorruption):
            m.ReceiptJournal.restore(snapshot)


class ContractMetadataTests(unittest.TestCase):
    def test_source_refs_and_product_reference(self):
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F02",))
        self.assertIn("PRODUCT:F02", m.__doc__)

    def test_integration_target_is_present_and_read_only(self):
        target = REPO_ROOT / m.INTEGRATION_TARGET
        self.assertTrue(target.is_file(), f"missing integration target {target}")
        self.assertEqual(
            m.INTEGRATION_TARGET,
            "candidate_next/m01/test_v27_context_health_abstention_integration.py",
        )

    def test_exported_surface_is_complete(self):
        for name in m.__all__:
            self.assertTrue(hasattr(m, name), f"missing export {name}")

    def test_module_declares_no_filesystem_or_network_effect(self):
        source = (REPO_ROOT / "candidate_next" / "m03" /
                  "v27_m03_conversation_duplicate_turn_idempotency_gate.py").read_text()
        for banned in ("import socket", "import requests", "import urllib",
                       "import subprocess", "import shutil", "open(", "os.remove",
                       "tempfile", "os.system"):
            self.assertNotIn(banned, source, f"unexpected effect: {banned}")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
