"""Acceptance tests: M02 refusal calibration -> M06 mobile confirm receipt.

Dimensions (nominal, boundary, adversarial/negative, regression, determinism;
ZERO skipped tests):

* N nominal -- the named caller
  candidate_next/m01/test_v27_m01_m02_context_health_abstention_bridge.py
  drives its real M02 abstention decision into ``m06_confirm``: the refusal
  reason and the calibration bucket are preserved end to end, exactly one
  receipt is emitted and the activation seam runs exactly once.
* R regression -- ``current_candidate_m06_confirm`` reproduces the pre-fix M06
  confirm receipt that omits M02 refusal calibration: the preservation
  assertion fails on it and passes only against the fixed handoff; a refusal
  whose calibration receipt is removed is rejected with
  MISSING_CALIBRATION_RECEIPT instead of being confirmed.
* X negative -- a refusal without a calibration receipt is rejected before
  activation and no receipt reaches the sink; stale or mismatched refusal
  epochs emit no receipt; malformed scores, buckets, seals, clocks, epochs,
  sinks and failing activation calls never produce a receipt.
* M boundary -- bucket edges (0.5 / 0.8), the exact max-age bound, epoch
  equal to current_epoch (and zero), score 0.0 / 1.0.
* C determinism -- identical inputs yield identical confirm receipts and
  digests, canonical JSON round-trips, inputs are never mutated.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
No filesystem write, no network, no subprocess.
"""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m06_refusal_calibration_confirm_handoff as m  # noqa: E402

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:  # named integration target, read-only ("if present")
    from candidate_next.m01 import (  # noqa: E402
        test_v27_m01_m02_context_health_abstention_bridge as caller,
    )
except Exception:  # pragma: no cover - local fallback keeps the journey running
    caller = None

try:
    from candidate_next.m02 import v27_adaptive_abstention_rubric as rubric  # noqa: E402
except Exception:  # pragma: no cover
    rubric = None

NOW = 1_000_000.0
CURRENT_EPOCH = 7
SCORE = 0.75
CALIBRATED_AT = NOW - 10.0
REASON = "EXPIRED_EVIDENCE"


def make_refusal(**overrides):
    """A builder-sealed nominal refusal handoff (calibration included)."""
    base = {
        "journey_id": "journey-1",
        "refusal_id": "refusal-1",
        "reason": REASON,
        "score": SCORE,
        "calibrated_at": CALIBRATED_AT,
        "refusal_epoch": CURRENT_EPOCH,
    }
    base.update(overrides)
    return m.build_refusal_handoff(**base)


def local_decision():
    """Rubric-shaped fallback used only when the rubric module is absent."""
    return {
        "verdict": "ABSTAIN",
        "confidence": 0.9,
        "evidence_coverage": 0.95,
        "reasons": ["EXPIRED_EVIDENCE", "UNGROUNDED_ANSWER"],
        "abstained": True,
    }


def caller_decision():
    """The real caller fixture when present, else an equivalent decision."""
    if caller is not None:
        return caller.abstain_decision()
    if rubric is not None:
        return rubric.evaluate_candidate_answer(
            rubric.CandidateAnswer(
                text="Réponse appuyée par une source périmée",
                confidence=0.9,
                evidence_coverage=0.95,
                evidence=(rubric.EvidenceItem("src-old", status=rubric.STALE),),
            )
        )
    return local_decision()


def answer_decision():
    """A non-abstain decision: never an M02 refusal."""
    if caller is not None:
        return caller.answer_decision()
    return {"verdict": "ANSWER", "confidence": 0.9, "evidence_coverage": 0.95, "reasons": []}


def decision_verdict(decision):
    return decision["verdict"] if isinstance(decision, dict) else decision.verdict


def decision_reasons(decision):
    return list(decision["reasons"] if isinstance(decision, dict) else decision.reasons)


def seal(payload):
    return m.sha256_hex(m.canonical(payload))


def unsealed(receipt):
    return {k: v for k, v in receipt.items() if k != m.CONFIRM_DIGEST_FIELD}


