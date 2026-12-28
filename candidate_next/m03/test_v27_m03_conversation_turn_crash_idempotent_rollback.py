"""Nominal, crash-window, boundary, and adversarial tests for the M03 turn gate.

All persistence is an in-memory snapshot fixture.  The integration consumer is
the real read-only ``consumer_8f73b84c99a6.py`` module; no production runtime,
network, filesystem write, model call, or product qualification is involved.
"""

import ast
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_conversation_turn_crash_idempotent_rollback as m  # noqa: E402

M01_DIR = pathlib.Path(__file__).resolve().parents[1] / "m01"
sys.path.insert(0, str(M01_DIR))
import consumer_8f73b84c99a6 as consumer  # noqa: E402

CONVERSATION = "a" * 32
OTHER_CONVERSATION = "b" * 32
KEY = "0123456789abcdef0123456789abcdef"
KEY2 = "fedcba9876543210fedcba9876543210"
EPOCH = 7
_DEFAULT_REQUEST = object()


def make_turn(key=KEY, epoch=EPOCH, request=_DEFAULT_REQUEST, conversation=CONVERSATION):
    return {
        "schema": m.SCHEMA,
        "conversation_id": conversation,
        "idempotency_key": key,
        "epoch": epoch,
        "request": (
            {"task_id": consumer.CANONICAL_TASK_ID}
            if request is _DEFAULT_REQUEST
            else request
        ),
    }


class ConnectedConsumer:
    """Callable port to the actual M01 consumer, with an observable call count."""

    def __init__(self):
        self.calls = 0
        self.requests = []
        self.source = consumer.ReceiptSource.canonical()

    def __call__(self, request):
        self.calls += 1
        self.requests.append(copy.deepcopy(request))
        return consumer.consume(self.source, request["task_id"])


def make_boundary(*, epoch=EPOCH, crash_after_effect=False, crash_after_receipt=False):
    store = m.TurnStore()
    state = m.ConversationState(crash_after_effect=crash_after_effect)
    boundary = m.ConversationTurnBoundary(
        store,
        state,
        epoch=epoch,
        crash_after_receipt_before_ack=crash_after_receipt,
    )
    return boundary, store, state, ConnectedConsumer()


def restart(
    boundary,
    *,
    epoch=None,
    crash_after_effect=False,
    crash_after_receipt=False,
):
    """Reconstruct every durable component, retaining no coordinator state."""
    store = m.TurnStore.from_snapshot(boundary.store.snapshot())
    state = m.ConversationState.from_snapshot(
        boundary.state.snapshot(), crash_after_effect=crash_after_effect
    )
    return m.ConversationTurnBoundary(
        store,
        state,
        epoch=boundary.epoch if epoch is None else epoch,
        crash_after_receipt_before_ack=crash_after_receipt,
    )


def event_names(store, key=KEY):
    return [event["event"] for event in store.events if event["idempotency_key"] == key]


