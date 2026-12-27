"""Nominal, boundary, adversarial, replay and restart tests for PRODUCT:F02."""
from __future__ import annotations

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_m01_m03_release_inventory_schema_boundary as boundary  # noqa: E402


def make_inventory(version="1.0.0", content=b"alpha\n"):
    return ri.build_inventory(
        {
            "source_version": version,
            "files": [
                {
                    "path": "pkg/release.txt",
                    "sha256": ri.digest(content),
                    "size": len(content),
                    "containment": "package-contained",
                }
            ],
        }
    )


def make_record(inventory=None, restart_id="restart-1", release_id="release-1"):
    return boundary.build_restart_record(
        inventory if inventory is not None else make_inventory(), restart_id, release_id
    )


class NominalConsumerTests(unittest.TestCase):
    def test_real_inventory_is_emitted_once_to_both_after_restart(self):
        inventory = make_inventory()
        durable = boundary.export_state(boundary.initial_state())
        restarted = [
            boundary.ReleaseInventoryConsumer.from_snapshot(durable, consumer_id=name)
            for name in boundary.CONSUMER_IDS
        ]
        record = boundary.prepare_restart_record(
            restarted[0].state, inventory, "restart-2026-12-27", "release-1"
        )

        results = [consumer.consume(record) for consumer in restarted]

        self.assertTrue(boundary.assert_consumer_parity(results))
        self.assertEqual(results[0]["rollback_receipt"], results[1]["rollback_receipt"])
        self.assertEqual(results[0]["state"], results[1]["state"])
        self.assertEqual([result["status"] for result in results], ["ADVANCED", "ADVANCED"])
        self.assertEqual([consumer.release_seq for consumer in restarted], [1, 1])
        self.assertEqual(record["inventory"], inventory)
        self.assertEqual(
            record["rollback_receipt"]["inventory_sha256"], inventory["inventory_sha256"]
        )
        self.assertIsNone(record["rollback_receipt"]["previous_inventory_sha256"])

    def test_pair_emission_uses_real_builder_and_consumer_ids(self):
        emitted = boundary.emit_inventory_record(make_inventory(), "restart-1", "release-1")
        self.assertEqual(tuple(emitted["consumers"]), boundary.CONSUMER_IDS)
        self.assertEqual(emitted["parity"], True)
        self.assertEqual(emitted["source_refs"], ["PRODUCT:F02"])
        self.assertEqual(emitted["consumers"][boundary.CONSUMER_IDS[0]]["release_seq"], 1)
        self.assertEqual(
            emitted["record"]["record_sha256"],
            boundary.validate_restart_record(emitted["record"])["record_sha256"],
        )

    def test_mapping_text_and_bytes_records_have_identical_results(self):
        record = make_record()
        encoded = boundary.canonical(record)
        results = [
            boundary.apply_restart_record(boundary.initial_state(), form)
            for form in (record, encoded, encoded.encode("utf-8"))
        ]
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])

    def test_restart_snapshot_round_trip_is_canonical_and_private(self):
        consumer = boundary.ReleaseInventoryConsumer()
        accepted = consumer.consume(make_record())
        snapshot = consumer.export_state()
        restored = boundary.ReleaseInventoryConsumer.from_snapshot(snapshot)
        self.assertEqual(restored.state, accepted["state"])
        self.assertEqual(restored.export_state(), snapshot)
        external_copy = restored.state
        external_copy["release_seq"] = 999
        self.assertEqual(restored.release_seq, 1)

    def test_sequential_releases_bind_exact_previous_inventory(self):
        first = boundary.apply_restart_record(boundary.initial_state(), make_record())
        second_inventory = make_inventory("2.0.0", b"beta\n")
        second_record = boundary.prepare_restart_record(
            first["state"], second_inventory, "restart-2", "release-2"
        )
        second = boundary.apply_restart_record(first["state"], second_record)
        receipt = second["rollback_receipt"]
        self.assertEqual(second["release_seq"], 2)
        self.assertEqual(receipt["previous_release_id"], "release-1")
        self.assertEqual(
            receipt["previous_inventory_sha256"],
            first["state"]["inventory"]["inventory_sha256"],
        )
        self.assertEqual(receipt["inventory_sha256"], second_inventory["inventory_sha256"])

    def test_inputs_are_never_mutated(self):
        state = boundary.initial_state()
        record = make_record()
        state_before = copy.deepcopy(state)
        record_before = copy.deepcopy(record)
        result = boundary.apply_restart_record(state, record)
        self.assertEqual(state, state_before)
        self.assertEqual(record, record_before)
        result["state"]["processed_restarts"].clear()
        self.assertEqual(state, state_before)
        self.assertEqual(record, record_before)