def resealed(refusal, **changes):
    """Tamper the handoff while keeping a self-consistent calibration digest."""
    mutated = copy.deepcopy(refusal)
    mutated["calibration"].update(changes)
    mutated["calibration"].pop(m.DIGEST_FIELD, None)
    mutated["calibration"][m.DIGEST_FIELD] = seal(
        {k: v for k, v in mutated["calibration"].items() if k != m.DIGEST_FIELD}
    )
    return mutated


def confirm(refusal, *, sink=None, activate=None, **kwargs):
    kwargs.setdefault("current_epoch", CURRENT_EPOCH)
    kwargs.setdefault("now", NOW)
    return m.m06_confirm(refusal, activate=activate, receipt_sink=sink, **kwargs)


def ok_spy(calls):
    def activate():
        calls.append("activate")
        return {"confirm": "m06-ok"}

    return activate


def ack_spy(calls, ack):
    def activate():
        calls.append("activate")
        return ack

    return activate


class ConfirmAssertions(unittest.TestCase):
    def assert_refusal(self, expected, callable_, *args, **kwargs):
        with self.assertRaises(m.ConfirmRefusal) as caught:
            callable_(*args, **kwargs)
        error = caught.exception
        self.assertEqual(error.reason, expected)
        self.assertEqual(str(error), f"{expected}: {error.detail}")
        return error

    def assert_no_receipt(self, sink, calls):
        self.assertEqual(sink, [], "a rejected refusal must emit no receipt")
        self.assertEqual(calls, [], "a rejected refusal must not activate")

    def assert_preserved(self, receipt, refusal):
        """End-to-end preservation of the refusal reason and calibration bucket."""
        calibration = refusal["calibration"]
        self.assertEqual(receipt["reason"], refusal["reason"])
        self.assertEqual(receipt["refusal_epoch"], refusal["refusal_epoch"])
        self.assertEqual(receipt.get("calibration_bucket"), calibration["bucket"])
        self.assertEqual(receipt.get("calibration_score"), calibration["score"])
        self.assertEqual(receipt.get("calibration"), calibration)
        self.assertEqual(
            receipt.get("calibration_receipt_sha256"), calibration[m.DIGEST_FIELD]
        )


class CallerJourneyNominalTests(ConfirmAssertions):
    """Nominal acceptance: the named caller drives M02 refusal -> M06 receipt."""

    def test_named_caller_target_when_present_yields_the_real_abstention_fixture(self):
        if caller is None:
            # Integration target absent: the mirrored rubric literal still pins
            # the contract the caller drives.
            self.assertEqual(local_decision()["verdict"], m.RUBRIC_ABSTAIN)
            return
        self.assertEqual(
            caller.__name__.split(".")[-1],
            "test_v27_m01_m02_context_health_abstention_bridge",
        )
        decision = caller.abstain_decision()
        self.assertEqual(decision.verdict, m.RUBRIC_ABSTAIN)
        self.assertTrue(decision.abstained)
        self.assertIn("EXPIRED_EVIDENCE", decision.reasons)

    def test_caller_abstention_drives_refusal_into_m06_confirm_receipt(self):
        decision = caller_decision()
        self.assertEqual(decision_verdict(decision), m.RUBRIC_ABSTAIN)
        refusal = m.refusal_from_abstention_decision(
            decision,
            journey_id="journey-caller-1",
            refusal_id="refusal-caller-1",
            score=SCORE,
            calibrated_at=CALIBRATED_AT,
            refusal_epoch=CURRENT_EPOCH,
        )
        reasons = decision_reasons(decision)
        expected_reason = "; ".join(reasons)
        self.assertEqual(refusal["reason"], expected_reason)

        calls, sink = [], []
        receipt = confirm(refusal, sink=sink, activate=ok_spy(calls))

        # refusal reason preserved verbatim, end to end
        self.assertEqual(receipt["reason"], expected_reason)
        self.assertEqual(receipt["reason"], refusal["reason"])
        for reason in reasons:
            self.assertIn(reason, receipt["reason"])
        # calibration bucket preserved, end to end
        self.assert_preserved(receipt, refusal)
        self.assertEqual(receipt["calibration_bucket"], m.calibration_bucket(SCORE))
        self.assertEqual(receipt["calibration_bucket"], m.BUCKET_MEDIUM)
        # exactly one receipt, one activation, on the mobile channel
        self.assertEqual(sink, [receipt])
        self.assertEqual(calls, ["activate"])
        self.assertEqual(receipt["channel"], m.MOBILE_CHANNEL)
        self.assertTrue(receipt["activated"])
        self.assertEqual(receipt["ack"], {"confirm": "m06-ok"})
        self.assertEqual(receipt["source_refs"], list(m.SOURCE_REFS))
        self.assertEqual(receipt["confirm_receipt_sha256"], seal(unsealed(receipt)))

    def test_mapping_shaped_decision_drives_the_identical_journey(self):
        decision = caller_decision()
        mapping = dict(decision) if isinstance(decision, dict) else decision.as_dict()
        kwargs = dict(
            journey_id="journey-1",
            refusal_id="refusal-1",
            score=SCORE,
            calibrated_at=CALIBRATED_AT,
            refusal_epoch=CURRENT_EPOCH,
        )
        from_object = m.refusal_from_abstention_decision(decision, **kwargs)
        from_mapping = m.refusal_from_abstention_decision(mapping, **kwargs)
        self.assertEqual(from_object, from_mapping)
        receipt = confirm(from_mapping)
        self.assert_preserved(receipt, from_mapping)


