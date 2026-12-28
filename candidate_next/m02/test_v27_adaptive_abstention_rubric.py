"""Synthetic V27 tests for selective answering and held-out calibration."""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError
import math
import unittest

from candidate_next.m02.source_freshness import (
    SourceRef,
    select_current_evidence,
)
from candidate_next.m02.v27_adaptive_abstention_rubric import (
    ABSTAIN,
    ANSWER,
    CONFLICTING,
    CURRENT,
    EXPIRED,
    INACCESSIBLE,
    MAX_EVIDENCE_ITEMS,
    MAX_HELD_OUT_CASES,
    MISSING,
    QUALIFIED_ANSWER,
    STALE,
    AbstentionDecision,
    CalibrationCase,
    CandidateAnswer,
    EvidenceItem,
    HeldOutCase,
    RubricThresholds,
    compute_calibration_metrics,
    evaluate_answer,
    evaluate_candidate_answer,
)


def evidence(source_id="doc", **changes):
    return EvidenceItem(source_id, **changes)


def candidate(confidence=0.95, coverage=1.0, items=None, text="Supported claim"):
    if items is None:
        items = (evidence(),)
    return CandidateAnswer(text, confidence, coverage, items)


def held_out(confidence, correct, coverage=1.0, items=None):
    return HeldOutCase(candidate(confidence, coverage, items), correct)


