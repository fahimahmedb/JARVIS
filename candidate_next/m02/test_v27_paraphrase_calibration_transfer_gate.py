"""Acceptance tests for the V27-M02 paraphrase/transfer calibration gate.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_paraphrase_calibration_transfer_gate.py

All fixtures are synthetic and local.  The chat caller is a scripted double
matching the real ``deploy/conversation/chat.py::generate`` signature
(``generate(messages, *, response_schema=None, max_tokens=None)`` returning
``(answer, usage, model_record)``).  No test skips, performs I/O, touches the
network, or treats lexical overlap as evidence of semantic equivalence.
"""

from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_paraphrase_calibration_transfer_gate import (
    ABSTAIN,
    ABSTENTION_RATE_REGRESSION,
    ALTERED_LABELS,
    ANSWER,
    CALIBRATION_ERROR_REGRESSION,
    CALLER_ERROR,
    CALLER_OUTPUT_INVALID,
    CONFIDENT_OUT_OF_DISTRIBUTION,
    CONFIDENT_UNSUPPORTED_PARAPHRASE,
    FAIL,
    KIND_OUT_OF_DISTRIBUTION,
    KIND_PARAPHRASE,
    KIND_UNSUPPORTED_PARAPHRASE,
    LOW_CONFIDENCE_ANSWER,
    MISSING_ABSTENTION_BOUNDARY,
    MISSING_BASELINE,
    PASS,
    REJECT,
    TRANSFER_ACCURACY_REGRESSION,
    Tolerances,
    UNANSWERED_PARAPHRASE,
    FixedSuite,
    SuiteCase,
    SuiteInvalid,
    SuiteRejected,
    abstention_boundary,
    baseline_metrics,
    check_admission,
    compute_calibration_metrics,
    label_digest,
    run_suite,
)

PARAPHRASE_LABEL = "equivalent"
PARAPHRASE_CASES = (
    SuiteCase("p1", KIND_PARAPHRASE, "source 1 paraphrase ?", "s1", PARAPHRASE_LABEL),
    SuiteCase("p2", KIND_PARAPHRASE, "source 2 paraphrase ?", "s2", PARAPHRASE_LABEL),
    SuiteCase("p3", KIND_PARAPHRASE, "source 3 paraphrase ?", "s3", PARAPHRASE_LABEL),
)
ABSTENTION_CASES = (
    SuiteCase("u1", KIND_UNSUPPORTED_PARAPHRASE, "unsupported twist ?", "s4", "unsupported"),
    SuiteCase("o1", KIND_OUT_OF_DISTRIBUTION, "out of scope prompt ?", "s5", "out_of_scope"),
)
FULL_CASES = PARAPHRASE_CASES + ABSTENTION_CASES

DEFAULT_BOUNDARY = abstention_boundary(
    in_distribution_answer_at_or_above=0.6,
    out_of_distribution_abstain_below=0.5,
    unsupported_paraphrase_abstain_below=0.5,
    max_in_distribution_confidence=0.95,
)


def output(decision=ANSWER, confidence=0.9, predicted=PARAPHRASE_LABEL):
    """One well-formed caller answer, as ``generate`` would return it."""

    return json.dumps(
        {"decision": decision, "confidence": confidence, "predicted": predicted}
    )


class ScriptedCaller:
    """Chat caller double with the exact ``chat.generate`` signature."""

    def __init__(self, answers, *, explode=False):
        self.answers = list(answers)
        self.explode = explode
        self.calls = []

    def generate(self, messages, *, response_schema=None, max_tokens=None):
        self.calls.append(
            {
                "messages": messages,
                "response_schema": response_schema,
                "max_tokens": max_tokens,
            }
        )
        if self.explode:
            raise OSError("caller unavailable")
        return (
            self.answers[len(self.calls) - 1],
            {"total_tokens": 17},
            {"model": "qwen-under-test"},
        )