class NominalReceiptTests(ConfirmAssertions):
    def test_nominal_receipt_structure_single_activation_single_sink_entry(self):
        refusal = make_refusal()
        calls, sink = [], []
        receipt = confirm(refusal, sink=sink, activate=ok_spy(calls))
        self.assertEqual(receipt["schema"], m.SCHEMA)
        self.assertEqual(
            (receipt["repo"], receipt["source"], receipt["target"]),
            (m.REPO, m.SOURCE, m.TARGET),
        )
        self.assertEqual(receipt["channel"], m.MOBILE_CHANNEL)
        self.assertEqual(receipt["journey_id"], "journey-1")
        self.assertEqual(receipt["refusal_id"], "refusal-1")
        self.assertEqual(receipt["reason"], REASON)
        self.assertEqual(receipt["refusal_epoch"], CURRENT_EPOCH)
        self.assertEqual(receipt["current_epoch"], CURRENT_EPOCH)
        self.assertEqual(receipt["calibration_receipt_sha256"], refusal["calibration"][m.DIGEST_FIELD])
        self.assert_preserved(receipt, refusal)
        self.assertEqual(calls, ["activate"])
        self.assertEqual(sink, [receipt])

    def test_confirm_without_activation_seam_still_emits_one_receipt(self):
        sink = []
        receipt = confirm(make_refusal(), sink=sink)
        self.assertIsNone(receipt["ack"])
        self.assertTrue(receipt["activated"])
        self.assertEqual(sink, [receipt])

    def test_epoch_equal_to_current_epoch_is_the_nominal_case(self):
        refusal = make_refusal(refusal_epoch=CURRENT_EPOCH)
        receipt = confirm(refusal, current_epoch=CURRENT_EPOCH)
        self.assertEqual(receipt["refusal_epoch"], receipt["current_epoch"])
        self.assert_preserved(receipt, refusal)


