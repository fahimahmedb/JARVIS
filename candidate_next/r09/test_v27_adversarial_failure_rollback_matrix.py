"""Tests for the R09 V27 adversarial failure / rollback matrix (F06/F07/F08).

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N nominal  -- every write failure kind (timeout, partial_write,
  unhandled_exception) rolls back to the exact initial state and emits a
  verifiable rollback receipt whose before/after digests attest restoration.
* N nominal  -- stale and missing source evidence are rejected through the real
  M02 freshness adapter with zero state mutation and a verified receipt.
* X negative -- silent success, escaped unhandled exceptions and rollback faults
  are rejected by the matrix with explicit violation codes.
* X negative -- stale or missing source evidence cannot be waived or accepted,
  including waiver attempts and fresh-evidence contradictions.
* M boundary -- partial writes on new files are removed, empty/single-update
  cases, inclusive validity cutoffs, digest determinism, receipt truncation.
* X adversarial -- tampered receipts fail verification and malformed inputs
  raise typed refusals rather than producing silent results.

Local in-memory fixtures only: no filesystem writes, network, or subprocess.
"""

from __future__ import annotations

from dataclasses import replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.source_freshness import SourceRef  # noqa: E402
import v27_adversarial_failure_rollback_matrix as matrix  # noqa: E402

REFERENCE = "2026-12-25T12:00:00Z"
VALID = "2026-12-26T12:00:00Z"
OBSERVED = "2026-12-25T11:00:00Z"

INITIAL = {
    "notes/a.txt": b"before-a",
    "notes/b.txt": b"before-b",
}


def fresh_ref(identity="doc", version="v1"):
    return SourceRef(identity, version, valid_at=VALID, observed_at=OBSERVED)


def stale_ref(identity="doc", version="v1"):
    return SourceRef(identity, version, valid_at=VALID, observed_at=OBSERVED)


