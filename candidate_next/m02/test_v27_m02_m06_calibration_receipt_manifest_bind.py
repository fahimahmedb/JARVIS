"""Acceptance tests for the M02 calibration -> M06 manifest binding.

Nominal, regression, boundary and adversarial fixtures are entirely in memory.
There are no skips or expected failures.  The regression case first witnesses
that the pre-fix candidate accepts a mismatched calibration digest, then proves
that the fixed caller rejects that exact same manifest before calling M06.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m06_calibration_receipt_manifest_bind as m  # noqa: E402

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
DIGEST_C = "c" * 64


def report(epoch=7, receipt_sha256=DIGEST_A):
    return {"epoch": epoch, "receipt_sha256": receipt_sha256}


def payload():
    return {
        "source_version": "m06-fixture-v1",
        "files": [{"path": "evidence/f02.json", "sha256": DIGEST_C, "size": 42}],
    }


def manifest(current=None, body=None):
    return m.build_bound_manifest(report() if current is None else current, payload() if body is None else body)


def reseal(value):
    """Recompute M06 integrity after a deliberate calibration-field mutation."""

    value = copy.deepcopy(value)
    value.pop(m.MANIFEST_DIGEST_FIELD, None)
    value[m.MANIFEST_DIGEST_FIELD] = m.manifest_digest(value)
    return value


class RefusalAssertions(unittest.TestCase):
    def assert_refusal(self, reason, callable_, *args, **kwargs):
        with self.assertRaises(m.AcceptanceRefusal) as caught:
            callable_(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)
        self.assertTrue(str(caught.exception).startswith(reason + ": "))
        self.assertEqual(
            str(caught.exception), f"{reason}: {caught.exception.detail}"
        )
        return caught.exception


class NominalAcceptanceTests(RefusalAssertions):
    def test_matching_binding_passes_end_to_end_and_records_both_digests(self):
        current = report()
        bound = manifest(current)
        journey = m.run_acceptance_journey(bound, current)
        self.assertTrue(journey["accepted"])
        self.assertEqual(journey["calibration_receipt_sha256"], DIGEST_A)
        self.assertEqual(journey["manifest_sha256"], bound[m.MANIFEST_DIGEST_FIELD])
        receipt = journey["acceptance_receipt"]
        self.assertTrue(receipt["accepted"])
        self.assertEqual(receipt[m.CALIBRATION_DIGEST_FIELD], DIGEST_A)
        self.assertEqual(receipt[m.CALIBRATION_EPOCH_FIELD], 7)
        self.assertEqual(receipt[m.MANIFEST_DIGEST_FIELD], bound[m.MANIFEST_DIGEST_FIELD])
        self.assertTrue(receipt["m06_receipt"]["accepted"])

    def test_acceptance_is_deterministic_and_json_serializable(self):
        bound = manifest()
        first = m.acceptance_caller(bound, report())
        second = m.acceptance_caller(copy.deepcopy(bound), report())
        self.assertEqual(first, second)
        self.assertEqual(json.loads(m.canonical(first)), first)
        self.assertEqual(json.loads(json.dumps(first)), first)

    def test_binding_is_covered_by_manifest_integrity_digest(self):
        first = manifest(report(epoch=7, receipt_sha256=DIGEST_A))
        changed_digest = manifest(report(epoch=7, receipt_sha256=DIGEST_B))
        changed_epoch = manifest(report(epoch=8, receipt_sha256=DIGEST_A))
        self.assertNotEqual(first[m.MANIFEST_DIGEST_FIELD], changed_digest[m.MANIFEST_DIGEST_FIELD])
        self.assertNotEqual(first[m.MANIFEST_DIGEST_FIELD], changed_epoch[m.MANIFEST_DIGEST_FIELD])
        self.assertEqual(m.manifest_digest(first), first[m.MANIFEST_DIGEST_FIELD])

    def test_real_delegate_receives_the_original_manifest_exactly_once(self):
        bound = manifest()
        calls = []

        def delegate(value):
            calls.append(copy.deepcopy(value))
            return m.accept_manifest(value)

        receipt = m.acceptance_caller(bound, report(), manifest_acceptance=delegate)
        self.assertEqual(calls, [bound])
        self.assertEqual(receipt["m06_receipt"], m.accept_manifest(bound))

    def test_zero_epoch_is_a_valid_exact_boundary(self):
        current = report(epoch=0)
        bound = manifest(current)
        receipt = m.acceptance_caller(bound, current)
        self.assertEqual(receipt[m.CALIBRATION_EPOCH_FIELD], 0)

    def test_inputs_are_not_mutated(self):
        bound = manifest()
        current = report()
        before = copy.deepcopy((bound, current))
        m.acceptance_caller(bound, current)
        self.assertEqual((bound, current), before)


class CurrentCandidateRegressionTests(RefusalAssertions):
    def test_current_candidate_ignores_calibration_digest_fixed_caller_rejects_it(self):
        # Valid M06 digest, wrong M02 receipt: this is the pre-fix regression.
        stale_or_other_receipt = manifest(report(receipt_sha256=DIGEST_B))
        current_result = m.current_candidate_manifest_acceptance(stale_or_other_receipt)
        self.assertTrue(current_result["accepted"])
        self.assertNotIn(m.CALIBRATION_DIGEST_FIELD, current_result)

        calls = []
        self.assert_refusal(
            m.CALIBRATION_RECEIPT_DIGEST_MISMATCH,
            m.acceptance_caller,
            stale_or_other_receipt,
            report(receipt_sha256=DIGEST_A),
            manifest_acceptance=lambda value: calls.append(value),
        )
        self.assertEqual(calls, [], "M06 must not be called with the wrong M02 receipt")

    def test_current_candidate_also_ignores_stale_epoch_fixed_caller_does_not(self):
        stale = manifest(report(epoch=6, receipt_sha256=DIGEST_A))
        self.assertTrue(m.current_candidate_manifest_acceptance(stale)["accepted"])
        self.assert_refusal(
            m.STALE_CALIBRATION_RECEIPT, m.acceptance_caller, stale, report(epoch=7)
        )


class NegativeBindingTests(RefusalAssertions):
    def test_previous_epoch_fails_closed_before_m06_even_with_same_digest(self):
        stale = manifest(report(epoch=3, receipt_sha256=DIGEST_A))
        calls = []
        error = self.assert_refusal(
            m.STALE_CALIBRATION_RECEIPT,
            m.acceptance_caller,
            stale,
            report(epoch=4, receipt_sha256=DIGEST_A),
            manifest_acceptance=lambda value: calls.append(value),
        )
        self.assertIn("epoch", error.detail)
        self.assertEqual(calls, [])

    def test_future_or_other_epoch_is_also_rejected(self):
        future = manifest(report(epoch=8))
        self.assert_refusal(
            m.CALIBRATION_EPOCH_MISMATCH, m.acceptance_caller, future, report(epoch=7)
        )

    def test_missing_receipt_digest_has_deterministic_error_and_no_default(self):
        bound = manifest()
        del bound[m.CALIBRATION_DIGEST_FIELD]
        bound = reseal(bound)
        calls = []
        error = self.assert_refusal(
            m.MISSING_CALIBRATION_RECEIPT_DIGEST,
            m.acceptance_caller,
            bound,
            report(),
            manifest_acceptance=lambda value: calls.append(value),
        )
        self.assertEqual(
            str(error),
            f"{m.MISSING_CALIBRATION_RECEIPT_DIGEST}: manifest must carry {m.CALIBRATION_DIGEST_FIELD}",
        )
        self.assertEqual(calls, [])
        # The old candidate would accept this same self-consistent manifest.
        self.assertTrue(m.current_candidate_manifest_acceptance(bound)["accepted"])

    def test_missing_epoch_is_not_defaulted_to_current_epoch(self):
        bound = manifest()
        del bound[m.CALIBRATION_EPOCH_FIELD]
        bound = reseal(bound)
        self.assert_refusal(
            m.MISSING_CALIBRATION_EPOCH, m.acceptance_caller, bound, report()
        )

    def test_digest_mismatch_takes_precedence_before_delegate(self):
        wrong = manifest(report(epoch=6, receipt_sha256=DIGEST_B))
        calls = []
        self.assert_refusal(
            m.CALIBRATION_RECEIPT_DIGEST_MISMATCH,
            m.acceptance_caller,
            wrong,
            report(epoch=7, receipt_sha256=DIGEST_A),
            manifest_acceptance=lambda value: calls.append(value),
        )
        self.assertEqual(calls, [])

    def test_malformed_manifest_calibration_digests_are_rejected(self):
        bad_values = (None, "", "a" * 63, "a" * 65, "A" * 64, "g" * 64, 7, True, [DIGEST_A])
        for bad in bad_values:
            with self.subTest(bad=bad):
                bound = manifest()
                bound[m.CALIBRATION_DIGEST_FIELD] = bad
                self.assert_refusal(
                    m.INVALID_CALIBRATION_RECEIPT_DIGEST,
                    m.acceptance_caller,
                    bound,
                    report(),
                )

    def test_malformed_manifest_epochs_are_rejected(self):
        for bad in (None, -1, 1.0, "7", True, False, [], {}):
            with self.subTest(bad=bad):
                bound = manifest()
                bound[m.CALIBRATION_EPOCH_FIELD] = bad
                self.assert_refusal(
                    m.INVALID_CALIBRATION_EPOCH,
                    m.acceptance_caller,
                    bound,
                    report(),
                )

    def test_missing_current_report_fields_are_explicit_errors(self):
        bound = manifest()
        self.assert_refusal(
            m.MISSING_CURRENT_CALIBRATION_DIGEST,
            m.acceptance_caller,
            bound,
            {"epoch": 7},
        )
        self.assert_refusal(
            m.MISSING_CURRENT_CALIBRATION_EPOCH,
            m.acceptance_caller,
            bound,
            {"receipt_sha256": DIGEST_A},
        )

    def test_malformed_current_report_fields_fail_closed(self):
        bound = manifest()
        self.assert_refusal(
            m.INVALID_CURRENT_CALIBRATION_DIGEST,
            m.acceptance_caller,
            bound,
            report(receipt_sha256="not-a-digest"),
        )
        for bad in (-1, "7", True, None):
            with self.subTest(bad=bad):
                self.assert_refusal(
                    m.INVALID_CURRENT_CALIBRATION_EPOCH,
                    m.acceptance_caller,
                    bound,
                    report(epoch=bad),
                )

    def test_non_mapping_boundaries_are_rejected(self):
        for bad in (None, [], "manifest", 7):
            with self.subTest(manifest=bad):
                self.assert_refusal("INVALID_INPUT", m.acceptance_caller, bad, report())
        for bad in (None, [], "report", 7):
            with self.subTest(report=bad):
                self.assert_refusal("INVALID_INPUT", m.acceptance_caller, manifest(), bad)


class ManifestAndDelegateTests(RefusalAssertions):
    def test_tampered_manifest_payload_is_rejected_by_m06(self):
        bound = manifest()
        bound["files"][0]["sha256"] = DIGEST_B
        self.assert_refusal("MANIFEST_DIGEST_MISMATCH", m.acceptance_caller, bound, report())

    def test_missing_or_malformed_manifest_digest_is_rejected(self):
        bound = manifest()
        del bound[m.MANIFEST_DIGEST_FIELD]
        self.assert_refusal("MISSING_MANIFEST_DIGEST", m.acceptance_caller, bound, report())
        for bad in (None, "x", "A" * 64, 7):
            with self.subTest(bad=bad):
                bound = manifest()
                bound[m.MANIFEST_DIGEST_FIELD] = bad
                self.assert_refusal("INVALID_MANIFEST_DIGEST", m.acceptance_caller, bound, report())

    def test_added_untrusted_field_cannot_bypass_manifest_digest(self):
        bound = manifest()
        bound["approval_override"] = True
        self.assert_refusal("MANIFEST_DIGEST_MISMATCH", m.acceptance_caller, bound, report())

    def test_delegate_refusal_never_becomes_acceptance(self):
        bound = manifest()
        for result in (None, {}, {"accepted": False}, {"accepted": 1}, []):
            with self.subTest(result=result):
                self.assert_refusal(
                    "MANIFEST_NOT_ACCEPTED",
                    m.acceptance_caller,
                    bound,
                    report(),
                    manifest_acceptance=lambda value, result=result: result,
                )

    def test_delegate_must_record_the_same_manifest_digest(self):
        bound = manifest()
        self.assert_refusal(
            "ACCEPTANCE_MANIFEST_DIGEST_MISMATCH",
            m.acceptance_caller,
            bound,
            report(),
            manifest_acceptance=lambda value: {
                "accepted": True,
                m.MANIFEST_DIGEST_FIELD: DIGEST_B,
            },
        )

    def test_fake_delegate_cannot_accept_a_tampered_manifest(self):
        bound = manifest()
        bound["files"] = []
        self.assert_refusal(
            "MANIFEST_DIGEST_MISMATCH",
            m.acceptance_caller,
            bound,
            report(),
            manifest_acceptance=lambda value: {
                "accepted": True,
                m.MANIFEST_DIGEST_FIELD: bound[m.MANIFEST_DIGEST_FIELD],
            },
        )

    def test_delegate_exception_is_not_rewritten_as_success(self):
        class DelegateRefusal(RuntimeError):
            pass

        def refuse(value):
            raise DelegateRefusal("M06 refused")

        with self.assertRaises(DelegateRefusal):
            m.acceptance_caller(manifest(), report(), manifest_acceptance=refuse)

    def test_non_callable_delegate_is_rejected_before_validation_or_acceptance(self):
        self.assert_refusal(
            "INVALID_DELEGATE", m.acceptance_caller, manifest(), report(), manifest_acceptance=None
        )

    def test_empty_and_noncanonical_manifest_payloads_are_rejected(self):
        self.assert_refusal("EMPTY_MANIFEST", m.manifest_digest, {})
        self.assert_refusal(
            "INVALID_MANIFEST", m.manifest_digest, {"value": float("nan")}
        )
        self.assert_refusal("INVALID_MANIFEST", m.manifest_digest, {"value": object()})


class BuilderContractTests(RefusalAssertions):
    def test_builder_produces_a_self_consistent_bound_manifest(self):
        bound = m.build_bound_manifest(report(), payload())
        self.assertEqual(bound[m.CALIBRATION_DIGEST_FIELD], DIGEST_A)
        self.assertEqual(bound[m.CALIBRATION_EPOCH_FIELD], 7)
        self.assertEqual(m.accept_manifest(bound)["accepted"], True)

    def test_builder_does_not_mutate_payload(self):
        body = payload()
        before = copy.deepcopy(body)
        m.build_bound_manifest(report(), body)
        self.assertEqual(body, before)

    def test_builder_refuses_predeclared_integrity_or_binding_fields(self):
        for field in (
            m.MANIFEST_DIGEST_FIELD,
            m.CALIBRATION_DIGEST_FIELD,
            m.CALIBRATION_EPOCH_FIELD,
        ):
            with self.subTest(field=field):
                body = payload()
                body[field] = "attacker-controlled"
                self.assert_refusal("INVALID_MANIFEST", m.build_bound_manifest, report(), body)

    def test_builder_requires_valid_current_report_fields(self):
        self.assert_refusal(
            m.MISSING_CURRENT_CALIBRATION_DIGEST, m.build_bound_manifest, {"epoch": 1}, payload()
        )
        self.assert_refusal(
            m.MISSING_CURRENT_CALIBRATION_EPOCH,
            m.build_bound_manifest,
            {"receipt_sha256": DIGEST_A},
            payload(),
        )
        self.assert_refusal(
            m.INVALID_CURRENT_CALIBRATION_DIGEST,
            m.build_bound_manifest,
            report(receipt_sha256="bad"),
            payload(),
        )

    def test_validate_binding_returns_only_the_exact_binding(self):
        bound = manifest()
        self.assertEqual(
            m.validate_calibration_binding(bound, report()),
            {m.CALIBRATION_DIGEST_FIELD: DIGEST_A, m.CALIBRATION_EPOCH_FIELD: 7},
        )


if __name__ == "__main__":
    unittest.main()