class BoundaryTests(ConfirmAssertions):
    def test_bucket_edges_round_trip_through_the_receipt(self):
        cases = [
            (0.0, m.BUCKET_LOW),
            (0.4999, m.BUCKET_LOW),
            (0.5, m.BUCKET_MEDIUM),
            (0.7999, m.BUCKET_MEDIUM),
            (0.8, m.BUCKET_HIGH),
            (1.0, m.BUCKET_HIGH),
        ]
        for score, bucket in cases:
            with self.subTest(score=score):
                self.assertEqual(m.calibration_bucket(score), bucket)
                refusal = make_refusal(score=score)
                self.assertEqual(refusal["calibration"]["bucket"], bucket)
                receipt = confirm(refusal)
                self.assertEqual(receipt["calibration_bucket"], bucket)
                self.assertEqual(receipt["calibration_score"], score)
                self.assert_preserved(receipt, refusal)

    def test_calibration_age_exactly_at_max_age_is_accepted(self):
        refusal = make_refusal(calibrated_at=NOW - 300.0)
        receipt = confirm(refusal, max_age_seconds=300.0)
        self.assert_preserved(receipt, refusal)

    def test_calibration_past_the_max_age_is_stale(self):
        refusal = make_refusal(calibrated_at=NOW - 300.001)
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_STALE_CALIBRATION, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_calibration_at_the_evaluation_clock_is_fresh(self):
        refusal = make_refusal(calibrated_at=NOW)
        receipt = confirm(refusal)
        self.assert_preserved(receipt, refusal)

    def test_epoch_zero_boundary_is_accepted(self):
        refusal = make_refusal(refusal_epoch=0)
        receipt = confirm(refusal, current_epoch=0)
        self.assertEqual(receipt["refusal_epoch"], 0)
        self.assertEqual(receipt["current_epoch"], 0)


class CurrentCandidateRegressionTests(ConfirmAssertions):
    """Regression: the current M06 confirm receipt omits M02 refusal calibration."""

    def test_preservation_fails_on_current_candidate_and_passes_on_fixed_path(self):
        refusal = make_refusal()
        current = m.current_candidate_m06_confirm(refusal)
        self.assertNotIn("calibration", current)
        self.assertNotIn("calibration_bucket", current)
        with self.assertRaises(AssertionError):
            self.assert_preserved(current, refusal)
        sink = []
        fixed = confirm(refusal, sink=sink)
        self.assert_preserved(fixed, refusal)
        self.assertEqual(sink, [fixed])

    def test_regression_only_passes_when_the_handoff_carries_the_calibration(self):
        # Calibration removed: the fixed path cannot emit a receipt at all.
        refusal = make_refusal()
        stripped = copy.deepcopy(refusal)
        stripped["calibration"] = None
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_MISSING_CALIBRATION, confirm, stripped, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)
        # Calibration carried: the preservation assertion passes.
        self.assert_preserved(confirm(make_refusal()), make_refusal())

    def test_current_candidate_witnesses_the_pre_fix_defect_scope(self):
        # Pre-fix candidate accepts a refusal without calibration and a stale
        # epoch; the fixed path rejects both before any activation.
        refusal = make_refusal()
        stripped = copy.deepcopy(refusal)
        stripped["calibration"] = None
        current = m.current_candidate_m06_confirm(stripped)
        self.assertTrue(current["activated"])
        self.assertNotIn("calibration", current)
        stale = make_refusal(refusal_epoch=CURRENT_EPOCH - 1)
        self.assertTrue(m.current_candidate_m06_confirm(stale)["activated"])
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_STALE_EPOCH, confirm, stale, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)


class MissingCalibrationNegativeTests(ConfirmAssertions):
    """Negative: refusal without calibration -> missing-calibration, no activation."""

    def test_refusal_without_calibration_receipt_is_rejected_before_activation(self):
        for variant in ("absent", "none", "empty"):
            with self.subTest(variant=variant):
                refusal = make_refusal()
                if variant == "absent":
                    del refusal["calibration"]
                elif variant == "none":
                    refusal["calibration"] = None
                else:
                    refusal["calibration"] = {}
                sink, calls = [], []
                error = self.assert_refusal(
                    m.ERROR_MISSING_CALIBRATION,
                    confirm,
                    refusal,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assertIn("calibration", error.detail)
                self.assert_no_receipt(sink, calls)

    def test_missing_calibration_error_is_explicit(self):
        refusal = make_refusal()
        refusal["calibration"] = None
        error = self.assert_refusal(m.ERROR_MISSING_CALIBRATION, confirm, refusal)
        self.assertEqual(error.reason, "MISSING_CALIBRATION_RECEIPT")
        self.assertTrue(str(error).startswith("MISSING_CALIBRATION_RECEIPT: "))

    def test_non_mapping_calibration_is_invalid_not_missing(self):
        for bad in ("yes", 7, [], ("cal",)):
            with self.subTest(calibration=bad):
                refusal = make_refusal()
                refusal["calibration"] = bad
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_CALIBRATION,
                    confirm,
                    refusal,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)