class NominalMatrixTests(unittest.TestCase):
    def test_default_nominal_matrix_passes_with_receipts_for_every_case(self):
        report = matrix.run_matrix(matrix.default_matrix_cases(), INITIAL)
        self.assertTrue(report.passed)
        self.assertEqual(report.violations, ())
        self.assertEqual(len(report.cases), len(matrix.default_matrix_cases()))
        self.assertEqual(len(report.receipts), len(report.cases))
        for case in report.cases:
            self.assertTrue(case.ok, case.case_id)
            self.assertEqual(case.outcome, matrix.EXPECTED_OUTCOMES[case.failure_kind])
            self.assertIsNotNone(case.receipt)
            self.assertTrue(matrix.verify_receipt(case.receipt))
            self.assertTrue(case.receipt.rollback_verified)
            self.assertEqual(case.state_before_sha256, report.initial_state_sha256)
            self.assertEqual(case.state_after_sha256, report.initial_state_sha256)
            self.assertEqual(case.receipt.state_before_sha256, report.initial_state_sha256)
            self.assertEqual(case.receipt.state_after_sha256, report.initial_state_sha256)
            self.assertEqual(case.receipt.case_id, case.case_id)
            self.assertEqual(case.receipt.failure_kind, case.failure_kind)
            self.assertEqual(case.receipt.outcome, case.outcome)

    def test_timeout_mid_commit_restores_touched_paths(self):
        case = matrix.FailureCase(
            case_id="timeout",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates=matrix.DEFAULT_UPDATES,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLED_BACK)
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))
        self.assertEqual(result.receipt.restored_paths, ("notes/a.txt",))
        self.assertEqual(result.receipt.removed_paths, ())
        self.assertEqual(result.receipt.reason, "INJECTED_TIMEOUT_ROLLED_BACK")
        self.assertEqual(result.exception_type, "InjectedFailure")

    def test_partial_write_second_file_restores_both_paths(self):
        case = matrix.FailureCase(
            case_id="partial",
            failure_kind=matrix.FAILURE_PARTIAL_WRITE,
            updates=matrix.DEFAULT_UPDATES,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLED_BACK)
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))
        self.assertEqual(
            result.receipt.restored_paths, ("notes/a.txt", "notes/b.txt")
        )
        self.assertEqual(result.receipt.reason, "INJECTED_PARTIAL_WRITE_ROLLED_BACK")
        self.assertEqual(result.exception_type, "InjectedFailure")

    def test_partial_write_on_new_file_is_removed_on_rollback(self):
        case = matrix.FailureCase(
            case_id="partial-new-file",
            failure_kind=matrix.FAILURE_PARTIAL_WRITE,
            updates=(("notes/new.txt", b"fresh-content"),),
            fail_at_index=0,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLED_BACK)
        self.assertEqual(result.receipt.restored_paths, ())
        self.assertEqual(result.receipt.removed_paths, ("notes/new.txt",))
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_unhandled_exception_injected_is_rolled_back_not_escaped(self):
        case = matrix.FailureCase(
            case_id="unhandled",
            failure_kind=matrix.FAILURE_UNHANDLED_EXCEPTION,
            updates=matrix.DEFAULT_UPDATES,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLED_BACK)
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))
        self.assertEqual(result.exception_type, "RuntimeError")
        self.assertEqual(result.receipt.reason, "INJECTED_UNHANDLED_EXCEPTION_ROLLED_BACK")

    def test_stale_source_rejected_without_state_mutation(self):
        case = matrix.FailureCase(
            case_id="stale",
            failure_kind=matrix.FAILURE_STALE_SOURCE,
            updates=matrix.DEFAULT_UPDATES,
            source_refs=(stale_ref(),),
            current_versions={"doc": "v2"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_REJECTED)
        self.assertFalse(result.waiver_denied)
        self.assertEqual(result.receipt.restored_paths, ())
        self.assertEqual(result.receipt.removed_paths, ())
        self.assertTrue(result.receipt.rollback_verified)
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))
        self.assertIn("stale:CURRENT_VERSION_NOT_PRESENT", result.receipt.reason)

    def test_missing_source_rejected_without_state_mutation(self):
        case = matrix.FailureCase(
            case_id="missing",
            failure_kind=matrix.FAILURE_MISSING_SOURCE,
            updates=matrix.DEFAULT_UPDATES,
            source_refs=(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_REJECTED)
        self.assertEqual(result.receipt.reason, "MISSING_SOURCE_EVIDENCE")
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_each_default_kind_covered_by_matrix(self):
        report = matrix.run_matrix(matrix.default_matrix_cases(), INITIAL)
        covered = {case.failure_kind for case in report.cases}
        self.assertEqual(covered, set(matrix.FAILURE_KINDS))
        for kind in matrix.FAILURE_KINDS:
            cases = report.by_kind(kind)
            self.assertGreaterEqual(len(cases), 1)
            self.assertTrue(all(case.ok for case in cases))


class NegativeAcceptanceTests(unittest.TestCase):
    def test_silent_success_is_rejected_by_matrix(self):
        case = matrix.FailureCase(
            case_id="silent",
            failure_kind=matrix.FAILURE_PARTIAL_WRITE,
            updates=matrix.DEFAULT_UPDATES,
            silent_success=True,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertFalse(result.ok)
        self.assertIn("SILENT_SUCCESS_ON_INJECTED_FAILURE", result.violations)
        self.assertIn("MISSING_ROLLBACK_RECEIPT", result.violations)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.outcome, matrix.OUTCOME_COMMITTED)

    def test_unhandled_exception_escape_is_recorded_as_violation(self):
        case = matrix.FailureCase(
            case_id="escape",
            failure_kind=matrix.FAILURE_UNHANDLED_EXCEPTION,
            updates=matrix.DEFAULT_UPDATES,
            propagate_unhandled=True,
        )
        with self.assertRaises(RuntimeError):
            matrix.run_failure_case(case, INITIAL)
        report = matrix.run_matrix((case,), INITIAL)
        self.assertFalse(report.passed)
        self.assertEqual(report.violations, (("escape", "UNHANDLED_EXCEPTION_ESCAPED"),))
        result = report.cases[0]
        self.assertEqual(result.outcome, matrix.OUTCOME_VIOLATION)
        self.assertEqual(result.exception_type, "RuntimeError")
        self.assertIsNone(result.receipt)

    def test_rollback_fault_is_rejected_even_with_receipt(self):
        case = matrix.FailureCase(
            case_id="fault",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates=matrix.DEFAULT_UPDATES,
            rollback_fault=True,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertFalse(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLBACK_FAILED)
        self.assertIsNotNone(result.receipt)
        self.assertTrue(matrix.verify_receipt(result.receipt))
        self.assertFalse(result.receipt.rollback_verified)
        self.assertIn("ROLLBACK_FAILED", result.violations)
        self.assertIn("ROLLBACK_NOT_VERIFIED", result.violations)
        self.assertIn(
            "UNEXPECTED_OUTCOME:rollback_failed!=rolled_back", result.violations
        )
        self.assertNotEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_default_negative_cases_all_fail_matrix(self):
        report = matrix.run_matrix(matrix.default_negative_cases(), INITIAL)
        self.assertFalse(report.passed)
        self.assertEqual(len(report.cases), 3)
        codes = {code for _, code in report.violations}
        self.assertIn("SILENT_SUCCESS_ON_INJECTED_FAILURE", codes)
        self.assertIn("UNHANDLED_EXCEPTION_ESCAPED", codes)
        self.assertIn("ROLLBACK_FAILED", codes)
        self.assertTrue(all(not case.ok for case in report.cases))

    def test_stale_source_cannot_be_waived(self):
        case = matrix.FailureCase(
            case_id="stale-waiver",
            failure_kind=matrix.FAILURE_STALE_SOURCE,
            updates=matrix.DEFAULT_UPDATES,
            source_refs=(stale_ref(),),
            current_versions={"doc": "v2"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
            waiver_requested=True,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_REJECTED)
        self.assertTrue(result.waiver_denied)
        self.assertTrue(result.receipt.waiver_denied)
        self.assertTrue(result.receipt.reason.startswith("WAIVER_NOT_PERMITTED:"))
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_missing_source_waiver_attempt_is_denied(self):
        case = matrix.FailureCase(
            case_id="missing-waiver",
            failure_kind=matrix.FAILURE_MISSING_SOURCE,
            updates=(),
            source_refs=(),
            current_versions={},
            current_acl={},
            reference_time=REFERENCE,
            required_identities=("doc",),
            waiver_requested=True,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_REJECTED)
        self.assertTrue(result.waiver_denied)
        self.assertEqual(
            result.receipt.reason, "WAIVER_NOT_PERMITTED:MISSING_SOURCE_EVIDENCE"
        )

    def test_fresh_source_supplied_to_failure_case_cannot_silently_pass(self):
        case = matrix.FailureCase(
            case_id="fresh-on-stale-case",
            failure_kind=matrix.FAILURE_STALE_SOURCE,
            updates=matrix.DEFAULT_UPDATES,
            source_refs=(fresh_ref(),),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertFalse(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_COMMITTED)
        self.assertIn("STALE_OR_MISSING_SOURCE_ACCEPTED", result.violations)
        self.assertIn(
            "UNEXPECTED_OUTCOME:committed!=rejected", result.violations
        )
        self.assertNotEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_fresh_source_waiver_does_not_launder_commit(self):
        case = matrix.FailureCase(
            case_id="fresh-waiver",
            failure_kind=matrix.FAILURE_STALE_SOURCE,
            updates=matrix.DEFAULT_UPDATES,
            source_refs=(fresh_ref(),),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
            waiver_requested=True,
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertFalse(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_COMMITTED)
        self.assertIn("STALE_OR_MISSING_SOURCE_ACCEPTED", result.violations)


class SourceGateTests(unittest.TestCase):
    def test_waiver_is_structurally_impossible(self):
        self.assertFalse(matrix.may_waive())
        with self.assertRaises(matrix.WaiverNotPermitted):
            matrix.request_waiver("any-case")
        with self.assertRaises(ValueError):
            matrix.request_waiver("")

    def test_current_evidence_accepted(self):
        decision = matrix.evaluate_source_gate(
            source_refs=(fresh_ref(),),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "CURRENT_EVIDENCE_ACCEPTED")
        self.assertEqual(decision.accepted_identities, ("doc",))
        self.assertFalse(decision.waivable)
        self.assertFalse(decision.waiver_denied)

    def test_inclusive_validity_and_observation_boundaries_accepted(self):
        ref = SourceRef(
            "doc", "v1", valid_at=REFERENCE, observed_at=REFERENCE
        )
        decision = matrix.evaluate_source_gate(
            source_refs=(ref,),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertTrue(decision.allowed)

    def test_passed_validity_cutoff_and_superseded_rejected(self):
        expired = SourceRef(
            "doc", "v1", valid_at="2026-12-24T12:00:00Z", observed_at=OBSERVED
        )
        decision = matrix.evaluate_source_gate(
            source_refs=(expired,),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertFalse(decision.allowed)
        self.assertIn("stale:VALIDITY_CUTOFF_PASSED", decision.reason)

        superseded = SourceRef(
            "doc", "v1", valid_at=VALID, observed_at=OBSERVED, superseded=True
        )
        decision = matrix.evaluate_source_gate(
            source_refs=(superseded,),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertFalse(decision.allowed)
        self.assertIn("stale:EXPLICITLY_SUPERSEDED", decision.reason)

    def test_acl_denied_and_future_observation_rejected(self):
        denied = matrix.evaluate_source_gate(
            source_refs=(fresh_ref(),),
            current_versions={"doc": "v1"},
            current_acl={"doc": False},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertFalse(denied.allowed)
        self.assertIn("inaccessible:CURRENT_ACL_NOT_GRANTED", denied.reason)

        future = SourceRef(
            "doc", "v1", valid_at=VALID, observed_at="2026-12-25T13:00:00Z"
        )
        future_decision = matrix.evaluate_source_gate(
            source_refs=(future,),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
            required_identities=("doc",),
        )
        self.assertFalse(future_decision.allowed)
        self.assertIn("conflicting:FUTURE_OBSERVATION", future_decision.reason)

    def test_missing_reference_time_rejected(self):
        decision = matrix.evaluate_source_gate(
            source_refs=(fresh_ref(),),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=None,
            required_identities=("doc",),
        )
        self.assertFalse(decision.allowed)
        self.assertIn("MISSING_REFERENCE_TIME", decision.reason)

    def test_required_identity_missing_from_refs_is_missing_evidence(self):
        decision = matrix.evaluate_source_gate(
            source_refs=(fresh_ref("doc"),),
            current_versions={"doc": "v1", "other": "v1"},
            current_acl={"doc": True, "other": True},
            reference_time=REFERENCE,
            required_identities=("doc", "other"),
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "MISSING_SOURCE_EVIDENCE")

    def test_waiver_request_returns_denied_marker_and_never_allows(self):
        decision = matrix.evaluate_source_gate(
            source_refs=(),
            current_versions={},
            current_acl={},
            reference_time=REFERENCE,
            required_identities=("doc",),
            waiver_requested=True,
        )
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.waiver_requested)
        self.assertTrue(decision.waiver_denied)
        self.assertFalse(decision.waivable)
        self.assertTrue(decision.reason.startswith("WAIVER_NOT_PERMITTED:"))

    def test_gate_input_validation(self):
        with self.assertRaises(TypeError):
            matrix.evaluate_source_gate(
                source_refs=(fresh_ref(),),
                current_versions={"doc": "v1"},
                current_acl={"doc": True},
                reference_time=REFERENCE,
                waiver_requested=1,
            )
        with self.assertRaises(TypeError):
            matrix.evaluate_source_gate(
                source_refs=("doc",),
                current_versions={"doc": "v1"},
                current_acl={"doc": True},
                reference_time=REFERENCE,
            )
        with self.assertRaises(ValueError):
            matrix.evaluate_source_gate(
                source_refs=(fresh_ref(),),
                current_versions={"doc": "v1"},
                current_acl={"doc": True},
                reference_time=REFERENCE,
                required_identities=("doc", "doc"),
            )


class ReceiptAndDigestTests(unittest.TestCase):
    def test_state_digest_is_deterministic_and_order_independent(self):
        forward = matrix.state_digest(INITIAL)
        reverse = matrix.state_digest(
            {"notes/b.txt": b"before-b", "notes/a.txt": b"before-a"}
        )
        self.assertEqual(forward, reverse)
        self.assertEqual(len(forward), 64)
        self.assertNotEqual(forward, matrix.state_digest({"notes/a.txt": b"before-a"}))
        self.assertNotEqual(
            matrix.state_digest({"notes/a.txt": b"before-aX", "notes/b.txt": b"before-b"}),
            forward,
        )

    def test_receipt_is_deterministic_and_verifiable(self):
        first = matrix.build_receipt(
            case_id="c1",
            failure_kind=matrix.FAILURE_TIMEOUT,
            outcome=matrix.OUTCOME_ROLLED_BACK,
            state_before_sha256="a" * 64,
            state_after_sha256="a" * 64,
            restored_paths=("b.txt", "a.txt", "a.txt"),
            rollback_verified=True,
            reason="ok",
        )
        second = matrix.build_receipt(
            case_id="c1",
            failure_kind=matrix.FAILURE_TIMEOUT,
            outcome=matrix.OUTCOME_ROLLED_BACK,
            state_before_sha256="a" * 64,
            state_after_sha256="a" * 64,
            restored_paths=("a.txt", "b.txt"),
            rollback_verified=True,
            reason="ok",
        )
        self.assertEqual(first, second)
        self.assertEqual(first.restored_paths, ("a.txt", "b.txt"))
        self.assertTrue(matrix.verify_receipt(first))

    def test_receipt_reason_is_truncated_to_limit(self):
        receipt = matrix.build_receipt(
            case_id="c1",
            failure_kind=matrix.FAILURE_TIMEOUT,
            outcome=matrix.OUTCOME_ROLLED_BACK,
            state_before_sha256="a" * 64,
            state_after_sha256="a" * 64,
            rollback_verified=True,
            reason="x" * (matrix.MAX_REASON_LENGTH + 50),
        )
        self.assertEqual(len(receipt.reason), matrix.MAX_REASON_LENGTH)
        self.assertTrue(matrix.verify_receipt(receipt))

    def test_tampered_or_malformed_receipt_fails_closed(self):
        good = matrix.build_receipt(
            case_id="c1",
            failure_kind=matrix.FAILURE_TIMEOUT,
            outcome=matrix.OUTCOME_ROLLED_BACK,
            state_before_sha256="a" * 64,
            state_after_sha256="a" * 64,
            rollback_verified=True,
            reason="ok",
        )
        self.assertTrue(matrix.verify_receipt(good))
        self.assertFalse(matrix.verify_receipt(replace(good, reason="tampered")))
        self.assertFalse(matrix.verify_receipt(replace(good, outcome=matrix.OUTCOME_COMMITTED)))
        self.assertFalse(matrix.verify_receipt(replace(good, schema_version="other")))
        self.assertFalse(matrix.verify_receipt(replace(good, receipt_sha256="z" * 64)))
        self.assertFalse(matrix.verify_receipt(replace(good, receipt_sha256="abc")))
        self.assertFalse(matrix.verify_receipt(object()))
        self.assertFalse(matrix.verify_receipt(None))

    def test_matrix_results_are_deterministic_across_runs(self):
        first = matrix.run_matrix(matrix.default_matrix_cases(), INITIAL)
        second = matrix.run_matrix(matrix.default_matrix_cases(), INITIAL)
        self.assertEqual(first, second)
        self.assertEqual(first.receipts, second.receipts)


class BoundaryAndValidationTests(unittest.TestCase):
    def test_single_update_default_failure_index_is_zero(self):
        case = matrix.FailureCase(
            case_id="single",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates=(("notes/a.txt", b"later"),),
        )
        self.assertEqual(case.fail_at_index, 0)
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.receipt.restored_paths, ())

    def test_default_failure_index_for_multi_update_is_second(self):
        case = matrix.FailureCase(
            case_id="multi",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates=matrix.DEFAULT_UPDATES,
        )
        self.assertEqual(case.fail_at_index, 1)
        result = matrix.run_failure_case(case, INITIAL)
        self.assertEqual(result.receipt.restored_paths, ("notes/a.txt",))

    def test_empty_updates_case_still_yields_modified_outcome(self):
        case = matrix.FailureCase(
            case_id="empty",
            failure_kind=matrix.FAILURE_PARTIAL_WRITE,
            updates=(),
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.outcome, matrix.OUTCOME_ROLLED_BACK)
        self.assertEqual(result.receipt.restored_paths, ())
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_updates_accept_mapping_and_sequence_normalization(self):
        from_mapping = matrix.FailureCase(
            case_id="mapping",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates={"notes/a.txt": b"after-a"},
        )
        from_sequence = matrix.FailureCase(
            case_id="sequence",
            failure_kind=matrix.FAILURE_TIMEOUT,
            updates=[["notes/a.txt", b"after-a"]],
        )
        self.assertEqual(from_mapping.updates, from_sequence.updates)
        self.assertEqual(from_mapping.updates, (("notes/a.txt", b"after-a"),))

    def test_rollback_of_partial_write_existing_file_boundary(self):
        case = matrix.FailureCase(
            case_id="partial-existing",
            failure_kind=matrix.FAILURE_PARTIAL_WRITE,
            updates=(("notes/a.txt", b"after-a"),),
        )
        result = matrix.run_failure_case(case, INITIAL)
        self.assertTrue(result.ok)
        self.assertEqual(result.receipt.restored_paths, ("notes/a.txt",))
        self.assertEqual(result.state_after_sha256, matrix.state_digest(INITIAL))

    def test_unknown_failure_kind_and_flag_combinations_refused(self):
        with self.assertRaises(ValueError):
            matrix.FailureCase(case_id="x", failure_kind="unknown", updates=())
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="x",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=matrix.DEFAULT_UPDATES,
                waiver_requested=True,
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="x",
                failure_kind=matrix.FAILURE_STALE_SOURCE,
                updates=(),
                rollback_fault=True,
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="x",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=matrix.DEFAULT_UPDATES,
                propagate_unhandled=True,
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="x",
                failure_kind=matrix.FAILURE_STALE_SOURCE,
                updates=(),
                silent_success=True,
            )

    def test_case_input_validation_boundaries(self):
        for bad_id in ("", " x", "x ", "x" * (matrix.MAX_CASE_ID_LENGTH + 1)):
            with self.assertRaises(ValueError):
                matrix.FailureCase(
                    case_id=bad_id,
                    failure_kind=matrix.FAILURE_TIMEOUT,
                    updates=(),
                )
        for bad_path in (
            "",
            "/abs",
            "a/../b",
            "a/./b",
            "a//b",
            "a\\b",
            "a\x00b",
            " lead",
            "x" * (matrix.MAX_PATH_LENGTH + 1),
        ):
            with self.assertRaises(ValueError):
                matrix.FailureCase(
                    case_id="paths",
                    failure_kind=matrix.FAILURE_TIMEOUT,
                    updates=((bad_path, b"x"),),
                )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="dup",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=(("a.txt", b"1"), ("a.txt", b"2")),
            )
        with self.assertRaises(TypeError):
            matrix.FailureCase(
                case_id="bad-update",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=(("a.txt", "not-bytes"),),
            )
        with self.assertRaises(TypeError):
            matrix.FailureCase(
                case_id="bad-ref",
                failure_kind=matrix.FAILURE_STALE_SOURCE,
                updates=(),
                source_refs=("doc",),
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="dup-required",
                failure_kind=matrix.FAILURE_STALE_SOURCE,
                updates=(),
                required_identities=("doc", "doc"),
            )
        with self.assertRaises(TypeError):
            matrix.FailureCase(
                case_id="bad-flag",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=(),
                silent_success=1,
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="bad-index",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=matrix.DEFAULT_UPDATES,
                fail_at_index=2,
            )
        with self.assertRaises(ValueError):
            matrix.FailureCase(
                case_id="bad-index",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=matrix.DEFAULT_UPDATES,
                fail_at_index=-2,
            )

    def test_state_digest_input_validation(self):
        with self.assertRaises(TypeError):
            matrix.state_digest([("a.txt", b"x")])
        with self.assertRaises(TypeError):
            matrix.state_digest({"a.txt": "str"})
        with self.assertRaises(ValueError):
            matrix.state_digest({"a.txt": b"x" * (matrix.MAX_CONTENT_BYTES + 1)})
        with self.assertRaises(ValueError):
            matrix.state_digest({f"f{i}.txt": b"x" for i in range(matrix.MAX_FILES + 1)})
        at_limit = {f"f{i}.txt": b"x" for i in range(matrix.MAX_FILES)}
        self.assertEqual(len(matrix.state_digest(at_limit)), 64)

    def test_run_failure_case_and_run_matrix_input_validation(self):
        with self.assertRaises(TypeError):
            matrix.run_failure_case("not-a-case", INITIAL)
        with self.assertRaises(ValueError):
            matrix.run_matrix((), INITIAL)
        duplicates = (
            matrix.FailureCase(
                case_id="same",
                failure_kind=matrix.FAILURE_TIMEOUT,
                updates=matrix.DEFAULT_UPDATES,
            ),
            matrix.FailureCase(
                case_id="same",
                failure_kind=matrix.FAILURE_PARTIAL_WRITE,
                updates=matrix.DEFAULT_UPDATES,
            ),
        )
        with self.assertRaises(ValueError):
            matrix.run_matrix(duplicates, INITIAL)
        with self.assertRaises(TypeError):
            matrix.run_matrix(("not-a-case",), INITIAL)

    def test_matrix_does_not_mutate_caller_state(self):
        initial = dict(INITIAL)
        matrix.run_matrix(matrix.default_matrix_cases(), initial)
        self.assertEqual(initial, INITIAL)
        report = matrix.run_matrix(
            matrix.default_matrix_cases()[:3], initial
        )
        self.assertTrue(report.passed)
        self.assertEqual(
            report.initial_state_sha256, matrix.state_digest(INITIAL)
        )


if __name__ == "__main__":
    unittest.main()