class ReplayAndRecoveryTests(unittest.TestCase):
    def test_same_restart_replay_never_duplicates_release_or_receipt(self):
        consumer = boundary.ReleaseInventoryConsumer()
        record = make_record()
        first = consumer.consume(record)
        state_before = consumer.export_state()
        receipt_before = consumer.rollback_receipt
        restarted = boundary.ReleaseInventoryConsumer.from_snapshot(state_before)
        replay = restarted.consume(record)
        self.assertEqual(replay["status"], boundary.STATUS_REPLAYED)
        self.assertTrue(replay["replayed"])
        self.assertFalse(replay["advanced"])
        self.assertEqual(replay["release_seq"], 1)
        self.assertEqual(replay["rollback_receipt"], first["rollback_receipt"])
        self.assertEqual(replay["rollback_receipt"], receipt_before)
        self.assertEqual(replay["state"], first["state"])
        self.assertEqual(restarted.export_state(), state_before)

    def test_old_replay_does_not_replace_newer_retained_receipt(self):
        consumer = boundary.ReleaseInventoryConsumer()
        first_record = make_record()
        first = consumer.consume(first_record)
        second_record = boundary.prepare_restart_record(
            consumer.state, make_inventory("2", b"second"), "restart-2", "release-2"
        )
        second = consumer.consume(second_record)
        snapshot = consumer.export_state()
        replay = consumer.consume(first_record)
        self.assertEqual(replay["status"], boundary.STATUS_REPLAYED)
        self.assertEqual(replay["rollback_receipt"], first["rollback_receipt"])
        self.assertEqual(replay["retained_receipt"], second["rollback_receipt"])
        self.assertEqual(consumer.export_state(), snapshot)
        self.assertEqual(consumer.release_seq, 2)

    def test_conflicting_replay_is_refused_without_state_change(self):
        consumer = boundary.ReleaseInventoryConsumer()
        consumer.consume(make_record())
        before = consumer.export_state()
        conflicting = make_record(
            make_inventory("other", b"other"), "restart-1", "release-other"
        )
        with self.assertRaises(boundary.SchemaBoundaryError) as caught:
            consumer.consume(conflicting)
        self.assertEqual(caught.exception.reason, boundary.REASON_REPLAY_CONFLICT)
        self.assertEqual(consumer.export_state(), before)

    def test_new_restart_cannot_advance_same_release_twice(self):
        consumer = boundary.ReleaseInventoryConsumer()
        consumer.consume(make_record())
        duplicate = boundary.prepare_restart_record(
            consumer.state, make_inventory(), "restart-2", "release-1"
        )
        before = consumer.export_state()
        with self.assertRaises(boundary.SchemaBoundaryError) as caught:
            consumer.consume(duplicate)
        self.assertEqual(caught.exception.reason, boundary.REASON_DUPLICATE_RELEASE)
        self.assertEqual(consumer.export_state(), before)

    def test_partial_new_state_write_retains_prior_durable_receipt(self):
        consumer = boundary.ReleaseInventoryConsumer()
        first = consumer.consume(make_record())
        durable = consumer.export_state()
        second_record = boundary.prepare_restart_record(
            consumer.state, make_inventory("2", b"second"), "restart-2", "release-2"
        )
        consumer.consume(second_record)
        partial = consumer.export_state().encode("utf-8")[:-11]

        recovery = boundary.recover_after_partial_write(durable, partial)

        self.assertEqual(recovery["status"], boundary.STATUS_PARTIAL_QUARANTINED)
        self.assertEqual(recovery["rejected"]["reason"], boundary.REASON_TRUNCATED_STATE)
        self.assertEqual(recovery["state"], first["state"])
        self.assertEqual(recovery["rollback_receipt"], first["rollback_receipt"])
        self.assertEqual(recovery["release_seq"], 1)
        restarted = boundary.ReleaseInventoryConsumer.from_snapshot(recovery["state"])
        replay = restarted.consume(make_record())
        self.assertEqual(replay["rollback_receipt"], first["rollback_receipt"])
        self.assertEqual(restarted.release_seq, 1)

    def test_complete_descendant_snapshot_is_restored(self):
        consumer = boundary.ReleaseInventoryConsumer()
        consumer.consume(make_record())
        durable = consumer.export_state()
        second = boundary.prepare_restart_record(
            consumer.state, make_inventory("2", b"second"), "restart-2", "release-2"
        )
        accepted = consumer.consume(second)
        recovery = boundary.recover_after_partial_write(durable, consumer.export_state())
        self.assertEqual(recovery["status"], boundary.STATUS_RESTORED)
        self.assertIsNone(recovery["rejected"])
        self.assertEqual(recovery["state"], accepted["state"])
        self.assertEqual(recovery["release_seq"], 2)

    def test_non_descendant_valid_snapshot_cannot_replace_durable_state(self):
        durable_consumer = boundary.ReleaseInventoryConsumer()
        durable_consumer.consume(make_record())
        durable = durable_consumer.export_state()
        other = boundary.apply_restart_record(
            boundary.initial_state(), make_record(restart_id="other", release_id="other")
        )
        recovery = boundary.recover_after_partial_write(durable, other["state"])
        self.assertEqual(recovery["status"], boundary.STATUS_PARTIAL_QUARANTINED)
        self.assertEqual(recovery["rejected"]["reason"], boundary.REASON_STATE_DIVERGENCE)
        self.assertEqual(recovery["state"], durable_consumer.state)