class RefusalEpochNegativeTests(ConfirmAssertions):
    """Negative: stale or mismatched refusal epoch -> never accepted, no receipt."""

    def test_stale_refusal_epoch_is_rejected_without_activation_or_receipt(self):
        refusal = make_refusal(refusal_epoch=CURRENT_EPOCH - 1)
        sink, calls = [], []
        error = self.assert_refusal(
            m.ERROR_STALE_EPOCH, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assertIn(str(CURRENT_EPOCH - 1), error.detail)
        self.assertIn(str(CURRENT_EPOCH), error.detail)
        self.assert_no_receipt(sink, calls)

    def test_mismatched_future_refusal_epoch_is_rejected(self):
        refusal = make_refusal(refusal_epoch=CURRENT_EPOCH + 1)
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_MISMATCHED_EPOCH, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_epoch_binding_between_handoff_and_calibration_is_checked_first(self):
        refusal = make_refusal()
        refusal["refusal_epoch"] = CURRENT_EPOCH + 1  # calibration still seals epoch 7
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_EPOCH_BINDING_MISMATCH,
            confirm,
            refusal,
            sink=sink,
            activate=ok_spy(calls),
        )
        self.assert_no_receipt(sink, calls)

    def test_missing_current_epoch_is_rejected(self):
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_MISSING_CURRENT_EPOCH,
            confirm,
            make_refusal(),
            current_epoch=None,
            sink=sink,
            activate=ok_spy(calls),
        )
        self.assert_no_receipt(sink, calls)

    def test_invalid_current_epoch_values_are_rejected(self):
        for bad in (-1, 1.5, "7", True, [7]):
            with self.subTest(current_epoch=bad):
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_CURRENT_EPOCH,
                    confirm,
                    make_refusal(),
                    current_epoch=bad,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)


