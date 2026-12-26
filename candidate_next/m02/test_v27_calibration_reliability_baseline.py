"""Acceptance tests for the calibration reliability baseline harness.

All fixtures are synthetic, fixed, in-memory cases with independent held-out
correctness labels.  No network, model, wall clock, randomness, registry or
production surface is touched.  Run from the repository root with the
Controller's exact unittest discovery command.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
import hashlib
import json
import math
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import v27_calibration_reliability_baseline as base  # noqa: E402


def case(case_id, confidence, correct):
    return base.FixtureCase(case_id, confidence, correct)


BASE_CASES = (
    case("f1", 0.95, True),
    case("f2", 0.90, False),
    case("f3", 0.55, True),
    case("f4", 0.45, False),
)

MANIFEST = base.FixtureManifest("fixture-v1", BASE_CASES)
PROVENANCE = base.RunProvenance(
    model="mimo-v2.6-flash",
    prompt="prompt/calibration-v27",
    dataset="fixtures/fixed-v1",
)


def build(manifest=MANIFEST, seed=12345, grid=base.DEFAULT_SWEEP_GRID,
          provenance=PROVENANCE):
    return base.run_calibration_baseline(
        manifest, seed=seed, grid=grid, provenance=provenance
    )


def refused(**kwargs):
    """Run the baseline and capture its fail-closed refusal."""

    kwargs.setdefault("manifest", MANIFEST)
    kwargs.setdefault("seed", 12345)
    kwargs.setdefault("provenance", PROVENANCE)
    try:
        base.run_calibration_baseline(**kwargs)
    except base.CalibrationBaselineError as error:
        return error
    raise AssertionError("CalibrationBaselineError was not raised")


class FixtureCaseTests(unittest.TestCase):
    def test_case_stores_identity_label_and_correctness(self):
        item = case("f7", 0.42, False)
        self.assertEqual(item.case_id, "f7")
        self.assertEqual(item.confidence_label, 0.42)
        self.assertIs(item.correct, False)
        self.assertFalse(item.missing_label)
        self.assertEqual(
            item.as_dict(),
            {"case_id": "f7", "confidence_label": 0.42, "correct": False},
        )

    def test_omitted_confidence_label_is_representable_but_flagged(self):
        item = base.FixtureCase("f8", None, True)
        self.assertIsNone(item.confidence_label)
        self.assertTrue(item.missing_label)

    def test_case_id_must_be_trimmed_non_empty_text(self):
        for bad in ("", "  ", " padded", "padded ", "\tcase"):
            with self.assertRaises(ValueError):
                case(bad, 0.5, True)
        with self.assertRaises(ValueError):
            case("x" * 129, 0.5, True)
        with self.assertRaises(TypeError):
            case(7, 0.5, True)

    def test_confidence_label_must_be_a_finite_probability(self):
        for bad in (1.5, -0.1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                case("f1", bad, True)
        for bad in (True, "0.5", object(), 0j):
            with self.assertRaises(TypeError):
                case("f1", bad, True)

    def test_confidence_label_accepts_boundary_probabilities(self):
        self.assertEqual(case("lo", 0.0, True).confidence_label, 0.0)
        self.assertEqual(case("hi", 1, True).confidence_label, 1)
        self.assertEqual(case("int", 1, True).confidence_label, 1)

    def test_correct_must_be_a_strict_bool(self):
        for bad in (1, 0, "true", None):
            with self.assertRaises(TypeError):
                case("f1", 0.5, bad)

    def test_case_is_frozen(self):
        item = case("f1", 0.5, True)
        with self.assertRaises(FrozenInstanceError):
            item.correct = False


class FixtureManifestTests(unittest.TestCase):
    def test_manifest_records_identity_cases_and_digest(self):
        self.assertEqual(MANIFEST.case_ids, ("f1", "f2", "f3", "f4"))
        self.assertEqual(len(MANIFEST.sha256), 64)
        self.assertEqual(MANIFEST.sha256, MANIFEST.sha256)

    def test_manifest_digest_changes_when_a_label_flips(self):
        tampered = base.FixtureManifest(
            "fixture-v1", BASE_CASES[:3] + (case("f4", 0.45, True),)
        )
        self.assertNotEqual(tampered.sha256, MANIFEST.sha256)

    def test_manifest_digest_changes_when_a_confidence_moves(self):
        tampered = base.FixtureManifest(
            "fixture-v1", BASE_CASES[:1] + (case("f2", 0.91, False),) + BASE_CASES[2:]
        )
        self.assertNotEqual(tampered.sha256, MANIFEST.sha256)

    def test_manifest_rejects_empty_and_duplicate_cases(self):
        with self.assertRaises(ValueError):
            base.FixtureManifest("empty", ())
        with self.assertRaises(ValueError):
            base.FixtureManifest(
                "dup", (case("f1", 0.5, True), case("f1", 0.6, False))
            )

    def test_manifest_requires_only_fixture_cases(self):
        with self.assertRaises(TypeError):
            base.FixtureManifest("bad", ({"case_id": "f1"},))
        with self.assertRaises(TypeError):
            base.FixtureManifest("bad", "f1")
        with self.assertRaises(TypeError):
            base.FixtureManifest("bad", 7)

    def test_manifest_name_is_trimmed_text(self):
        for bad in ("", " padded", "x" * 129):
            with self.assertRaises(ValueError):
                base.FixtureManifest(bad, BASE_CASES)
        with self.assertRaises(TypeError):
            base.FixtureManifest(7, BASE_CASES)

    def test_manifest_accepts_any_non_string_iterable_once(self):
        built = base.FixtureManifest("gen", (item for item in BASE_CASES))
        self.assertEqual(built.case_ids, ("f1", "f2", "f3", "f4"))

    def test_manifest_as_dict_is_json_serializable(self):
        payload = MANIFEST.as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertEqual(payload["case_count"], 4)
        self.assertEqual(payload["sha256"], MANIFEST.sha256)

    def test_manifest_is_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            MANIFEST.name = "other"


class RunProvenanceTests(unittest.TestCase):
    def test_provenance_records_model_prompt_and_dataset_hashes(self):
        hashes = PROVENANCE.hashes
        self.assertEqual(
            hashes["model_sha256"],
            hashlib.sha256(b"mimo-v2.6-flash").hexdigest(),
        )
        self.assertEqual(
            hashes["prompt_sha256"],
            hashlib.sha256(b"prompt/calibration-v27").hexdigest(),
        )
        self.assertEqual(
            hashes["dataset_sha256"],
            hashlib.sha256(b"fixtures/fixed-v1").hexdigest(),
        )

    def test_provenance_hashes_are_deterministic(self):
        twin = base.RunProvenance(
            model="mimo-v2.6-flash",
            prompt="prompt/calibration-v27",
            dataset="fixtures/fixed-v1",
        )
        self.assertEqual(twin.hashes, PROVENANCE.hashes)
        other = base.RunProvenance("glm-5.3", "prompt/calibration-v27", "d")
        self.assertNotEqual(other.hashes["model_sha256"], PROVENANCE.hashes["model_sha256"])

    def test_provenance_fields_are_strict_text(self):
        for field in ("model", "prompt", "dataset"):
            with self.assertRaises(ValueError):
                base.RunProvenance(**{**self._values(), field: ""})
            with self.assertRaises(ValueError):
                base.RunProvenance(**{**self._values(), field: " padded"})
            with self.assertRaises(TypeError):
                base.RunProvenance(**{**self._values(), field: 7})
        with self.assertRaises(ValueError):
            base.RunProvenance("m" * 129, "p", "d")
        with self.assertRaises(ValueError):
            base.RunProvenance("m", "p", "d" * 129)
        with self.assertRaises(ValueError):
            base.RunProvenance("m", "p", "x" * 8193)

    def test_provenance_as_dict_is_json_serializable(self):
        payload = PROVENANCE.as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertIn("model_sha256", payload)
        self.assertIn("prompt_sha256", payload)
        self.assertIn("dataset_sha256", payload)

    @staticmethod
    def _values():
        return {"model": "m", "prompt": "p", "dataset": "d"}


class NominalRunTests(unittest.TestCase):
    """Nominal acceptance: bins, ECE and threshold sensitivity on fixtures."""

    def test_run_reports_reliability_bins_and_ece_on_fixed_fixtures(self):
        run = build()
        reliability = run.reliability
        self.assertEqual(reliability.case_count, 4)
        self.assertEqual(reliability.bin_count, base.RELIABILITY_BINS)
        self.assertEqual(sum(b.count for b in reliability.bins), 4)
        self.assertEqual([b.index for b in reliability.bins], [4, 5, 9])
        by_index = {b.index: b for b in reliability.bins}
        self.assertEqual(by_index[9].count, 2)
        self.assertAlmostEqual(by_index[9].mean_confidence, 0.925)
        self.assertAlmostEqual(by_index[9].accuracy, 0.5)
        self.assertAlmostEqual(by_index[9].absolute_error, 0.425)
        self.assertAlmostEqual(by_index[5].accuracy, 1.0)
        self.assertAlmostEqual(by_index[4].accuracy, 0.0)

    def test_expected_calibration_error_matches_hand_computation(self):
        run = build()
        # 0.425 * 2/4 + 0.45 * 1/4 + 0.45 * 1/4
        self.assertAlmostEqual(run.expected_calibration_error, 0.4375)
        self.assertAlmostEqual(run.reliability.max_calibration_error, 0.45)
        self.assertAlmostEqual(run.reliability.mean_confidence, 0.7125)
        self.assertAlmostEqual(run.reliability.observed_accuracy, 0.5)
        self.assertAlmostEqual(run.reliability.calibration_in_the_large, 0.2125)

    def test_run_reports_abstention_threshold_sensitivity(self):
        run = build()
        self.assertEqual(len(run.sensitivity), len(base.DEFAULT_SWEEP_GRID))
        self.assertEqual(
            tuple(t.threshold for t in run.sensitivity), base.DEFAULT_SWEEP_GRID
        )
        by_threshold = {t.threshold: t for t in run.sensitivity}
        self.assertEqual(by_threshold[0.50].answered_count, 3)
        self.assertEqual(by_threshold[0.50].abstained_count, 1)
        self.assertEqual(by_threshold[0.55].answered_count, 3)
        self.assertEqual(by_threshold[0.95].answered_count, 1)
        self.assertEqual(by_threshold[0.95].abstained_count, 3)
        self.assertEqual(by_threshold[1.00].answered_count, 0)
        self.assertAlmostEqual(by_threshold[0.95].objective_value, 0.8)

    def test_run_selects_the_most_conservative_best_threshold(self):
        run = build()
        self.assertEqual(run.selected_threshold, 0.95)
        self.assertEqual(run.best_trial.threshold, 0.95)
        self.assertAlmostEqual(run.best_trial.objective_value, 0.8)
        self.assertAlmostEqual(run.best_trial.abstention_recall, 1.0)
        self.assertAlmostEqual(run.best_trial.abstention_precision, 2.0 / 3.0)

    def test_run_records_fixture_manifest_and_provenance_hashes(self):
        run = build()
        self.assertEqual(run.seed, 12345)
        self.assertEqual(run.fixture_manifest_sha256, MANIFEST.sha256)
        self.assertEqual(run.model_sha256, PROVENANCE.hashes["model_sha256"])
        self.assertEqual(run.prompt_sha256, PROVENANCE.hashes["prompt_sha256"])
        self.assertEqual(run.dataset_sha256, PROVENANCE.hashes["dataset_sha256"])

    def test_run_reports_every_sensitivity_trial_case(self):
        run = build()
        for trial in run.sensitivity:
            self.assertEqual(trial.case_count, 4)
            self.assertEqual(
                trial.answered_count + trial.abstained_count, 4
            )
            self.assertTrue(math.isfinite(trial.objective_value))

    def test_run_makes_no_network_calls(self):
        with mock.patch(
            "socket.socket", side_effect=AssertionError("network access attempted")
        ), mock.patch(
            "urllib.request.urlopen",
            side_effect=AssertionError("network access attempted"),
        ):
            build()

    def test_limits_state_the_local_non_qualification_scope(self):
        joined = " ".join(base.LIMITS)
        self.assertIn("never establishes truth", joined)
        self.assertIn("not a product or model qualification", joined)


class DeterminismTests(unittest.TestCase):
    def test_identical_inputs_produce_identical_runs(self):
        self.assertEqual(build(), build())
        self.assertEqual(build().run_id, build().run_id)

    def test_run_identifier_is_a_sha256_digest(self):
        run = build()
        self.assertEqual(len(run.run_id), 64)
        self.assertEqual(run.run_id, run.run_id)
        self.assertRegex(run.run_id, r"^[0-9a-f]{64}$")

    def test_changing_the_seed_changes_the_run_identifier(self):
        self.assertNotEqual(build(seed=1).run_id, build(seed=2).run_id)

    def test_changing_the_grid_changes_the_run_identifier(self):
        coarse = build(grid=(0.5, 0.95))
        self.assertNotEqual(coarse.run_id, build().run_id)

    def test_changing_provenance_changes_the_run_identifier(self):
        other = base.run_calibration_baseline(
            MANIFEST,
            seed=12345,
            provenance=base.RunProvenance("glm-5.3", "prompt/other", "d1"),
        )
        self.assertNotEqual(other.run_id, build().run_id)

    def test_changing_a_fixture_changes_the_run_identifier(self):
        tampered = base.FixtureManifest(
            "fixture-v1", BASE_CASES[:3] + (case("f4", 0.46, False),)
        )
        self.assertNotEqual(
            build(manifest=tampered).run_id, build().run_id
        )

    def test_run_does_not_read_the_wall_clock_or_randomness(self):
        with mock.patch(
            "time.time", side_effect=AssertionError("wall clock read")
        ), mock.patch(
            "random.random", side_effect=AssertionError("randomness read")
        ):
            self.assertEqual(build().run_id, build().run_id)


class BoundaryTests(unittest.TestCase):
    def test_single_case_fixture_completes_a_full_run(self):
        solo = base.FixtureManifest(
            "solo", (base.FixtureCase("only", 1.0, True),)
        )
        run = build(manifest=solo, grid=(0.5, 1.0))
        self.assertEqual(run.reliability.case_count, 1)
        self.assertEqual(len(run.reliability.bins), 1)
        self.assertAlmostEqual(run.expected_calibration_error, 0.0)
        self.assertEqual(run.sensitivity[-1].answered_count, 1)
        self.assertEqual(run.sensitivity[-1].abstained_count, 0)
        # Undefined abstention recall scores zero everywhere: every tie is
        # broken toward the highest, most conservative threshold.
        self.assertEqual(run.selected_threshold, 1.0)

    def test_zero_confidence_is_binned_and_swept_at_the_edges(self):
        zero = base.FixtureManifest(
            "zero", (base.FixtureCase("z", 0.0, False),)
        )
        run = build(manifest=zero, grid=(0.0, 0.5))
        self.assertEqual(run.reliability.bins[0].index, 0)
        self.assertAlmostEqual(run.reliability.calibration_in_the_large, -0.0)
        self.assertEqual(run.sensitivity[0].answered_count, 1)
        self.assertEqual(run.sensitivity[1].answered_count, 0)

    def test_bin_boundaries_are_half_open_with_the_last_bin_closed(self):
        labels = (0.0, 0.09, 0.1, 0.95, 1.0)
        manifest = base.FixtureManifest(
            "edges",
            tuple(
                base.FixtureCase(f"e{i}", label, label >= 0.5)
                for i, label in enumerate(labels)
            ),
        )
        run = build(manifest=manifest, grid=(0.5,))
        by_index = {b.index: b for b in run.reliability.bins}
        self.assertEqual(sorted(by_index), [0, 1, 9])
        self.assertEqual(by_index[0].count, 2)
        self.assertEqual(by_index[1].count, 1)
        self.assertEqual(by_index[9].count, 2)

    def test_single_point_grid_is_a_complete_sweep(self):
        run = build(grid=(0.5,))
        self.assertEqual(len(run.sensitivity), 1)
        self.assertEqual(run.sensitivity[0].threshold, 0.5)
        self.assertEqual(run.selected_threshold, 0.5)

    def test_seed_bounds_are_enforced(self):
        self.assertEqual(build(seed=0).seed, 0)
        self.assertEqual(build(seed=base.MAX_SEED - 1).seed, base.MAX_SEED - 1)
        with self.assertRaises(ValueError):
            build(seed=-1)
        with self.assertRaises(ValueError):
            build(seed=base.MAX_SEED)
        for bad in (True, 5.0, "7"):
            with self.assertRaises(TypeError):
                build(seed=bad)

    def test_grid_entries_are_strictly_bounded(self):
        for bad in ((1.5,), (-0.1,), (float("nan"),), (float("inf"),)):
            with self.assertRaises(ValueError):
                build(grid=bad)
        for bad in ((True,), (None,), (object(),)):
            with self.assertRaises(TypeError):
                build(grid=bad)
        with self.assertRaises(ValueError):
            build(grid=(0.5, 0.5))
        with self.assertRaises(ValueError):
            build(grid=tuple(point / 100.0 for point in range(102)))
        with self.assertRaises(TypeError):
            build(grid=0.5)

    def test_generator_grids_and_manifests_are_accepted_once(self):
        run = build(grid=(point for point in (0.5, 0.95)))
        self.assertEqual(run.grid, (0.5, 0.95))
        self.assertEqual(len(run.sensitivity), 2)
        generated = base.FixtureManifest("gen", (item for item in BASE_CASES))
        expected = base.FixtureManifest("gen", BASE_CASES)
        self.assertEqual(build(manifest=generated).run_id, build(manifest=expected).run_id)
        self.assertNotEqual(build(manifest=generated).run_id, build().run_id)

    def test_all_correct_and_all_incomplete_labels_are_handled(self):
        uniform = base.FixtureManifest(
            "uniform",
            tuple(case(f"u{i}", 0.7, True) for i in range(4)),
        )
        run = build(manifest=uniform, grid=(0.7,))
        self.assertAlmostEqual(run.expected_calibration_error, 0.3)
        self.assertEqual(run.sensitivity[0].answered_count, 4)
        self.assertEqual(run.sensitivity[0].abstention_recall, None)


class MissingIngredientTests(unittest.TestCase):
    """Negative acceptance: an incomplete run is refused fail-closed."""

    def test_run_without_fixture_manifest_is_refused(self):
        error = refused(manifest=None)
        self.assertEqual(error.reasons, (base.MISSING_FIXTURE_MANIFEST,))

    def test_run_without_fixed_seed_is_refused(self):
        error = refused(seed=None)
        self.assertEqual(error.reasons, (base.MISSING_FIXED_SEED,))

    def test_run_without_threshold_sweep_is_refused(self):
        error = refused(grid=None)
        self.assertEqual(error.reasons, (base.MISSING_THRESHOLD_SWEEP,))

    def test_run_with_empty_threshold_sweep_is_refused(self):
        error = refused(grid=())
        self.assertEqual(error.reasons, (base.MISSING_THRESHOLD_SWEEP,))

    def test_run_without_confidence_labels_is_refused(self):
        unlabeled = base.FixtureManifest(
            "unlabeled", BASE_CASES[:2] + (base.FixtureCase("f3", None, True),)
        )
        error = refused(manifest=unlabeled)
        self.assertEqual(error.reasons, (base.MISSING_CONFIDENCE_LABEL,))

    def test_every_unlabeled_case_still_refuses_the_whole_run(self):
        unlabeled = base.FixtureManifest(
            "unlabeled",
            (
                base.FixtureCase("u1", None, True),
                base.FixtureCase("u2", None, False),
            ),
        )
        error = refused(manifest=unlabeled)
        self.assertEqual(error.reasons, (base.MISSING_CONFIDENCE_LABEL,))

    def test_run_without_provenance_is_refused(self):
        error = refused(provenance=None)
        self.assertEqual(error.reasons, (base.MISSING_RUN_PROVENANCE,))

    def test_all_missing_ingredients_are_reported_together(self):
        error = refused(manifest=None, seed=None, grid=None, provenance=None)
        self.assertEqual(
            error.reasons,
            (
                base.MISSING_FIXTURE_MANIFEST,
                base.MISSING_FIXED_SEED,
                base.MISSING_THRESHOLD_SWEEP,
                base.MISSING_RUN_PROVENANCE,
            ),
        )

    def test_refusal_message_carries_the_reason_codes(self):
        error = refused(seed=None)
        self.assertIsInstance(error, ValueError)
        self.assertIn(base.MISSING_FIXED_SEED, str(error))
        self.assertNotIn(base.MISSING_FIXTURE_MANIFEST, str(error))

    def test_refusals_must_carry_known_non_empty_reasons(self):
        with self.assertRaises(ValueError):
            base.CalibrationBaselineError(())
        with self.assertRaises(ValueError):
            base.CalibrationBaselineError(("MADE_UP",))
        error = base.CalibrationBaselineError((base.MISSING_FIXED_SEED,))
        self.assertEqual(error.reasons, (base.MISSING_FIXED_SEED,))
        self.assertTrue(set(base.MISSING_REASONS).issuperset(error.reasons))

    def test_reliability_helper_refuses_unlabeled_cases(self):
        unlabeled = (base.FixtureCase("u1", None, True),)
        with self.assertRaises(base.CalibrationBaselineError) as caught:
            base.compute_fixture_reliability(unlabeled)
        self.assertEqual(caught.exception.reasons, (base.MISSING_CONFIDENCE_LABEL,))

    def test_sensitivity_helper_refuses_an_omitted_sweep(self):
        with self.assertRaises(base.CalibrationBaselineError) as caught:
            base.compute_fixture_sensitivity(BASE_CASES, grid=None)
        self.assertEqual(caught.exception.reasons, (base.MISSING_THRESHOLD_SWEEP,))
        with self.assertRaises(base.CalibrationBaselineError) as caught:
            base.compute_fixture_sensitivity(BASE_CASES, grid=())
        self.assertEqual(caught.exception.reasons, (base.MISSING_THRESHOLD_SWEEP,))

    def test_helper_refuses_empty_and_malformed_case_sets(self):
        with self.assertRaises(ValueError):
            base.compute_fixture_reliability(())
        with self.assertRaises(TypeError):
            base.compute_fixture_reliability(({"case_id": "f1"},))
        with self.assertRaises(ValueError):
            base.compute_fixture_reliability(BASE_CASES + (case("f1", 0.5, True),))

    def test_run_rejects_a_manifest_that_is_not_a_manifest(self):
        with self.assertRaises(TypeError):
            base.run_calibration_baseline(
                {"cases": []}, seed=1, provenance=PROVENANCE
            )
        with self.assertRaises(TypeError):
            build(provenance={"model": "m"})


class AdversarialTests(unittest.TestCase):
    def test_tampered_label_is_visible_in_the_manifest_digest(self):
        clean = build().fixture_manifest_sha256
        tampered = base.FixtureManifest(
            "fixture-v1", BASE_CASES[:3] + (case("f4", 0.45, True),)
        )
        self.assertNotEqual(tampered.sha256, clean)

    def test_reordered_fixtures_are_a_different_manifest(self):
        shuffled = base.FixtureManifest("fixture-v1", tuple(reversed(BASE_CASES)))
        self.assertNotEqual(shuffled.sha256, MANIFEST.sha256)

    def test_a_label_omitted_after_construction_still_refuses(self):
        item = base.FixtureCase("f9", 0.5, True)
        stripped = replace(item, confidence_label=None)
        error = refused(
            manifest=base.FixtureManifest("stripped", (stripped,))
        )
        self.assertEqual(error.reasons, (base.MISSING_CONFIDENCE_LABEL,))

    def test_malformed_case_values_fail_before_any_metric(self):
        with self.assertRaises(ValueError):
            build(manifest=base.FixtureManifest("bad", (case("f1", 1.5, True),)))
        with self.assertRaises(TypeError):
            build(manifest=base.FixtureManifest("bad", (case("f1", 0.5, 1),)))
        with self.assertRaises(ValueError):
            build(manifest=base.FixtureManifest("bad", (case("f1 ", 0.5, True),)))

    def test_report_payload_cannot_be_silently_widened(self):
        payload = build().as_dict()
        with self.assertRaises(ValueError):
            base.CalibrationBaselineRun(
                seed=build().seed,
                manifest=MANIFEST,
                provenance=PROVENANCE,
                grid=base.DEFAULT_SWEEP_GRID,
                reliability=build().reliability,
                sensitivity=build().sensitivity,
                run_id="",
            )
        self.assertEqual(payload["run_id"], build().run_id)

    def test_report_rejects_wrong_block_types(self):
        run = build()
        with self.assertRaises(TypeError):
            replace(run, provenance=object())
        with self.assertRaises(TypeError):
            replace(run, reliability=object())
        with self.assertRaises(ValueError):
            replace(run, grid=())
        with self.assertRaises(TypeError):
            replace(run, grid=(object(),))

    def test_undefined_abstention_objectives_score_zero_not_one(self):
        all_correct = base.FixtureManifest(
            "all-correct", tuple(case(f"a{i}", 0.6, True) for i in range(3))
        )
        run = build(manifest=all_correct, grid=(0.5, 0.9))
        self.assertTrue(all(t.objective_value == 0.0 for t in run.sensitivity))
        self.assertTrue(all(t.abstention_recall is None for t in run.sensitivity))
        self.assertEqual(run.selected_threshold, 0.9)


class ReportingTests(unittest.TestCase):
    def test_report_exposes_bins_ece_and_sensitivity_as_json(self):
        payload = build().as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertEqual(payload["seed"], 12345)
        self.assertEqual(
            payload["fixture"]["sha256"], MANIFEST.sha256
        )
        self.assertAlmostEqual(payload["expected_calibration_error"], 0.4375)
        self.assertEqual(len(payload["reliability"]["bins"]), 3)
        self.assertEqual(len(payload["sensitivity"]), 21)
        self.assertEqual(payload["selected_threshold"], 0.95)
        self.assertIn("model_sha256", payload["provenance"])
        self.assertIn("prompt_sha256", payload["provenance"])
        self.assertIn("dataset_sha256", payload["provenance"])

    def test_report_types_are_the_reused_metric_contracts(self):
        run = build()
        self.assertIsInstance(run.reliability, base.ReliabilityMetrics)
        self.assertIsInstance(run.sensitivity[0], base.ThresholdTrial)
        self.assertEqual(run.grid, base.DEFAULT_SWEEP_GRID)

    def test_run_is_frozen(self):
        run = build()
        with self.assertRaises(FrozenInstanceError):
            run.seed = 1

    def test_helper_reliability_and_sensitivity_match_the_run(self):
        reliability = base.compute_fixture_reliability(BASE_CASES)
        sensitivity = base.compute_fixture_sensitivity(BASE_CASES)
        run = build()
        self.assertEqual(reliability, run.reliability)
        self.assertEqual(sensitivity, run.sensitivity)

    def test_threshold_trials_cover_every_grid_point_exactly_once(self):
        run = build(grid=(0.2, 0.6, 1.0))
        self.assertEqual(
            tuple(t.threshold for t in run.sensitivity), (0.2, 0.6, 1.0)
        )
        self.assertEqual(len(run.sensitivity), 3)


if __name__ == "__main__":
    unittest.main()