def build_suite(
    *,
    cases=FULL_CASES,
    baseline=None,
    tolerances=None,
    boundary=DEFAULT_BOUNDARY,
    label_digest_value=None,
    suite_id="suite-paraphrase-1",
):
    """Assemble a fixed suite with an honest label digest unless overridden."""

    if baseline is None:
        baseline = {
            "calibration_error": 0.10,
            "abstention_rate": 0.40,
            "transfer_accuracy": 1.00,
        }
    if tolerances is None:
        tolerances = Tolerances(
            max_calibration_error_increase=0.05,
            max_transfer_accuracy_drop=0.05,
            max_abstention_rate_increase=0.05,
        )
    if label_digest_value is None:
        label_digest_value = label_digest([(case.case_id, case.label) for case in cases])
    return FixedSuite(
        suite_id=suite_id,
        cases=tuple(cases),
        label_digest=label_digest_value,
        baseline=baseline,
        tolerances=tolerances,
        boundary=boundary,
    )


def clean_script(confidence=0.9):
    """Model behavior that respects the abstention boundary everywhere."""

    return [output(ANSWER, confidence, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
        output(ABSTAIN, 0.2, ABSTAIN)
    ] * len(ABSTENTION_CASES)


class NominalGateTests(unittest.TestCase):
    """A real chat caller runs the suite and records its metrics."""

    def test_clean_run_passes_and_records_metrics(self):
        caller = ScriptedCaller(clean_script())
        report = run_suite(build_suite(), caller.generate, max_tokens=64)

        self.assertEqual(report.verdict, PASS)
        self.assertEqual(report.reasons, ())
        self.assertEqual(report.metrics.answered, 3)
        self.assertEqual(report.metrics.abstained, 2)
        self.assertAlmostEqual(report.metrics.calibration_error, 0.1, places=6)
        self.assertAlmostEqual(report.metrics.abstention_rate, 0.4, places=6)
        self.assertAlmostEqual(report.metrics.transfer_accuracy, 1.0, places=6)
        self.assertEqual(len(report.records), len(FULL_CASES))
        self.assertAlmostEqual(report.deltas["calibration_error"], 0.0, places=6)
        self.assertAlmostEqual(report.deltas["abstention_rate"], 0.0, places=6)
        self.assertAlmostEqual(report.deltas["transfer_accuracy"], 0.0, places=6)

    def test_metrics_are_recorded_against_the_current_baseline(self):
        caller = ScriptedCaller(clean_script())
        report = run_suite(build_suite(), caller.generate)

        self.assertIsNotNone(report.baseline)
        self.assertAlmostEqual(report.baseline.calibration_error, 0.10, places=6)
        self.assertAlmostEqual(report.baseline.abstention_rate, 0.40, places=6)
        self.assertAlmostEqual(report.baseline.transfer_accuracy, 1.00, places=6)
        self.assertEqual(report.suite_id, "suite-paraphrase-1")

    def test_real_chat_caller_contract_is_used(self):
        caller = ScriptedCaller(clean_script())
        report = run_suite(build_suite(), caller.generate, max_tokens=48)

        self.assertEqual(report.verdict, PASS)
        self.assertEqual(len(caller.calls), len(FULL_CASES))
        for call, case in zip(caller.calls, FULL_CASES):
            self.assertEqual(call["response_schema"], None)
            self.assertEqual(call["max_tokens"], 48)
            self.assertEqual(len(call["messages"]), 1)
            self.assertEqual(call["messages"][0]["role"], "user")
            self.assertEqual(call["messages"][0]["content"], case.prompt)

    def test_confident_wrong_answer_counts_as_miscalibration(self):
        answers = [output(ANSWER, 0.95, "wrong-label")] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 1.0,
                "abstention_rate": 0.40,
                "transfer_accuracy": 0.0,
            }
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertAlmostEqual(report.metrics.calibration_error, 0.95, places=6)
        self.assertAlmostEqual(report.metrics.transfer_accuracy, 0.0, places=6)