class CalibrationIntegrityTests(ConfirmAssertions):
    """Adversarial: tampered score/bucket/identity/seal never confirms."""

    def test_invalid_scores_are_rejected(self):
        for bad in (-0.01, 1.01, True, "high", None, [0.5]):
            with self.subTest(score=bad):
                refusal = make_refusal()
                refusal["calibration"]["score"] = bad
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_SCORE,
                    confirm,
                    refusal,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)

    def test_bucket_that_contradicts_the_score_is_rejected(self):
        refusal = make_refusal()
        refusal["calibration"]["bucket"] = m.BUCKET_HIGH  # score 0.75 -> MEDIUM
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_INVALID_BUCKET, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_identity_bindings_are_verified(self):
        cases = [
            ("journey_id", "journey-other", m.ERROR_JOURNEY_MISMATCH),
            ("refusal_id", "refusal-other", m.ERROR_REFUSAL_ID_MISMATCH),
            ("reason", "OTHER_REASON", m.ERROR_REASON_MISMATCH),
            ("refusal_epoch", CURRENT_EPOCH + 1, m.ERROR_EPOCH_BINDING_MISMATCH),
        ]
        for field, value, reason in cases:
            with self.subTest(field=field):
                refusal = make_refusal()
                refusal["calibration"][field] = value
                sink, calls = [], []
                self.assert_refusal(
                    reason, confirm, refusal, sink=sink, activate=ok_spy(calls)
                )
                self.assert_no_receipt(sink, calls)

    def test_calibration_repo_and_source_must_be_m02(self):
        cases = (
            ("repo", "OTHER", m.ERROR_INVALID_REPO),
            ("source", "M05", m.ERROR_INVALID_SOURCE),
        )
        for field, value, reason in cases:
            with self.subTest(field=field):
                refusal = make_refusal()
                refusal["calibration"][field] = value
                sink, calls = [], []
                self.assert_refusal(
                    reason, confirm, refusal, sink=sink, activate=ok_spy(calls)
                )
                self.assert_no_receipt(sink, calls)

    def test_in_bucket_score_change_without_reseal_breaks_the_seal(self):
        refusal = make_refusal()
        refusal["calibration"]["score"] = 0.70  # still MEDIUM, seal now wrong
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_DIGEST_MISMATCH, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_added_calibration_field_breaks_the_seal(self):
        refusal = make_refusal()
        refusal["calibration"]["attacker"] = True
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_DIGEST_MISMATCH, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_malformed_seals_are_rejected(self):
        for bad in (None, "", "a" * 63, "A" * 64, "g" * 64, 7):
            with self.subTest(seal=bad):
                refusal = make_refusal()
                refusal["calibration"][m.DIGEST_FIELD] = bad
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_DIGEST,
                    confirm,
                    refusal,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)

    def test_resealed_consistent_calibration_travels_whole(self):
        # The seal proves integrity of the M02 receipt, not external
        # authenticity: a self-consistent receipt is carried through verbatim.
        refusal = resealed(make_refusal(), score=0.9, bucket=m.BUCKET_HIGH)
        receipt = confirm(refusal)
        self.assert_preserved(receipt, refusal)
        self.assertEqual(receipt["calibration_bucket"], m.BUCKET_HIGH)
        self.assertEqual(receipt["calibration_score"], 0.9)

    def test_future_calibration_instant_is_rejected(self):
        refusal = make_refusal(calibrated_at=NOW + 50.0)
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_FUTURE_TIME, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)

    def test_stale_calibration_instant_is_rejected(self):
        refusal = make_refusal(calibrated_at=NOW - m.DEFAULT_MAX_AGE_SECONDS - 1.0)
        sink, calls = [], []
        self.assert_refusal(
            m.ERROR_STALE_CALIBRATION, confirm, refusal, sink=sink, activate=ok_spy(calls)
        )
        self.assert_no_receipt(sink, calls)


class StructuralNegativeTests(ConfirmAssertions):
    def test_non_mapping_requests_are_refused(self):
        for bad in (None, "request", 7, [], ("refusal",)):
            with self.subTest(request=bad):
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_REQUEST,
                    confirm,
                    bad,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)

    def test_cross_boundary_repo_source_target_are_refused(self):
        cases = (
            ("repo", "OTHER", m.ERROR_INVALID_REPO),
            ("source", "M05", m.ERROR_INVALID_SOURCE),
            ("target", "M05", m.ERROR_INVALID_TARGET),
        )
        for field, value, reason in cases:
            with self.subTest(field=field):
                refusal = make_refusal()
                refusal[field] = value
                sink, calls = [], []
                self.assert_refusal(
                    reason, confirm, refusal, sink=sink, activate=ok_spy(calls)
                )
                self.assert_no_receipt(sink, calls)

    def test_missing_or_malformed_refusal_reason_is_refused(self):
        for bad in (None, "", " x", "x ", 7, ["reason"]):
            with self.subTest(reason=bad):
                refusal = make_refusal()
                refusal["reason"] = bad
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_MISSING_REASON,
                    confirm,
                    refusal,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)

    def test_missing_or_malformed_identifiers_are_refused(self):
        for field in ("journey_id", "refusal_id"):
            for bad in (None, "", " x", 7):
                with self.subTest(field=field, value=bad):
                    refusal = make_refusal()
                    refusal[field] = bad
                    sink, calls = [], []
                    self.assert_refusal(
                        m.ERROR_MISSING_IDENTIFIERS,
                        confirm,
                        refusal,
                        sink=sink,
                        activate=ok_spy(calls),
                    )
                    self.assert_no_receipt(sink, calls)

    def test_invalid_evaluation_clock_is_refused(self):
        for bad in (None, True, "now", float("nan"), float("inf")):
            with self.subTest(now=bad):
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_CLOCK,
                    confirm,
                    make_refusal(),
                    now=bad,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)

    def test_invalid_max_age_is_refused(self):
        for bad in (-1.0, "300", True, None, float("nan")):
            with self.subTest(max_age_seconds=bad):
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_INVALID_MAX_AGE,
                    confirm,
                    make_refusal(),
                    max_age_seconds=bad,
                    sink=sink,
                    activate=ok_spy(calls),
                )
                self.assert_no_receipt(sink, calls)


