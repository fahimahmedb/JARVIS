"""Synthetic V27 tests for rollback-safe schema-replay auditing (R08).

Covers the four SFD acceptance criteria explicitly, plus nominal, boundary
and adversarial cases: structural refusal, duplicate-intent audit emission,
non-idempotent replay conflicts, schema-mismatch refusals, LIFO rollback,
audit-chain verification and execution-boundary invariants.  No skipped
tests; everything runs in memory with no I/O.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_schema_replay_rollback_guard as guard  # noqa: E402

DIGEST_A = "a" * 64
SCHEMA = {"fields": ["id", "payload"], "version": 1, "strict": True}
_DEFAULT = object()


def make_op(boundary="m02.boundary.v1", intent_id="intent-001",
            base_digest=_DEFAULT, schema=_DEFAULT, **changes):
    # A dedicated sentinel, not None: None is itself an adversarial value
    # some cases must forward to validation untouched.
    op = {
        "schema_version": guard.REPLAY_SCHEMA_VERSION,
        "intent_id": intent_id,
        "boundary": boundary,
        "base_digest": guard.INITIAL_STATE_DIGEST if base_digest is _DEFAULT else base_digest,
        "schema": deepcopy(SCHEMA) if schema is _DEFAULT else schema,
    }
    op.update(changes)
    return op


def commit_op(manager, **changes):
    """Commit one op chained onto the boundary's current digest."""
    op = make_op(base_digest=manager.boundary_digest(changes.get("boundary", "m02.boundary.v1")), **changes)
    result = manager.submit(op)
    assert result.committed, "fixture helper must commit"
    return result


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()

    def test_valid_operation_returns_detached_normalized_copy(self):
        op = make_op()
        normalized = guard.validate_operation(op)
        self.assertEqual(normalized["intent_id"], "intent-001")
        normalized["schema"]["fields"].append("mutated")
        self.assertEqual(op["schema"]["fields"], ["id", "payload"])

    def test_input_envelope_is_not_mutated(self):
        op = make_op(schema={"a": {"b": [1, 2, {"c": None}]}})
        before = deepcopy(op)
        guard.validate_operation(op)
        self.assertEqual(op, before)
        invalid = make_op(intent_id="intent-002", schema={"x": float("nan")})
        invalid_before = deepcopy(invalid)
        with self.assertRaises(guard.SchemaError):
            guard.validate_operation(invalid)
        self.assertEqual(invalid, invalid_before)

    def test_each_required_field_is_mandatory(self):
        for field_name in ("schema_version", "intent_id", "boundary", "base_digest",
                           "schema"):
            op = make_op()
            del op[field_name]
            with self.subTest(field=field_name):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(op)
                self.assertEqual(ctx.exception.code, "MISSING_FIELD")

    def test_unsupported_field_rejected(self):
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(make_op(grant=True))
        self.assertEqual(ctx.exception.code, "UNSUPPORTED_FIELD")
        self.assertEqual(ctx.exception.path, "$.grant")

    def test_unsupported_schema_version_rejected(self):
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(make_op(schema_version="jarvis.other.v9"))
        self.assertEqual(ctx.exception.code, "UNSUPPORTED_SCHEMA_VERSION")

    def test_non_object_envelopes_rejected(self):
        for bad in (None, [], "", 5, True, (("schema_version", 1),)):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(bad)
                self.assertEqual(ctx.exception.code, "INVALID_TYPE")

    def test_non_string_operation_keys_rejected(self):
        op = make_op()
        op[7] = "x"
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(op)
        self.assertEqual(ctx.exception.code, "INVALID_TYPE")

    def test_invalid_identifiers_rejected(self):
        for bad in ("", " leading", "trailing ", "-dash", "a" * 129, "a b", "ünïcode"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(intent_id=bad))
                self.assertIn(
                    ctx.exception.code, ("EMPTY_FIELD", "INVALID_FIELD_VALUE")
                )
                with self.assertRaises(guard.SchemaError):
                    guard.validate_operation(make_op(boundary=bad))

    def test_base_digest_must_be_lowercase_sha256(self):
        for bad in (DIGEST_A.upper(), "a" * 63, "z" * 64, 17, None, "a" * 64 + "0"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(base_digest=bad))
                self.assertEqual(ctx.exception.code, "INVALID_FIELD_VALUE")

    def test_schema_root_must_be_non_empty_object(self):
        for bad in ({}, [], "text", 3, None, True):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(schema=bad))
                self.assertIn(
                    ctx.exception.code, ("INVALID_TYPE", "EMPTY_FIELD")
                )

    def test_schema_accepts_bounded_scalars_and_nesting(self):
        schema = {
            "text": "ok",
            "int": 42,
            "neg": -7,
            "float": 0.5,
            "zero": 0,
            "true": True,
            "false": False,
            "none": None,
            "nested": {"list": [1, "two", {"deep": [True]}]},
        }
        normalized = guard.validate_operation(make_op(schema=schema))
        self.assertEqual(normalized["schema"], schema)

    def test_schema_depth_limit(self):
        deep = {"leaf": 1}
        for _ in range(guard.MAX_SCHEMA_DEPTH):
            deep = {"n": deep}
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(make_op(schema=deep))
        self.assertEqual(ctx.exception.code, "OVERSIZED_FIELD")

    def test_schema_container_size_limit(self):
        wide = {"k": ["v" for _ in range(guard.MAX_CONTAINER_ITEMS + 1)]}
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(make_op(schema=wide))
        self.assertEqual(ctx.exception.code, "OVERSIZED_FIELD")
        many = {f"k{i}": i for i in range(guard.MAX_CONTAINER_ITEMS + 1)}
        with self.assertRaises(guard.SchemaError):
            guard.validate_operation(make_op(schema=many))

    def test_schema_string_limits(self):
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(
                make_op(schema={"k": "x" * (guard.MAX_STRING_LENGTH + 1)})
            )
        self.assertEqual(ctx.exception.code, "OVERSIZED_FIELD")
        for bad in ("", "  ", " padded"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(schema={"k": bad}))
                self.assertIn(
                    ctx.exception.code, ("EMPTY_FIELD", "INVALID_FIELD_VALUE")
                )

    def test_schema_rejects_non_finite_floats(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(schema={"k": bad}))
                self.assertEqual(ctx.exception.code, "INVALID_FIELD_VALUE")

    def test_schema_rejects_oversized_integers(self):
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(
                make_op(schema={"k": 10 ** guard.MAX_NUMBER_DIGITS})
            )
        self.assertEqual(ctx.exception.code, "OVERSIZED_FIELD")

    def test_schema_rejects_unsupported_types(self):
        for bad in ((1, 2), {1, 2}, b"bytes", object()):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(guard.SchemaError) as ctx:
                    guard.validate_operation(make_op(schema={"k": bad}))
                self.assertEqual(ctx.exception.code, "INVALID_TYPE")

    def test_oversized_canonical_operation_rejected(self):
        big = {"k": "x" * guard.MAX_STRING_LENGTH}
        schema = {f"f{i}": dict(big) for i in range(8)}
        with self.assertRaises(guard.SchemaError) as ctx:
            guard.validate_operation(make_op(schema=schema))
        self.assertEqual(ctx.exception.code, "OVERSIZED_FIELD")

    def test_validation_refusals_leave_guard_untouched(self):
        with self.assertRaises(guard.SchemaError):
            self.manager.submit(make_op(schema={"k": float("nan")}))
        self.assertEqual(self.manager.audit_count, 0)
        self.assertEqual(self.manager.committed_count, 0)
        self.assertEqual(self.manager.snapshot_count, 0)
        self.assertEqual(self.manager.state_digests(), {})


class CommitAndRollbackTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()

    def test_first_submit_commits_and_advances_state(self):
        result = self.manager.submit(make_op())
        self.assertEqual(result.status, guard.COMMIT)
        self.assertTrue(result.committed)
        self.assertTrue(result.should_apply)
        self.assertFalse(result.duplicate)
        self.assertEqual(
            self.manager.boundary_digest("m02.boundary.v1"), result.state_digest
        )
        self.assertNotEqual(result.state_digest, guard.INITIAL_STATE_DIGEST)
        self.assertEqual(self.manager.verify_audit_chain(), 1)

    def test_commit_emits_rollback_safe_audit_record(self):
        self.manager.submit(make_op())
        record = self.manager.audit_records[0]
        self.assertEqual(record.kind, guard.COMMIT)
        self.assertTrue(record.rollback_safe)
        self.assertTrue(record.state_changed)
        self.assertEqual(record.state_digest_before, guard.INITIAL_STATE_DIGEST)
        self.assertEqual(record.state_digest_after, self.manager.boundary_digest(
            "m02.boundary.v1"))
        self.assertIsNone(record.rollback_of)
        self.assertEqual(record.execution_status, guard.NOT_EXECUTED)
        self.assertFalse(record.authority_granted)

    def test_sequential_ops_chain_on_current_digest(self):
        first = commit_op(self.manager, intent_id="intent-001")
        second = commit_op(self.manager, intent_id="intent-002",
                           schema={"fields": ["id"], "version": 2, "strict": True})
        self.assertNotEqual(first.state_digest, second.state_digest)
        self.assertEqual(self.manager.snapshot_count, 2)
        # A stale base digest (the first op's pre-state) must be refused.
        with self.assertRaises(guard.SchemaMismatchError):
            self.manager.submit(make_op(intent_id="intent-003",
                                        base_digest=guard.INITIAL_STATE_DIGEST))

    def test_rollback_restores_prior_state_and_audits(self):
        first = commit_op(self.manager, intent_id="intent-001")
        second = commit_op(self.manager, intent_id="intent-002",
                           schema={"fields": ["id"], "version": 2, "strict": True})
        outcome = self.manager.rollback()
        self.assertEqual(outcome.boundary, "m02.boundary.v1")
        self.assertEqual(outcome.intent_id, "intent-002")
        self.assertEqual(outcome.restored_digest, first.state_digest)
        self.assertEqual(outcome.rolled_back_of, second.sequence)
        self.assertEqual(self.manager.boundary_digest("m02.boundary.v1"),
                         first.state_digest)
        record = self.manager.audit_records[-1]
        self.assertEqual(record.kind, guard.ROLLBACK)
        self.assertEqual(record.rollback_of, second.sequence)
        self.assertTrue(record.rollback_safe)
        self.assertEqual(self.manager.snapshot_count, 1)
        # 2 commits + 1 rollback record in the audit trail.
        self.assertEqual(self.manager.verify_audit_chain(), 3)

    def test_rollback_of_first_op_clears_boundary(self):
        commit_op(self.manager)
        outcome = self.manager.rollback()
        self.assertEqual(outcome.restored_digest, guard.INITIAL_STATE_DIGEST)
        self.assertEqual(self.manager.state_digests(), {})
        self.assertNotIn("m02.boundary.v1", self.manager.state_digests())
        self.assertEqual(self.manager.committed_keys(), ())

    def test_rolled_back_intent_can_be_reapplied(self):
        first = commit_op(self.manager)
        self.manager.rollback()
        again = self.manager.submit(make_op())
        self.assertTrue(again.committed)
        self.assertNotEqual(again.sequence, first.sequence)
        self.assertEqual(again.state_digest, first.state_digest)
        self.assertEqual(self.manager.verify_audit_chain(), 3)

    def test_rollback_is_lifo_across_boundaries(self):
        commit_op(self.manager, boundary="b.one", intent_id="intent-a")
        commit_op(self.manager, boundary="b.two", intent_id="intent-b")
        outcome = self.manager.rollback()
        self.assertEqual(outcome.boundary, "b.two")
        self.assertNotIn("b.two", self.manager.state_digests())
        self.assertIn("b.one", self.manager.state_digests())
        outcome = self.manager.rollback()
        self.assertEqual(outcome.boundary, "b.one")
        self.assertEqual(self.manager.state_digests(), {})

    def test_boundaries_are_tracked_independently(self):
        one = commit_op(self.manager, boundary="b.one", intent_id="intent-a")
        two = commit_op(self.manager, boundary="b.two", intent_id="intent-a")
        # The boundary is part of the canonical payload, so the same intent
        # content applied to two boundaries carries two distinct fingerprints.
        self.assertNotEqual(one.fingerprint, two.fingerprint)
        self.assertEqual(sorted(self.manager.committed_keys()),
                         [("b.one", "intent-a"), ("b.two", "intent-a")])
        digests = self.manager.state_digests()
        self.assertEqual(digests["b.one"], one.state_digest)
        self.assertEqual(digests["b.two"], two.state_digest)

    def test_rollback_without_history_raises_without_audit(self):
        with self.assertRaises(guard.RollbackUnavailableError):
            self.manager.rollback()
        self.assertEqual(self.manager.audit_count, 0)
        self.assertEqual(self.manager.state_digests(), {})
        commit_op(self.manager)
        self.manager.rollback()
        with self.assertRaises(guard.RollbackUnavailableError):
            self.manager.rollback()
        self.assertEqual(self.manager.audit_count, 2)

    def test_audit_chain_verifies_clean_guard(self):
        commit_op(self.manager, intent_id="intent-001")
        self.manager.submit(make_op(intent_id="intent-001"))
        commit_op(self.manager, intent_id="intent-002",
                  schema={"fields": ["id"], "version": 2, "strict": True})
        self.manager.rollback()
        self.assertEqual(self.manager.verify_audit_chain(), 4)

    def test_audit_chain_detects_tampered_record(self):
        commit_op(self.manager)
        tampered = replace(self.manager.audit_records[0],
                           state_digest_after=DIGEST_A)
        self.manager._audit[0] = tampered
        with self.assertRaises(guard.AuditChainError):
            self.manager.verify_audit_chain()

    def test_audit_chain_rejects_replay_claiming_state_change(self):
        commit_op(self.manager)
        self.manager.submit(make_op(intent_id="intent-001"))
        tampered = replace(self.manager.audit_records[1], state_changed=True)
        self.manager._audit[1] = tampered
        with self.assertRaises(guard.AuditChainError):
            self.manager.verify_audit_chain()


class DuplicateReplayTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()
        self.committed = commit_op(self.manager)

    def test_replay_guard_emits_rollback_safe_audit_record_for_duplicate_schema_boundaries(self):
        # SFD nominal criterion 1.
        result = self.manager.submit(make_op())
        self.assertEqual(result.status, guard.REPLAY)
        self.assertTrue(result.duplicate)
        self.assertFalse(result.should_apply)
        self.assertEqual(self.manager.audit_count, 2)
        record = self.manager.audit_records[-1]
        self.assertEqual(record.kind, guard.REPLAY)
        self.assertTrue(record.rollback_safe)
        self.assertFalse(record.state_changed)
        self.assertEqual(record.state_digest_before, record.state_digest_after)
        self.assertEqual(record.snapshot_id, self.committed.snapshot_id)
        self.assertEqual(self.manager.verify_audit_chain(), 2)

    def test_no_state_mutation_when_replay_guard_detects_duplicate_intent(self):
        # SFD negative criterion 2.
        state_before = self.manager.state_digests()
        keys_before = self.manager.committed_keys()
        snapshots_before = self.manager.snapshot_count
        for _ in range(3):
            replayed = self.manager.submit(make_op())
            self.assertTrue(replayed.duplicate)
        self.assertEqual(self.manager.state_digests(), state_before)
        self.assertEqual(self.manager.committed_keys(), keys_before)
        self.assertEqual(self.manager.snapshot_count, snapshots_before)
        self.assertEqual(self.manager.committed_count, 1)
        # The only growth is the append-only audit trail.
        self.assertEqual(self.manager.audit_count, 4)

    def test_replay_returns_recorded_identity(self):
        replayed = self.manager.submit(make_op())
        self.assertEqual(replayed.fingerprint, self.committed.fingerprint)
        self.assertEqual(replayed.state_digest, self.committed.state_digest)
        self.assertEqual(replayed.snapshot_id, self.committed.snapshot_id)
        self.assertEqual(replayed.sequence, self.committed.sequence)

    def test_key_order_is_not_payload_content(self):
        reordered = make_op()
        reordered["schema"] = {
            "strict": True,
            "version": 1,
            "fields": ["id", "payload"],
        }
        replayed = self.manager.submit(reordered)
        self.assertTrue(replayed.duplicate)

    def test_reordered_schema_with_same_content_but_different_values_differs(self):
        changed = make_op()
        changed["schema"] = {"strict": True, "version": 2, "fields": ["id", "payload"]}
        with self.assertRaises(guard.ReplayConflictError):
            self.manager.submit(changed)

    def test_repeated_replays_are_all_idempotent(self):
        first = self.manager.submit(make_op())
        self.assertEqual(first.status, guard.REPLAY)  # setUp already committed
        for _ in range(5):
            later = self.manager.submit(make_op())
            self.assertEqual(later.status, first.status)
            self.assertEqual(later.fingerprint, first.fingerprint)
        kinds = [record.kind for record in self.manager.audit_records]
        self.assertEqual(kinds, [guard.COMMIT] + [guard.REPLAY] * 6)
        self.assertEqual([r.sequence for r in self.manager.audit_records],
                         list(range(7)))

    def test_rejected_submission_leaves_no_record_so_correction_can_commit(self):
        with self.assertRaises(guard.SchemaMismatchError):
            self.manager.submit(make_op(intent_id="intent-009",
                                        base_digest=DIGEST_A))
        self.assertEqual(self.manager.committed_count, 1)
        fresh = self.manager.submit(make_op(intent_id="intent-009",
                                            base_digest=self.committed.state_digest,
                                            schema={"fields": ["id"],
                                                    "version": 2, "strict": True}))
        self.assertTrue(fresh.committed)

    def test_replay_after_rollback_commits_freshly(self):
        self.manager.rollback()
        result = self.manager.submit(make_op())
        self.assertEqual(result.status, guard.COMMIT)
        self.assertEqual(self.manager.audit_records[-1].kind, guard.COMMIT)


class ConflictTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()
        self.committed = commit_op(self.manager)

    def test_rollback_guard_rejects_non_idempotent_replay_without_mutating_state(self):
        # SFD nominal criterion 2.
        state_before = self.manager.state_digests()
        audit_before = self.manager.audit_count
        snapshots_before = self.manager.snapshot_count
        keys_before = self.manager.committed_keys()
        conflicting = make_op(schema={"fields": ["id"], "version": 99, "strict": False})
        for _ in range(3):
            with self.assertRaises(guard.ReplayConflictError) as ctx:
                self.manager.submit(conflicting)
            self.assertEqual(ctx.exception.code, "REPLAY_PAYLOAD_MISMATCH")
            self.assertEqual(ctx.exception.boundary, "m02.boundary.v1")
            self.assertEqual(ctx.exception.intent_id, "intent-001")
        self.assertEqual(self.manager.state_digests(), state_before)
        self.assertEqual(self.manager.audit_count, audit_before)
        self.assertEqual(self.manager.snapshot_count, snapshots_before)
        self.assertEqual(self.manager.committed_keys(), keys_before)

    def test_conflict_preserves_the_original_record(self):
        with self.assertRaises(guard.ReplayConflictError):
            self.manager.submit(make_op(schema={"fields": ["id"],
                                                "version": 99, "strict": False}))
        replayed = self.manager.submit(make_op())
        self.assertTrue(replayed.duplicate)
        self.assertEqual(replayed.fingerprint, self.committed.fingerprint)
        self.assertEqual(self.manager.boundary_digest("m02.boundary.v1"),
                         self.committed.state_digest)

    def test_conflict_never_records_the_conflicting_payload(self):
        conflicting = make_op(schema={"fields": ["id"], "version": 99,
                                      "strict": False})
        with self.assertRaises(guard.ReplayConflictError):
            self.manager.submit(conflicting)
        with self.assertRaises(guard.ReplayConflictError):
            self.manager.submit(conflicting)
        self.assertEqual(self.manager.committed_count, 1)
        self.assertEqual(self.manager.audit_count, 1)

    def test_conflict_error_carries_both_fingerprints(self):
        conflicting = make_op(schema={"fields": ["id"], "version": 99,
                                      "strict": False})
        with self.assertRaises(guard.ReplayConflictError) as ctx:
            self.manager.submit(conflicting)
        self.assertEqual(ctx.exception.expected_fingerprint,
                         self.committed.fingerprint)
        self.assertEqual(ctx.exception.actual_fingerprint,
                         guard.operation_fingerprint(
                             guard.validate_operation(conflicting)))
        self.assertNotEqual(ctx.exception.expected_fingerprint,
                            ctx.exception.actual_fingerprint)


class SchemaMismatchTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()

    def test_no_rollback_audit_record_on_schema_mismatch(self):
        # SFD negative criterion 1: a never-applied op leaves zero audit trail.
        with self.assertRaises(guard.SchemaMismatchError) as ctx:
            self.manager.submit(make_op(base_digest=DIGEST_A))
        self.assertEqual(ctx.exception.code, "SCHEMA_MISMATCH")
        self.assertEqual(self.manager.audit_count, 0)
        self.assertEqual(self.manager.audit_records, ())

    def test_stale_base_digest_after_commit_rejected_without_audit(self):
        commit_op(self.manager, intent_id="intent-001")
        audit_before = self.manager.audit_count
        state_before = self.manager.state_digests()
        with self.assertRaises(guard.SchemaMismatchError):
            self.manager.submit(make_op(intent_id="intent-002",
                                        base_digest=guard.INITIAL_STATE_DIGEST))
        self.assertEqual(self.manager.audit_count, audit_before)
        self.assertEqual(self.manager.state_digests(), state_before)
        self.assertEqual(self.manager.snapshot_count, 1)

    def test_mismatch_error_carries_expected_and_actual_digests(self):
        with self.assertRaises(guard.SchemaMismatchError) as ctx:
            self.manager.submit(make_op(base_digest=DIGEST_A))
        self.assertEqual(ctx.exception.expected_digest, guard.INITIAL_STATE_DIGEST)
        self.assertEqual(ctx.exception.actual_digest, DIGEST_A)
        self.assertEqual(ctx.exception.boundary, "m02.boundary.v1")

    def test_corrected_base_digest_after_mismatch_commits(self):
        with self.assertRaises(guard.SchemaMismatchError):
            self.manager.submit(make_op(base_digest=DIGEST_A))
        result = self.manager.submit(make_op())
        self.assertTrue(result.committed)
        self.assertEqual(self.manager.audit_count, 1)


