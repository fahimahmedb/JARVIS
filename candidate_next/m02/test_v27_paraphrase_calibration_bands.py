"""Acceptance tests for the V27-M02 paraphrase calibration bands.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_paraphrase_calibration_bands.py

All fixtures are synthetic and local.  No test skips, performs network I/O,
calls a model, or treats fit-split metrics as held-out evidence.  The one
subprocess test only re-runs the deterministic, offline reproduction command.
"""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_paraphrase_calibration_bands import (
    BAND_HIGH,
    BAND_LOW,
    BAND_MEDIUM,
    CALIBRATION_METRICS_ON_FIT_EXAMPLES,
    DUPLICATE_CASE_ID,
    EMPTY_CALIBRATION_SPLIT,
    EMPTY_EVALUATION_SPLIT,
    FAIL,
    INSUFFICIENT_PARAPHRASE_FAMILIES,
    MAX_CASES,
    MISSING_NEGATIVE_CONTROL_SLICE,
    MISSING_OUT_OF_DOMAIN_SLICE,
    MIN_PARAPHRASE_FAMILIES,
    OBJECTIVE_ABSTENTION_F1,
    PASS,
    SLICE_NEGATIVE_CONTROL,
    SLICE_OUT_OF_DOMAIN,
    SPLIT_EVALUATION,
    SPLIT_FIT,
    CalibrationCase,
    band_of,
    build_demo_dataset,
    calibrate_and_report,
    fit_threshold,
    main,
    wilson_interval,
)

MODULE_PATH = pathlib.Path(__file__).resolve().parent / "v27_paraphrase_calibration_bands.py"
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

FAMILIES = ("family:lexical", "family:syntactic", "family:semantic")


def case(
    case_id,
    family="family:lexical",
    split=SPLIT_EVALUATION,
    slice_id=SLICE_NEGATIVE_CONTROL,
    confidence=0.9,
    correct=True,
    text=None,
):
    return CalibrationCase(
        case_id=case_id,
        family=family,
        split=split,
        slice_id=slice_id,
        answer_text=text or f"answer for {case_id}",
        confidence=confidence,
        correct=correct,
    )


def nominal_cases():
    """Three families, both splits, negative-control and out-of-domain slices."""

    slices = (SLICE_NEGATIVE_CONTROL, SLICE_OUT_OF_DOMAIN, "nominal")
    confidences = (0.95, 0.75, 0.45, 0.25)
    cases = []
    for family_index, family in enumerate(FAMILIES):
        for case_index, confidence in enumerate(confidences):
            correct = confidence >= 0.45
            for split in (SPLIT_FIT, SPLIT_EVALUATION):
                cases.append(
                    case(
                        f"{split}-{family_index}-{case_index}",
                        family=family,
                        split=split,
                        slice_id=slices[case_index % len(slices)],
                        confidence=confidence,
                        correct=correct,
                    )
                )
    return cases


def defect_codes(report):
    return [defect["code"] for defect in report["defects"]]