class SelectiveAnsweringTests(unittest.TestCase):
    def test_nominal_strong_grounded_answer(self):
        result = evaluate_candidate_answer(candidate())
        self.assertEqual(result.verdict, ANSWER)
        self.assertEqual(result.reasons, ())
        self.assertTrue(result.answered)
        self.assertFalse(result.abstained)
        self.assertEqual(
            result.as_dict(),
            {
                "verdict": ANSWER,
                "confidence": 0.95,
                "evidence_coverage": 1.0,
                "reasons": [],
                "abstained": False,
            },
        )
        self.assertEqual(evaluate_answer(candidate()), result)

    def test_answer_thresholds_are_inclusive(self):
        result = evaluate_candidate_answer(candidate(0.80, 0.90))
        self.assertEqual(result.verdict, ANSWER)
        self.assertEqual(result.reasons, ())

    def test_moderate_confidence_produces_qualified_answer(self):
        result = evaluate_candidate_answer(candidate(0.70, 1.0))
        self.assertEqual(result.verdict, QUALIFIED_ANSWER)
        self.assertEqual(result.reasons, ("MODERATE_CONFIDENCE",))
        self.assertTrue(result.answered)

    def test_moderate_coverage_produces_qualified_answer(self):
        result = evaluate_candidate_answer(candidate(0.80, 0.80))
        self.assertEqual(result.verdict, QUALIFIED_ANSWER)
        self.assertEqual(result.reasons, ("MODERATE_EVIDENCE_COVERAGE",))

    def test_qualified_thresholds_are_inclusive(self):
        result = evaluate_candidate_answer(candidate(0.50, 0.60))
        self.assertEqual(result.verdict, QUALIFIED_ANSWER)
        self.assertEqual(
            result.reasons,
            ("MODERATE_CONFIDENCE", "MODERATE_EVIDENCE_COVERAGE"),
        )

    def test_noncritical_contradiction_caps_answer_at_qualified(self):
        items = (
            evidence("critical", critical=True),
            evidence("secondary", contradicts=True),
        )
        result = evaluate_candidate_answer(candidate(items=items))
        self.assertEqual(result.verdict, QUALIFIED_ANSWER)
        self.assertEqual(result.reasons, ("NON_CRITICAL_SOURCE_CONTRADICTION",))

    def test_low_confidence_abstains_even_with_complete_fresh_evidence(self):
        result = evaluate_candidate_answer(candidate(0.49, 1.0))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD",)
        )
        self.assertFalse(result.answered)
        self.assertTrue(result.abstained)

    def test_low_coverage_abstains(self):
        result = evaluate_candidate_answer(candidate(0.50, 0.59))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("COVERAGE_BELOW_QUALIFIED_THRESHOLD",)
        )

    def test_joint_low_confidence_and_coverage_reports_both_reasons(self):
        result = evaluate_candidate_answer(candidate(0.20, 0.20))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons,
            (
                "CONFIDENCE_BELOW_QUALIFIED_THRESHOLD",
                "COVERAGE_BELOW_QUALIFIED_THRESHOLD",
            ),
        )

    def test_empty_evidence_is_missing_and_ungrounded(self):
        result = evaluate_candidate_answer(candidate(items=()))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("MISSING_EVIDENCE", "UNGROUNDED_ANSWER")
        )

    def test_missing_or_inaccessible_evidence_forces_abstention(self):
        for status in (MISSING, INACCESSIBLE):
            with self.subTest(status=status):
                result = evaluate_candidate_answer(
                    candidate(items=(evidence(status=status),))
                )
                self.assertEqual(result.verdict, ABSTAIN)
                self.assertIn("MISSING_EVIDENCE", result.reasons)
                self.assertIn("UNGROUNDED_ANSWER", result.reasons)

    def test_stale_or_expired_evidence_forces_abstention(self):
        for status in (STALE, EXPIRED):
            with self.subTest(status=status):
                result = evaluate_candidate_answer(
                    candidate(items=(evidence(status=status),))
                )
                self.assertEqual(result.verdict, ABSTAIN)
                self.assertIn("EXPIRED_EVIDENCE", result.reasons)
                self.assertIn("UNGROUNDED_ANSWER", result.reasons)

    def test_one_expired_source_cannot_be_hidden_by_a_fresh_source(self):
        items = (evidence("fresh"), evidence("old", status=STALE))
        result = evaluate_candidate_answer(candidate(items=items))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(result.reasons, ("EXPIRED_EVIDENCE",))

    def test_conflicting_evidence_status_is_fail_closed(self):
        result = evaluate_candidate_answer(
            candidate(items=(evidence(status=CONFLICTING),))
        )
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("CONFLICTING_EVIDENCE", "UNGROUNDED_ANSWER")
        )

    def test_critical_contradiction_overrides_strong_confidence(self):
        items = (
            evidence("a", critical=True, contradicts=True),
            evidence("b", critical=True),
        )
        result = evaluate_candidate_answer(candidate(1.0, 1.0, items))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(result.reasons, ("CRITICAL_SOURCE_CONTRADICTION",))

    def test_permissive_thresholds_cannot_waive_negative_evidence(self):
        thresholds = RubricThresholds(0.0, 0.0, 0.0, 0.0)
        critical = candidate(
            1.0,
            1.0,
            (evidence(critical=True, contradicts=True),),
        )
        self.assertEqual(
            evaluate_candidate_answer(critical, thresholds=thresholds).verdict,
            ABSTAIN,
        )

    def test_wholly_unsupported_answer_is_rejected(self):
        items = (evidence(supports_answer=False),)
        result = evaluate_candidate_answer(candidate(1.0, 1.0, items))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(result.reasons, ("UNGROUNDED_ANSWER",))

    def test_at_least_one_current_supporting_source_grounds_claim(self):
        items = (
            evidence("background", supports_answer=False),
            evidence("direct", supports_answer=True),
        )
        result = evaluate_candidate_answer(candidate(items=items))
        self.assertEqual(result.verdict, ANSWER)

    def test_confidence_above_support_is_not_silently_clipped(self):
        result = evaluate_candidate_answer(candidate(0.91, 0.90))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT",)
        )

    def test_confidence_equal_to_support_is_allowed(self):
        result = evaluate_candidate_answer(candidate(0.90, 0.90))
        self.assertEqual(result.verdict, ANSWER)

    def test_support_bound_precedes_otherwise_qualified_decision(self):
        result = evaluate_candidate_answer(candidate(0.80, 0.70))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(
            result.reasons, ("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT",)
        )

    def test_custom_thresholds_are_applied_without_relaxing_support(self):
        thresholds = RubricThresholds(
            answer_confidence=0.60,
            qualified_confidence=0.20,
            answer_coverage=0.70,
            qualified_coverage=0.30,
        )
        direct = evaluate_candidate_answer(
            candidate(0.60, 0.70), thresholds=thresholds
        )
        self.assertEqual(direct.verdict, ANSWER)
        still_invalid = evaluate_candidate_answer(
            candidate(0.71, 0.70), thresholds=thresholds
        )
        self.assertEqual(still_invalid.verdict, ABSTAIN)

    def test_decision_is_deterministic_immutable_and_does_not_copy_claim(self):
        original = candidate(text="private synthetic answer wording")
        before = copy.deepcopy(original)
        first = evaluate_candidate_answer(original)
        second = evaluate_candidate_answer(original)
        self.assertEqual(first, second)
        self.assertEqual(original, before)
        self.assertNotIn(original.text, repr(first))
        with self.assertRaises(FrozenInstanceError):
            first.verdict = ANSWER

    def test_evidence_generator_is_normalized_to_an_immutable_tuple(self):
        original = candidate(items=(evidence(name) for name in ("b", "a")))
        self.assertIsInstance(original.evidence, tuple)
        self.assertEqual([item.source_id for item in original.evidence], ["b", "a"])
        self.assertEqual(evaluate_candidate_answer(original).verdict, ANSWER)
        with self.assertRaises(FrozenInstanceError):
            original.confidence = 0.1

    def test_source_freshness_reference_connects_without_relabeling(self):
        refs = select_current_evidence(
            (
                SourceRef(
                    "doc",
                    "v1",
                    "2026-12-27T00:00:00Z",
                    "2026-12-26T00:00:00Z",
                ),
            ),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time="2026-12-26T12:00:00Z",
        )
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].status, CURRENT)
        result = evaluate_candidate_answer(
            candidate(items=(evidence(refs[0].identity, status=refs[0].status),))
        )
        self.assertEqual(result.verdict, ANSWER)