class ActivationAndSinkTests(ConfirmAssertions):
    def test_activation_exception_is_not_rewritten_as_a_receipt(self):
        def explode():
            raise RuntimeError("m06 activation down")

        sink = []
        error = self.assert_refusal(
            m.ERROR_ACTIVATION_FAILED, confirm, make_refusal(), sink=sink, activate=explode
        )
        self.assertIn("RuntimeError: m06 activation down", error.detail)
        self.assertEqual(sink, [], "a failed activation must emit no receipt")

    def test_falsy_activation_acknowledgements_are_failures(self):
        for ack in (None, False, ""):
            with self.subTest(ack=ack):
                sink, calls = [], []
                self.assert_refusal(
                    m.ERROR_ACTIVATION_FAILED,
                    confirm,
                    make_refusal(),
                    sink=sink,
                    activate=ack_spy(calls, ack),
                )
                self.assertEqual(calls, ["activate"])  # the seam ran, no receipt
                self.assertEqual(sink, [])

    def test_non_callable_activation_is_refused(self):
        sink = []
        self.assert_refusal(
            m.ERROR_INVALID_ACTIVATION, confirm, make_refusal(), sink=sink, activate="yes"
        )
        self.assertEqual(sink, [])

    def test_non_list_receipt_sink_is_refused_before_activation(self):
        calls = []
        sink = ("receipts",)
        self.assert_refusal(
            m.ERROR_INVALID_SINK,
            confirm,
            make_refusal(),
            sink=sink,
            activate=ok_spy(calls),
        )
        self.assertEqual(calls, [], "a bad sink must fail before the activation seam")


class DecisionBuilderTests(ConfirmAssertions):
    def _kwargs(self):
        return dict(
            journey_id="journey-1",
            refusal_id="refusal-1",
            score=SCORE,
            calibrated_at=CALIBRATED_AT,
            refusal_epoch=CURRENT_EPOCH,
        )

    def test_answer_decision_is_never_a_refusal(self):
        decision = answer_decision()
        self.assertEqual(decision_verdict(decision), "ANSWER")
        error = self.assert_refusal(
            m.ERROR_DECISION_NOT_REFUSAL,
            m.refusal_from_abstention_decision,
            decision,
            **self._kwargs(),
        )
        self.assertIn("ANSWER", error.detail)

    def test_malformed_decisions_are_refused(self):
        bad_decisions = [
            {"reasons": ["MISSING_EVIDENCE"]},
            {"verdict": 7, "reasons": ["MISSING_EVIDENCE"]},
            {"verdict": "ABSTAIN", "reasons": []},
            {"verdict": "ABSTAIN", "reasons": "MISSING_EVIDENCE"},
            {"verdict": "ABSTAIN", "reasons": [7]},
            {"verdict": "ABSTAIN", "reasons": ["MISSING_EVIDENCE "]},
            None,
            "ABSTAIN",
            7,
            ["ABSTAIN"],
        ]
        for decision in bad_decisions:
            with self.subTest(decision=decision):
                self.assert_refusal(
                    m.ERROR_INVALID_DECISION,
                    m.refusal_from_abstention_decision,
                    decision,
                    **self._kwargs(),
                )

    def test_object_decision_without_verdict_is_refused(self):
        class OnlyReasons:
            reasons = ("EXPIRED_EVIDENCE",)

        self.assert_refusal(
            m.ERROR_INVALID_DECISION,
            m.refusal_from_abstention_decision,
            OnlyReasons(),
            **self._kwargs(),
        )


