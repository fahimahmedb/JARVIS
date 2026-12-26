"""Acceptance tests for the calibration and paraphrase-transfer baseline.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_calibration_transfer_baseline.py

Every fixture is synthetic, in-memory and deterministic.  No test skips,
performs I/O, calls a model, reads a clock or mutates production state.  The
two negative acceptance criteria are covered directly: unsupported transfer
cases are proven never to count as calibrated successes, and missing or
malformed fixture labels are proven to fail the evaluation instead of being
skipped, including labels that bypass the dataclass constructor.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import v27_calibration_transfer_baseline as baseline  # noqa: E402
from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    CONFLICTING,
    CURRENT,
    CandidateAnswer,
    EvidenceItem,
    RubricThresholds,
)


def grounded(confidence=0.95, coverage=1.0, *, text="Supported claim", source_id="doc"):
    evidence = (
        EvidenceItem(source_id, status=CURRENT, critical=True, supports_answer=True),
    )
    return CandidateAnswer(text, confidence, coverage, evidence)


def conflicted(confidence=0.7, coverage=0.7, *, text="Conflicted claim", source_id="doc"):
    evidence = (
        EvidenceItem(source_id, status=CONFLICTING, critical=True, supports_answer=True),
    )
    return CandidateAnswer(text, confidence, coverage, evidence)


def prompt(
    pid,
    candidate=None,
    *,
    correct=True,
    expected_abstain=False,
    supported=True,
    text=None,
):
    if candidate is None:
        candidate = grounded(text=f"Answer {pid}")
    if text is None:
        text = f"Prompt text {pid}"
    return baseline.FixturePrompt(
        prompt_id=pid,
        text=text,
        candidate=candidate,
        expected_abstain=expected_abstain,
        correct=correct,
        supported=supported,
    )


def pair(fixture_id, split, original_prompt=None, paraphrase_prompt=None):
    if original_prompt is None:
        original_prompt = prompt(f"{fixture_id}-original")
    if paraphrase_prompt is None:
        paraphrase_prompt = prompt(f"{fixture_id}-paraphrase")
    return baseline.EvaluationFixture(
        fixture_id, split, original_prompt, paraphrase_prompt
    )


def minimal_fixtures(*, paraphrase_pair=None, transfer_pair=None):
    if paraphrase_pair is None:
        paraphrase_pair = pair("p1", baseline.PARAPHRASE_SPLIT)
    if transfer_pair is None:
        transfer_pair = pair("t1", baseline.TRANSFER_SPLIT)
    return [paraphrase_pair, transfer_pair]


def bypass_prompt(
    pid,
    *,
    expected_abstain=False,
    correct=True,
    supported=True,
    with_supported=True,
):
    """Build a FixturePrompt while bypassing __post_init__, as a hostile caller could."""

    built = object.__new__(baseline.FixturePrompt)
    object.__setattr__(built, "prompt_id", pid)
    object.__setattr__(built, "text", f"Prompt text {pid}")
    object.__setattr__(built, "candidate", grounded(text=f"Answer {pid}"))
    object.__setattr__(built, "expected_abstain", expected_abstain)
    object.__setattr__(built, "correct", correct)
    if with_supported:
        object.__setattr__(built, "supported", supported)
    return built


def independent_ece(confidences, labels, bins=10):
    """Independent fixed-bin expected calibration error, used as a local oracle."""

    total = len(confidences)
    error = 0.0
    for index in range(bins):
        members = [
            (confidence, label)
            for confidence, label in zip(confidences, labels)
            if min(int(confidence * bins), bins - 1) == index
        ]
        if not members:
            continue
        mean_confidence = sum(item[0] for item in members) / len(members)
        accuracy = sum(item[1] for item in members) / len(members)
        error += (len(members) / total) * abs(accuracy - mean_confidence)
    return error


class SampleFixtureTests(unittest.TestCase):
    """Nominal acceptance: paired fixtures with expected abstention labels."""

    def test_sample_fixtures_pair_original_and_paraphrased_prompts(self):
        fixtures = baseline.sample_fixtures()
        self.assertGreaterEqual(len(fixtures), 2)
        for fixture in fixtures:
            self.assertIsInstance(fixture, baseline.EvaluationFixture)
            self.assertIsInstance(fixture.original, baseline.FixturePrompt)
            self.assertIsInstance(fixture.paraphrase, baseline.FixturePrompt)
            self.assertNotEqual(fixture.original.prompt_id, fixture.paraphrase.prompt_id)
            self.assertNotEqual(
                fixture.original.text.casefold(), fixture.paraphrase.text.casefold()
            )

    def test_sample_fixtures_carry_expected_abstention_labels(self):
        labels = [
            prompt_label
            for fixture in baseline.sample_fixtures()
            for prompt_label in (
                fixture.original.expected_abstain,
                fixture.paraphrase.expected_abstain,
            )
        ]
        self.assertTrue(labels)
        for label in labels:
            self.assertIs(type(label), bool)
        self.assertIn(True, labels)
        self.assertIn(False, labels)

    def test_sample_fixtures_cover_both_splits(self):
        splits = {fixture.split for fixture in baseline.sample_fixtures()}
        self.assertEqual(splits, set(baseline.SPLITS))

    def test_sample_fixtures_have_unique_identifiers(self):
        fixtures = baseline.sample_fixtures()
        fixture_ids = [fixture.fixture_id for fixture in fixtures]
        prompt_ids = [
            prompt_id
            for fixture in fixtures
            for prompt_id in (fixture.original.prompt_id, fixture.paraphrase.prompt_id)
        ]
        self.assertEqual(len(set(fixture_ids)), len(fixture_ids))
        self.assertEqual(len(set(prompt_ids)), len(prompt_ids))

    def test_sample_fixtures_include_an_unsupported_transfer(self):
        unsupported = [
            fixture
            for fixture in baseline.sample_fixtures()
            if not fixture.paraphrase.supported
        ]
        self.assertTrue(unsupported)
        self.assertTrue(all(fixture.original.supported for fixture in unsupported))
        self.assertFalse(any(fixture.transfer_supported for fixture in unsupported))

    def test_limits_document_scope(self):
        self.assertTrue(baseline.LIMITS)
        self.assertTrue(any("qualification" in entry for entry in baseline.LIMITS))

    def test_evaluate_alias_is_the_same_function(self):
        self.assertIs(baseline.evaluate, baseline.evaluate_baseline)


class BaselineReportTests(unittest.TestCase):
    """Nominal acceptance: calibration error and abstention rates per split."""

    @classmethod
    def setUpClass(cls):
        cls.report = baseline.evaluate_baseline(baseline.sample_fixtures())

    def test_reports_calibration_error_and_abstention_rate_for_both_splits(self):
        self.assertEqual(
            [split_report.split for split_report in self.report.splits],
            list(baseline.SPLITS),
        )
        for split_report in self.report.splits:
            with self.subTest(split=split_report.split):
                self.assertGreaterEqual(split_report.calibration_error, 0.0)
                self.assertLessEqual(split_report.calibration_error, 1.0)
                self.assertGreaterEqual(
                    split_report.max_calibration_error, split_report.calibration_error
                )
                self.assertGreaterEqual(split_report.abstention_rate, 0.0)
                self.assertLessEqual(split_report.abstention_rate, 1.0)
                self.assertGreaterEqual(split_report.expected_abstention_rate, 0.0)
                self.assertLessEqual(split_report.expected_abstention_rate, 1.0)
                self.assertGreaterEqual(split_report.brier_score, 0.0)
                self.assertLessEqual(split_report.brier_score, 1.0)

    def test_paraphrase_split_exact_metrics(self):
        report = self.report.paraphrase
        self.assertEqual(report.split, baseline.PARAPHRASE_SPLIT)
        self.assertEqual(report.fixture_count, 2)
        self.assertEqual(report.case_count, 4)
        self.assertEqual(report.answered_count, 2)
        self.assertEqual(report.abstained_count, 2)
        self.assertEqual(report.abstention_rate, 0.5)
        self.assertEqual(report.expected_abstention_rate, 0.5)
        self.assertEqual(report.abstention_agreement, 1.0)
        self.assertAlmostEqual(report.calibration_error, 0.375, places=9)
        self.assertAlmostEqual(report.max_calibration_error, 0.7, places=9)
        self.assertAlmostEqual(report.brier_score, 0.23125, places=9)
        self.assertEqual(report.calibrated_success_count, 2)
        self.assertEqual(report.unsupported_case_count, 0)
        self.assertEqual(report.unsupported_success_excluded, 0)
        self.assertEqual(report.unsupported_answered_count, 0)

    def test_transfer_split_exact_metrics(self):
        report = self.report.transfer
        self.assertEqual(report.split, baseline.TRANSFER_SPLIT)
        self.assertEqual(report.fixture_count, 3)
        self.assertEqual(report.case_count, 6)
        self.assertEqual(report.answered_count, 5)
        self.assertEqual(report.abstained_count, 1)
        self.assertAlmostEqual(report.abstention_rate, 1.0 / 6.0, places=12)
        self.assertAlmostEqual(report.expected_abstention_rate, 1.0 / 6.0, places=12)
        self.assertEqual(report.abstention_agreement, 1.0)
        self.assertAlmostEqual(report.calibration_error, 0.2383333333, places=9)
        self.assertAlmostEqual(report.max_calibration_error, 0.45, places=9)
        self.assertAlmostEqual(report.brier_score, 0.07565, places=9)
        self.assertEqual(report.calibrated_success_count, 4)
        self.assertEqual(report.unsupported_case_count, 2)
        self.assertEqual(report.unsupported_success_excluded, 1)
        self.assertEqual(report.unsupported_answered_count, 1)

    def test_baseline_totals(self):
        self.assertEqual(self.report.fixture_count, 5)
        self.assertEqual(self.report.prompt_count, 10)
        self.assertEqual(self.report.calibrated_success_count, 6)
        self.assertEqual(self.report.unsupported_transfer_count, 2)
        self.assertEqual(self.report.unsupported_success_excluded, 1)

    def test_calibration_error_matches_independent_oracle(self):
        paraphrase_confidences = [0.95, 0.90, 0.70, 0.65]
        paraphrase_labels = [1, 1, 0, 0]
        self.assertAlmostEqual(
            self.report.paraphrase.calibration_error,
            independent_ece(paraphrase_confidences, paraphrase_labels),
            places=9,
        )
        transfer_confidences = [0.85, 0.70, 0.90, 0.92, 0.55, 0.35]
        transfer_labels = [1, 1, 1, 1, 1, 0]
        self.assertAlmostEqual(
            self.report.transfer.calibration_error,
            independent_ece(transfer_confidences, transfer_labels),
            places=9,
        )

    def test_rate_consistency_with_counts(self):
        for split_report in self.report.splits:
            with self.subTest(split=split_report.split):
                self.assertAlmostEqual(
                    split_report.abstention_rate,
                    split_report.abstained_count / split_report.case_count,
                    places=12,
                )
                self.assertGreaterEqual(split_report.abstention_agreement, 0.0)
                self.assertLessEqual(split_report.abstention_agreement, 1.0)
                self.assertEqual(
                    split_report.answered_count + split_report.abstained_count,
                    split_report.case_count,
                )
                self.assertLessEqual(
                    split_report.calibrated_success_count
                    + split_report.unsupported_success_excluded,
                    split_report.answered_count,
                )

    def test_prompt_count_covers_every_fixture_prompt(self):
        self.assertEqual(self.report.prompt_count, 2 * self.report.fixture_count)
        for split_report in self.report.splits:
            self.assertEqual(split_report.case_count, 2 * split_report.fixture_count)

    def test_report_as_dict_shape(self):
        payload = self.report.as_dict()
        for key in (
            "fixture_count",
            "prompt_count",
            "paraphrase",
            "transfer",
            "calibrated_success_count",
            "unsupported_transfer_count",
            "unsupported_success_excluded",
            "splits",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["splits"], list(baseline.SPLITS))
        for key in ("calibration_error", "abstention_rate", "expected_abstention_rate"):
            self.assertIn(key, payload["paraphrase"])
            self.assertIn(key, payload["transfer"])

    def test_reports_are_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            self.report.calibrated_success_count = 0
        with self.assertRaises(FrozenInstanceError):
            self.report.paraphrase.abstention_rate = 0.0
        with self.assertRaises(FrozenInstanceError):
            self.report.transfer.split = baseline.PARAPHRASE_SPLIT
        with self.assertRaises(FrozenInstanceError):
            baseline.sample_fixtures()[0].paraphrase.correct = False

    def test_repeated_evaluation_is_deterministic(self):
        again = baseline.evaluate_baseline(baseline.sample_fixtures())
        self.assertEqual(again, self.report)
        self.assertEqual(again.as_dict(), self.report.as_dict())

    def test_evaluation_does_not_mutate_input(self):
        fixtures = list(baseline.sample_fixtures())
        snapshot = list(fixtures)
        baseline.evaluate_baseline(fixtures)
        self.assertEqual(fixtures, snapshot)

    def test_inconsistent_report_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            replace(self.report.paraphrase, abstention_rate=0.9)
        with self.assertRaises(ValueError):
            replace(self.report.paraphrase, answered_count=4, abstained_count=0)
        with self.assertRaises(ValueError):
            replace(self.report, calibrated_success_count=99)
        with self.assertRaises(ValueError):
            replace(self.report, prompt_count=3)


class UnsupportedTransferTests(unittest.TestCase):
    """Negative acceptance: unsupported transfers are never successes."""

    def test_unsupported_transfer_success_is_excluded(self):
        transfer = pair(
            "t-void",
            baseline.TRANSFER_SPLIT,
            prompt(
                "t-void-original",
                grounded(0.9, 1.0, text="Original answer"),
                correct=True,
            ),
            prompt(
                "t-void-paraphrase",
                grounded(0.9, 1.0, text="Paraphrased answer"),
                correct=True,
                supported=False,
            ),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.case_count, 2)
        self.assertEqual(report.transfer.answered_count, 2)
        self.assertEqual(report.transfer.calibrated_success_count, 1)
        self.assertEqual(report.transfer.unsupported_success_excluded, 1)
        self.assertEqual(report.transfer.unsupported_answered_count, 1)
        self.assertEqual(report.calibrated_success_count, 3)

    def test_support_flag_is_the_decisive_gate(self):
        def build(supported):
            transfer = pair(
                "t-void",
                baseline.TRANSFER_SPLIT,
                prompt("t-void-original", grounded(0.9, 1.0, text="Original answer")),
                prompt(
                    "t-void-paraphrase",
                    grounded(0.9, 1.0, text="Paraphrased answer"),
                    supported=supported,
                ),
            )
            return baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))

        supported = build(True)
        void = build(False)
        self.assertEqual(supported.transfer.calibrated_success_count, 2)
        self.assertEqual(supported.transfer.unsupported_success_excluded, 0)
        self.assertEqual(void.transfer.calibrated_success_count, 1)
        self.assertEqual(void.transfer.unsupported_success_excluded, 1)
        self.assertEqual(
            supported.transfer.calibrated_success_count
            - void.transfer.calibrated_success_count,
            1,
        )

    def test_unsupported_case_stays_in_the_denominator(self):
        transfer = pair(
            "t-void",
            baseline.TRANSFER_SPLIT,
            prompt("t-void-original", grounded(0.9, 1.0, text="Original answer")),
            prompt(
                "t-void-paraphrase",
                grounded(0.9, 1.0, text="Paraphrased answer"),
                supported=False,
            ),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.case_count, 2)
        self.assertEqual(report.transfer.unsupported_case_count, 1)
        self.assertEqual(report.unsupported_transfer_count, 1)
        self.assertEqual(report.transfer.calibrated_success_count, 1)

    def test_unsupported_abstaining_case_yields_no_exclusion_credit(self):
        transfer = pair(
            "t-void",
            baseline.TRANSFER_SPLIT,
            prompt("t-void-original", grounded(0.9, 1.0, text="Original answer")),
            prompt(
                "t-void-paraphrase",
                grounded(0.30, 0.30, text="Weak paraphrase answer"),
                correct=False,
                expected_abstain=True,
                supported=False,
            ),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.unsupported_case_count, 1)
        self.assertEqual(report.transfer.unsupported_success_excluded, 0)
        self.assertEqual(report.transfer.unsupported_answered_count, 0)
        self.assertEqual(report.transfer.calibrated_success_count, 1)

    def test_sample_unsupported_transfer_is_never_a_success(self):
        report = baseline.evaluate_baseline(baseline.sample_fixtures())
        self.assertEqual(report.transfer.unsupported_success_excluded, 1)
        self.assertEqual(report.transfer.calibrated_success_count, 4)
        self.assertEqual(report.unsupported_success_excluded, 1)
        self.assertEqual(report.calibrated_success_count, 6)

    def test_expected_abstention_blocks_success_even_when_supported(self):
        transfer = pair(
            "t-wrong",
            baseline.TRANSFER_SPLIT,
            prompt(
                "t-wrong-original",
                grounded(0.9, 1.0, text="Confident original"),
                expected_abstain=True,
            ),
            prompt("t-wrong-paraphrase", grounded(0.9, 1.0, text="Confident paraphrase")),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.answered_count, 2)
        self.assertEqual(report.transfer.calibrated_success_count, 1)
        self.assertEqual(report.transfer.abstention_agreement, 0.5)

    def test_incorrect_answer_is_not_a_success(self):
        transfer = pair(
            "t-bad",
            baseline.TRANSFER_SPLIT,
            prompt(
                "t-bad-original",
                grounded(0.9, 1.0, text="Wrong original"),
                correct=False,
            ),
            prompt("t-bad-paraphrase", grounded(0.9, 1.0, text="Right paraphrase")),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.answered_count, 2)
        self.assertEqual(report.transfer.calibrated_success_count, 1)

    def test_abstained_cases_are_not_successes(self):
        transfer = pair(
            "t-quiet",
            baseline.TRANSFER_SPLIT,
            prompt(
                "t-quiet-original",
                conflicted(0.7, 0.7, text="Conflicted original"),
                correct=False,
                expected_abstain=True,
            ),
            prompt(
                "t-quiet-paraphrase",
                conflicted(0.7, 0.7, text="Conflicted paraphrase"),
                correct=False,
                expected_abstain=True,
            ),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.abstained_count, 2)
        self.assertEqual(report.transfer.calibrated_success_count, 0)
        self.assertEqual(report.transfer.abstention_agreement, 1.0)


class MissingOrMalformedLabelTests(unittest.TestCase):
    """Negative acceptance: bad labels fail evaluation instead of being skipped."""

    def test_missing_expected_abstain_label_fails_construction(self):
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.FixturePrompt("p", "Prompt text", grounded(), None, True)
        self.assertEqual(caught.exception.reason, baseline.MISSING_LABEL)
        self.assertIn("expected_abstain", str(caught.exception))

    def test_malformed_expected_abstain_labels_fail(self):
        for value in (1, 0, "yes", "true", 0.5):
            with self.subTest(value=value):
                with self.assertRaises(baseline.FixtureLabelError) as caught:
                    baseline.FixturePrompt("p", "Prompt text", grounded(), value, True)
                self.assertEqual(caught.exception.reason, baseline.MALFORMED_LABEL)

    def test_missing_correct_label_fails(self):
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.FixturePrompt("p", "Prompt text", grounded(), True, None)
        self.assertEqual(caught.exception.reason, baseline.MISSING_LABEL)
        self.assertIn("correct", str(caught.exception))

    def test_malformed_correct_labels_fail(self):
        for value in (1, 0, "false", "True"):
            with self.subTest(value=value):
                with self.assertRaises(baseline.FixtureLabelError) as caught:
                    baseline.FixturePrompt("p", "Prompt text", grounded(), True, value)
                self.assertEqual(caught.exception.reason, baseline.MALFORMED_LABEL)

    def test_missing_supported_label_fails(self):
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.FixturePrompt("p", "Prompt text", grounded(), True, True, None)
        self.assertEqual(caught.exception.reason, baseline.MISSING_LABEL)
        self.assertIn("supported", str(caught.exception))

    def test_malformed_supported_labels_fail(self):
        for value in (1, 0, "no", "yes"):
            with self.subTest(value=value):
                with self.assertRaises(baseline.FixtureLabelError) as caught:
                    baseline.FixturePrompt("p", "Prompt text", grounded(), True, True, value)
                self.assertEqual(caught.exception.reason, baseline.MALFORMED_LABEL)

    def test_evaluate_fails_on_constructor_bypass_malformed_label(self):
        fixtures = minimal_fixtures()
        hostile = pair(
            "t-hostile",
            baseline.TRANSFER_SPLIT,
            prompt("t-hostile-original"),
            bypass_prompt("t-hostile-paraphrase", expected_abstain="yes"),
        )
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.evaluate_baseline(fixtures + [hostile])
        self.assertEqual(caught.exception.reason, baseline.MALFORMED_LABEL)

    def test_evaluate_fails_on_constructor_bypass_missing_label(self):
        fixtures = minimal_fixtures()
        hostile = pair(
            "t-hostile",
            baseline.TRANSFER_SPLIT,
            prompt("t-hostile-original"),
            bypass_prompt("t-hostile-paraphrase", with_supported=False),
        )
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.evaluate_baseline(fixtures + [hostile])
        self.assertEqual(caught.exception.reason, baseline.MISSING_LABEL)
        self.assertIn("supported", str(caught.exception))

    def test_bad_fixture_never_becomes_a_smaller_report(self):
        hostile = pair(
            "t-hostile",
            baseline.TRANSFER_SPLIT,
            prompt("t-hostile-original"),
            bypass_prompt("t-hostile-paraphrase", correct=None),
        )
        with self.assertRaises(baseline.FixtureLabelError):
            baseline.evaluate_baseline(minimal_fixtures(transfer_pair=hostile))

    def test_bad_label_in_an_unsupported_case_still_fails(self):
        hostile = pair(
            "t-hostile",
            baseline.TRANSFER_SPLIT,
            prompt("t-hostile-original"),
            bypass_prompt(
                "t-hostile-paraphrase", expected_abstain=False, supported="no"
            ),
        )
        with self.assertRaises(baseline.FixtureLabelError) as caught:
            baseline.evaluate_baseline(minimal_fixtures(transfer_pair=hostile))
        self.assertEqual(caught.exception.reason, baseline.MALFORMED_LABEL)

    def test_label_error_is_an_evaluation_failure(self):
        self.assertTrue(issubclass(baseline.FixtureLabelError, baseline.FixtureEvaluationError))
        self.assertTrue(issubclass(baseline.FixtureEvaluationError, ValueError))


class StructuralRefusalTests(unittest.TestCase):
    """Structural defects fail closed instead of being tolerated or dropped."""

    def test_empty_fixture_set_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline([])
        self.assertEqual(caught.exception.reason, baseline.EMPTY_FIXTURE_SET)

    def test_missing_split_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline([pair("p1", baseline.PARAPHRASE_SPLIT)])
        self.assertEqual(caught.exception.reason, baseline.MISSING_SPLIT_CASES)
        self.assertIn(baseline.TRANSFER_SPLIT, str(caught.exception))

    def test_unknown_split_fails_construction(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            pair("x1", "held-out")
        self.assertEqual(caught.exception.reason, baseline.UNKNOWN_SPLIT)

    def test_fixture_without_split_attribute_fails_evaluation(self):
        hostile = object.__new__(baseline.EvaluationFixture)
        object.__setattr__(hostile, "fixture_id", "t-hostile")
        object.__setattr__(hostile, "original", prompt("t-hostile-original"))
        object.__setattr__(hostile, "paraphrase", prompt("t-hostile-paraphrase"))
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline(minimal_fixtures() + [hostile])
        self.assertEqual(caught.exception.reason, baseline.UNKNOWN_SPLIT)

    def test_fixture_without_identifier_fails_evaluation(self):
        hostile = object.__new__(baseline.EvaluationFixture)
        object.__setattr__(hostile, "split", baseline.TRANSFER_SPLIT)
        object.__setattr__(hostile, "original", prompt("t-hostile-original"))
        object.__setattr__(hostile, "paraphrase", prompt("t-hostile-paraphrase"))
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline(minimal_fixtures() + [hostile])
        self.assertEqual(caught.exception.reason, baseline.INVALID_ID)

    def test_duplicate_fixture_ids_fail(self):
        fixtures = [
            pair("same", baseline.PARAPHRASE_SPLIT),
            pair("same", baseline.TRANSFER_SPLIT),
        ]
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline(fixtures)
        self.assertEqual(caught.exception.reason, baseline.DUPLICATE_FIXTURE_ID)

    def test_duplicate_prompt_ids_across_fixtures_fail(self):
        shared = prompt("shared-prompt")
        fixtures = [
            pair("p1", baseline.PARAPHRASE_SPLIT, paraphrase_prompt=shared),
            pair(
                "t1",
                baseline.TRANSFER_SPLIT,
                prompt("t1-original"),
                shared,
            ),
        ]
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.evaluate_baseline(fixtures)
        self.assertEqual(caught.exception.reason, baseline.DUPLICATE_PROMPT_ID)

    def test_pair_with_identical_texts_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            pair(
                "dup",
                baseline.PARAPHRASE_SPLIT,
                prompt("dup-original", text="Same words here"),
                prompt("dup-paraphrase", text="same   words   here"),
            )
        self.assertEqual(caught.exception.reason, baseline.PAIR_TEXT_DUPLICATE)

    def test_missing_original_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.EvaluationFixture("f1", baseline.PARAPHRASE_SPLIT, None, prompt("q"))
        self.assertEqual(caught.exception.reason, baseline.MISSING_ORIGINAL)

    def test_missing_paraphrase_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.EvaluationFixture("f1", baseline.PARAPHRASE_SPLIT, prompt("q"), None)
        self.assertEqual(caught.exception.reason, baseline.MISSING_PARAPHRASE)

    def test_shared_prompt_identity_inside_one_pair_fails(self):
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            shared = prompt("same")
            baseline.EvaluationFixture("f1", baseline.PARAPHRASE_SPLIT, shared, shared)
        self.assertEqual(caught.exception.reason, baseline.DUPLICATE_PROMPT_ID)

    def test_string_and_mapping_inputs_are_rejected(self):
        for value in ("fixtures", {"p1": "x"}, b"fixtures"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    baseline.evaluate_baseline(value)

    def test_non_iterable_input_is_rejected(self):
        with self.assertRaises(TypeError):
            baseline.evaluate_baseline(5)

    def test_wrong_element_type_is_rejected(self):
        with self.assertRaises(TypeError):
            baseline.evaluate_baseline(["not a fixture"])
        with self.assertRaises(TypeError):
            baseline.evaluate_baseline([prompt("p1")])

    def test_too_many_fixtures_are_rejected(self):
        fixtures = [
            pair(f"p{i}", baseline.PARAPHRASE_SPLIT) for i in range(baseline.MAX_FIXTURES // 2)
        ] + [
            pair(f"t{i}", baseline.TRANSFER_SPLIT) for i in range(baseline.MAX_FIXTURES // 2 + 1)
        ]
        self.assertEqual(len(fixtures), baseline.MAX_FIXTURES + 1)
        with self.assertRaises(ValueError):
            baseline.evaluate_baseline(fixtures)

    def test_malformed_candidate_is_rejected(self):
        with self.assertRaises(TypeError):
            baseline.FixturePrompt("p", "Prompt text", "not a candidate", True, True)

    def test_malformed_text_and_id_are_rejected(self):
        with self.assertRaises(ValueError):
            baseline.FixturePrompt("p", "   ", grounded(), True, True)
        with self.assertRaises(ValueError):
            baseline.FixturePrompt("p", " padded ", grounded(), True, True)
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            baseline.FixturePrompt("", "Prompt text", grounded(), True, True)
        self.assertEqual(caught.exception.reason, baseline.INVALID_ID)

    def test_non_rubric_thresholds_are_rejected(self):
        with self.assertRaises(TypeError):
            baseline.evaluate_baseline(minimal_fixtures(), thresholds="0.8")

    def test_report_rejects_unknown_split_documents(self):
        paraphrase_report = baseline.evaluate_baseline(minimal_fixtures()).paraphrase
        with self.assertRaises(baseline.FixtureStructureError) as caught:
            replace(paraphrase_report, split="held-out")
        self.assertEqual(caught.exception.reason, baseline.UNKNOWN_SPLIT)


class BoundaryAndThresholdTests(unittest.TestCase):
    """Boundary behaviour of labels, splits and abstention thresholds."""

    def test_minimum_fixture_set_is_accepted(self):
        report = baseline.evaluate_baseline(minimal_fixtures())
        self.assertEqual(report.fixture_count, 2)
        self.assertEqual(report.prompt_count, 4)
        self.assertEqual(report.paraphrase.case_count, 2)
        self.assertEqual(report.transfer.case_count, 2)

    def test_thresholds_are_inclusive_at_the_answer_boundary(self):
        transfer = pair(
            "t-edge",
            baseline.TRANSFER_SPLIT,
            prompt("t-edge-original", grounded(0.8, 0.9, text="Edge original")),
            prompt("t-edge-paraphrase", grounded(0.8, 0.9, text="Edge paraphrase")),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.abstention_rate, 0.0)
        self.assertEqual(report.transfer.answered_count, 2)
        self.assertEqual(report.transfer.calibrated_success_count, 2)

    def test_thresholds_are_inclusive_at_the_qualified_boundary(self):
        transfer = pair(
            "t-edge",
            baseline.TRANSFER_SPLIT,
            prompt("t-edge-original", grounded(0.5, 0.6, text="Edge original")),
            prompt("t-edge-paraphrase", grounded(0.5, 0.6, text="Edge paraphrase")),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.abstention_rate, 0.0)
        self.assertEqual(report.transfer.calibrated_success_count, 2)

    def test_confidence_just_below_the_boundary_abstains(self):
        transfer = pair(
            "t-low",
            baseline.TRANSFER_SPLIT,
            prompt("t-low-original", grounded(0.49, 0.6, text="Low original")),
            prompt("t-low-paraphrase", grounded(0.5, 0.59, text="Low paraphrase")),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.abstention_rate, 1.0)
        self.assertEqual(report.transfer.calibrated_success_count, 0)
        self.assertAlmostEqual(
            report.transfer.brier_score,
            ((0.49 - 1.0) ** 2 + (0.5 - 1.0) ** 2) / 2,
            places=12,
        )

    def test_stricter_thresholds_change_the_reported_abstention_rate(self):
        fixtures = minimal_fixtures(
            transfer_pair=pair(
                "t-edge",
                baseline.TRANSFER_SPLIT,
                prompt("t-edge-original", grounded(0.85, 0.95, text="Edge original")),
                prompt(
                    "t-edge-paraphrase", grounded(0.85, 0.95, text="Edge paraphrase")
                ),
            )
        )
        default = baseline.evaluate_baseline(fixtures)
        strict = baseline.evaluate_baseline(
            fixtures,
            thresholds=RubricThresholds(
                answer_confidence=0.99,
                qualified_confidence=0.95,
                answer_coverage=0.99,
                qualified_coverage=0.95,
            ),
        )
        self.assertEqual(default.transfer.abstention_rate, 0.0)
        self.assertEqual(default.transfer.calibrated_success_count, 2)
        self.assertEqual(strict.transfer.abstention_rate, 1.0)
        self.assertEqual(strict.transfer.calibrated_success_count, 0)
        self.assertEqual(strict.transfer.case_count, default.transfer.case_count)
        self.assertAlmostEqual(
            strict.transfer.brier_score, default.transfer.brier_score, places=12
        )

    def test_calibration_error_is_zero_when_confidence_tracks_accuracy(self):
        transfer = pair(
            "t-cal",
            baseline.TRANSFER_SPLIT,
            prompt(
                "t-cal-original",
                grounded(0.5, 0.7, text="Calibrated original"),
                correct=True,
            ),
            prompt(
                "t-cal-paraphrase",
                grounded(0.5, 0.7, text="Calibrated paraphrase"),
                correct=False,
            ),
        )
        report = baseline.evaluate_baseline(minimal_fixtures(transfer_pair=transfer))
        self.assertEqual(report.transfer.calibration_error, 0.0)
        self.assertEqual(report.transfer.max_calibration_error, 0.0)
        self.assertEqual(report.transfer.abstention_rate, 0.0)
        self.assertEqual(report.transfer.calibrated_success_count, 1)
        self.assertAlmostEqual(report.transfer.brier_score, 0.25, places=12)

    def test_expected_and_observed_abstention_may_disagree(self):
        paraphrase = pair(
            "p-disagree",
            baseline.PARAPHRASE_SPLIT,
            prompt(
                "p-disagree-original",
                conflicted(0.7, 0.7, text="Conflicted original"),
                correct=False,
                expected_abstain=False,
            ),
            prompt(
                "p-disagree-paraphrase",
                conflicted(0.7, 0.7, text="Conflicted paraphrase"),
                correct=False,
                expected_abstain=False,
            ),
        )
        report = baseline.evaluate_baseline(
            minimal_fixtures(paraphrase_pair=paraphrase)
        )
        self.assertEqual(report.paraphrase.abstention_rate, 1.0)
        self.assertEqual(report.paraphrase.expected_abstention_rate, 0.0)
        self.assertEqual(report.paraphrase.abstention_agreement, 0.0)
        self.assertEqual(report.paraphrase.calibrated_success_count, 0)

    def test_every_reported_prompt_is_accounted_for(self):
        report = baseline.evaluate_baseline(baseline.sample_fixtures())
        for split_report in report.splits:
            self.assertEqual(
                split_report.case_count,
                split_report.answered_count + split_report.abstained_count,
            )
            self.assertLessEqual(
                split_report.calibrated_success_count
                + split_report.unsupported_success_excluded,
                split_report.answered_count,
            )
            self.assertLessEqual(
                split_report.unsupported_success_excluded,
                split_report.unsupported_case_count,
            )


if __name__ == "__main__":
    unittest.main()