class CapacityTests(unittest.TestCase):
    def test_commit_capacity_refuses_without_audit_or_mutation(self):
        manager = guard.SchemaRollbackGuard()
        for index in range(guard.MAX_COMMITTED_OPS):
            commit_op(manager, boundary="b.main", intent_id=f"intent-{index:05d}",
                      schema={"k": index})
        self.assertEqual(manager.committed_count, guard.MAX_COMMITTED_OPS)
        self.assertEqual(manager.audit_count, guard.MAX_COMMITTED_OPS)
        state_before = manager.state_digests()
        audit_before = manager.audit_count
        with self.assertRaises(guard.GuardCapacityError) as ctx:
            manager.submit(make_op(boundary="b.main", intent_id="overflow",
                                   base_digest=manager.boundary_digest("b.main"),
                                   schema={"k": "over"}))
        self.assertEqual(ctx.exception.code, "CAPACITY_EXCEEDED")
        self.assertEqual(manager.state_digests(), state_before)
        self.assertEqual(manager.audit_count, audit_before)
        self.assertEqual(manager.snapshot_count, guard.MAX_COMMITTED_OPS)

    def test_audit_capacity_refuses_replays_without_mutation(self):
        manager = guard.SchemaRollbackGuard()
        for index in range(guard.MAX_AUDIT_RECORDS):
            commit_op(manager, boundary="b.main", intent_id=f"intent-{index:05d}",
                      schema={"k": index})
        self.assertEqual(manager.audit_count, guard.MAX_AUDIT_RECORDS)
        state_before = manager.state_digests()
        audit_before = manager.audit_count
        # Re-exact payload of the first committed intent: a true duplicate,
        # whose REPLAY record cannot be appended because the audit is full.
        with self.assertRaises(guard.GuardCapacityError):
            manager.submit(make_op(boundary="b.main", intent_id="intent-00000",
                                   schema={"k": 0}))
        self.assertEqual(manager.audit_count, audit_before)
        self.assertEqual(manager.state_digests(), state_before)

    def test_rollback_refuses_when_audit_capacity_exhausted(self):
        manager = guard.SchemaRollbackGuard()
        for index in range(guard.MAX_COMMITTED_OPS):
            commit_op(manager, boundary="b.main", intent_id=f"intent-{index:05d}",
                      schema={"k": index})
        snapshots_before = manager.snapshot_count
        with self.assertRaises(guard.GuardCapacityError):
            manager.rollback()
        self.assertEqual(manager.snapshot_count, snapshots_before)


class ExecutionBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.manager = guard.SchemaRollbackGuard()

    def test_records_are_immutable_and_detached(self):
        commit_op(self.manager)
        record = self.manager.audit_records[0]
        with self.assertRaises(FrozenInstanceError):
            record.kind = "FORGED"
        payload = record.as_dict()
        payload["kind"] = "FORGED"
        self.assertEqual(self.manager.audit_records[0].kind, guard.COMMIT)
        self.assertEqual(payload["audit_schema"], guard.AUDIT_SCHEMA_VERSION)

    def test_state_digests_returns_detached_copy(self):
        commit_op(self.manager)
        copy = self.manager.state_digests()
        copy["b.mallory"] = DIGEST_A
        self.assertNotIn("b.mallory", self.manager.state_digests())
        copy["m02.boundary.v1"] = DIGEST_A
        self.assertNotEqual(self.manager.boundary_digest("m02.boundary.v1"),
                            DIGEST_A)

    def test_results_never_grant_execution_or_authority(self):
        result = commit_op(self.manager)
        self.manager.submit(make_op())
        self.manager.rollback()
        for record in self.manager.audit_records:
            self.assertEqual(record.execution_status, guard.NOT_EXECUTED)
            self.assertFalse(record.authority_granted)
        self.assertFalse(hasattr(result, "authority_granted"))
        self.assertFalse(hasattr(result, "should_emit"))

    def test_two_guards_do_not_share_state(self):
        other = guard.SchemaRollbackGuard()
        commit_op(self.manager)
        self.assertEqual(other.audit_count, 0)
        self.assertEqual(other.state_digests(), {})
        self.assertEqual(other.boundary_digest("m02.boundary.v1"),
                         guard.INITIAL_STATE_DIGEST)

    def test_fingerprint_helper_ignores_key_order(self):
        first = guard.validate_operation(make_op())
        second = make_op()
        second["schema"] = {"version": 1, "fields": ["id", "payload"], "strict": True}
        self.assertEqual(guard.operation_fingerprint(first),
                         guard.operation_fingerprint(guard.validate_operation(second)))


if __name__ == "__main__":
    unittest.main()