class SchemaBoundaryNegativeTests(unittest.TestCase):
    def assert_both_reject_without_advance(self, bad_record, reason):
        for consumer_id in boundary.CONSUMER_IDS:
            with self.subTest(consumer=consumer_id):
                consumer = boundary.ReleaseInventoryConsumer(consumer_id=consumer_id)
                before = consumer.export_state()
                with self.assertRaises(boundary.SchemaBoundaryError) as caught:
                    consumer.consume(bad_record)
                self.assertEqual(caught.exception.reason, reason)
                self.assertEqual(consumer.release_seq, 0)
                self.assertIsNone(consumer.rollback_receipt)
                self.assertEqual(consumer.export_state(), before)

    def test_missing_rollback_receipt_is_rejected_by_both(self):
        record = make_record()
        del record["rollback_receipt"]
        self.assert_both_reject_without_advance(record, boundary.REASON_MISSING_RECEIPT)
        self.assert_both_reject_without_advance(
            dict(record, rollback_receipt=None), boundary.REASON_MISSING_RECEIPT
        )

    def test_truncated_record_and_receipt_are_rejected_by_both(self):
        record = make_record()
        truncated_record = boundary.canonical(record)[:-9]
        self.assert_both_reject_without_advance(
            truncated_record, boundary.REASON_TRUNCATED_RECORD
        )
        truncated_receipt = copy.deepcopy(record)
        truncated_receipt["rollback_receipt"] = '{"schema":'
        self.assert_both_reject_without_advance(
            truncated_receipt, boundary.REASON_INVALID_RECEIPT
        )

    def test_unknown_record_field_is_rejected_even_with_repaired_seal(self):
        record = make_record()
        record["unexpected"] = "must-not-be-silently-accepted"
        record = boundary.seal_restart_record(record)
        self.assert_both_reject_without_advance(record, boundary.REASON_UNKNOWN_FIELD)

    def test_unknown_receipt_field_is_rejected_even_with_repaired_seals(self):
        record = make_record()
        record["rollback_receipt"]["unexpected"] = True
        record["rollback_receipt"] = boundary.seal_rollback_receipt(
            record["rollback_receipt"]
        )
        record = boundary.seal_restart_record(record)
        self.assert_both_reject_without_advance(record, boundary.REASON_UNKNOWN_FIELD)

    def test_unknown_inventory_field_is_not_hidden_by_inventory_projection(self):
        record = make_record()
        record["inventory"]["unexpected"] = "ignored by release_inventory.inventory_hash"
        record = boundary.seal_restart_record(record)
        self.assert_both_reject_without_advance(record, boundary.REASON_INVALID_INVENTORY)

    def test_wrong_schema_and_missing_field_are_closed(self):
        wrong_schema = make_record()
        wrong_schema["schema"] = "other"
        self.assert_both_reject_without_advance(wrong_schema, boundary.REASON_SCHEMA_MISMATCH)
        missing = make_record()
        del missing["release_id"]
        self.assert_both_reject_without_advance(missing, boundary.REASON_MISSING_FIELD)

    def test_broken_record_and_receipt_seals_are_distinguished(self):
        bad_record = make_record()
        bad_record["record_sha256"] = "0" * 64
        self.assert_both_reject_without_advance(bad_record, boundary.REASON_RECORD_SEAL)
        bad_receipt = make_record()
        bad_receipt["rollback_receipt"]["receipt_sha256"] = "0" * 64
        self.assert_both_reject_without_advance(bad_receipt, boundary.REASON_RECEIPT_SEAL)

    def test_tampered_receipt_binding_cannot_be_resealed_into_acceptance(self):
        record = make_record()
        record["rollback_receipt"]["inventory_sha256"] = "f" * 64
        record["rollback_receipt"] = boundary.seal_rollback_receipt(
            record["rollback_receipt"]
        )
        record = boundary.seal_restart_record(record)
        self.assert_both_reject_without_advance(record, boundary.REASON_INVENTORY_MISMATCH)

    def test_tampered_inventory_cannot_be_resealed_into_acceptance(self):
        record = make_record()
        record["inventory"]["source_version"] = "tampered"
        record = boundary.seal_restart_record(record)
        self.assert_both_reject_without_advance(record, boundary.REASON_INVENTORY_MISMATCH)

    def test_previous_release_mismatch_does_not_advance(self):
        record = boundary.build_restart_record(
            make_inventory(), "restart-1", "release-1", "old-release", "0" * 64
        )
        self.assert_both_reject_without_advance(record, boundary.REASON_PREVIOUS_STATE)

    def test_duplicate_json_keys_and_non_finite_numbers_are_rejected(self):
        record = make_record()
        text = boundary.canonical(record)
        duplicate = text[:-1] + ',"release_id":"another"}'
        self.assert_both_reject_without_advance(duplicate, boundary.REASON_TRUNCATED_RECORD)
        non_finite = text[:-1] + ',"unknown":NaN}'
        self.assert_both_reject_without_advance(non_finite, boundary.REASON_TRUNCATED_RECORD)

    def test_invalid_identifiers_and_partial_previous_pair_are_rejected(self):
        for bad in ("", "contains space", True, "x" * 129):
            with self.subTest(identifier=bad):
                with self.assertRaises(boundary.SchemaBoundaryError) as caught:
                    make_record(restart_id=bad)
                self.assertEqual(caught.exception.reason, boundary.REASON_INVALID_IDENTIFIER)
        with self.assertRaises(boundary.SchemaBoundaryError) as caught:
            boundary.make_rollback_receipt("r", "rel", "a" * 64, "old", None)
        self.assertEqual(caught.exception.reason, boundary.REASON_INVALID_RECEIPT)

    def test_malformed_durable_state_fails_closed(self):
        state = boundary.initial_state()
        state["extra"] = "not accepted"
        with self.assertRaises(boundary.SchemaBoundaryError) as caught:
            boundary.validate_state(state)
        self.assertEqual(caught.exception.reason, boundary.REASON_UNKNOWN_FIELD)
        with self.assertRaises(boundary.SchemaBoundaryError) as truncated:
            boundary.parse_state('{"schema":')
        self.assertEqual(truncated.exception.reason, boundary.REASON_TRUNCATED_STATE)