class NominalCalibrationTests(unittest.TestCase):
    def test_report_passes_for_three_families(self):
        report = calibrate_and_report(nominal_cases())
        self.assertEqual(report["status"], PASS)
        self.assertEqual(report["defects"], [])
        self.assertGreaterEqual(report["family_count"], MIN_PARAPHRASE_FAMILIES)
        self.assertEqual(sorted(report["families"]), sorted(FAMILIES))
        self.assertIn(report["threshold"], [i / 100 for i in range(101)])

    def test_every_family_band_has_counts_and_95ci(self):
        report = calibrate_and_report(nominal_cases())
        for family, family_report in report["families"].items():
            total = 0
            for band in (BAND_LOW, BAND_MEDIUM, BAND_HIGH):
                band_report = family_report["bands"][band]
                total += band_report["sample_count"]
                self.assertGreaterEqual(band_report["sample_count"], 0)
                low, high = band_report["accuracy_ci95"]
                if band_report["accuracy"] is None:
                    self.assertIsNone(low)
                    self.assertIsNone(high)
                else:
                    self.assertLessEqual(low, band_report["accuracy"])
                    self.assertLessEqual(band_report["accuracy"], high)
                    self.assertGreaterEqual(low, 0.0)
                    self.assertLessEqual(high, 1.0)
                a_low, a_high = band_report["answer_rate_ci95"]
                if band_report["answer_rate"] is not None:
                    self.assertLessEqual(a_low, band_report["answer_rate"])
                    self.assertLessEqual(band_report["answer_rate"], a_high)
            self.assertEqual(total, family_report["sample_count"])
            self.assertGreater(family_report["sample_count"], 0)

    def test_threshold_selected_on_fit_split_only(self):
        cases = nominal_cases()
        fit_count = sum(c.split == SPLIT_FIT for c in cases)
        eval_count = sum(c.split == SPLIT_EVALUATION for c in cases)
        report = calibrate_and_report(cases)
        selection = report["threshold_selection"]
        self.assertEqual(selection["objective"], OBJECTIVE_ABSTENTION_F1)
        self.assertEqual(selection["fit_case_count"], fit_count)
        self.assertEqual(report["evaluation_case_count"], eval_count)
        self.assertEqual(
            report["threshold"], fit_threshold([c for c in cases if c.split == SPLIT_FIT])["threshold"]
        )

    def test_report_is_json_serializable(self):
        report = calibrate_and_report(build_demo_dataset())
        payload = json.dumps(report, sort_keys=True)
        self.assertIn("\"status\": \"PASS\"", payload)
        self.assertEqual(json.loads(payload)["threshold"], report["threshold"])

    def test_deterministic_reproduction_command(self):
        completed = subprocess.run(
            [sys.executable, str(MODULE_PATH)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        again = subprocess.run(
            [sys.executable, str(MODULE_PATH)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.stdout, again.stdout)
        payload = json.loads(completed.stdout)
        report = calibrate_and_report(build_demo_dataset())
        self.assertEqual(payload["threshold"], report["threshold"])
        self.assertEqual(payload["status"], PASS)
        self.assertEqual(payload["objective"], OBJECTIVE_ABSTENTION_F1)
        self.assertEqual(payload["family_count"], report["family_count"])

    def test_main_returns_zero_on_demo_dataset(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            exit_code = main(None)
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["status"], PASS)

    def test_report_is_input_order_independent(self):
        cases = nominal_cases()
        reordered = list(reversed(cases))
        self.assertEqual(
            json.dumps(calibrate_and_report(cases), sort_keys=True),
            json.dumps(calibrate_and_report(reordered), sort_keys=True),
        )

    def test_demo_dataset_has_all_coverage_gates(self):
        report = calibrate_and_report(build_demo_dataset())
        self.assertEqual(report["status"], PASS)
        for family_report in report["families"].values():
            self.assertIn(SLICE_NEGATIVE_CONTROL, family_report["slice_ids"])
            self.assertIn(SLICE_OUT_OF_DOMAIN, family_report["slice_ids"])


class BandAndIntervalBoundaryTests(unittest.TestCase):
    def test_band_edges_are_inclusive_upward(self):
        self.assertEqual(band_of(0.0), BAND_LOW)
        self.assertEqual(band_of(0.4999), BAND_LOW)
        self.assertEqual(band_of(0.5), BAND_MEDIUM)
        self.assertEqual(band_of(0.7999), BAND_MEDIUM)
        self.assertEqual(band_of(0.8), BAND_HIGH)
        self.assertEqual(band_of(1.0), BAND_HIGH)

    def test_band_of_rejects_out_of_range_confidence(self):
        for bad in (-0.01, 1.01, float("nan"), True, "0.5"):
            with self.assertRaises((ValueError, TypeError)):
                band_of(bad)

    def test_wilson_interval_boundaries(self):
        self.assertEqual(wilson_interval(0, 0), (None, None))
        low, high = wilson_interval(0, 10)
        self.assertEqual(low, 0.0)
        self.assertGreater(high, 0.0)
        low, high = wilson_interval(10, 10)
        self.assertEqual(high, 1.0)
        self.assertLess(low, 1.0)
        low, high = wilson_interval(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertLessEqual(low, high)

    def test_wilson_interval_rejects_invalid_counts(self):
        for successes, total in ((-1, 10), (11, 10), (1, 0), ("1", 10)):
            with self.assertRaises((ValueError, TypeError)):
                wilson_interval(successes, total)

    def test_empty_band_reports_none_metrics(self):
        cases = []
        for family_index, family in enumerate(FAMILIES):
            for split in (SPLIT_FIT, SPLIT_EVALUATION):
                cases.append(
                    case(
                        f"{split}-{family_index}-high",
                        family=family,
                        split=split,
                        slice_id=SLICE_OUT_OF_DOMAIN,
                        confidence=0.95,
                        correct=True,
                    )
                )
                cases.append(
                    case(
                        f"{split}-{family_index}-low",
                        family=family,
                        split=split,
                        slice_id=SLICE_NEGATIVE_CONTROL,
                        confidence=0.15,
                        correct=False,
                    )
                )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], PASS)
        medium = report["families"][FAMILIES[0]]["bands"][BAND_MEDIUM]
        self.assertEqual(medium["sample_count"], 0)
        self.assertIsNone(medium["answer_rate"])
        self.assertIsNone(medium["accuracy"])
        self.assertEqual(medium["accuracy_ci95"], [None, None])

    def test_threshold_tie_prefers_larger_fail_closed_value(self):
        fit = [
            case("fit-good", split=SPLIT_FIT, confidence=0.9, correct=True),
            case("fit-bad", split=SPLIT_FIT, confidence=0.1, correct=False),
        ]
        selection = fit_threshold(fit)
        self.assertEqual(selection["threshold"], 0.9)
        self.assertEqual(selection["objective_value"], 1.0)

    def test_fit_threshold_rejects_evaluation_split(self):
        with self.assertRaises(ValueError):
            fit_threshold([case("eval-only", split=SPLIT_EVALUATION)])

    def test_fit_threshold_rejects_empty_and_mixed_input(self):
        with self.assertRaises(ValueError):
            fit_threshold([])
        with self.assertRaises(ValueError):
            fit_threshold(
                [
                    case("fit-ok", split=SPLIT_FIT),
                    case("eval-leak", split=SPLIT_EVALUATION),
                ]
            )


class StructuralValidationTests(unittest.TestCase):
    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            calibrate_and_report([])

    def test_non_case_elements_are_rejected(self):
        with self.assertRaises(TypeError):
            calibrate_and_report(["not-a-case"])
        with self.assertRaises(TypeError):
            calibrate_and_report("cases")

    def test_case_count_cap(self):
        oversized = [
            case(
                f"cap-{index}",
                family=FAMILIES[index % len(FAMILIES)],
                split=SPLIT_FIT if index % 2 else SPLIT_EVALUATION,
            )
            for index in range(MAX_CASES + 1)
        ]
        with self.assertRaises(ValueError):
            calibrate_and_report(oversized)

    def test_case_field_validation(self):
        with self.assertRaises(ValueError):
            case("bad-split", split="tuning")
        with self.assertRaises(TypeError):
            case("bad-correct", correct=1)
        with self.assertRaises(ValueError):
            case("bad-confidence", confidence=1.5)
        with self.assertRaises(TypeError):
            case("bool-confidence", confidence=True)
        with self.assertRaises(ValueError):
            case("nan-confidence", confidence=float("nan"))
        with self.assertRaises(ValueError):
            CalibrationCase(
                case_id=" ",
                family="family:lexical",
                split=SPLIT_FIT,
                slice_id=SLICE_NEGATIVE_CONTROL,
                answer_text="text",
                confidence=0.5,
                correct=True,
            )
        with self.assertRaises(ValueError):
            CalibrationCase(
                case_id="untrimmed",
                family="family:lexical",
                split=SPLIT_FIT,
                slice_id=SLICE_NEGATIVE_CONTROL,
                answer_text=" padded ",
                confidence=0.5,
                correct=True,
            )


class NegativeAcceptanceTests(unittest.TestCase):
    def test_metrics_on_fit_examples_fail(self):
        """Same examples used to fit the threshold must fail the report."""

        cases = nominal_cases()
        leaked = [
            case(
                original.case_id,
                family=original.family,
                split=SPLIT_EVALUATION,
                slice_id=original.slice_id,
                confidence=original.confidence,
                correct=original.correct,
            )
            for original in (c for c in cases if c.split == SPLIT_FIT)
        ]
        report = calibrate_and_report(cases + leaked)
        self.assertEqual(report["status"], FAIL)
        self.assertIn(CALIBRATION_METRICS_ON_FIT_EXAMPLES, defect_codes(report))

    def test_identical_id_across_splits_is_leakage(self):
        cases = nominal_cases()
        cases.append(
            case(
                cases[0].case_id,
                family=cases[0].family,
                split=SPLIT_EVALUATION,
                slice_id=SLICE_OUT_OF_DOMAIN,
                confidence=0.6,
                correct=False,
            )
        )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        codes = defect_codes(report)
        self.assertIn(CALIBRATION_METRICS_ON_FIT_EXAMPLES, codes)
        self.assertIn(DUPLICATE_CASE_ID, codes)

    def test_family_without_negative_control_slice_fails(self):
        cases = []
        for family in FAMILIES:
            for split in (SPLIT_FIT, SPLIT_EVALUATION):
                cases.append(
                    case(
                        f"{split}-{family}-ood",
                        family=family,
                        split=split,
                        slice_id=SLICE_OUT_OF_DOMAIN,
                        confidence=0.7,
                        correct=True,
                    )
                )
                cases.append(
                    case(
                        f"{split}-{family}-nominal",
                        family=family,
                        split=split,
                        slice_id="nominal",
                        confidence=0.3,
                        correct=False,
                    )
                )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        self.assertIn(MISSING_NEGATIVE_CONTROL_SLICE, defect_codes(report))

    def test_family_without_out_of_domain_slice_fails(self):
        cases = []
        for family in FAMILIES:
            for split in (SPLIT_FIT, SPLIT_EVALUATION):
                cases.append(
                    case(
                        f"{split}-{family}-neg",
                        family=family,
                        split=split,
                        slice_id=SLICE_NEGATIVE_CONTROL,
                        confidence=0.7,
                        correct=True,
                    )
                )
                cases.append(
                    case(
                        f"{split}-{family}-nominal",
                        family=family,
                        split=split,
                        slice_id="nominal",
                        confidence=0.3,
                        correct=False,
                    )
                )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        self.assertIn(MISSING_OUT_OF_DOMAIN_SLICE, defect_codes(report))

    def test_only_two_families_fail(self):
        cases = []
        for family in FAMILIES[:2]:
            for split in (SPLIT_FIT, SPLIT_EVALUATION):
                for slice_id in (SLICE_NEGATIVE_CONTROL, SLICE_OUT_OF_DOMAIN):
                    cases.append(
                        case(
                            f"{split}-{family}-{slice_id}",
                            family=family,
                            split=split,
                            slice_id=slice_id,
                            confidence=0.8,
                            correct=True,
                        )
                    )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        codes = defect_codes(report)
        self.assertIn(INSUFFICIENT_PARAPHRASE_FAMILIES, codes)
        self.assertEqual(report["family_count"], 2)

    def test_missing_fit_split_fails_with_empty_threshold(self):
        cases = [c for c in nominal_cases() if c.split == SPLIT_EVALUATION]
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        self.assertIn(EMPTY_CALIBRATION_SPLIT, defect_codes(report))
        self.assertIsNone(report["threshold"])

    def test_missing_evaluation_split_fails(self):
        cases = [c for c in nominal_cases() if c.split == SPLIT_FIT]
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        codes = defect_codes(report)
        self.assertIn(EMPTY_EVALUATION_SPLIT, codes)
        self.assertIn(INSUFFICIENT_PARAPHRASE_FAMILIES, codes)
        self.assertEqual(report["evaluation_case_count"], 0)

    def test_duplicate_case_id_fails(self):
        cases = nominal_cases()
        cases.append(
            case(
                cases[-1].case_id,
                family=cases[-1].family,
                split=SPLIT_EVALUATION,
                slice_id=SLICE_NEGATIVE_CONTROL,
                confidence=0.5,
                correct=True,
            )
        )
        report = calibrate_and_report(cases)
        self.assertEqual(report["status"], FAIL)
        self.assertIn(DUPLICATE_CASE_ID, defect_codes(report))

    def test_failed_report_still_exposes_metrics(self):
        report = calibrate_and_report(
            [c for c in nominal_cases() if c.split == SPLIT_FIT]
        )
        self.assertEqual(report["status"], FAIL)
        self.assertGreater(report["fit_case_count"], 0)
        self.assertIn("threshold_selection", report)


if __name__ == "__main__":
    unittest.main()