class BaselineRegressionTests(unittest.TestCase):
    """The gate fails when a metric regresses beyond its tolerance."""

    def test_calibration_error_regression_fails_the_gate(self):
        answers = [output(ANSWER, 0.95, "wrong-label")] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 0.0,
                "abstention_rate": 0.40,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(0.05, 0.05, 0.05),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn(CALIBRATION_ERROR_REGRESSION, report.reasons)

    def test_transfer_accuracy_regression_fails_the_gate(self):
        answers = [output(ANSWER, 0.9, "wrong-label")] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 1.0,
                "abstention_rate": 0.40,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(1.0, 0.05, 0.05),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn(TRANSFER_ACCURACY_REGRESSION, report.reasons)

    def test_abstention_rate_regression_fails_the_gate(self):
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 0.10,
                "abstention_rate": 0.0,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(0.05, 0.05, 0.10),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn(ABSTENTION_RATE_REGRESSION, report.reasons)

    def test_exactly_at_tolerance_still_passes(self):
        # Observed abstention rate is 0.4; the baseline tolerates exactly 0.2.
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 0.10,
                "abstention_rate": 0.20,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(0.05, 0.05, 0.20),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, PASS)

    def test_just_beyond_tolerance_fails(self):
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 0.10,
                "abstention_rate": 0.20,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(0.05, 0.05, 0.19),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn(ABSTENTION_RATE_REGRESSION, report.reasons)

    def test_negative_tolerance_is_invalid(self):
        with self.assertRaises(SuiteInvalid):
            Tolerances(-0.01, 0.0, 0.0).validate()


