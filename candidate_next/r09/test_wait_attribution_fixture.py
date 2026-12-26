"""B165 R09 wait-attribution regression tests — DEV_CANDIDATE_ONLY.

Pure local synthetic regression fixture for the Opt runtime wait-attribution
fixes. No live or provider effects, no network, no daemon, no dashboard.

Run from the repo root:
    python3 -m unittest discover -s candidate_next/r09 -p test_wait_attribution_fixture.py
"""

from __future__ import annotations

import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from wait_attribution_fixture import (  # noqa: E402
    B129_OBSERVATION,
    OUTCOME_ATTRIBUTED,
    OUTCOME_NONE,
    OUTCOME_OVERLAP,
    OUTCOME_UNKNOWN,
    V18_WORKER_SAMPLES,
    WAIT_CATEGORIES,
    classify_attempt,
    summarize_worker_timeline,
)


def b129(evidence=None, **overrides):
    kwargs = {
        "worker_seconds": B129_OBSERVATION["worker_seconds"],
        "provider_span_seconds": B129_OBSERVATION["provider_span_seconds"],
        "ttft_seconds": B129_OBSERVATION["ttft_seconds"],
        "evidence": evidence,
    }
    kwargs.update(overrides)
    return classify_attempt(**kwargs)


class B129ResidualTests(unittest.TestCase):
    def test_residual_is_exact_and_never_attributed(self):
        result = b129()
        # Actual observation: worker 27.789183s vs provider span 26.556s.
        self.assertEqual(result["residual_seconds"], Decimal("1.233183"))
        self.assertTrue(result["residual_unattributed"])
        # TTFT is null, so no wait may be computed and no category is earned.
        self.assertIsNone(result["ttft_seconds"])
        self.assertIsNone(result["wait_seconds"])
        self.assertEqual(result["categories"], [])
        self.assertEqual(result["outcome"], OUTCOME_UNKNOWN)
        # Every category, provider included, stays an explicit unknown.
        self.assertEqual(result["uncertainty"], sorted(WAIT_CATEGORIES))
        self.assertNotIn("provider", result["categories"])

    def test_residual_stays_unattributed_even_with_ttft_observed(self):
        # A TTFT alone does not turn the residual into provider evidence.
        result = b129(ttft_seconds="0.812")
        self.assertEqual(result["residual_seconds"], Decimal("1.233183"))
        self.assertTrue(result["residual_unattributed"])
        self.assertEqual(result["categories"], [])
        self.assertEqual(result["outcome"], OUTCOME_UNKNOWN)

    def test_negative_seconds_are_not_observed_evidence(self):
        with self.assertRaises(ValueError):
            classify_attempt(evidence={"cpu": "-1"})
        with self.assertRaises(ValueError):
            classify_attempt(worker_seconds="nan")


class EvidenceDisciplineTests(unittest.TestCase):
    def test_missing_sources_never_fabricate_a_wait(self):
        result = classify_attempt()
        self.assertEqual(result["outcome"], OUTCOME_UNKNOWN)
        self.assertIsNone(result["wait_seconds"])
        self.assertEqual(result["categories"], [])
        # Lack of source is NOT the same as an observed absence of wait.
        self.assertNotEqual(result["outcome"], OUTCOME_NONE)

    def test_observed_zero_evidence_is_none_not_unknown(self):
        result = classify_attempt(evidence={"ready_queue": 0, "cpu": "0"})
        self.assertEqual(result["outcome"], OUTCOME_NONE)
        self.assertEqual(result["wait_seconds"], Decimal(0))
        self.assertEqual(result["categories"], [])
        self.assertEqual(result["observed_zero"], ["cpu", "ready_queue"])
        self.assertEqual(result["uncertainty"], sorted(set(WAIT_CATEGORIES) - {"cpu", "ready_queue"}))

    def test_ready_queue_attributed_only_from_exact_observed_interval(self):
        result = classify_attempt(evidence={"ready_queue": "1.5"})
        self.assertEqual(result["outcome"], OUTCOME_ATTRIBUTED)
        self.assertEqual(result["categories"], ["ready_queue"])
        self.assertEqual(result["wait_seconds"], Decimal("1.5"))

    def test_each_exact_source_maps_to_its_single_category(self):
        for category in WAIT_CATEGORIES:
            result = classify_attempt(evidence={category: "0.25"})
            self.assertEqual(result["outcome"], OUTCOME_ATTRIBUTED, category)
            self.assertEqual(result["categories"], [category])
            self.assertEqual(result["wait_seconds"], Decimal("0.25"))

    def test_unavailable_source_is_uncertainty_not_attribution(self):
        result = classify_attempt(
            evidence={"cpu": {"seconds": 2, "source_available": False}}
        )
        self.assertEqual(result["outcome"], OUTCOME_UNKNOWN)
        self.assertEqual(result["categories"], [])
        self.assertIn("cpu", result["uncertainty"])

    def test_mutually_compatible_categories_report_explicit_overlap(self):
        result = classify_attempt(
            evidence={"ready_queue": "1.5", "route_rpm": "0.4"}
        )
        # Compatible evidence stays an explicit overlap; no single winner.
        self.assertEqual(result["outcome"], OUTCOME_OVERLAP)
        self.assertEqual(result["categories"], ["ready_queue", "route_rpm"])
        self.assertEqual(result["durations"]["ready_queue"], Decimal("1.5"))
        self.assertEqual(result["durations"]["route_rpm"], Decimal("0.4"))

    def test_provider_category_needs_provider_evidence_not_residual(self):
        # Provider evidence earns the provider category...
        with_provider = classify_attempt(
            worker_seconds="27.789183",
            provider_span_seconds="26.556",
            evidence={"provider": "0.375"},
        )
        self.assertEqual(with_provider["categories"], ["provider"])
        self.assertTrue(with_provider["residual_unattributed"])
        # ...and an unknown category name is rejected outright.
        with self.assertRaises(ValueError):
            classify_attempt(evidence={"queue": 1})