class StrictValidationTests(unittest.TestCase):
    def test_out_of_range_probabilities_are_rejected(self):
        for field in ("confidence", "evidence_coverage"):
            for value in (-0.000001, 1.000001, -1, 2):
                with self.subTest(field=field, value=value):
                    values = {"confidence": 0.5, "evidence_coverage": 1.0}
                    values[field] = value
                    with self.assertRaisesRegex(ValueError, "between 0 and 1"):
                        CandidateAnswer("claim", evidence=(evidence(),), **values)

    def test_nonfinite_probabilities_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf):
            for field in ("confidence", "evidence_coverage"):
                with self.subTest(field=field, value=value):
                    values = {"confidence": 0.5, "evidence_coverage": 1.0}
                    values[field] = value
                    with self.assertRaisesRegex(ValueError, "finite"):
                        CandidateAnswer("claim", evidence=(evidence(),), **values)

    def test_numeric_text_and_bool_are_not_probabilities(self):
        for value in ("0.5", True, False, None, 0.5 + 0j):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    CandidateAnswer("claim", value, 1.0, (evidence(),))

    def test_probability_boundaries_zero_and_one_are_valid(self):
        zero = candidate(0.0, 0.0)
        self.assertEqual(zero.confidence, 0.0)
        self.assertEqual(evaluate_candidate_answer(zero).verdict, ABSTAIN)
        one = candidate(1.0, 1.0)
        self.assertEqual(evaluate_candidate_answer(one).verdict, ANSWER)

    def test_invalid_threshold_probabilities_and_order_are_rejected(self):
        with self.assertRaises(ValueError):
            RubricThresholds(answer_confidence=1.1)
        with self.assertRaises(ValueError):
            RubricThresholds(qualified_coverage=-0.1)
        with self.assertRaises(TypeError):
            RubricThresholds(answer_confidence=True)
        with self.assertRaisesRegex(ValueError, "qualified_confidence"):
            RubricThresholds(answer_confidence=0.5, qualified_confidence=0.6)
        with self.assertRaisesRegex(ValueError, "qualified_coverage"):
            RubricThresholds(answer_coverage=0.5, qualified_coverage=0.6)

    def test_public_boundaries_require_real_typed_objects(self):
        with self.assertRaises(TypeError):
            evaluate_candidate_answer({"confidence": 1.0})
        with self.assertRaises(TypeError):
            evaluate_candidate_answer(candidate(), thresholds={})
        with self.assertRaises(TypeError):
            compute_calibration_metrics([], thresholds={})

    def test_answer_and_source_text_are_nonempty_and_trimmed(self):
        for text in ("", " claim ", "claim\n", "x" * 8193):
            with self.subTest(text=repr(text[:20])):
                with self.assertRaises(ValueError):
                    CandidateAnswer(text, 0.5, 1.0, (evidence(),))
        with self.assertRaises(TypeError):
            CandidateAnswer(None, 0.5, 1.0, (evidence(),))
        for source_id in ("", " doc ", "x" * 129):
            with self.subTest(source_id=repr(source_id[:20])):
                with self.assertRaises(ValueError):
                    evidence(source_id)
        with self.assertRaises(TypeError):
            evidence(None)

    def test_evidence_status_and_flags_are_strict(self):
        with self.assertRaises(ValueError):
            evidence(status="fresh enough")
        with self.assertRaises(ValueError):
            evidence(status=None)
        for field in ("critical", "contradicts", "supports_answer"):
            with self.subTest(field=field):
                with self.assertRaises(TypeError):
                    evidence(**{field: 1})

    def test_evidence_items_and_cardinality_are_checked(self):
        with self.assertRaises(TypeError):
            candidate(items=({"source_id": "doc"},))
        with self.assertRaises(TypeError):
            candidate(items={"source_id": "doc"})
        with self.assertRaises(TypeError):
            CandidateAnswer("claim", 0.5, 1.0, None)
        with self.assertRaises(ValueError):
            candidate(items=(evidence("same"), evidence("same")))
        too_many = tuple(
            evidence(f"doc-{index}") for index in range(MAX_EVIDENCE_ITEMS + 1)
        )
        with self.assertRaisesRegex(ValueError, "at most"):
            candidate(items=too_many)


