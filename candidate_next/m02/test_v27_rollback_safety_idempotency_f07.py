"""Nominal, boundary, and adversarial fixtures for F07/F08 rollback safety."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_rollback_safety_idempotency_f07 import (
    ALREADY_SAFE,
    MUTATION,
    READY,
    REJECTED,
    RESTORED,
    ROLLBACK,
    RecoveryState,
    RollbackRequest,
    RollbackStepResult,
    StateSnapshot,
    StateTransition,
    apply_recorded_mutation,
    complete_rollback,
    execute_rollback,
    idempotent_rollback,
    prepare_rollback,
    safe_idempotent_rollback,
    state_digest,
)

TARGET = "synthetic-skill"


def request_for(state, snapshot, request_id="rollback-1"):
    return RollbackRequest(
        request_id=request_id,
        target_id=state.target_id,
        snapshot_digest=snapshot.digest,
        expected_state_digest=state.current_digest,
        reason="synthetic verified recovery",
    )


def successful_results(plan):
    return tuple(
        RollbackStepResult(change.path, True, change.before, change.after)
        for change in plan.changes
    )


class RollbackFixture:
    def setUp(self):
        self.origin = StateSnapshot(TARGET, {"a": "0", "b": "keep"})
        self.alternate = StateSnapshot(TARGET, {"a": "alternate", "b": "keep"})
        self.initial = RecoveryState(
            TARGET, (self.origin, self.alternate), self.origin.digest, (), self.origin.entries
        )
        self.changed = apply_recorded_mutation(
            self.initial, "mutation-1", {"a": "1", "c": "new"}
        )
        self.request = request_for(self.changed, self.origin)

    def assert_refused(self, decision, code):
        self.assertEqual(decision.status, REJECTED, decision.as_dict())
        self.assertFalse(decision.accepted, decision.as_dict())
        self.assertIn(code, decision.error_codes, decision.as_dict())
        self.assertIsNone(decision.recovered_state)
        self.assertFalse(decision.rollback_performed)
        self.assertEqual(decision.mutation_count, 0)
        self.assertFalse(decision.production_mutated)
        self.assertIs(decision.safe_state, decision.preserved_state)


class RollbackNominalTests(RollbackFixture, unittest.TestCase):
    def test_nominal_rollback_restores_snapshot_and_appends_one_record(self):
        original_entries = dict(self.changed.entries)
        original_journal = self.changed.transitions
        decision = safe_idempotent_rollback(self.changed, self.request)

        self.assertEqual(decision.status, RESTORED, decision.as_dict())
        self.assertTrue(decision.accepted)
        self.assertTrue(decision.rollback_performed)
        self.assertEqual(decision.mutation_count, 1)
        self.assertEqual(decision.recovered_state.entries, self.origin.entries)
        self.assertEqual(decision.recovered_state.current_digest, self.origin.digest)
        self.assertEqual(len(decision.recovered_state.transitions), 2)
        appended = decision.recovered_state.transitions[-1]
        self.assertEqual(appended.operation, ROLLBACK)
        self.assertEqual(appended.request_id, self.request.request_id)
        self.assertEqual(appended.before_state_digest, self.changed.current_digest)
        self.assertEqual(appended.after_state_digest, self.origin.digest)
        self.assertEqual(appended.previous_digest, self.changed.head_digest)
        self.assertEqual(dict(self.changed.entries), original_entries)
        self.assertEqual(self.changed.transitions, original_journal)
        self.assertFalse(decision.production_mutated)

    def test_repeated_request_is_effect_free_and_byte_deterministic(self):
        first = safe_idempotent_rollback(self.changed, self.request)
        safe_state = first.recovered_state
        original_journal = safe_state.transitions

        second = safe_idempotent_rollback(safe_state, self.request)
        third = idempotent_rollback(safe_state, self.request)

        self.assertEqual(second.status, ALREADY_SAFE, second.as_dict())
        self.assertTrue(second.accepted)
        self.assertFalse(second.rollback_performed)
        self.assertEqual(second.mutation_count, 0)
        self.assertIs(second.recovered_state, safe_state)
        self.assertEqual(second.recovered_state.transitions, original_journal)
        self.assertEqual(second, third)
        self.assertEqual(second.as_dict(), third.as_dict())
        self.assertEqual(second.receipt_digest, third.receipt_digest)

    def test_target_already_at_snapshot_is_a_noop_even_without_prior_request(self):
        request = request_for(self.initial, self.origin, "first-noop")
        first = safe_idempotent_rollback(self.initial, request)
        second = execute_rollback(self.initial, request)

        self.assertEqual(first.status, ALREADY_SAFE)
        self.assertEqual(first.recovered_state, self.initial)
        self.assertEqual(first.recovered_state.transitions, ())
        self.assertEqual(first.mutation_count, 0)
        self.assertEqual(first, second)

    def test_alias_uses_identical_nominal_transition(self):
        direct = safe_idempotent_rollback(self.changed, self.request)
        alias = execute_rollback(self.changed, self.request)
        self.assertEqual(alias, direct)
        self.assertEqual(alias.receipt_digest, direct.receipt_digest)

    def test_consumed_request_cannot_be_replayed_after_a_later_mutation(self):
        first = safe_idempotent_rollback(self.changed, self.request)
        later = apply_recorded_mutation(
            first.recovered_state, "mutation-2", {"a": "later"}
        )
        replay = request_for(later, self.origin, self.request.request_id)

        decision = safe_idempotent_rollback(later, replay)
        self.assert_refused(decision, "REQUEST_ID_ALREADY_CONSUMED")
        self.assertEqual(decision.preserved_state, later)

    def test_same_idempotency_key_cannot_name_another_snapshot(self):
        first = safe_idempotent_rollback(self.changed, self.request)
        conflicting = request_for(
            first.recovered_state, self.alternate, self.request.request_id
        )

        decision = safe_idempotent_rollback(first.recovered_state, conflicting)
        self.assert_refused(decision, "REQUEST_ID_CONFLICT")
        self.assertEqual(decision.preserved_state.entries, self.origin.entries)

    def test_new_key_after_later_recorded_mutation_can_restore_again(self):
        first = safe_idempotent_rollback(self.changed, self.request)
        later = apply_recorded_mutation(
            first.recovered_state, "mutation-2", {"a": "later"}
        )
        second_request = request_for(later, self.origin, "rollback-2")
        second = safe_idempotent_rollback(later, second_request)

        self.assertEqual(second.status, RESTORED, second.as_dict())
        self.assertEqual(second.recovered_state.entries, self.origin.entries)
        self.assertEqual(len(second.recovered_state.transitions), 4)


class RollbackNegativeFixture(RollbackFixture, unittest.TestCase):
    def test_unrecorded_value_mutation_refuses_and_preserves_divergence_evidence(self):
        silent_entries = dict(self.changed.entries)
        silent_entries["a"] = "silent"
        observed = RecoveryState(
            TARGET,
            self.changed.snapshots,
            self.changed.origin_snapshot_digest,
            self.changed.transitions,
            silent_entries,
        )
        decision = safe_idempotent_rollback(observed, request_for(observed, self.origin))

        self.assert_refused(decision, "UNRECORDED_MUTATION")
        self.assertEqual(decision.preserved_state, observed)
        self.assertEqual(decision.evidence.observed_state_digest, observed.current_digest)
        self.assertEqual(
            decision.evidence.recorded_state_digest, self.changed.current_digest
        )
        self.assertEqual(decision.evidence.divergent_paths, ("a",))
        self.assertEqual(decision.preserved_state.transitions, self.changed.transitions)

    def test_unrecorded_addition_and_deletion_are_both_reported(self):
        silent_entries = dict(self.changed.entries)
        del silent_entries["b"]
        silent_entries["extra"] = "unrecorded"
        observed = RecoveryState(
            TARGET,
            self.changed.snapshots,
            self.changed.origin_snapshot_digest,
            self.changed.transitions,
            silent_entries,
        )
        decision = safe_idempotent_rollback(observed, request_for(observed, self.origin))

        self.assert_refused(decision, "UNRECORDED_MUTATION")
        self.assertEqual(decision.evidence.divergent_paths, ("b", "extra"))

    def test_missing_snapshot_fails_closed(self):
        missing = RollbackRequest(
            "missing-snapshot",
            TARGET,
            "0" * 64,
            self.changed.current_digest,
        )
        decision = safe_idempotent_rollback(self.changed, missing)
        self.assert_refused(decision, "TARGET_SNAPSHOT_MISSING")
        self.assertEqual(decision.preserved_state, self.changed)

    def test_mismatched_target_identity_fails_closed_even_with_valid_digest(self):
        mismatched = RollbackRequest(
            "wrong-target",
            "another-skill",
            self.origin.digest,
            self.changed.current_digest,
        )
        decision = safe_idempotent_rollback(self.changed, mismatched)
        self.assert_refused(decision, "TARGET_IDENTITY_MISMATCH")
        self.assertEqual(decision.preserved_state, self.changed)

    def test_snapshot_from_another_target_cannot_be_smuggled_into_state(self):
        other = StateSnapshot("another-skill", {"a": "0"})
        contaminated = RecoveryState(
            TARGET,
            (self.origin, other),
            self.origin.digest,
            (),
            self.origin.entries,
        )
        request = request_for(contaminated, self.origin)
        decision = safe_idempotent_rollback(contaminated, request)
        self.assert_refused(decision, "SNAPSHOT_TARGET_MISMATCH")
        self.assertEqual(decision.preserved_state, contaminated)

    def test_stale_source_precondition_has_no_rollback_effect(self):
        stale = RollbackRequest(
            "stale-request", TARGET, self.origin.digest, "0" * 64
        )
        decision = safe_idempotent_rollback(self.changed, stale)
        self.assert_refused(decision, "STALE_SOURCE_STATE")
        self.assertEqual(decision.preserved_state, self.changed)

    def test_missing_origin_snapshot_invalidates_the_whole_recovery_evidence(self):
        broken = RecoveryState(
            TARGET,
            (self.alternate,),
            self.origin.digest,
            (),
            self.alternate.entries,
        )
        decision = safe_idempotent_rollback(broken, request_for(broken, self.alternate))
        self.assert_refused(decision, "ORIGIN_SNAPSHOT_MISSING")
        self.assertIsNone(decision.evidence.recorded_state_digest)

    def test_recorded_transition_with_false_source_digest_is_rejected(self):
        original = self.changed.transitions[0]
        forged = StateTransition(
            original.sequence,
            original.request_id,
            original.operation,
            original.target_id,
            "0" * 64,
            original.after_state_digest,
            original.changes,
            original.previous_digest,
        )
        broken = RecoveryState(
            TARGET,
            self.changed.snapshots,
            self.changed.origin_snapshot_digest,
            (forged,),
            self.changed.entries,
        )
        decision = safe_idempotent_rollback(broken, request_for(broken, self.origin))
        self.assert_refused(decision, "STATE_INTEGRITY_FAILURE")
        self.assertEqual(decision.preserved_state, broken)

    def test_broken_hash_parent_is_rejected_before_rollback(self):
        twice = apply_recorded_mutation(self.changed, "mutation-2", {"b": "changed"})
        original = twice.transitions[1]
        forged = StateTransition(
            original.sequence,
            original.request_id,
            original.operation,
            original.target_id,
            original.before_state_digest,
            original.after_state_digest,
            original.changes,
            "0" * 64,
        )
        broken = RecoveryState(
            TARGET,
            twice.snapshots,
            twice.origin_snapshot_digest,
            (twice.transitions[0], forged),
            twice.entries,
        )
        decision = safe_idempotent_rollback(broken, request_for(broken, self.origin))
        self.assert_refused(decision, "STATE_INTEGRITY_FAILURE")


class PartialRollbackFixture(RollbackFixture, unittest.TestCase):
    def test_prepare_is_pure_and_contains_complete_sorted_changes(self):
        original_entries = dict(self.changed.entries)
        original_transitions = self.changed.transitions
        original_digest = self.changed.current_digest
        preparation = prepare_rollback(self.changed, self.request)

        self.assertEqual(preparation.status, READY)
        self.assertTrue(preparation.ready)
        self.assertEqual(preparation.issues, ())
        self.assertEqual(self.changed.current_digest, self.request.expected_state_digest)
        self.assertEqual(len(preparation.plan.changes), 2)
        self.assertEqual(
            [item.path for item in preparation.plan.changes], ["a", "c"]
        )
        self.assertEqual(self.changed.transitions[0].operation, MUTATION)
        self.assertEqual(dict(self.changed.entries), original_entries)
        self.assertEqual(self.changed.transitions, original_transitions)
        self.assertEqual(self.changed.current_digest, original_digest)

    def test_partial_step_failure_blocks_and_retains_all_step_evidence(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = list(successful_results(preparation.plan))
        last = preparation.plan.changes[-1]
        results[-1] = RollbackStepResult(
            last.path, False, last.before, last.before, "synthetic write failure"
        )

        decision = complete_rollback(preparation, results)
        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertEqual(decision.preserved_state, self.changed)
        self.assertEqual(decision.step_results, tuple(results))
        self.assertTrue(decision.step_results[0].applied)
        self.assertFalse(decision.step_results[-1].applied)
        self.assertEqual(decision.preserved_state.entries, self.changed.entries)

    def test_missing_step_result_is_not_treated_as_success(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = successful_results(preparation.plan)[:-1]
        decision = complete_rollback(preparation, results)

        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertEqual(decision.preserved_state, self.changed)

    def test_wrong_after_observation_blocks_inconsistent_exposure(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = list(successful_results(preparation.plan))
        last = results[-1]
        results[-1] = RollbackStepResult(
            last.path, True, last.observed_before, "wrong-after"
        )
        decision = complete_rollback(preparation, results)

        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertIsNone(decision.recovered_state)

    def test_changed_before_observation_invalidates_the_approved_plan(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = list(successful_results(preparation.plan))
        first = results[0]
        results[0] = RollbackStepResult(
            first.path, True, "concurrent-change", first.observed_after
        )
        decision = complete_rollback(preparation, results)

        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertEqual(decision.preserved_state.current_digest, self.changed.current_digest)

    def test_duplicate_and_unexpected_steps_cannot_substitute_for_missing_work(self):
        preparation = prepare_rollback(self.changed, self.request)
        valid = successful_results(preparation.plan)
        duplicate = valid[0]
        unexpected = RollbackStepResult("unexpected", True, None, "value")
        decision = complete_rollback(preparation, (valid[0], duplicate, unexpected))

        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertGreaterEqual(decision.error_codes.count("PARTIAL_ROLLBACK_BLOCKED"), 3)

    def test_error_text_on_an_otherwise_applied_step_fails_closed(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = list(successful_results(preparation.plan))
        first = results[0]
        results[0] = RollbackStepResult(
            first.path,
            True,
            first.observed_before,
            first.observed_after,
            "unverified side effect",
        )
        decision = complete_rollback(preparation, results)
        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")

    def test_complete_success_accepts_observation_order_independently(self):
        preparation = prepare_rollback(self.changed, self.request)
        results = tuple(reversed(successful_results(preparation.plan)))
        decision = complete_rollback(preparation, results)

        self.assertEqual(decision.status, RESTORED, decision.as_dict())
        self.assertEqual(decision.recovered_state.entries, self.origin.entries)
        self.assertEqual(decision.step_results, results)

    def test_retry_after_partial_failure_uses_original_state_and_succeeds_once(self):
        preparation = prepare_rollback(self.changed, self.request)
        failed = complete_rollback(preparation, ())
        retry = safe_idempotent_rollback(failed.preserved_state, self.request)
        repeated = safe_idempotent_rollback(retry.recovered_state, self.request)

        self.assert_refused(failed, "PARTIAL_ROLLBACK_BLOCKED")
        self.assertEqual(retry.status, RESTORED, retry.as_dict())
        self.assertEqual(len(retry.recovered_state.transitions), 2)
        self.assertEqual(repeated.status, ALREADY_SAFE)
        self.assertEqual(len(repeated.recovered_state.transitions), 2)

    def test_invalid_step_result_container_cannot_produce_a_state(self):
        preparation = prepare_rollback(self.changed, self.request)
        decision = complete_rollback(preparation, ({},))
        self.assert_refused(decision, "PARTIAL_ROLLBACK_BLOCKED")


class BoundaryAndValueTests(RollbackFixture, unittest.TestCase):
    def test_empty_snapshot_and_deletion_restore_are_supported(self):
        empty = StateSnapshot(TARGET, {})
        initial = RecoveryState(TARGET, (empty,), empty.digest, (), empty.entries)
        changed = apply_recorded_mutation(initial, "add", {"x": "value"})
        decision = safe_idempotent_rollback(changed, request_for(changed, empty))

        self.assertEqual(decision.status, RESTORED, decision.as_dict())
        self.assertEqual(dict(decision.recovered_state.entries), {})
        self.assertIsNone(decision.recovered_state.transitions[-1].changes[0].after)

    def test_empty_text_is_distinct_from_absence(self):
        empty_text = StateSnapshot(TARGET, {"x": ""})
        absent = StateSnapshot(TARGET, {})
        self.assertNotEqual(empty_text.digest, absent.digest)
        self.assertNotEqual(state_digest(TARGET, {"x": ""}), state_digest(TARGET, {}))

    def test_snapshot_digest_binds_exact_values_and_target_identity(self):
        same_entries_other_target = StateSnapshot("other", self.origin.entries)
        altered = StateSnapshot(TARGET, {"a": "0", "b": "Keep"})
        self.assertNotEqual(self.origin.digest, same_entries_other_target.digest)
        self.assertNotEqual(self.origin.digest, altered.digest)
        self.assertEqual(self.origin.snapshot_id, self.origin.digest)

    def test_inputs_are_detached_and_decision_values_are_immutable(self):
        entries = {"x": "original"}
        snapshot = StateSnapshot(TARGET, entries)
        state_entries = dict(entries)
        state = RecoveryState(TARGET, (snapshot,), snapshot.digest, (), state_entries)
        entries["x"] = "changed"
        state_entries["x"] = "also changed"

        self.assertEqual(snapshot.entries["x"], "original")
        self.assertEqual(state.entries["x"], "original")
        with self.assertRaises(TypeError):
            snapshot.entries["x"] = "mutation"
        with self.assertRaises(FrozenInstanceError):
            snapshot.target_id = "other"
        decision = safe_idempotent_rollback(state, request_for(state, snapshot))
        with self.assertRaises(FrozenInstanceError):
            decision.status = REJECTED

    def test_receipt_is_json_serializable_without_external_effect_claim(self):
        decision = safe_idempotent_rollback(self.changed, self.request)
        serialized = decision.as_dict()
        encoded = json.dumps(serialized, sort_keys=True)

        self.assertIsInstance(encoded, str)
        self.assertFalse(serialized["production_mutated"])
        self.assertEqual(serialized["mutation_count"], 1)
        self.assertNotIn("timestamp", serialized)
        self.assertNotIn("partial_state", serialized)

    def test_refusal_receipt_preserves_json_evidence(self):
        observed = RecoveryState(
            TARGET,
            self.changed.snapshots,
            self.changed.origin_snapshot_digest,
            self.changed.transitions,
            {"a": "silent"},
        )
        decision = safe_idempotent_rollback(observed, request_for(observed, self.origin))
        serialized = decision.as_dict()
        self.assertFalse(serialized["accepted"])
        self.assertEqual(serialized["evidence"]["divergent_paths"], ["a", "b", "c"])
        self.assertIsInstance(json.dumps(serialized, sort_keys=True), str)

    def test_recorded_mutation_rejects_noop_and_preexisting_drift(self):
        with self.assertRaisesRegex(ValueError, "effective change"):
            apply_recorded_mutation(self.changed, "noop", {"a": "1"})
        drift = RecoveryState(
            TARGET,
            self.changed.snapshots,
            self.changed.origin_snapshot_digest,
            self.changed.transitions,
            {"a": "silent"},
        )
        with self.assertRaisesRegex(ValueError, "unrecorded-drift"):
            apply_recorded_mutation(drift, "another", {"a": "value"})

    def test_programming_boundary_rejects_wrong_object_types(self):
        with self.assertRaises(TypeError):
            prepare_rollback({}, self.request)
        with self.assertRaises(TypeError):
            prepare_rollback(self.changed, {})
        with self.assertRaises(TypeError):
            complete_rollback({}, ())
        with self.assertRaises(TypeError):
            apply_recorded_mutation({}, "mutation", {"a": "2"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