class V18WorkerTimelineTests(unittest.TestCase):
    def test_transitions_observed_exactly(self):
        summary = summarize_worker_timeline(V18_WORKER_SAMPLES)
        self.assertEqual(
            summary["transitions"],
            [
                {"at": "20:18:25", "workers_before": 8, "workers_after": 3},
                {"at": "20:23:04", "workers_before": 3, "workers_after": 0},
            ],
        )
        # Zero WAIT and planned/parked empty in the actual observation.
        self.assertEqual(summary["recorded_wait_count"], 0)
        self.assertEqual(summary["fabricated_wait_count"], 0)
        self.assertEqual(summary["planned_or_parked"], "empty")
        self.assertFalse(summary["capacity_inference_across_gaps"])

    def test_gaps_stay_unknown_without_capacity_inference(self):
        summary = summarize_worker_timeline(V18_WORKER_SAMPLES)
        self.assertEqual(len(summary["gaps"]), 2)
        for gap in summary["gaps"]:
            # Worker-count drops (8->3->0) never become a wait.
            self.assertIsNone(gap["wait_seconds"])
            self.assertEqual(gap["wait_count"], 0)
            self.assertFalse(gap["capacity_inference"])
        self.assertEqual(summary["gaps"][0]["workers_before"], 8)
        self.assertEqual(summary["gaps"][1]["workers_after"], 0)

    def test_capacity_inference_across_gaps_is_refused(self):
        with self.assertRaises(ValueError):
            summarize_worker_timeline(
                V18_WORKER_SAMPLES, infer_from_worker_change=True
            )

    def test_recorded_wait_inside_gap_is_counted_others_stay_unknown(self):
        summary = summarize_worker_timeline(
            V18_WORKER_SAMPLES,
            wait_records=[{"at": "20:10:00", "category": "route_rpm", "seconds": "1.25"}],
        )
        self.assertEqual(summary["recorded_wait_count"], 1)
        first, second = summary["gaps"]
        self.assertEqual(first["wait_seconds"], Decimal("1.25"))
        self.assertEqual(first["wait_categories"], ["route_rpm"])
        self.assertIsNone(second["wait_seconds"])
        self.assertEqual(second["wait_count"], 0)

    def test_wait_record_outside_timeline_is_never_forced_into_a_gap(self):
        summary = summarize_worker_timeline(
            V18_WORKER_SAMPLES,
            wait_records=[{"at": "20:23:04", "category": "ready_queue", "seconds": 1}],
            planned=("something-planned",),
        )
        self.assertEqual(summary["unmatched_wait_count"], 1)
        self.assertEqual(summary["fabricated_wait_count"], 0)
        self.assertTrue(all(gap["wait_count"] == 0 for gap in summary["gaps"]))
        self.assertEqual(summary["planned_or_parked"], "non-empty")

    def test_malformed_observations_are_rejected(self):
        with self.assertRaises(ValueError):
            summarize_worker_timeline((("20:01:16", 8),))
        with self.assertRaises(ValueError):
            summarize_worker_timeline((("20:23:04", 0), ("20:18:25", 3)))
        with self.assertRaises(ValueError):
            summarize_worker_timeline((("20:01:16", -1), ("20:18:25", 3)))
        with self.assertRaises(ValueError):
            summarize_worker_timeline(
                V18_WORKER_SAMPLES,
                wait_records=[{"at": "20:10:00", "category": "queue", "seconds": 1}],
            )


if __name__ == "__main__":
    unittest.main()
