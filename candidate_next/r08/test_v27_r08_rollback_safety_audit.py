"""Nominal, boundary, and adversarial fixtures for pure rollback/audit safety."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_r08_rollback_safety_audit import (  # noqa: E402
    ALREADY_RESTORED,
    REJECTED,
    RESTORED,
    ArtifactRollbackState,
    ArtifactVersion,
    AuditRecord,
    StateFingerprint,
    canonical_audit_json,
    deterministic_rollback,
    execute_rollback,
    rollback_artifact,
    rollback_with_audit,
    sha256_bytes,
    verify_audit_log,
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def version(content: bytes, artifact_id: str = "artifact") -> ArtifactVersion:
    return ArtifactVersion(artifact_id, content, digest(content))


class RollbackFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.old = version(b"old\x00artifact\n")
        self.new = version(b"new artifact\n")
        self.state = ArtifactRollbackState(
            current=self.new,
            backups=(self.old, self.new),
        )

    def assert_aborted_without_mutation(self, decision, code: str) -> None:
        self.assertEqual(REJECTED, decision.status)
        self.assertFalse(decision.accepted)
        self.assertFalse(decision.mutated)
        self.assertIsNone(decision.restored_state)
        self.assertIsNone(decision.audit_record)
        self.assertIn(code, decision.error_codes)
        self.assertIs(self.state, decision.state)
        self.assertEqual(self.new, decision.state.current)
        self.assertEqual((), decision.state.audit_log)


class NominalRollbackTests(RollbackFixture):
    def test_restores_exact_prior_bytes_and_verifies_checksum(self):
        decision = deterministic_rollback(self.state, self.old.sha256)

        self.assertEqual(RESTORED, decision.status)
        self.assertTrue(decision.accepted)
        self.assertTrue(decision.mutated)
        self.assertFalse(decision.production_mutated)
        self.assertEqual(self.old.content, decision.state.current.content)
        self.assertEqual(self.old.sha256, decision.state.current.sha256)
        self.assertEqual(self.old.sha256, decision.state.current.content_sha256)
        self.assertTrue(decision.state.current.intact)
        self.assertEqual(self.old.sha256, decision.restored_sha256)
        self.assertIs(decision.state, decision.restored_state)
        self.assertEqual(self.new, self.state.current, "input state must be unchanged")
        self.assertEqual((), self.state.audit_log)

    def test_success_audit_has_exact_before_after_and_parent(self):
        decision = deterministic_rollback(self.state, self.old.sha256)

        self.assertEqual(1, len(decision.state.audit_log))
        record = decision.audit_record
        self.assertIsNotNone(record)
        self.assertEqual(0, record.sequence)
        self.assertEqual("ROLLBACK", record.operation)
        self.assertEqual("artifact", record.artifact_id)
        self.assertEqual(self.old.sha256, record.backup_sha256)
        self.assertEqual(self.new.fingerprint(), record.before)
        self.assertEqual(self.old.fingerprint(), record.after)
        self.assertIsNone(record.previous_sha256)
        self.assertTrue(record.before.intact)
        self.assertTrue(record.after.intact)
        self.assertTrue(record.intact)
        self.assertEqual(record.entry_sha256, record.computed_sha256)
        self.assertEqual(record.entry_sha256, decision.state.audit_head_sha256)
        self.assertEqual((), verify_audit_log(decision.state))

    def test_second_attempt_is_idempotent_and_cannot_overwrite_or_duplicate(self):
        first = deterministic_rollback(self.state, self.old.sha256)
        restored_bytes = first.state.current.content
        audit_json = canonical_audit_json(first.state)
        state_digest = first.state.state_sha256

        second = deterministic_rollback(
            first.state,
            self.old.sha256,
            expected_current_sha256=self.old.sha256,
            reason="retry with a different operational reason",
        )

        self.assertEqual(ALREADY_RESTORED, second.status)
        self.assertTrue(second.accepted)
        self.assertFalse(second.mutated)
        self.assertIs(first.state, second.state)
        self.assertEqual(restored_bytes, second.state.current.content)
        self.assertEqual(audit_json, canonical_audit_json(second.state))
        self.assertEqual(state_digest, second.state.state_sha256)
        self.assertEqual(1, len(second.state.audit_log))
        self.assertIsNone(second.audit_record)

    def test_already_at_requested_backup_is_an_audited_noop(self):
        already_old = ArtifactRollbackState(self.old, (self.old, self.new))
        decision = deterministic_rollback(already_old, self.old.sha256)

        self.assertEqual(ALREADY_RESTORED, decision.status)
        self.assertTrue(decision.accepted)
        self.assertFalse(decision.mutated)
        self.assertIs(already_old, decision.state)
        self.assertEqual((), decision.state.audit_log)

    def test_identical_requests_are_deterministic(self):
        left = deterministic_rollback(self.state, self.old.sha256)
        right = deterministic_rollback(self.state, self.old.sha256)

        self.assertEqual(left.as_dict(), right.as_dict())
        self.assertEqual(left.receipt_digest, right.receipt_digest)
        self.assertEqual(left.state.snapshot(), right.state.snapshot())
        self.assertEqual(canonical_audit_json(left.state), canonical_audit_json(right.state))

    def test_backup_constructor_order_does_not_change_outcome(self):
        reversed_state = ArtifactRollbackState(self.new, (self.new, self.old))
        self.assertEqual(self.state.snapshot(), reversed_state.snapshot())
        left = deterministic_rollback(self.state, self.old.sha256)
        right = deterministic_rollback(reversed_state, self.old.sha256)
        self.assertEqual(left.receipt_digest, right.receipt_digest)

    def test_optional_current_checksum_guard_admits_exact_state(self):
        decision = deterministic_rollback(
            self.state,
            self.old.sha256,
            expected_current_sha256=self.new.sha256,
        )
        self.assertEqual(RESTORED, decision.status)
        self.assertEqual(self.old.content, decision.state.current.content)

    def test_empty_artifact_is_a_valid_boundary_restoration(self):
        empty = version(b"")
        state = ArtifactRollbackState(self.new, (empty,))
        decision = deterministic_rollback(state, empty.sha256)

        self.assertEqual(RESTORED, decision.status)
        self.assertEqual(b"", decision.state.current.content)
        self.assertEqual(digest(b""), decision.state.current.content_sha256)
        self.assertEqual(0, decision.audit_record.after.size_bytes)

    def test_success_receipt_is_json_serializable_without_external_claim(self):
        decision = deterministic_rollback(self.state, self.old.sha256)
        payload = decision.as_dict()
        encoded = json.dumps(payload, sort_keys=True, allow_nan=False)

        self.assertIn('"status": "RESTORED"', encoded)
        self.assertFalse(payload["production_mutated"])
        self.assertEqual("NOT_EXECUTED", payload["activation_status"])
        self.assertEqual(64, len(decision.receipt_digest))
        self.assertEqual(payload, json.loads(encoded))

    def test_integration_aliases_share_the_same_safe_behavior(self):
        results = [
            operation(self.state, self.old.sha256)
            for operation in (
                deterministic_rollback,
                rollback_artifact,
                rollback_with_audit,
                execute_rollback,
            )
        ]
        self.assertEqual([RESTORED] * 4, [item.status for item in results])
        self.assertEqual(1, len({item.receipt_digest for item in results}))


class MissingAndChecksumRefusalTests(RollbackFixture):
    def test_missing_backup_aborts_without_partial_mutation(self):
        missing = "1" * 64
        self.assertNotIn(missing, (self.old.sha256, self.new.sha256))
        decision = deterministic_rollback(self.state, missing)
        self.assert_aborted_without_mutation(decision, "BACKUP_MISSING")

    def test_backup_checksum_mismatch_aborts_without_partial_mutation(self):
        corrupt_backup = ArtifactVersion("artifact", b"tampered", self.old.sha256)
        state = ArtifactRollbackState(self.new, (corrupt_backup, self.new))
        decision = deterministic_rollback(state, self.old.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("BACKUP_CHECKSUM_MISMATCH", decision.error_codes)
        self.assertIs(state, decision.state)
        self.assertEqual(self.new, decision.state.current)
        self.assertEqual((), decision.state.audit_log)
        self.assertIsNone(decision.audit_record)

    def test_current_checksum_mismatch_aborts_before_restore(self):
        corrupt_current = ArtifactVersion("artifact", self.new.content, self.old.sha256)
        state = ArtifactRollbackState(corrupt_current, (self.old, self.new))
        decision = deterministic_rollback(state, self.old.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("CURRENT_CHECKSUM_MISMATCH", decision.error_codes)
        self.assertIs(state, decision.state)
        self.assertIs(corrupt_current, decision.state.current)
        self.assertEqual((), decision.state.audit_log)

    def test_backup_for_another_artifact_is_refused(self):
        foreign = version(self.old.content, "another-artifact")
        state = ArtifactRollbackState(self.new, (foreign,))
        decision = deterministic_rollback(state, foreign.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("BACKUP_ARTIFACT_MISMATCH", decision.error_codes)
        self.assertIs(state, decision.state)
        self.assertEqual(self.new, decision.state.current)
        self.assertEqual((), decision.state.audit_log)

    def test_missing_current_artifact_is_refused(self):
        state = ArtifactRollbackState(None, (self.old,))
        decision = deterministic_rollback(state, self.old.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("ARTIFACT_MISSING", decision.error_codes)
        self.assertIs(state, decision.state)
        self.assertIsNone(decision.state.current)
        self.assertEqual((), decision.state.audit_log)

    def test_lost_update_guard_aborts_instead_of_overwriting_new_work(self):
        unexpected = digest(b"concurrent update")
        decision = deterministic_rollback(
            self.state,
            self.old.sha256,
            expected_current_sha256=unexpected,
        )
        self.assert_aborted_without_mutation(decision, "CURRENT_STATE_MISMATCH")

    def test_corrupt_backup_cannot_be_used_for_an_idempotent_success(self):
        corrupt = ArtifactVersion("artifact", b"different", self.new.sha256)
        state = ArtifactRollbackState(self.new, (corrupt,))
        decision = deterministic_rollback(state, self.new.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("BACKUP_CHECKSUM_MISMATCH", decision.error_codes)
        self.assertIs(state, decision.state)

    def test_duplicate_backup_identity_is_not_ambiguously_deduplicated(self):
        conflicting = ArtifactVersion("artifact", b"conflicting", self.old.sha256)
        with self.assertRaisesRegex(ValueError, "duplicate backup identity"):
            ArtifactRollbackState(self.new, (self.old, conflicting))
        with self.assertRaisesRegex(ValueError, "duplicate backup identity"):
            ArtifactRollbackState(self.new, (self.old, self.old))


class InputBoundaryTests(RollbackFixture):
    def test_malformed_backup_checksums_are_refused(self):
        for value in ("", "0" * 63, "A" * 64, "g" * 64, None, 7, b"0" * 64):
            with self.subTest(value=value):
                decision = deterministic_rollback(self.state, value)
                self.assert_aborted_without_mutation(
                    decision, "INVALID_TARGET_CHECKSUM"
                )

    def test_malformed_expected_current_checksums_are_refused(self):
        for value in ("", "F" * 64, "0" * 65, 0, False, b"x"):
            with self.subTest(value=value):
                decision = deterministic_rollback(
                    self.state,
                    self.old.sha256,
                    expected_current_sha256=value,
                )
                self.assert_aborted_without_mutation(
                    decision, "INVALID_EXPECTED_CURRENT_CHECKSUM"
                )

    def test_invalid_reasons_are_refused_without_an_audit_entry(self):
        for value in ("", " ", " leading", "trailing ", "line\nbreak", "x" * 257, None, 1):
            with self.subTest(value=value):
                decision = deterministic_rollback(
                    self.state, self.old.sha256, reason=value
                )
                self.assert_aborted_without_mutation(
                    decision, "INVALID_ROLLBACK_REASON"
                )

    def test_exact_reason_length_boundary_is_accepted(self):
        reason = "x" * 256
        decision = deterministic_rollback(
            self.state, self.old.sha256, reason=reason
        )
        self.assertEqual(RESTORED, decision.status)
        self.assertEqual(reason, decision.audit_record.reason)

    def test_artifact_structure_validation_rejects_ambiguous_types(self):
        for content in ("text", bytearray(b"bytes"), None, 1):
            with self.subTest(content=content):
                with self.assertRaises(TypeError):
                    ArtifactVersion("artifact", content, digest(b""))
        for artifact_id in ("", " untrimmed", "x" * 129, "bad\nid", None, 3):
            with self.subTest(artifact_id=artifact_id):
                with self.assertRaises(ValueError):
                    ArtifactVersion(artifact_id, b"", digest(b""))
        for checksum in ("", "A" * 64, "0" * 63, None, 0):
            with self.subTest(checksum=checksum):
                with self.assertRaises(ValueError):
                    ArtifactVersion("artifact", b"", checksum)

    def test_sha256_helper_does_not_coerce_text_or_bytearray(self):
        self.assertEqual(digest(b"abc"), sha256_bytes(b"abc"))
        for value in ("abc", bytearray(b"abc"), None):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    sha256_bytes(value)

    def test_rollback_rejects_wrong_state_type(self):
        with self.assertRaises(TypeError):
            deterministic_rollback({}, self.old.sha256)


class AuditIntegrityTests(RollbackFixture):
    def restored_state(self):
        return deterministic_rollback(self.state, self.old.sha256).state

    def two_entry_state(self):
        first = deterministic_rollback(self.state, self.old.sha256)
        second = deterministic_rollback(first.state, self.new.sha256)
        self.assertEqual(RESTORED, second.status)
        return second.state

    def test_chained_rollbacks_capture_every_transition_in_order(self):
        state = self.two_entry_state()

        self.assertEqual(2, len(state.audit_log))
        first, second = state.audit_log
        self.assertEqual((0, 1), (first.sequence, second.sequence))
        self.assertEqual(first.after, second.before)
        self.assertEqual(first.entry_sha256, second.previous_sha256)
        self.assertEqual(self.new.fingerprint(), second.after)
        self.assertNotEqual(first.entry_sha256, second.entry_sha256)
        self.assertEqual((), verify_audit_log(state))

    def test_audit_input_order_is_canonical_and_has_no_duplicates(self):
        state = self.two_entry_state()
        reordered = ArtifactRollbackState(
            current=state.current,
            backups=reversed(state.backups),
            audit_log=reversed(state.audit_log),
        )

        self.assertEqual(state.snapshot(), reordered.snapshot())
        self.assertEqual(canonical_audit_json(state), canonical_audit_json(reordered))
        self.assertEqual((), verify_audit_log(reordered))
        self.assertEqual(2, len(reordered.audit_log))

    def test_exact_duplicate_audit_entries_are_rejected(self):
        state = self.restored_state()
        record = state.audit_log[0]
        with self.assertRaisesRegex(ValueError, "duplicate audit entries"):
            ArtifactRollbackState(
                current=state.current,
                backups=state.backups,
                audit_log=(record, record),
            )

    def test_tampered_last_audit_digest_blocks_future_mutation(self):
        state = self.restored_state()
        tampered = replace(state.audit_log[0], reason="forged reason")
        corrupted = ArtifactRollbackState(
            current=state.current,
            backups=state.backups,
            audit_log=(tampered,),
        )
        decision = deterministic_rollback(corrupted, self.new.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("AUDIT_DIGEST_MISMATCH", decision.error_codes)
        self.assertIs(corrupted, decision.state)
        self.assertEqual(self.old, decision.state.current)
        self.assertEqual(1, len(decision.state.audit_log))

    def test_broken_parent_link_blocks_future_mutation(self):
        state = self.two_entry_state()
        broken = replace(state.audit_log[1], previous_sha256=None)
        corrupted = ArtifactRollbackState(
            current=state.current,
            backups=state.backups,
            audit_log=(state.audit_log[0], broken),
        )
        decision = deterministic_rollback(corrupted, self.old.sha256)

        self.assertEqual(REJECTED, decision.status)
        self.assertIn("AUDIT_CHAIN_MISMATCH", decision.error_codes)
        self.assertIn("AUDIT_DIGEST_MISMATCH", decision.error_codes)
        self.assertIs(corrupted, decision.state)
        self.assertEqual(self.new, decision.state.current)

    def test_current_state_must_match_final_audited_after_state(self):
        state = self.restored_state()
        corrupted = ArtifactRollbackState(
            current=self.new,
            backups=state.backups,
            audit_log=state.audit_log,
        )
        issues = verify_audit_log(corrupted)
        self.assertIn("AUDIT_HEAD_STATE_MISMATCH", tuple(item.code for item in issues))

        decision = deterministic_rollback(corrupted, self.new.sha256)
        self.assertEqual(REJECTED, decision.status)
        self.assertIs(corrupted, decision.state)
        self.assertEqual(self.new, decision.state.current)

    def test_forged_noop_audit_record_is_not_valid(self):
        record = AuditRecord.create(
            sequence=0,
            artifact_id="artifact",
            backup_sha256=self.old.sha256,
            reason="forged no-op",
            before=self.old.fingerprint(),
            after=self.old.fingerprint(),
            previous_sha256=None,
        )
        state = ArtifactRollbackState(self.old, (self.old,), (record,))
        codes = tuple(item.code for item in verify_audit_log(state))
        self.assertIn("AUDIT_NOOP_ENTRY", codes)
        decision = deterministic_rollback(state, self.old.sha256)
        self.assertEqual(REJECTED, decision.status)
        self.assertIs(state, decision.state)

    def test_audit_after_state_must_match_selected_backup(self):
        record = AuditRecord.create(
            sequence=0,
            artifact_id="artifact",
            backup_sha256=self.new.sha256,
            reason="wrong backup binding",
            before=self.new.fingerprint(),
            after=self.old.fingerprint(),
            previous_sha256=None,
        )
        state = ArtifactRollbackState(self.old, (self.old, self.new), (record,))
        codes = tuple(item.code for item in verify_audit_log(state))
        self.assertIn("AUDIT_RESTORED_STATE_MISMATCH", codes)

    def test_audit_transition_must_begin_at_prior_after_state(self):
        state = self.two_entry_state()
        first, second = state.audit_log
        forged_before = StateFingerprint(
            artifact_id="artifact",
            declared_sha256=digest(b"unobserved"),
            content_sha256=digest(b"unobserved"),
            size_bytes=len(b"unobserved"),
        )
        forged = AuditRecord.create(
            sequence=1,
            artifact_id="artifact",
            backup_sha256=self.new.sha256,
            reason="forged transition",
            before=forged_before,
            after=self.new.fingerprint(),
            previous_sha256=first.entry_sha256,
        )
        corrupted = ArtifactRollbackState(
            current=state.current,
            backups=state.backups,
            audit_log=(first, forged),
        )
        codes = tuple(item.code for item in verify_audit_log(corrupted))
        self.assertIn("AUDIT_TRANSITION_MISMATCH", codes)

    def test_audit_readback_and_verification_require_real_state(self):
        with self.assertRaises(TypeError):
            canonical_audit_json({})
        with self.assertRaises(TypeError):
            verify_audit_log(())


if __name__ == "__main__":
    unittest.main()
