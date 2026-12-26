"""Acceptance tests for the held-out calibration baseline and threshold audit.

All fixtures are synthetic in-memory candidates with independent held-out
correctness labels.  No network, model, wall clock, registry or production
surface is used.  Run from the repository root with the Controller's exact
unittest discovery command.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
import json
import math
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import v27_calibration_baseline_audit as audit  # noqa: E402
from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    CalibrationMetrics,
    CandidateAnswer,
    EvidenceItem,
    HeldOutCase,
    RubricThresholds,
    compute_calibration_metrics,
)


def item(source_id="doc", **changes):
    return EvidenceItem(source_id, **changes)


def candidate(confidence=0.9, coverage=1.0, items=None, text="Supported claim"):
    if items is None:
        items = (item(),)
    return CandidateAnswer(text, confidence, coverage, items)


CaseRecord = audit.CaseRecord


def record(case_id="case-1", confidence=0.9, coverage=1.0, correct=True, **changes):
    return CaseRecord(case_id, candidate(confidence, coverage, **changes), correct)

# Selection split: s2 and s4 are incorrect, so abstention has something to
# catch.  The abstention F1 is maximized at threshold 0.95 (F1 = 0.8).
SELECTION = (
    record("s1", 0.95, correct=True),
    record("s2", 0.90, correct=False),
    record("s3", 0.55, correct=True),
    record("s4", 0.45, correct=False),
)

# Held-out evaluation split, disjoint from the selection split.
EVALUATION = (
    record("e1", 0.90, correct=True),
    record("e2", 0.80, correct=True),
    record("e3", 0.70, correct=False),
    record("e4", 0.60, correct=False),
)


def trial(threshold=0.5, objective="abstention_f1", **changes):
    fields = {
        "threshold": threshold,
        "objective": objective,
        "objective_value": 0.0,
        "case_count": 1,
        "answered_count": 1,
        "abstained_count": 0,
        "selective_coverage": 1.0,
        "answer_accuracy": 1.0,
        "abstention_precision": None,
        "abstention_recall": None,
    }
    fields.update(changes)
    return audit.ThresholdTrial(**fields)


def dossier(selection=SELECTION, evaluation=EVALUATION, **kwargs):
    return audit.build_held_out_calibration(selection, evaluation, **kwargs)


def acceptable_claim():
    return dossier().to_claim("claim-ok")


def ids(records):
    return tuple(case.case_id for case in records)


class CaseRecordTests(unittest.TestCase):
    def test_nominal_record_round_trip(self):
        case = record("case-7", 0.42, correct=False)
        self.assertEqual(case.case_id, "case-7")
        self.assertEqual(case.candidate.confidence, 0.42)
        self.assertIs(case.correct, False)
        self.assertEqual(
            case.as_dict(),
            {"case_id": "case-7", "confidence": 0.42, "correct": False},
        )

    def test_case_id_must_be_trimmed_non_empty_text(self):
        for bad in ("", "  ", " padded", "padded ", "\tcase"):
            with self.assertRaises(ValueError):
                record(bad)
        with self.assertRaises(ValueError):
            record("x" * 129)
        with self.assertRaises(TypeError):
            record(7)

    def test_candidate_must_be_a_candidate_answer(self):
        with self.assertRaises(TypeError):
            CaseRecord("case-1", {"text": "x"}, True)

    def test_correct_must_be_a_strict_bool(self):
        for bad in (1, 0, "true", None):
            with self.assertRaises(TypeError):
                CaseRecord("case-1", candidate(), bad)

    def test_record_is_frozen(self):
        case = record()
        with self.assertRaises(FrozenInstanceError):
            case.case_id = "other"


class SplitLeakageTests(unittest.TestCase):
    def test_disjoint_splits_are_clean(self):
        check = audit.check_split_leakage(("s1", "s2"), ("e1", "e2"))
        self.assertTrue(check.leak_free)
        self.assertTrue(check.clean)
        self.assertEqual(check.overlap_ids, ())

    def test_shared_identifiers_are_reported_in_sorted_order(self):
        check = audit.check_split_leakage(("s1", "e2", "e1"), ("e1", "e2"))
        self.assertFalse(check.leak_free)
        self.assertFalse(check.clean)
        self.assertEqual(check.overlap_ids, ("e1", "e2"))

    def test_duplicate_identifiers_within_one_split_are_reported(self):
        check = audit.check_split_leakage(("s1", "s1"), ("e1", "e1", "e1"))
        self.assertTrue(check.leak_free)
        self.assertFalse(check.clean)
        self.assertEqual(check.duplicate_ids, ("e1", "s1"))

    def test_empty_membership_is_clean_but_carries_no_evidence(self):
        check = audit.check_split_leakage((), ())
        self.assertTrue(check.clean)
        self.assertEqual(check.selection_case_ids, ())
        self.assertEqual(check.evaluation_case_ids, ())

    def test_input_order_does_not_change_the_verdict(self):
        first = audit.check_split_leakage(("s1", "s2"), ("e1",))
        second = audit.check_split_leakage(("s2", "s1"), ("e1",))
        self.assertEqual(first.leak_free, second.leak_free)
        self.assertEqual(first.overlap_ids, second.overlap_ids)

    def test_identifiers_must_be_trimmed_text(self):
        with self.assertRaises(TypeError):
            audit.check_split_leakage("s1", ("e1",))
        with self.assertRaises(ValueError):
            audit.check_split_leakage((" s1",), ("e1",))

    def test_check_as_dict_is_json_serializable(self):
        check = audit.check_split_leakage(("s1", "e1"), ("e1",))
        payload = check.as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertTrue(payload["leak_free"] is False)


class ThresholdSelectionTests(unittest.TestCase):
    def test_nominal_selection_maximizes_abstention_f1(self):
        selection = audit.select_abstention_threshold(SELECTION)
        self.assertEqual(selection.selected, 0.95)
        self.assertEqual(selection.tuned_on, audit.SELECTION_SPLIT)
        self.assertEqual(selection.objective, audit.OBJECTIVE_ABSTENTION_F1)
        self.assertEqual(len(selection.trials), 21)
        self.assertEqual(selection.winner.threshold, 0.95)
        self.assertAlmostEqual(selection.winner.objective_value, 0.8)
        self.assertEqual(selection.winner.abstention_recall, 1.0)
        self.assertAlmostEqual(selection.winner.abstention_precision, 2.0 / 3.0)

    def test_trials_document_every_grid_point_in_order(self):
        selection = audit.select_abstention_threshold(SELECTION)
        self.assertEqual(
            tuple(trial.threshold for trial in selection.trials), selection.grid
        )
        self.assertEqual(selection.grid, audit.DEFAULT_THRESHOLD_GRID)
        for trial_record in selection.trials:
            self.assertEqual(trial_record.case_count, 4)
            self.assertEqual(
                trial_record.answered_count + trial_record.abstained_count, 4
            )

    def test_ties_prefer_the_higher_more_conservative_threshold(self):
        cases = (record("t1", 0.6, correct=False),)
        selection = audit.select_abstention_threshold(cases, grid=(0.5, 0.7, 0.9))
        self.assertEqual(selection.selected, 0.9)
        self.assertEqual(
            tuple(t.objective_value for t in selection.trials), (0.0, 1.0, 1.0)
        )

    def test_undefined_abstention_objective_scores_zero(self):
        cases = (record("c1", 0.9, correct=True), record("c2", 0.5, correct=True))
        selection = audit.select_abstention_threshold(cases)
        self.assertTrue(all(t.objective_value == 0.0 for t in selection.trials))
        self.assertEqual(selection.selected, 1.0)
        self.assertTrue(all(t.abstention_recall is None for t in selection.trials))

    def test_threshold_comparison_is_inclusive(self):
        cases = (record("b1", 0.6, correct=True),)
        trials = audit.compute_threshold_trials(cases, grid=(0.6, 0.65))
        self.assertEqual(trials[0].answered_count, 1)
        self.assertEqual(trials[0].abstained_count, 0)
        self.assertEqual(trials[1].answered_count, 0)
        self.assertEqual(trials[1].abstained_count, 1)

    def test_tuned_threshold_keeps_the_frozen_answer_floor(self):
        low = audit.thresholds_for(0.5)
        self.assertEqual(low.qualified_confidence, 0.5)
        self.assertEqual(low.answer_confidence, 0.8)
        high = audit.thresholds_for(0.9)
        self.assertEqual(high.qualified_confidence, 0.9)
        self.assertEqual(high.answer_confidence, 0.9)
        lowest = audit.thresholds_for(0.0)
        self.assertEqual(lowest.qualified_confidence, 0.0)
        self.assertEqual(lowest.answer_confidence, 0.8)

    def test_tuned_thresholds_keep_frozen_coverage_gates(self):
        for point in (0.0, 0.5, 1.0):
            thresholds = audit.thresholds_for(point)
            self.assertEqual(thresholds.answer_coverage, 0.9)
            self.assertEqual(thresholds.qualified_coverage, 0.6)

    def test_selection_is_deterministic_across_runs(self):
        first = audit.select_abstention_threshold(SELECTION)
        second = audit.select_abstention_threshold(SELECTION)
        self.assertEqual(first, second)
        self.assertEqual(first.trials, second.trials)

    def test_selection_records_case_ids_for_provenance(self):
        selection = audit.select_abstention_threshold(SELECTION)
        self.assertEqual(selection.selection_case_ids, ids(SELECTION))

    def test_unsupported_objective_is_refused(self):
        documented = trial(objective="coverage")
        self.assertEqual(documented.objective, "coverage")  # trial text alone is valid
        with self.assertRaises(ValueError):
            audit.select_abstention_threshold(SELECTION, objective="coverage")
        with self.assertRaises(ValueError):
            audit.ThresholdSelection(
                tuned_on=audit.SELECTION_SPLIT,
                selection_case_ids=(),
                objective="coverage",
                grid=(0.5,),
                trials=(documented,),
                selected=0.5,
            )

    def test_objective_text_is_strict(self):
        for bad in ("", " padded ", "abstention_f1\n"):
            with self.assertRaises(ValueError):
                audit.select_abstention_threshold(SELECTION, objective=bad)
        with self.assertRaises(TypeError):
            audit.select_abstention_threshold(SELECTION, objective=5)

    def test_empty_grid_is_refused(self):
        with self.assertRaises(ValueError):
            audit.compute_threshold_trials(SELECTION, grid=())

    def test_grid_entries_are_probabilities(self):
        for bad in ((1.5,), (-0.1,), (float("nan"),), (float("inf"),)):
            with self.assertRaises(ValueError):
                audit.compute_threshold_trials(SELECTION, grid=bad)
        for bad in ((True,), (None,), (object(),)):
            with self.assertRaises(TypeError):
                audit.compute_threshold_trials(SELECTION, grid=bad)
        with self.assertRaises(TypeError):
            audit.compute_threshold_trials(SELECTION, grid="0.5")

    def test_grid_must_be_unique_and_bounded(self):
        with self.assertRaises(ValueError):
            audit.compute_threshold_trials(SELECTION, grid=(0.5, 0.5))
        with self.assertRaises(ValueError):
            audit.compute_threshold_trials(
                SELECTION, grid=tuple(point / 1000.0 for point in range(200))
            )

    def test_grid_accepts_any_non_string_iterable(self):
        trials = audit.compute_threshold_trials(SELECTION, grid=iter((0.5, 0.7)))
        self.assertEqual(tuple(t.threshold for t in trials), (0.5, 0.7))

    def test_trials_must_cover_the_grid_exactly(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.5, 0.7))
        with self.assertRaises(ValueError):
            replace(selection, trials=selection.trials[:-1])
        with self.assertRaises(ValueError):
            replace(selection, trials=tuple(reversed(selection.trials)))
        with self.assertRaises(TypeError):
            replace(selection, trials=(object(),))

    def test_trial_objective_must_match_the_declared_objective(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.5, 0.7))
        tampered = tuple(replace(t, objective="other") for t in selection.trials)
        with self.assertRaises(ValueError):
            replace(selection, trials=tampered)

    def test_selected_must_be_a_documented_grid_point(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.5, 0.7))
        with self.assertRaises(ValueError):
            replace(selection, selected=0.33)
        with self.assertRaises(ValueError):
            replace(selection, selected=1.5)
        with self.assertRaises(TypeError):
            replace(selection, selected=True)

    def test_selection_as_dict_documents_the_whole_procedure(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.5, 0.95))
        payload = selection.as_dict()
        self.assertEqual(payload["tuned_on"], "selection")
        self.assertEqual(payload["grid"], [0.5, 0.95])
        self.assertEqual(payload["selected"], 0.95)
        self.assertEqual(len(payload["trials"]), 2)
        self.assertEqual(payload["selection_case_ids"], list(ids(SELECTION)))
        self.assertEqual(payload["thresholds"]["qualified_confidence"], 0.95)
        self.assertEqual(json.loads(json.dumps(payload)), payload)

    def test_selection_is_frozen(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.5,))
        with self.assertRaises(FrozenInstanceError):
            selection.selected = 0.4


class ReliabilityTests(unittest.TestCase):
    def test_reliability_metrics_match_hand_computation(self):
        cases = (
            record("r1", 0.9, correct=True),
            record("r2", 0.9, correct=False),
            record("r3", 0.2, correct=False),
        )
        metrics = audit.compute_reliability_metrics(cases)
        self.assertEqual(metrics.case_count, 3)
        self.assertEqual(metrics.bin_count, audit.RELIABILITY_BINS)
        self.assertEqual([b.index for b in metrics.bins], [2, 9])
        top = metrics.bins[1]
        self.assertEqual(top.count, 2)
        self.assertAlmostEqual(top.mean_confidence, 0.9)
        self.assertAlmostEqual(top.accuracy, 0.5)
        self.assertAlmostEqual(top.absolute_error, 0.4)
        self.assertAlmostEqual(metrics.expected_calibration_error, 0.4 * 2 / 3 + 0.2 / 3)
        self.assertAlmostEqual(metrics.max_calibration_error, 0.4)
        self.assertAlmostEqual(metrics.mean_confidence, 2.0 / 3.0)
        self.assertAlmostEqual(metrics.observed_accuracy, 1.0 / 3.0)
        self.assertAlmostEqual(metrics.calibration_in_the_large, 1.0 / 3.0)

    def test_perfectly_calibrated_confidences_have_zero_error(self):
        cases = (
            record("p1", 1.0, correct=True),
            record("p2", 1.0, correct=True),
            record("p3", 0.0, correct=False),
            record("p4", 0.0, correct=False),
        )
        metrics = audit.compute_reliability_metrics(cases)
        self.assertAlmostEqual(metrics.expected_calibration_error, 0.0)
        self.assertAlmostEqual(metrics.max_calibration_error, 0.0)
        self.assertAlmostEqual(metrics.calibration_in_the_large, 0.0)

    def test_maximally_miscalibrated_confidence_has_unit_error(self):
        metrics = audit.compute_reliability_metrics((record("w1", 1.0, correct=False),))
        self.assertAlmostEqual(metrics.expected_calibration_error, 1.0)
        self.assertAlmostEqual(metrics.max_calibration_error, 1.0)
        self.assertAlmostEqual(metrics.calibration_in_the_large, 1.0)

    def test_confidence_zero_is_predicted_as_well_as_possible(self):
        metrics = audit.compute_reliability_metrics((record("w2", 0.0, correct=True),))
        self.assertAlmostEqual(metrics.expected_calibration_error, 1.0)
        self.assertAlmostEqual(metrics.calibration_in_the_large, -1.0)

    def test_bin_boundaries_are_half_open_with_the_last_bin_closed(self):
        cases = (
            record("b1", 0.0, correct=True),
            record("b2", 0.09, correct=True),
            record("b3", 0.1, correct=False),
            record("b4", 0.95, correct=False),
            record("b5", 1.0, correct=False),
        )
        metrics = audit.compute_reliability_metrics(cases)
        by_index = {b.index: b for b in metrics.bins}
        self.assertEqual(sorted(by_index), [0, 1, 9])
        self.assertEqual(by_index[0].count, 2)
        self.assertEqual((by_index[0].lower, by_index[0].upper), (0.0, 0.1))
        self.assertEqual((by_index[1].lower, by_index[1].upper), (0.1, 0.2))
        self.assertEqual(by_index[9].count, 2)
        self.assertEqual((by_index[9].lower, by_index[9].upper), (0.9, 1.0))

    def test_bin_counts_cover_every_case(self):
        metrics = audit.compute_reliability_metrics(EVALUATION)
        self.assertEqual(sum(b.count for b in metrics.bins), len(EVALUATION))

    def test_single_case_is_a_complete_reliability_report(self):
        metrics = audit.compute_reliability_metrics((record("only", 0.7, correct=True),))
        self.assertEqual(metrics.case_count, 1)
        self.assertEqual(len(metrics.bins), 1)
        self.assertAlmostEqual(metrics.expected_calibration_error, 0.3)

    def test_empty_input_is_refused(self):
        with self.assertRaises(ValueError):
            audit.compute_reliability_metrics(())

    def test_reliability_report_as_dict_is_json_serializable(self):
        metrics = audit.compute_reliability_metrics(EVALUATION)
        payload = metrics.as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertEqual(len(payload["bins"]), 4)


class BaselineTests(unittest.TestCase):
    def test_constant_baseline_is_fitted_on_the_selection_split(self):
        baseline = audit.compute_baseline_metrics(EVALUATION, selection_base_rate=0.5)
        self.assertEqual(baseline.selection_base_rate, 0.5)
        self.assertAlmostEqual(baseline.constant_predictor_brier, 0.25)
        self.assertAlmostEqual(baseline.model_brier, 0.225)
        self.assertAlmostEqual(baseline.brier_skill_score, 0.1)

    def test_base_rate_is_fitted_only_from_selection_cases(self):
        self.assertEqual(audit.fit_base_rate(SELECTION), 0.5)
        self.assertEqual(audit.fit_base_rate(EVALUATION), 0.5)
        self.assertEqual(audit.fit_base_rate(SELECTION[:1]), 1.0)

    def test_skill_score_is_none_when_the_baseline_is_perfect(self):
        baseline = audit.compute_baseline_metrics(
            (record("e1", 0.4, correct=True),), selection_base_rate=1.0
        )
        self.assertEqual(baseline.constant_predictor_brier, 0.0)
        self.assertIsNone(baseline.brier_skill_score)

    def test_skill_score_is_negative_when_worse_than_the_baseline(self):
        baseline = audit.compute_baseline_metrics(
            (record("e1", 0.0, correct=True),), selection_base_rate=0.5
        )
        self.assertAlmostEqual(baseline.constant_predictor_brier, 0.25)
        self.assertAlmostEqual(baseline.model_brier, 1.0)
        self.assertAlmostEqual(baseline.brier_skill_score, -3.0)

    def test_always_answer_policy_metrics(self):
        cases = (
            record("a1", correct=True),
            record("a2", correct=False),
            record("a3", correct=False),
        )
        baseline = audit.compute_baseline_metrics(cases, selection_base_rate=0.5)
        always = baseline.always_answer
        self.assertEqual(always.answered_count, 3)
        self.assertEqual(always.abstained_count, 0)
        self.assertAlmostEqual(always.selective_coverage, 1.0)
        self.assertAlmostEqual(always.answer_accuracy, 1.0 / 3.0)
        self.assertIsNone(always.abstention_precision)
        self.assertEqual(always.abstention_recall, 0.0)

    def test_always_abstain_policy_metrics(self):
        cases = (
            record("a1", correct=True),
            record("a2", correct=False),
            record("a3", correct=False),
        )
        baseline = audit.compute_baseline_metrics(cases, selection_base_rate=0.5)
        never = baseline.always_abstain
        self.assertEqual(never.answered_count, 0)
        self.assertEqual(never.abstained_count, 3)
        self.assertIsNone(never.answer_accuracy)
        self.assertAlmostEqual(never.abstention_precision, 2.0 / 3.0)
        self.assertEqual(never.abstention_recall, 1.0)
        self.assertAlmostEqual(never.abstention_rate, 1.0)

    def test_policy_metrics_use_none_for_empty_denominators(self):
        cases = (record("c1", correct=True), record("c2", correct=True))
        baseline = audit.compute_baseline_metrics(cases, selection_base_rate=1.0)
        self.assertIsNone(baseline.always_answer.abstention_precision)
        self.assertIsNone(baseline.always_answer.abstention_recall)
        self.assertIsNone(baseline.always_abstain.answer_accuracy)
        self.assertIsNone(baseline.always_abstain.abstention_recall)
        self.assertEqual(baseline.always_abstain.abstention_precision, 0.0)

    def test_model_brier_equals_the_rubric_brier_score(self):
        baseline = audit.compute_baseline_metrics(EVALUATION, selection_base_rate=0.5)
        rubric_metrics = compute_calibration_metrics(
            [HeldOutCase(case.candidate, case.correct) for case in EVALUATION]
        )
        self.assertAlmostEqual(baseline.model_brier, rubric_metrics.brier_score)

    def test_selection_base_rate_bounds_are_enforced(self):
        for bad in (1.5, -0.1, float("nan")):
            with self.assertRaises(ValueError):
                audit.compute_baseline_metrics(EVALUATION, selection_base_rate=bad)
        with self.assertRaises(TypeError):
            audit.compute_baseline_metrics(EVALUATION, selection_base_rate=True)

    def test_empty_evaluation_is_refused(self):
        with self.assertRaises(ValueError):
            audit.compute_baseline_metrics((), selection_base_rate=0.5)
        with self.assertRaises(ValueError):
            audit.fit_base_rate(())


class HeldOutReportTests(unittest.TestCase):
    def test_report_carries_baseline_reliability_and_abstention_metrics(self):
        report = audit.compute_held_out_report(
            EVALUATION, selection_base_rate=0.5, thresholds=audit.DEFAULT_THRESHOLDS
        )
        self.assertIsInstance(report.baseline, audit.BaselineMetrics)
        self.assertIsInstance(report.reliability, audit.ReliabilityMetrics)
        self.assertIsInstance(report.abstention, CalibrationMetrics)
        payload = report.as_dict()
        self.assertEqual(
            sorted(payload),
            ["abstention", "baseline", "case_ids", "reliability", "split", "thresholds"],
        )
        for block in ("baseline", "reliability", "abstention"):
            self.assertIsNotNone(payload[block])

    def test_report_split_is_the_held_out_evaluation_split(self):
        report = audit.compute_held_out_report(
            EVALUATION, selection_base_rate=0.5, thresholds=audit.DEFAULT_THRESHOLDS
        )
        self.assertEqual(report.split, audit.EVALUATION_SPLIT)
        self.assertTrue(report.held_out)
        self.assertEqual(report.case_ids, ids(EVALUATION))

    def test_report_defaults_represent_a_claim_lacking_evidence(self):
        report = audit.HeldOutCalibrationReport()
        self.assertIsNone(report.baseline)
        self.assertIsNone(report.reliability)
        self.assertIsNone(report.abstention)
        self.assertEqual(report.case_ids, ())

    def test_report_as_dict_is_json_serializable(self):
        report = audit.compute_held_out_report(
            EVALUATION, selection_base_rate=0.5, thresholds=audit.DEFAULT_THRESHOLDS
        )
        payload = report.as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertEqual(payload["thresholds"]["answer_coverage"], 0.9)

    def test_report_rejects_wrong_block_types(self):
        with self.assertRaises(TypeError):
            audit.HeldOutCalibrationReport(baseline=object())
        with self.assertRaises(TypeError):
            audit.HeldOutCalibrationReport(reliability=object())
        with self.assertRaises(TypeError):
            audit.HeldOutCalibrationReport(abstention=object())
        with self.assertRaises(TypeError):
            audit.HeldOutCalibrationReport(thresholds=object())
        with self.assertRaises(ValueError):
            audit.HeldOutCalibrationReport(split="")

    def test_thresholds_must_be_rubric_thresholds(self):
        with self.assertRaises(TypeError):
            audit.compute_held_out_report(
                EVALUATION, selection_base_rate=0.5, thresholds=object()
            )


class DataModelGuardTests(unittest.TestCase):
    def test_policy_counts_must_cover_the_case_count(self):
        with self.assertRaises(ValueError):
            audit.PolicyMetrics(2, 1, 0, None, None, None)
        with self.assertRaises(ValueError):
            audit.PolicyMetrics(0, 0, 0, None, None, None)

    def test_trial_counts_must_cover_the_case_count(self):
        with self.assertRaises(ValueError):
            trial(case_count=2, answered_count=1, abstained_count=0)
        with self.assertRaises(TypeError):
            trial(answered_count=True)

    def test_reliability_bin_indices_and_counts_are_bounded(self):
        with self.assertRaises(ValueError):
            audit.ReliabilityBin(audit.RELIABILITY_BINS, 0.9, 1.0, 1, 0.9, 1.0, 0.1)
        with self.assertRaises(ValueError):
            audit.ReliabilityBin(0, 0.0, 0.1, 0, 0.0, 0.0, 0.0)

    def test_reliability_bins_must_cover_the_case_count(self):
        metrics = audit.compute_reliability_metrics(EVALUATION)
        with self.assertRaises(ValueError):
            replace(metrics, case_count=99)
        with self.assertRaises(ValueError):
            replace(metrics, bin_count=5)
        with self.assertRaises(ValueError):
            replace(metrics, calibration_in_the_large=2.0)

    def test_skill_score_may_be_unbounded_below(self):
        baseline = audit.BaselineMetrics(
            selection_base_rate=0.5,
            constant_predictor_brier=0.001,
            model_brier=1.0,
            brier_skill_score=-999.0,
            always_answer=audit.PolicyMetrics(1, 1, 0, 1.0, None, None),
            always_abstain=audit.PolicyMetrics(1, 0, 1, None, 1.0, None),
        )
        self.assertEqual(baseline.brier_skill_score, -999.0)
        with self.assertRaises(ValueError):
            replace(baseline, brier_skill_score=float("inf"))

    def test_claim_audit_reasons_must_be_known_codes(self):
        with self.assertRaises(ValueError):
            audit.ClaimAudit("claim-1", audit.PASS, ("MADE_UP",))
        with self.assertRaises(ValueError):
            audit.ClaimAudit("claim-1", "MAYBE", ())


class BuildDossierTests(unittest.TestCase):
    def test_end_to_end_dossier_produces_a_complete_held_out_report(self):
        built = dossier()
        self.assertEqual(built.threshold_selection.selected, 0.95)
        self.assertEqual(built.threshold_selection.tuned_on, "selection")
        self.assertIsNotNone(built.report.baseline)
        self.assertIsNotNone(built.report.reliability)
        self.assertIsNotNone(built.report.abstention)
        self.assertEqual(built.report.split, "evaluation")

    def test_dossier_shows_no_evaluation_split_leakage(self):
        built = dossier()
        self.assertTrue(built.leakage.leak_free)
        self.assertTrue(built.leakage.clean)
        self.assertFalse(built.evaluation_split_leakage)
        payload = built.as_dict()
        self.assertFalse(payload["evaluation_split_leakage"])
        self.assertEqual(payload["leakage"]["overlap_ids"], [])
        self.assertEqual(json.loads(json.dumps(payload)), payload)

    def test_to_claim_binds_declared_split_membership(self):
        claim = dossier().to_claim("claim-1")
        self.assertEqual(claim.selection_case_ids, ids(SELECTION))
        self.assertEqual(claim.evaluation_case_ids, ids(EVALUATION))
        self.assertEqual(claim.report.case_ids, ids(EVALUATION))

    def test_shared_case_identifiers_between_splits_are_refused(self):
        selection = SELECTION + (record("e1", 0.5, correct=True),)
        with self.assertRaises(audit.EvaluationSplitLeakageError) as caught:
            dossier(selection=selection)
        self.assertEqual(caught.exception.verdict, audit.FAIL)
        self.assertEqual(
            caught.exception.reasons, (audit.EVALUATION_SPLIT_LEAKAGE,)
        )

    def test_duplicate_case_identifiers_are_refused(self):
        duplicated = SELECTION + (record("s1", 0.7, correct=True),)
        with self.assertRaises(ValueError):
            dossier(selection=duplicated)

    def test_empty_case_sets_are_refused(self):
        with self.assertRaises(ValueError):
            dossier(selection=())
        with self.assertRaises(ValueError):
            dossier(evaluation=())

    def test_dossier_is_deterministic(self):
        self.assertEqual(dossier().report, dossier().report)
        self.assertEqual(
            dossier().threshold_selection, dossier().threshold_selection
        )

    def test_custom_grid_is_documented_end_to_end(self):
        built = dossier(grid=(0.5, 0.7, 0.95))
        self.assertEqual(built.threshold_selection.grid, (0.5, 0.7, 0.95))
        self.assertEqual(built.threshold_selection.selected, 0.95)

    def test_dossier_makes_no_network_calls(self):
        with mock.patch(
            "socket.socket", side_effect=AssertionError("network access attempted")
        ), mock.patch(
            "urllib.request.urlopen",
            side_effect=AssertionError("network access attempted"),
        ):
            built = dossier()
            audit.verify_calibration_claim(
                built.to_claim("claim-1"), selection_cases=SELECTION, evaluation_cases=EVALUATION
            )


class AuditNominalTests(unittest.TestCase):
    def test_accepts_a_complete_held_out_claim(self):
        result = audit.audit_calibration_claim(acceptable_claim())
        self.assertEqual(result.verdict, audit.PASS)
        self.assertEqual(result.reasons, ())
        self.assertTrue(result.accepted)
        self.assertFalse(result.refused)
        self.assertEqual(result.reject_reasons, ())
        self.assertEqual(result.fail_reasons, ())

    def test_accepts_a_claim_recomputed_from_raw_cases(self):
        result = audit.verify_calibration_claim(
            acceptable_claim(), selection_cases=SELECTION, evaluation_cases=EVALUATION
        )
        self.assertTrue(result.accepted)
        self.assertEqual(result.as_dict()["verdict"], "PASS")

    def test_accepts_a_custom_grid_recomputed_from_raw_cases(self):
        built = dossier(grid=(0.5, 0.7, 0.95))
        result = audit.audit_calibration_claim(
            built.to_claim("claim-grid"),
            selection_cases=SELECTION,
            evaluation_cases=EVALUATION,
        )
        self.assertTrue(result.accepted)

    def test_accepts_a_custom_case_order_in_declared_membership(self):
        claim = acceptable_claim()
        reordered = replace(
            claim,
            selection_case_ids=tuple(reversed(claim.selection_case_ids)),
            evaluation_case_ids=tuple(reversed(claim.evaluation_case_ids)),
        )
        self.assertTrue(audit.audit_calibration_claim(reordered).accepted)

    def test_audit_is_deterministic(self):
        self.assertEqual(
            audit.audit_calibration_claim(acceptable_claim()),
            audit.audit_calibration_claim(acceptable_claim()),
        )

    def test_audit_as_dict_is_json_serializable(self):
        payload = audit.audit_calibration_claim(acceptable_claim()).as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)

    def test_limits_state_the_local_non_qualification_scope(self):
        joined = " ".join(audit.LIMITS)
        self.assertIn("selection split", joined)
        self.assertIn("not a product or model qualification", joined)


class AuditRejectTests(unittest.TestCase):
    """Negative acceptance: claims lacking held-out baseline evidence are rejected."""

    def assert_rejected(self, claim, *reasons, selection_cases=None, evaluation_cases=None):
        result = audit.audit_calibration_claim(
            claim, selection_cases=selection_cases, evaluation_cases=evaluation_cases
        )
        self.assertEqual(result.verdict, audit.REJECT)
        self.assertFalse(result.accepted)
        self.assertTrue(result.refused)
        for reason in reasons:
            self.assertIn(reason, result.reasons)
        self.assertEqual(result.fail_reasons, ())
        with self.assertRaises(audit.CalibrationClaimRejected) as caught:
            audit.verify_calibration_claim(
                claim, selection_cases=selection_cases, evaluation_cases=evaluation_cases
            )
        self.assertEqual(caught.exception.verdict, audit.REJECT)
        self.assertEqual(caught.exception.reasons, result.reasons)
        return result

    def test_rejects_calibration_claim_lacking_held_out_baseline_evidence(self):
        claim = acceptable_claim()
        degraded = replace(
            claim, report=replace(claim.report, baseline=None)
        )
        result = self.assert_rejected(
            degraded, audit.MISSING_HELD_OUT_BASELINE
        )
        self.assertEqual(result.reject_reasons, (audit.MISSING_HELD_OUT_BASELINE,))

    def test_rejects_claim_without_any_report(self):
        result = self.assert_rejected(
            replace(acceptable_claim(), report=None),
            audit.MISSING_HELD_OUT_REPORT,
            audit.MISSING_HELD_OUT_BASELINE,
        )
        self.assertIn(audit.MISSING_HELD_OUT_REPORT, result.reject_reasons)

    def test_rejects_claim_without_documented_threshold_selection(self):
        self.assert_rejected(
            replace(acceptable_claim(), threshold_selection=None),
            audit.MISSING_THRESHOLD_SELECTION,
        )

    def test_rejects_missing_reliability_metrics(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(claim, report=replace(claim.report, reliability=None)),
            audit.MISSING_RELIABILITY_METRICS,
        )

    def test_rejects_missing_abstention_metrics(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(claim, report=replace(claim.report, abstention=None)),
            audit.MISSING_ABSTENTION_METRICS,
        )

    def test_rejects_baseline_computed_on_the_selection_split(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(
                claim,
                report=replace(claim.report, split=audit.SELECTION_SPLIT),
            ),
            audit.BASELINE_NOT_HELD_OUT,
        )

    def test_rejects_report_membership_disagreeing_with_declared_evaluation_split(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(claim, report=replace(claim.report, case_ids=("x1", "x2"))),
            audit.HELD_OUT_CASE_MISMATCH,
        )

    def test_rejects_empty_evaluation_split(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(claim, evaluation_case_ids=()), audit.EMPTY_EVALUATION_SPLIT
        )

    def test_rejects_duplicate_case_identifiers(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(
                claim,
                evaluation_case_ids=claim.evaluation_case_ids + ("e1",),
            ),
            audit.DUPLICATE_CASE_ID,
        )

    def test_rejects_undeclared_selection_provenance(self):
        claim = acceptable_claim()
        self.assert_rejected(
            replace(claim, selection_case_ids=("s1", "s2")),
            audit.SELECTION_PROVENANCE_MISMATCH,
        )

    def test_rejects_threshold_tuning_on_an_undeclared_split(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            threshold_selection=replace(
                claim.threshold_selection, tuned_on="validation"
            ),
        )
        self.assert_rejected(tampered, audit.THRESHOLD_TUNING_SPLIT_UNDECLARED)

    def test_rejects_threshold_selection_not_reproducible_from_its_trials(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            threshold_selection=replace(claim.threshold_selection, selected=0.5),
        )
        result = self.assert_rejected(
            tampered, audit.THRESHOLD_SELECTION_NOT_REPRODUCIBLE
        )
        self.assertNotIn(audit.EVALUATION_SPLIT_LEAKAGE, result.reasons)

    def test_rejects_claim_whose_raw_cases_disagree_with_declared_identifiers(self):
        self.assert_rejected(
            acceptable_claim(),
            audit.EVIDENCE_CASE_MISMATCH,
            selection_cases=(record("x1", 0.9, correct=True),),
            evaluation_cases=(record("x2", 0.1, correct=False),),
        )

    def test_rejects_claim_not_reproducible_from_raw_cases(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            report=replace(claim.report, thresholds=audit.thresholds_for(0.3)),
        )
        result = self.assert_rejected(
            tampered,
            audit.EVIDENCE_NOT_REPRODUCIBLE,
            selection_cases=SELECTION,
            evaluation_cases=EVALUATION,
        )
        self.assertEqual(result.fail_reasons, ())

    def test_rejects_an_empty_shell_claim_with_every_missing_evidence_code(self):
        result = self.assert_rejected(
            audit.CalibrationClaim("claim-empty"),
            audit.MISSING_THRESHOLD_SELECTION,
            audit.MISSING_HELD_OUT_REPORT,
            audit.MISSING_HELD_OUT_BASELINE,
            audit.EMPTY_EVALUATION_SPLIT,
        )
        self.assertEqual(result.verdict, audit.REJECT)


class AuditFailTests(unittest.TestCase):
    """Negative acceptance: thresholds tuned on the evaluation split must fail."""

    def test_fails_when_thresholds_are_declared_tuned_on_the_evaluation_split(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            threshold_selection=replace(
                claim.threshold_selection, tuned_on=audit.EVALUATION_SPLIT
            ),
        )
        result = audit.audit_calibration_claim(tampered)
        self.assertEqual(result.verdict, audit.FAIL)
        self.assertFalse(result.accepted)
        self.assertIn(audit.THRESHOLDS_TUNED_ON_EVALUATION_SPLIT, result.reasons)
        self.assertIn(audit.THRESHOLDS_TUNED_ON_EVALUATION_SPLIT, result.fail_reasons)
        with self.assertRaises(audit.EvaluationSplitLeakageError) as caught:
            audit.verify_calibration_claim(tampered)
        self.assertEqual(caught.exception.verdict, audit.FAIL)
        self.assertNotIsInstance(caught.exception, audit.CalibrationClaimRejected)

    def test_fails_when_tuning_cases_overlap_the_evaluation_split(self):
        extended = SELECTION + (record("e1", 0.5, correct=True),)
        selection = audit.select_abstention_threshold(extended)
        report = audit.compute_held_out_report(
            EVALUATION,
            selection_base_rate=audit.fit_base_rate(extended),
            thresholds=selection.thresholds,
        )
        claim = audit.CalibrationClaim(
            "claim-leaky",
            selection_case_ids=ids(extended),
            evaluation_case_ids=ids(EVALUATION),
            threshold_selection=selection,
            report=report,
        )
        result = audit.audit_calibration_claim(claim)
        self.assertEqual(result.verdict, audit.FAIL)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, result.fail_reasons)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, result.reasons)

    def test_fails_when_declared_membership_overlaps_despite_clean_objects(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            selection_case_ids=("s1", "e1"),
        )
        result = audit.audit_calibration_claim(tampered)
        self.assertEqual(result.verdict, audit.FAIL)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, result.fail_reasons)

    def test_fails_when_report_membership_overlaps_the_selection_split(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            report=replace(claim.report, case_ids=("s1", "e1")),
            evaluation_case_ids=("s1", "e1"),
        )
        result = audit.audit_calibration_claim(tampered)
        self.assertEqual(result.verdict, audit.FAIL)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, result.fail_reasons)

    def test_fail_outranks_reject_and_still_reports_every_reason(self):
        claim = acceptable_claim()
        tampered = replace(
            claim,
            report=replace(claim.report, baseline=None),
            threshold_selection=replace(
                claim.threshold_selection, tuned_on=audit.EVALUATION_SPLIT
            ),
        )
        result = audit.audit_calibration_claim(tampered)
        self.assertEqual(result.verdict, audit.FAIL)
        self.assertFalse(result.accepted)
        self.assertIn(audit.MISSING_HELD_OUT_BASELINE, result.reject_reasons)
        self.assertIn(
            audit.THRESHOLDS_TUNED_ON_EVALUATION_SPLIT, result.fail_reasons
        )
        with self.assertRaises(audit.EvaluationSplitLeakageError):
            audit.verify_calibration_claim(tampered)

    def test_builder_refuses_to_tune_on_evaluation_split_data(self):
        with self.assertRaises(audit.EvaluationSplitLeakageError) as caught:
            dossier(evaluation=EVALUATION + (record("s1", 0.3, correct=True),))
        self.assertEqual(caught.exception.verdict, audit.FAIL)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, caught.exception.reasons)

    def test_errors_carry_machine_readable_reasons(self):
        error = audit.EvaluationSplitLeakageError((audit.EVALUATION_SPLIT_LEAKAGE,))
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.verdict, audit.FAIL)
        self.assertIn(audit.EVALUATION_SPLIT_LEAKAGE, str(error))
        rejected = audit.CalibrationClaimRejected((audit.MISSING_HELD_OUT_BASELINE,))
        self.assertEqual(rejected.verdict, audit.REJECT)
        self.assertNotIsInstance(rejected, audit.EvaluationSplitLeakageError)


class ClaimValidationTests(unittest.TestCase):
    def test_claim_id_must_be_trimmed_text(self):
        with self.assertRaises(ValueError):
            audit.CalibrationClaim(" padded ")
        with self.assertRaises(ValueError):
            audit.CalibrationClaim("")
        with self.assertRaises(TypeError):
            audit.CalibrationClaim(3)

    def test_claim_membership_must_be_identifier_tuples(self):
        with self.assertRaises(TypeError):
            audit.CalibrationClaim("claim-1", selection_case_ids="s1")
        with self.assertRaises(ValueError):
            audit.CalibrationClaim("claim-1", evaluation_case_ids=(" e1",))

    def test_claim_evidence_objects_are_type_checked(self):
        with self.assertRaises(TypeError):
            audit.CalibrationClaim("claim-1", threshold_selection=object())
        with self.assertRaises(TypeError):
            audit.CalibrationClaim("claim-1", report=object())

    def test_claim_is_frozen(self):
        claim = audit.CalibrationClaim("claim-1")
        with self.assertRaises(FrozenInstanceError):
            claim.claim_id = "claim-2"

    def test_audit_requires_a_calibration_claim(self):
        with self.assertRaises(TypeError):
            audit.audit_calibration_claim({"claim_id": "claim-1"})

    def test_raw_case_arguments_must_be_supplied_together(self):
        with self.assertRaises(ValueError):
            audit.audit_calibration_claim(acceptable_claim(), selection_cases=SELECTION)
        with self.assertRaises(ValueError):
            audit.audit_calibration_claim(acceptable_claim(), evaluation_cases=EVALUATION)

    def test_raw_case_arguments_must_be_case_records(self):
        with self.assertRaises(TypeError):
            audit.audit_calibration_claim(
                acceptable_claim(),
                selection_cases=({"case_id": "s1"},),
                evaluation_cases=EVALUATION,
            )

    def test_dossier_requires_its_documented_blocks(self):
        built = dossier()
        with self.assertRaises(TypeError):
            audit.CalibrationDossier(object(), built.report, built.leakage)
        with self.assertRaises(TypeError):
            audit.CalibrationDossier(built.threshold_selection, object(), built.leakage)
        with self.assertRaises(TypeError):
            audit.CalibrationDossier(built.threshold_selection, built.report, object())

    def test_case_record_count_is_bounded(self):
        with self.assertRaises(ValueError):
            audit.check_split_leakage(
                tuple("s" * 3 for _ in range(audit.MAX_CASES + 1)), ()
            )


class MetricSemanticsTests(unittest.TestCase):
    def test_abstention_metrics_reuse_the_rubric_decision_definition(self):
        claim = acceptable_claim()
        rubric_metrics = compute_calibration_metrics(
            [HeldOutCase(case.candidate, case.correct) for case in EVALUATION],
            thresholds=claim.threshold_selection.thresholds,
        )
        self.assertEqual(claim.report.abstention, rubric_metrics)
        self.assertEqual(claim.report.abstention.case_count, len(EVALUATION))

    def test_tuning_only_moves_the_abstention_boundary(self):
        selection = audit.select_abstention_threshold(SELECTION, grid=(0.2,))
        self.assertIsInstance(selection.thresholds, RubricThresholds)
        self.assertEqual(selection.thresholds.answer_confidence, 0.8)
        self.assertEqual(selection.thresholds.qualified_confidence, 0.2)

    def test_threshold_mapping_is_monotone(self):
        points = [audit.thresholds_for(point).qualified_confidence for point in (0.0, 0.5, 1.0)]
        self.assertEqual(points, sorted(points))

    def test_objective_value_is_the_documented_abstention_f1(self):
        trials = audit.compute_threshold_trials(SELECTION, grid=(0.95,))
        self.assertAlmostEqual(
            trials[0].objective_value,
            2.0 * (2.0 / 3.0) * 1.0 / ((2.0 / 3.0) + 1.0),
        )
        self.assertTrue(math.isfinite(trials[0].objective_value))


if __name__ == "__main__":
    unittest.main()