class ConnectedNominalTests(unittest.TestCase):
    def test_connected_turn_persists_key_and_replays_identically_after_restart(self):
        boundary, store, state, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        self.assertEqual(first["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(first["turn_result"]["adapter"], consumer.ADAPTER_PATH)
        self.assertEqual(first["turn_result"]["status"], "CONSUMED_LOCAL")
        self.assertEqual(store.intents[KEY]["request_sha256"], first["receipt"]["request_sha256"])
        self.assertEqual(state.mutation_count, 1)
        self.assertEqual(port.calls, 1)
        self.assertEqual(port.requests, [make_turn()["request"]])
        state_after_first = state.snapshot()

        boundary2 = restart(boundary)
        second = boundary2.submit(make_turn(), port)
        third = boundary2.submit(make_turn(), port)

        self.assertEqual(second, first)
        self.assertEqual(third, first)
        self.assertEqual(m.canonical_json(second), m.canonical_json(first))
        self.assertEqual(boundary2.state.snapshot(), state_after_first)
        self.assertEqual(boundary2.state.mutation_count, 1)
        self.assertEqual(port.calls, 1)
        self.assertEqual(boundary2.store.replay_count, 2)
        self.assertEqual(len(boundary2.store.success_receipts), 1)

    def test_rollback_boundary_receipt_precedes_acknowledgement(self):
        boundary, store, state, port = make_boundary()
        outcome = boundary.submit(make_turn(), port)
        names = event_names(store)
        self.assertEqual(
            names,
            ["effect_started", "effect_applied", "rollback_receipt", "acknowledgement"],
        )
        receipt_event = store.events[names.index("rollback_receipt")]
        ack_event = store.events[names.index("acknowledgement")]
        self.assertEqual(receipt_event["receipt_sha256"], outcome["receipt"]["receipt_sha256"])
        self.assertEqual(ack_event["receipt_sha256"], outcome["receipt"]["receipt_sha256"])
        self.assertTrue(outcome["acknowledged_after_receipt"])
        self.assertEqual(outcome["receipt"]["status"], m.RECEIPT_COMMITTED)
        self.assertTrue(outcome["receipt"]["rollback_safe"])
        self.assertEqual(
            outcome["receipt"]["after_state_sha256"],
            m.sha256_hex(m.canonical_json(state.snapshot())),
        )

    def test_receipt_digest_binds_original_result_and_turn_identity(self):
        boundary, _, _, port = make_boundary()
        outcome = boundary.submit(make_turn(), port)
        receipt = outcome["receipt"]
        body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
        self.assertEqual(receipt["receipt_sha256"], m.sha256_hex(m.canonical_json(body)))
        self.assertEqual(receipt["turn_result"], outcome["turn_result"])
        self.assertEqual(receipt["source_refs"], list(m.SOURCE_REFS))

    def test_crash_after_receipt_before_ack_recovers_original_result_without_effect(self):
        boundary, store, state, port = make_boundary(crash_after_receipt=True)
        with self.assertRaises(m.SimulatedCrash):
            boundary.submit(make_turn(), port)
        self.assertEqual(len(store.success_receipts), 1)
        self.assertEqual(store.acknowledgements, {})
        self.assertEqual(state.mutation_count, 1)
        self.assertEqual(event_names(store)[-1], "rollback_receipt")

        boundary2 = restart(boundary)
        recovered = boundary2.recover()
        self.assertEqual(len(recovered), 1)
        original = recovered[0]
        self.assertEqual(original["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(original["turn_result"]["adapter"], consumer.ADAPTER_PATH)
        replay = boundary2.submit(make_turn(), port)
        self.assertEqual(replay, original)
        self.assertEqual(boundary2.state.mutation_count, 1)
        self.assertEqual(port.calls, 1)
        self.assertEqual(event_names(boundary2.store).count("rollback_receipt"), 1)
        self.assertEqual(event_names(boundary2.store).count("acknowledgement"), 1)

    def test_replay_is_byte_stable_for_equivalent_json_object_ordering(self):
        boundary, _, state, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        reordered = make_turn()
        reordered["request"] = {"task_id": consumer.CANONICAL_TASK_ID}
        # Dict insertion order is intentionally different from canonical order.
        reordered = dict(reversed(list(reordered.items())))
        second = boundary.submit(reordered, port)
        self.assertEqual(m.canonical_json(first), m.canonical_json(second))
        self.assertEqual(state.mutation_count, 1)
        self.assertEqual(port.calls, 1)

    def test_returned_outcome_is_detached_from_durable_replay(self):
        boundary, store, _, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        first["turn_result"]["status"] = "LOCAL_TEST_MUTATION"
        first["receipt"]["status"] = "LOCAL_TEST_MUTATION"
        replay = boundary.submit(make_turn(), port)
        self.assertEqual(replay["turn_result"]["status"], "CONSUMED_LOCAL")
        self.assertEqual(replay["receipt"]["status"], m.RECEIPT_COMMITTED)
        self.assertEqual(store.receipts[KEY]["status"], m.RECEIPT_COMMITTED)

    def test_distinct_keys_have_isolated_effects_and_receipts(self):
        boundary, store, state, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        second = boundary.submit(make_turn(key=KEY2), port)
        self.assertNotEqual(first["receipt"]["receipt_sha256"], second["receipt"]["receipt_sha256"])
        self.assertEqual(state.mutation_count, 2)
        self.assertEqual(set(store.success_receipts), {KEY, KEY2})
        self.assertEqual(port.calls, 2)
        self.assertEqual(set(state.conversations[CONVERSATION]), {KEY, KEY2})


class CrashRollbackTests(unittest.TestCase):
    def test_crash_after_effect_before_receipt_rolls_back_then_rejects_replay(self):
        boundary, store, state, port = make_boundary(crash_after_effect=True)
        before = state.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            boundary.submit(make_turn(), port)
        self.assertNotEqual(state.snapshot(), before)  # the partial effect really happened
        self.assertEqual(state.mutation_count, 1)
        self.assertEqual(store.receipts, {})
        self.assertEqual(store.acknowledgements, {})

        boundary2 = restart(boundary)
        recovered = boundary2.recover()
        self.assertEqual(len(recovered), 1)
        abstention = recovered[0]
        self.assertEqual(abstention["status"], m.STATUS_ABSTAINED)
        self.assertEqual(abstention["reason"], m.REASON_CRASH_AFTER_EFFECT)
        self.assertIsNone(abstention["turn_result"])
        self.assertEqual(abstention["receipt"]["status"], m.RECEIPT_ROLLED_BACK)
        self.assertEqual(boundary2.state.snapshot(), before)
        self.assertEqual(boundary2.store.success_receipts, {})
        names = event_names(boundary2.store)
        self.assertLess(names.index("rollback_receipt"), names.index("acknowledgement"))

        snapshot_before_replay = boundary2.store.snapshot()
        replay = boundary2.submit(make_turn(), port)
        self.assertEqual(replay["status"], m.STATUS_REJECTED)
        self.assertEqual(replay["reason"], m.REASON_ROLLBACK_REPLAY)
        self.assertIsNone(replay["receipt"])
        self.assertIsNone(replay["turn_result"])
        self.assertEqual(boundary2.state.snapshot(), before)
        self.assertEqual(boundary2.store.snapshot(), snapshot_before_replay)
        self.assertEqual(port.calls, 1)

    def test_duplicate_submission_itself_recovers_crash_without_duplicate_effect(self):
        boundary, _, state, port = make_boundary(crash_after_effect=True)
        before = state.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            boundary.submit(make_turn(), port)
        boundary2 = restart(boundary)
        duplicate = boundary2.submit(make_turn(), port)
        self.assertEqual(duplicate["status"], m.STATUS_REJECTED)
        self.assertEqual(duplicate["reason"], m.REASON_ROLLBACK_REPLAY)
        self.assertEqual(boundary2.state.snapshot(), before)
        self.assertEqual(len(boundary2.store.rollback_receipts), 1)
        self.assertEqual(boundary2.store.success_receipts, {})
        self.assertEqual(port.calls, 1)

    def test_crash_after_rollback_receipt_before_abstention_ack_is_not_rolled_back_twice(self):
        boundary, _, state, port = make_boundary(crash_after_effect=True)
        before = state.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            boundary.submit(make_turn(), port)
        boundary2 = restart(boundary, crash_after_receipt=True)
        with self.assertRaises(m.SimulatedCrash):
            boundary2.recover()
        self.assertEqual(len(boundary2.store.rollback_receipts), 1)
        self.assertEqual(boundary2.store.acknowledgements, {})
        self.assertEqual(event_names(boundary2.store).count("rollback_receipt"), 1)

        boundary3 = restart(boundary2)
        recovered = boundary3.recover()
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["status"], m.STATUS_ABSTAINED)
        self.assertEqual(boundary3.state.snapshot(), before)
        self.assertEqual(event_names(boundary3.store).count("rollback_receipt"), 1)
        self.assertEqual(event_names(boundary3.store).count("acknowledgement"), 1)
        self.assertEqual(port.calls, 1)

    def test_consumer_crash_before_effect_abstains_without_inventing_side_effect(self):
        class CrashingConsumer:
            def __call__(self, request):
                raise m.SimulatedCrash("consumer crash before result")

        boundary, _, state, _ = make_boundary()
        before = state.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            boundary.submit(make_turn(), CrashingConsumer())
        boundary2 = restart(boundary)
        recovered = boundary2.recover()
        self.assertEqual(recovered[0]["status"], m.STATUS_ABSTAINED)
        self.assertEqual(recovered[0]["reason"], m.REASON_CRASH_BEFORE_RECEIPT)
        self.assertEqual(boundary2.state.snapshot(), before)
        self.assertEqual(boundary2.store.success_receipts, {})

    def test_consumer_exception_and_invalid_result_fail_closed(self):
        def failing(request):
            raise RuntimeError("synthetic consumer failure")

        for label, port in (
            ("exception", failing),
            ("non-object", lambda request: ["not", "an", "object"]),
            ("non-json", lambda request: {"bad": {1, 2}}),
        ):
            with self.subTest(case=label):
                boundary, store, state, _ = make_boundary()
                before = state.snapshot()
                outcome = boundary.submit(make_turn(), port)
                self.assertEqual(outcome["status"], m.STATUS_ABSTAINED)
                self.assertEqual(outcome["receipt"]["status"], m.RECEIPT_ROLLED_BACK)
                self.assertEqual(store.success_receipts, {})
                self.assertEqual(state.snapshot(), before)
                replay = boundary.submit(make_turn(), port)
                self.assertEqual(replay["reason"], m.REASON_ROLLBACK_REPLAY)
                self.assertEqual(state.snapshot(), before)


class SchemaAndFreshnessTests(unittest.TestCase):
    def assert_rejected_without_mutation(self, raw_turn, reason=m.REASON_SCHEMA_INVALID):
        boundary, store, state, port = make_boundary()
        store_before = store.snapshot()
        state_before = state.snapshot()
        outcome = boundary.submit(raw_turn, port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], reason)
        self.assertIsNone(outcome["receipt"])
        self.assertIsNone(outcome["turn_result"])
        self.assertEqual(store.snapshot(), store_before)
        self.assertEqual(state.snapshot(), state_before)
        self.assertEqual(store.success_receipts, {})
        self.assertEqual(port.calls, 0)

    def test_non_object_missing_and_extra_fields_are_rejected_atomically(self):
        for raw in (None, [], "turn", 7, ()):
            with self.subTest(raw=raw):
                self.assert_rejected_without_mutation(raw)
        for field in m.TURN_FIELDS:
            raw = make_turn()
            del raw[field]
            with self.subTest(missing=field):
                self.assert_rejected_without_mutation(raw)
        for field in ("trace", "callback", "attempt"):
            raw = make_turn()
            raw[field] = "unplanned"
            with self.subTest(extra=field):
                self.assert_rejected_without_mutation(raw)

    def test_identity_shapes_are_exact_chat_style_lowercase_hex(self):
        bad_ids = ("", "0" * 31, "0" * 33, "A" * 32, "g" * 32, " 0" + "0" * 31, None, 7)
        for field in ("conversation_id", "idempotency_key"):
            for bad in bad_ids:
                raw = make_turn()
                raw[field] = bad
                with self.subTest(field=field, value=bad):
                    self.assert_rejected_without_mutation(raw)
        for conversation in (CONVERSATION, OTHER_CONVERSATION):
            boundary, _, state, port = make_boundary()
            raw = make_turn(conversation=conversation)
            self.assertEqual(boundary.submit(raw, port)["status"], m.STATUS_ACKNOWLEDGED)
            self.assertEqual(state.mutation_count, 1)

    def test_epoch_schema_and_staleness_are_fail_closed(self):
        for epoch in (-1, True, False, 1.0, "7", None):
            with self.subTest(epoch=epoch):
                self.assert_rejected_without_mutation(make_turn(epoch=epoch))
        self.assert_rejected_without_mutation(make_turn(epoch=EPOCH - 1), m.REASON_STALE_EPOCH)
        self.assert_rejected_without_mutation(make_turn(epoch=EPOCH + 1), m.REASON_STALE_EPOCH)
        boundary, _, state, port = make_boundary(epoch=0)
        self.assertEqual(boundary.submit(make_turn(epoch=0), port)["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(state.mutation_count, 1)

    def test_request_must_be_bounded_exact_json_object(self):
        bad_requests = (
            None,
            [],
            "request",
            {"nan": float("nan")},
            {"infinity": float("inf")},
            {"set": {1, 2}},
            {1: "non-string-key"},
            {"tuple": (1, 2)},
            {"too_large": "x" * (m.MAX_REQUEST_BYTES + 1)},
        )
        for request in bad_requests:
            with self.subTest(request=type(request).__name__):
                self.assert_rejected_without_mutation(make_turn(request=request))

    def test_wrong_schema_and_non_callable_consumer_never_persist_intent(self):
        raw = make_turn()
        raw["schema"] = "jarvis.other-turn.v1"
        self.assert_rejected_without_mutation(raw)
        boundary, store, state, _ = make_boundary()
        before = store.snapshot()
        outcome = boundary.submit(make_turn(), None)
        self.assertEqual(outcome["reason"], m.REASON_CONSUMER_INVALID)
        self.assertEqual(store.snapshot(), before)
        self.assertEqual(state.mutation_count, 0)


class AdversarialReplayTests(unittest.TestCase):
    def test_schema_invalid_replay_does_not_return_existing_success(self):
        boundary, store, state, port = make_boundary()
        boundary.submit(make_turn(), port)
        store_before = store.snapshot()
        state_before = state.snapshot()
        raw = make_turn()
        raw["unexpected"] = True
        outcome = boundary.submit(raw, port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_SCHEMA_INVALID)
        self.assertIsNone(outcome["receipt"])
        self.assertEqual(store.snapshot(), store_before)
        self.assertEqual(state.snapshot(), state_before)
        self.assertEqual(port.calls, 1)

    def test_stale_replay_after_restart_preserves_state_and_does_not_emit_success(self):
        boundary, store, state, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        self.assertEqual(first["status"], m.STATUS_ACKNOWLEDGED)
        boundary2 = restart(boundary, epoch=EPOCH + 1)
        store_before = boundary2.store.snapshot()
        state_before = boundary2.state.snapshot()
        stale = boundary2.submit(make_turn(), port)
        self.assertEqual(stale["status"], m.STATUS_REJECTED)
        self.assertEqual(stale["reason"], m.REASON_STALE_EPOCH)
        self.assertIsNone(stale["receipt"])
        self.assertEqual(boundary2.store.snapshot(), store_before)
        self.assertEqual(boundary2.state.snapshot(), state_before)
        self.assertEqual(port.calls, 1)

        # Re-epoching the payload does not recycle an old idempotency identity.
        current_epoch = boundary2.submit(make_turn(epoch=EPOCH + 1), port)
        self.assertEqual(current_epoch["reason"], m.REASON_STALE_REPLAY)
        self.assertIsNone(current_epoch["receipt"])
        self.assertEqual(boundary2.state.snapshot(), state_before)
        self.assertEqual(port.calls, 1)

    def test_same_key_with_different_payload_is_conflict_not_replay(self):
        boundary, store, state, port = make_boundary()
        first = boundary.submit(make_turn(), port)
        before_state = state.snapshot()
        conflict = boundary.submit(
            make_turn(request={"task_id": consumer.CANONICAL_TASK_ID, "changed": True}), port
        )
        self.assertEqual(conflict["status"], m.STATUS_REJECTED)
        self.assertEqual(conflict["reason"], m.REASON_KEY_CONFLICT)
        self.assertIsNone(conflict["receipt"])
        self.assertEqual(store.receipts[KEY], first["receipt"])
        self.assertEqual(state.snapshot(), before_state)
        self.assertEqual(port.calls, 1)

    def test_tampered_receipt_is_rejected_without_mutating_conversation(self):
        boundary, store, state, port = make_boundary()
        boundary.submit(make_turn(), port)
        store.receipts[KEY]["turn_result"]["status"] = "FORGED_SUCCESS"
        before_state = state.snapshot()
        outcome = boundary.submit(make_turn(), port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
        self.assertIsNone(outcome["receipt"])
        self.assertEqual(state.snapshot(), before_state)
        self.assertEqual(port.calls, 1)

    def test_tampered_acknowledgement_cannot_replace_receipt_outcome(self):
        boundary, _, state, port = make_boundary()
        boundary.submit(make_turn(), port)
        boundary.store.acknowledgements[KEY]["turn_result"] = {"forged": True}
        before_state = state.snapshot()
        outcome = boundary.submit(make_turn(), port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
        self.assertIsNone(outcome["turn_result"])
        self.assertEqual(state.snapshot(), before_state)
        self.assertEqual(port.calls, 1)

    def test_tampered_intent_hash_fails_closed(self):
        boundary, _, state, port = make_boundary()
        boundary.submit(make_turn(), port)
        boundary.store.intents[KEY]["request_sha256"] = "f" * 64
        before_state = state.snapshot()
        outcome = boundary.submit(make_turn(), port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
        self.assertEqual(state.snapshot(), before_state)
        self.assertEqual(port.calls, 1)

    def test_receipt_without_intent_cannot_be_used_to_forge_success(self):
        boundary, store, state, port = make_boundary()
        boundary.submit(make_turn(), port)
        del store.intents[KEY]
        before_state = state.snapshot()
        outcome = boundary.submit(make_turn(), port)
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
        self.assertIsNone(outcome["receipt"])
        self.assertEqual(state.snapshot(), before_state)
        self.assertEqual(port.calls, 1)


class SnapshotAndRegressionTests(unittest.TestCase):
    def test_store_and_state_snapshots_are_detached_and_restart_stable(self):
        boundary, store, state, port = make_boundary()
        outcome = boundary.submit(make_turn(), port)
        store_snapshot = store.snapshot()
        state_snapshot = state.snapshot()
        store_snapshot["receipts"][KEY]["status"] = "LOCAL_MUTATION"
        state_snapshot["conversations"][CONVERSATION][KEY] = {"local": True}
        self.assertEqual(store.receipts[KEY]["status"], m.RECEIPT_COMMITTED)
        self.assertNotEqual(state.conversations[CONVERSATION][KEY], {"local": True})
        boundary2 = restart(boundary)
        self.assertEqual(boundary2.submit(make_turn(), port), outcome)

    def test_naive_retry_discriminator_really_duplicates_but_gate_does_not(self):
        class UnguardedState(m.ConversationState):
            def apply(self, normalized, turn_result):
                turns = self.conversations.setdefault(normalized["conversation_id"], {})
                turns[normalized["idempotency_key"]] = copy.deepcopy(turn_result)
                self.effect_keys.append(normalized["idempotency_key"])
                self.mutation_count += 1

        naive_state = UnguardedState()
        normalized = m.validate_turn(make_turn())
        _, _, _, port = make_boundary()
        result = port(make_turn()["request"])
        naive_state.apply(normalized, result)
        naive_state.apply(normalized, result)  # same key, two observed mutations
        self.assertEqual(naive_state.mutation_count, 2)
        self.assertEqual(naive_state.effect_keys, [KEY, KEY])

        boundary, _, gated_state, gated_port = make_boundary()
        boundary.submit(make_turn(), gated_port)
        boundary2 = restart(boundary)
        boundary2.submit(make_turn(), gated_port)
        self.assertEqual(gated_state.mutation_count, 1)
        self.assertEqual(gated_port.calls, 1)

    def test_source_contract_is_explicitly_dev_only(self):
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F02", "PRODUCT:F03", "PRODUCT:F04"))
        self.assertEqual(m.CONSUMER_ADAPTER, "candidate_next/m01/consumer_8f73b84c99a6.py")
        source = pathlib.Path(m.__file__).read_text(encoding="utf-8")
        imported = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, {"__future__", "copy", "hashlib", "json", "re", "typing"})
        self.assertIn("not a product-qualification claim", source)


if __name__ == "__main__":
    unittest.main()