class ConsumerParityTests(unittest.TestCase):
    def test_advanced_and_replayed_results_can_have_final_state_parity(self):
        record = make_record()
        fresh = boundary.apply_restart_record(boundary.initial_state(), record)
        replay = boundary.apply_restart_record(fresh["state"], record)
        self.assertNotEqual(fresh["status"], replay["status"])
        self.assertTrue(boundary.assert_consumer_parity([fresh, replay]))

    def test_regression_parity_divergence_is_a_hard_failure(self):
        first = boundary.apply_restart_record(boundary.initial_state(), make_record())
        second = boundary.apply_restart_record(
            boundary.initial_state(),
            make_record(make_inventory("different", b"different")),
        )
        self.assertNotEqual(first["rollback_receipt"], second["rollback_receipt"])
        with self.assertRaises(boundary.ConsumerParityError) as caught:
            boundary.assert_consumer_parity([first, second])
        self.assertEqual(caught.exception.reason, boundary.REASON_CONSUMER_PARITY)

    def test_pair_result_is_independent_of_input_container_order(self):
        record = make_record()
        pair = boundary.consume_pair(record)
        self.assertIsNot(
            pair["consumers"][boundary.CONSUMER_IDS[0]]["rollback_receipt"],
            pair["consumers"][boundary.CONSUMER_IDS[1]]["rollback_receipt"],
        )
        self.assertEqual(
            pair["consumers"][boundary.CONSUMER_IDS[0]]["rollback_receipt"],
            pair["consumers"][boundary.CONSUMER_IDS[1]]["rollback_receipt"],
        )


if __name__ == "__main__":
    unittest.main()