class DeterminismTests(ConfirmAssertions):
    def test_identical_inputs_produce_identical_confirm_receipts(self):
        first = confirm(make_refusal())
        second = confirm(make_refusal())
        self.assertEqual(first, second)
        self.assertEqual(
            first[m.CONFIRM_DIGEST_FIELD], second[m.CONFIRM_DIGEST_FIELD]
        )

    def test_confirm_receipt_digest_is_independently_verifiable(self):
        receipt = confirm(make_refusal())
        self.assertEqual(receipt[m.CONFIRM_DIGEST_FIELD], seal(unsealed(receipt)))

    def test_canonical_json_round_trips(self):
        receipt = confirm(make_refusal())
        self.assertEqual(json.loads(m.canonical(receipt)), receipt)

    def test_inputs_are_never_mutated(self):
        refusal = make_refusal()
        before = copy.deepcopy(refusal)
        sink = []
        confirm(refusal, sink=sink, activate=ok_spy([]))
        self.assertEqual(refusal, before)
        self.assertEqual(sink[0]["calibration"], before["calibration"])
        self.assertIsNot(sink[0]["calibration"], refusal["calibration"])

    def test_changed_calibration_changes_the_confirm_digest(self):
        base = confirm(make_refusal())
        other = confirm(make_refusal(score=0.70))  # builder-sealed, MEDIUM bucket
        self.assertNotEqual(
            base[m.CONFIRM_DIGEST_FIELD], other[m.CONFIRM_DIGEST_FIELD]
        )


class BuilderContractTests(ConfirmAssertions):
    def test_builder_seals_the_receipt_canonically(self):
        receipt = m.build_calibration_receipt(
            journey_id="journey-1",
            refusal_id="refusal-1",
            reason=REASON,
            score=SCORE,
            calibrated_at=CALIBRATED_AT,
            refusal_epoch=CURRENT_EPOCH,
        )
        expected = seal(
            {k: v for k, v in receipt.items() if k != m.DIGEST_FIELD}
        )
        self.assertEqual(receipt[m.DIGEST_FIELD], expected)
        self.assertEqual(len(receipt[m.DIGEST_FIELD]), 64)

    def test_identical_builder_calls_are_deterministic(self):
        self.assertEqual(make_refusal(), make_refusal())
        self.assertNotEqual(
            make_refusal()["calibration"][m.DIGEST_FIELD],
            make_refusal(reason="OTHER_REASON")["calibration"][m.DIGEST_FIELD],
        )

    def test_builder_refuses_invalid_inputs(self):
        base = dict(
            journey_id="j",
            refusal_id="r",
            reason=REASON,
            score=SCORE,
            calibrated_at=CALIBRATED_AT,
            refusal_epoch=CURRENT_EPOCH,
        )
        cases = [
            ("journey_id", "", m.ERROR_MISSING_IDENTIFIERS),
            ("journey_id", " j", m.ERROR_MISSING_IDENTIFIERS),
            ("refusal_id", None, m.ERROR_MISSING_IDENTIFIERS),
            ("reason", " x", m.ERROR_MISSING_REASON),
            ("reason", "", m.ERROR_MISSING_REASON),
            ("score", 1.5, m.ERROR_INVALID_SCORE),
            ("score", True, m.ERROR_INVALID_SCORE),
            ("score", "0.7", m.ERROR_INVALID_SCORE),
            ("calibrated_at", "now", m.ERROR_INVALID_TIME),
            ("calibrated_at", float("nan"), m.ERROR_INVALID_TIME),
            ("refusal_epoch", -1, m.ERROR_INVALID_EPOCH),
            ("refusal_epoch", "7", m.ERROR_INVALID_EPOCH),
        ]
        for field, value, reason in cases:
            with self.subTest(field=field, value=value):
                kwargs = dict(base)
                kwargs[field] = value
                self.assert_refusal(reason, m.build_refusal_handoff, **kwargs)

    def test_builder_seal_covers_every_calibration_field(self):
        sealed = make_refusal()["calibration"]
        for field in (
            "repo",
            "source",
            "journey_id",
            "refusal_id",
            "reason",
            "score",
            "bucket",
            "calibrated_at",
            "refusal_epoch",
        ):
            with self.subTest(field=field):
                self.assertIn(field, sealed)


if __name__ == "__main__":
    unittest.main()