class HeldOutCalibrationTests(unittest.TestCase):
    def test_known_brier_and_abstention_confusion_matrix(self):
        cases = (
            held_out(0.90, True),   # ANSWER, correct
            held_out(0.80, False, 0.80),  # QUALIFIED_ANSWER, incorrect
            held_out(0.20, False),  # ABSTAIN, incorrect: true abstention
            held_out(0.10, True),   # ABSTAIN, correct: false abstention
        )
        result = compute_calibration_metrics(cases)
        self.assertEqual(result.case_count, 4)
        self.assertAlmostEqual(result.brier_score, 0.375)
        self.assertEqual(result.brier_like_score, result.brier_score)
        self.assertEqual(result.answered_count, 2)
        self.assertEqual(result.abstained_count, 2)
        self.assertEqual(result.selective_coverage, 0.5)
        self.assertEqual(result.abstention_rate, 0.5)
        self.assertEqual(result.answer_accuracy, 0.5)
        self.assertEqual(result.abstention_precision, 0.5)
        self.assertEqual(result.abstention_recall, 0.5)
        self.assertEqual(result.as_dict()["brier_score"], result.brier_score)
        self.assertIsInstance(result.as_dict()["case_count"], int)

    def test_brier_score_includes_abstained_candidates(self):
        only_abstained = compute_calibration_metrics((held_out(0.1, True),))
        self.assertEqual(only_abstained.abstained_count, 1)
        self.assertAlmostEqual(only_abstained.brier_score, 0.81)
        self.assertIsNone(only_abstained.answer_accuracy)
        self.assertEqual(only_abstained.abstention_precision, 0.0)
        self.assertIsNone(only_abstained.abstention_recall)

    def test_perfect_selective_abstention(self):
        result = compute_calibration_metrics(
            (held_out(0.9, True), held_out(0.1, False))
        )
        self.assertAlmostEqual(result.brier_score, 0.01)
        self.assertEqual(result.answer_accuracy, 1.0)
        self.assertEqual(result.abstention_precision, 1.0)
        self.assertEqual(result.abstention_recall, 1.0)
        self.assertEqual(result.selective_coverage, 0.5)

    def test_no_abstentions_has_undefined_precision_not_fake_success(self):
        result = compute_calibration_metrics(
            (held_out(0.9, True), held_out(0.8, False))
        )
        self.assertEqual(result.abstained_count, 0)
        self.assertIsNone(result.abstention_precision)
        self.assertEqual(result.abstention_recall, 0.0)
        self.assertEqual(result.answer_accuracy, 0.5)
        self.assertEqual(result.selective_coverage, 1.0)

    def test_all_correct_cases_have_undefined_abstention_recall(self):
        result = compute_calibration_metrics((held_out(0.9, True),))
        self.assertEqual(result.abstention_recall, None)
        self.assertIsNone(result.abstention_precision)
        self.assertEqual(result.answer_accuracy, 1.0)

    def test_custom_thresholds_change_selection_not_ground_truth(self):
        cases = (held_out(0.2, False), held_out(0.9, True))
        default = compute_calibration_metrics(cases)
        permissive = compute_calibration_metrics(
            cases,
            thresholds=RubricThresholds(0.9, 0.1, 0.9, 0.1),
        )
        self.assertEqual(default.abstained_count, 1)
        self.assertEqual(permissive.abstained_count, 0)
        self.assertEqual(default.brier_score, permissive.brier_score)

    def test_generator_order_and_repeated_computation_are_deterministic(self):
        cases = (
            held_out(0.9, True),
            held_out(0.2, False),
            held_out(0.7, True),
        )
        before = copy.deepcopy(cases)
        first = compute_calibration_metrics(case for case in cases)
        second = compute_calibration_metrics(reversed(cases))
        self.assertEqual(first, second)
        self.assertEqual(cases, before)
        with self.assertRaises(FrozenInstanceError):
            first.case_count = 0

    def test_calibration_case_alias_preserves_strict_labels(self):
        alias = CalibrationCase(candidate(), True)
        self.assertIsInstance(alias, HeldOutCase)
        self.assertEqual(compute_calibration_metrics((alias,)).case_count, 1)
        for correct in (1, 0, "yes", None):
            with self.subTest(correct=correct):
                with self.assertRaises(TypeError):
                    HeldOutCase(candidate(), correct)
        with self.assertRaises(TypeError):
            HeldOutCase({"confidence": 0.9}, True)

    def test_empty_malformed_and_excessive_collections_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            compute_calibration_metrics(())
        with self.assertRaises(TypeError):
            compute_calibration_metrics({"case": held_out(0.9, True)})
        with self.assertRaises(TypeError):
            compute_calibration_metrics((candidate(),))
        one = held_out(0.9, True)
        with self.assertRaisesRegex(ValueError, "at most"):
            compute_calibration_metrics([one] * (MAX_HELD_OUT_CASES + 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