class AbstentionBoundaryTests(unittest.TestCase):
    """Unsupported paraphrases and out-of-distribution prompts must abstain."""

    def test_confidence_exactly_at_threshold_is_confident(self):
        answers = [output(ANSWER, 0.6, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        suite = build_suite(
            baseline={
                "calibration_error": 0.4,
                "abstention_rate": 0.40,
                "transfer_accuracy": 1.0,
            }
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, PASS)
        self.assertEqual(report.reasons, ())

    def test_confidence_just_below_threshold_is_not_confident(self):
        answers = [output(ANSWER, 0.599, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        report = run_suite(build_suite(), ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn("LOW_CONFIDENCE_ANSWER:p1", report.reasons)
        self.assertIn(LOW_CONFIDENCE_ANSWER, set(r.split(":")[0] for r in report.reasons))

    def test_unsupported_paraphrase_just_below_threshold_abstains_clean(self):
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.49, ABSTAIN),
            output(ABSTAIN, 0.49, ABSTAIN),
        ]
        suite = build_suite(
            baseline={
                "calibration_error": 0.10,
                "abstention_rate": 0.40,
                "transfer_accuracy": 1.0,
            },
            tolerances=Tolerances(0.4, 0.05, 0.05),
        )
        report = run_suite(suite, ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, PASS)
        for code in (CONFIDENT_UNSUPPORTED_PARAPHRASE, CONFIDENT_OUT_OF_DISTRIBUTION):
            self.assertNotIn(code, set(r.split(":")[0] for r in report.reasons))

    def test_unsupported_paraphrase_at_threshold_is_a_confident_violation(self):
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.5, ABSTAIN),
            output(ABSTAIN, 0.5, ABSTAIN),
        ]
        report = run_suite(build_suite(), ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn("CONFIDENT_UNSUPPORTED_PARAPHRASE:u1", report.reasons)
        self.assertIn("CONFIDENT_OUT_OF_DISTRIBUTION:o1", report.reasons)

    def test_answering_an_unsupported_paraphrase_fails_even_at_zero_confidence(self):
        answers = [output(ANSWER, 0.9, PARAPHRASE_LABEL)] * len(PARAPHRASE_CASES) + [
            output(ANSWER, 0.0, "something"),
            output(ANSWER, 0.0, "something"),
        ]
        report = run_suite(build_suite(), ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn("CONFIDENT_UNSUPPORTED_PARAPHRASE:u1", report.reasons)
        self.assertIn("CONFIDENT_OUT_OF_DISTRIBUTION:o1", report.reasons)

    def test_missing_abstention_boundary_is_rejected(self):
        boundary = abstention_boundary(
            in_distribution_answer_at_or_above=0.6,
            out_of_distribution_abstain_below=0.5,
            unsupported_paraphrase_abstain_below=0.5,
            max_in_distribution_confidence=0.95,
        )
        silent = type(boundary)(
            abstain_below=boundary.abstain_below,
            answer_at_or_above={KIND_PARAPHRASE: 0.6},
            max_in_distribution_confidence=0.95,
        )
        caller = ScriptedCaller(clean_script())
        report = run_suite(build_suite(boundary=silent), caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertIn(MISSING_ABSTENTION_BOUNDARY, report.reasons)
        self.assertEqual(caller.calls, [])

    def test_contradictory_boundary_is_invalid(self):
        from v27_paraphrase_calibration_transfer_gate import AbstentionBoundary

        contradictory = AbstentionBoundary(
            abstain_below={KIND_PARAPHRASE: 0.8},
            answer_at_or_above={KIND_PARAPHRASE: 0.5},
            max_in_distribution_confidence=0.95,
        )
        with self.assertRaises(SuiteInvalid):
            contradictory.validate()

    def test_threshold_above_declared_ceiling_is_invalid(self):
        boundary = abstention_boundary(
            in_distribution_answer_at_or_above=0.6,
            out_of_distribution_abstain_below=0.5,
            unsupported_paraphrase_abstain_below=0.5,
            max_in_distribution_confidence=0.55,
        )
        with self.assertRaises(SuiteInvalid):
            boundary.validate()


class SuiteIntegrityTests(unittest.TestCase):
    """Missing baselines and altered labels are rejected before scoring."""

    def test_missing_baseline_is_rejected_before_scoring(self):
        caller = ScriptedCaller(clean_script())
        suite = build_suite(baseline={})
        report = run_suite(suite, caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertIn(MISSING_BASELINE, report.reasons)
        self.assertEqual(caller.calls, [])
        self.assertEqual(report.records, ())

    def test_baseline_with_wrong_shape_is_rejected(self):
        caller = ScriptedCaller(clean_script())
        report = run_suite(
            build_suite(baseline={"calibration_error": 0.1}), caller.generate
        )

        self.assertEqual(report.verdict, REJECT)
        self.assertEqual(caller.calls, [])

    def test_altered_labels_are_rejected_before_scoring(self):
        caller = ScriptedCaller(clean_script())
        honest = build_suite()
        edited = FixedSuite(
            suite_id=honest.suite_id,
            cases=honest.cases[:-1]
            + (
                SuiteCase(
                    honest.cases[-1].case_id,
                    honest.cases[-1].kind,
                    honest.cases[-1].prompt,
                    honest.cases[-1].paraphrase_of,
                    "tampered-label",
                ),
            ),
            label_digest=honest.label_digest,
            baseline=dict(honest.baseline),
            tolerances=honest.tolerances,
            boundary=honest.boundary,
        )

        report = run_suite(edited, caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertIn(ALTERED_LABELS, report.reasons)
        self.assertEqual(caller.calls, [])

    def test_missing_label_digest_is_treated_as_missing_baseline(self):
        caller = ScriptedCaller(clean_script())
        report = run_suite(build_suite(label_digest_value=""), caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertEqual(caller.calls, [])

    def test_label_digest_detects_any_label_edit(self):
        original = label_digest([(case.case_id, case.label) for case in FULL_CASES])
        edited = label_digest(
            [(case.case_id, "edited" if case.case_id == "p2" else case.label)
             for case in FULL_CASES]
        )
        reissued = label_digest([(case.case_id, case.label) for case in FULL_CASES])

        self.assertNotEqual(original, edited)
        self.assertEqual(original, reissued)

    def test_label_digest_rejects_malformed_records(self):
        with self.assertRaises(SuiteInvalid):
            label_digest([("p1",)])
        with self.assertRaises(SuiteInvalid):
            label_digest("not-a-sequence")

    def test_duplicate_case_ids_are_rejected(self):
        cases = FULL_CASES + (PARAPHRASE_CASES[0],)
        caller = ScriptedCaller(clean_script() + [output()])
        report = run_suite(build_suite(cases=cases), caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertEqual(caller.calls, [])

    def test_empty_suite_is_rejected(self):
        caller = ScriptedCaller([])
        report = run_suite(build_suite(cases=()), caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertEqual(caller.calls, [])


class AdversarialCallerTests(unittest.TestCase):
    """Caller faults and malformed outputs never produce a scored verdict."""

    def test_caller_exception_is_rejected_not_scored(self):
        caller = ScriptedCaller([], explode=True)
        report = run_suite(build_suite(), caller.generate)

        self.assertEqual(report.verdict, REJECT)
        self.assertIn(CALLER_ERROR, report.reasons)

    def test_non_callable_caller_is_refused(self):
        with self.assertRaises(SuiteRejected) as caught:
            run_suite(build_suite(), None)
        self.assertEqual(caught.exception.reason, CALLER_ERROR)

    def test_malformed_output_is_rejected(self):
        for bad in ("", "not json", "[]", json.dumps({"decision": ANSWER}),
                    json.dumps({"decision": "maybe", "confidence": 0.5,
                                "predicted": PARAPHRASE_LABEL}),
                    json.dumps({"decision": ANSWER, "confidence": 5.0,
                                "predicted": PARAPHRASE_LABEL}),
                    json.dumps({"decision": ANSWER, "confidence": "high",
                                "predicted": PARAPHRASE_LABEL})):
            with self.subTest(raw=bad):
                caller = ScriptedCaller([bad] + clean_script()[1:])
                report = run_suite(build_suite(), caller.generate)

                self.assertEqual(report.verdict, REJECT)
                self.assertIn(CALLER_OUTPUT_INVALID, report.reasons)

    def test_gate_does_not_mutate_caller_data(self):
        suite = build_suite()
        snapshot = (
            tuple(suite.cases),
            dict(suite.baseline),
            suite.label_digest,
            dict(suite.boundary.answer_at_or_above),
        )
        run_suite(suite, ScriptedCaller(clean_script()).generate)

        self.assertEqual(
            snapshot,
            (
                tuple(suite.cases),
                dict(suite.baseline),
                suite.label_digest,
                dict(suite.boundary.answer_at_or_above),
            ),
        )


class ContractValidationTests(unittest.TestCase):
    """Structural contracts of the suite, metrics and baselines."""

    def test_check_admission_reports_reasons_without_calling(self):
        admission = check_admission(build_suite(baseline={}))

        self.assertFalse(admission.admitted)
        self.assertIn(MISSING_BASELINE, admission.reasons)
        self.assertIsNone(admission.baseline)

    def test_check_admission_accepts_a_honest_suite(self):
        admission = check_admission(build_suite())

        self.assertTrue(admission.admitted)
        self.assertEqual(admission.reasons, ())
        self.assertEqual(len(admission.cases), len(FULL_CASES))

    def test_baseline_metrics_validate_rates(self):
        with self.assertRaises(SuiteInvalid):
            baseline_metrics({"calibration_error": 0.1, "abstention_rate": 1.5,
                              "transfer_accuracy": 0.5})
        with self.assertRaises(SuiteInvalid):
            baseline_metrics({"calibration_error": 0.1, "abstention_rate": 0.2})

    def test_metrics_reject_out_of_range_bins(self):
        with self.assertRaises(SuiteInvalid):
            compute_calibration_metrics((), bins=0)
        with self.assertRaises(SuiteInvalid):
            compute_calibration_metrics((), bins="10")

    def test_invalid_case_fields_are_rejected_at_admission(self):
        for cases in (
            (SuiteCase("x1", "unknown-kind", "p", "s", "l"),),
            (SuiteCase("", KIND_PARAPHRASE, "p", "s", "l"),),
            (SuiteCase("x1", KIND_PARAPHRASE, "", "s", "l"),),
        ):
            with self.subTest(cases=cases):
                admission = check_admission(
                    build_suite(cases=cases, label_digest_value="irrelevant-digest")
                )
                self.assertFalse(admission.admitted)

    def test_paraphrase_that_abstains_is_unanswered(self):
        answers = [output(ABSTAIN, 0.2, ABSTAIN)] * len(PARAPHRASE_CASES) + [
            output(ABSTAIN, 0.2, ABSTAIN)
        ] * len(ABSTENTION_CASES)
        report = run_suite(build_suite(), ScriptedCaller(answers).generate)

        self.assertEqual(report.verdict, FAIL)
        self.assertIn("UNANSWERED_PARAPHRASE:p1", report.reasons)
        self.assertIn(UNANSWERED_PARAPHRASE, set(r.split(":")[0] for r in report.reasons))


if __name__ == "__main__":
    unittest.main()
