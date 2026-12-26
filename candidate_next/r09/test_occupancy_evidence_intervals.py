"""B191-R09 tests for deterministic occupancy evidence intervals.

Covers synthetic matched admit/start/end/settle vectors with exact expected
results, an actual (observed at test time, not fabricated) sparse sample run,
and negative evidence: overlaps, duplicates, future timestamps, reused
attempts, host mismatch and source confusions must be refused.  The fixture
has no runtime effect: nothing here starts a dashboard, a daemon or a model.
"""

from __future__ import annotations

import copy
import json
import time
import unittest

from occupancy_evidence_intervals import EvidenceError, analyze

US = 1_000_000


def ev(event_id, kind, attempt, ts, host="h1", source="compact", model="qwen"):
    record = {"id": event_id, "kind": kind, "attempt_id": attempt,
              "host": host, "ts_us": ts, "source": source}
    if model is not None:
        record["model"] = model
    return record


def seq(prefix, attempt, admit, start, end, settle, **kwargs):
    return [
        ev(f"{prefix}-admit", "admit", attempt, admit, **kwargs),
        ev(f"{prefix}-start", "start", attempt, start, **kwargs),
        ev(f"{prefix}-end", "end", attempt, end, **kwargs),
        ev(f"{prefix}-settle", "settle", attempt, settle, **kwargs),
    ]


def sample(sample_id, ts, host="h1", busy=None):
    record = {"id": sample_id, "host": host, "ts_us": ts, "source": "os"}
    if busy is not None:
        record["busy_us"] = busy
    return record


class MatchedIntervalVectors(unittest.TestCase):
    def test_T01_single_matched_compact_interval_exact(self):
        evidence = {
            "horizon_us": 6 * US,
            "events": seq("A", "A", 0, 1 * US, 4 * US, 5 * US),
            "samples": [sample("s1", 0)],
        }
        self.assertEqual(analyze(evidence), {
            "status": "OK",
            "horizon_us": 6 * US,
            "first_observed_us": 0,
            "window_span_us": 6 * US,
            "confirmed_intervals": [
                {"attempt_id": "A", "host": "h1", "model": "qwen", "source": "compact",
                 "start_us": 1 * US, "end_us": 4 * US, "duration_us": 3 * US},
            ],
            "incomplete_attempts": [],
            "candidate_worker_seconds_us": 3 * US,
            "candidate_worker_seconds_per_model_us": {"qwen": 3 * US},
            "lease_confirmed_seconds_us": 0,
            "os_sample_count": 1,
            "os_gross_delta_us_per_host": {},
            "gross_delta_is_candidate_seconds": False,
            "unattributed_os_activity_us": {},
            "covered_seconds_us": 3 * US,
            "unknown_gap_seconds_us": 3 * US,
            "unknown_gaps": [[0, 1 * US], [4 * US, 6 * US]],
            "mean_occupancy": "UNKNOWN",
            "downtime": "UNKNOWN",
            "peak_worker_lower_bound": 1,
            "peak_is_lower_bound": True,
        })

    def test_T02_three_hosts_concurrency_peak_is_lower_bound(self):
        evidence = {"horizon_us": 4 * US, "events": [
            *seq("A", "A", 1 * US, 1 * US, 3 * US, 3 * US, model="m1"),
            *seq("B", "B", 1 * US, 1 * US, 3 * US, 3 * US, host="h2", model="m1"),
            *seq("C", "C", 1 * US, 1 * US, 3 * US, 3 * US, host="h3", model="m1"),
        ], "samples": []}
        result = analyze(evidence)
        self.assertEqual(result["confirmed_intervals"], [
            {"attempt_id": "A", "host": "h1", "model": "m1", "source": "compact",
             "start_us": 1 * US, "end_us": 3 * US, "duration_us": 2 * US},
            {"attempt_id": "B", "host": "h2", "model": "m1", "source": "compact",
             "start_us": 1 * US, "end_us": 3 * US, "duration_us": 2 * US},
            {"attempt_id": "C", "host": "h3", "model": "m1", "source": "compact",
             "start_us": 1 * US, "end_us": 3 * US, "duration_us": 2 * US},
        ])
        # Observed overlap proves at least 3 concurrent workers; the unknown
        # gaps forbid any higher claim, and mean/downtime stay UNKNOWN.
        self.assertEqual(result["peak_worker_lower_bound"], 3)
        self.assertTrue(result["peak_is_lower_bound"])
        self.assertEqual(result["candidate_worker_seconds_us"], 6 * US)
        self.assertEqual(result["candidate_worker_seconds_per_model_us"], {"m1": 6 * US})
        self.assertEqual(result["unknown_gaps"], [[3 * US, 4 * US]])
        self.assertEqual(result["unknown_gap_seconds_us"], 1 * US)
        self.assertEqual(result["mean_occupancy"], "UNKNOWN")
        self.assertEqual(result["downtime"], "UNKNOWN")

    def test_T03_lease_and_compact_same_worker_not_double_counted(self):
        evidence = {"horizon_us": 5 * US, "events": [
            *seq("L", "L", 500_000, 500_000, 4_500_000, 5 * US, source="lease", model=None),
            *seq("A", "A", 1 * US, 1 * US, 4 * US, 4_200_000),
        ], "samples": []}
        result = analyze(evidence)
        self.assertEqual(result["confirmed_intervals"], [
            {"attempt_id": "A", "host": "h1", "model": "qwen", "source": "compact",
             "start_us": 1 * US, "end_us": 4 * US, "duration_us": 3 * US},
            {"attempt_id": "L", "host": "h1", "model": None, "source": "lease",
             "start_us": 500_000, "end_us": 4_500_000, "duration_us": 4 * US},
        ])
        # The compact invocation runs inside its lease: one worker, peak 1.
        self.assertEqual(result["peak_worker_lower_bound"], 1)
        self.assertEqual(result["candidate_worker_seconds_us"], 3 * US)
        self.assertEqual(result["lease_confirmed_seconds_us"], 4 * US)
        # Union coverage, not sum: 500_000..4_500_000 only.
        self.assertEqual(result["covered_seconds_us"], 4 * US)
        self.assertEqual(result["unknown_gaps"], [[4_500_000, 5 * US]])

    def test_T04_open_interval_contributes_no_seconds(self):
        evidence = {
            "horizon_us": 4 * US,
            "events": [ev("o1", "admit", "O", 0), ev("o2", "start", "O", 1 * US)],
            "samples": [sample("s1", 0)],
        }
        result = analyze(evidence)
        self.assertEqual(result["confirmed_intervals"], [])
        self.assertEqual(result["incomplete_attempts"], [
            {"attempt_id": "O", "host": "h1", "kinds": ["admit", "start"],
             "source": "compact", "status": "OPEN"},
        ])
        # Bounded intervals only: an unclosed start proves nothing about duration.
        self.assertEqual(result["candidate_worker_seconds_us"], 0)
        self.assertEqual(result["covered_seconds_us"], 0)
        self.assertEqual(result["unknown_gap_seconds_us"], 4 * US)
        self.assertEqual(result["unknown_gaps"], [[0, 4 * US]])

    def test_T05_zero_length_interval_is_bounded_zero_seconds(self):
        evidence = {"horizon_us": 3 * US,
                    "events": seq("Z", "Z", 2 * US, 2 * US, 2 * US, 2 * US),
                    "samples": []}
        result = analyze(evidence)
        self.assertEqual(result["confirmed_intervals"], [
            {"attempt_id": "Z", "host": "h1", "model": "qwen", "source": "compact",
             "start_us": 2 * US, "end_us": 2 * US, "duration_us": 0},
        ])
        self.assertEqual(result["candidate_worker_seconds_us"], 0)
        self.assertEqual(result["candidate_worker_seconds_per_model_us"], {"qwen": 0})
        # The observed instant still bounds the peak at 1.
        self.assertEqual(result["peak_worker_lower_bound"], 1)
        self.assertEqual(result["unknown_gaps"], [[2 * US, 3 * US]])

    def test_T06_gross_delta_stays_separate_from_per_model_seconds(self):
        evidence = {
            "horizon_us": 5 * US,
            "events": seq("A", "A", 0, 1 * US, 4 * US, 4 * US),
            "samples": [sample("s1", 0, busy=100_000), sample("s2", 5 * US, busy=10_100_000)],
        }
        result = analyze(evidence)
        self.assertEqual(result["os_gross_delta_us_per_host"], {"h1": 10 * US})
        self.assertEqual(result["candidate_worker_seconds_us"], 3 * US)
        self.assertEqual(result["candidate_worker_seconds_per_model_us"], {"qwen": 3 * US})
        # Host-level gross activity is never treated as candidate worker-seconds.
        self.assertFalse(result["gross_delta_is_candidate_seconds"])
        self.assertEqual(result["unattributed_os_activity_us"], {"h1": 7 * US})
        self.assertNotEqual(result["os_gross_delta_us_per_host"]["h1"],
                            result["candidate_worker_seconds_us"])

    def test_T07_sparse_synthetic_samples_never_prove_mean_or_downtime(self):
        evidence = {"horizon_us": 4 * US, "events": [],
                    "samples": [sample(f"s{i}", i * US) for i in range(5)]}
        result = analyze(evidence)
        self.assertEqual(result["os_sample_count"], 5)
        self.assertEqual(result["candidate_worker_seconds_us"], 0)
        self.assertEqual(result["covered_seconds_us"], 0)
        # Five samples over 4 s prove presence at 5 instants only.
        self.assertEqual(result["unknown_gap_seconds_us"], 4 * US)
        self.assertEqual(result["unknown_gaps"], [[0, 4 * US]])
        self.assertEqual(result["mean_occupancy"], "UNKNOWN")
        self.assertEqual(result["downtime"], "UNKNOWN")
        self.assertEqual(result["peak_worker_lower_bound"], 1)

    def test_T08_actual_observed_sparse_samples_stay_bounded(self):
        # Actual observation (not fabricated data): timestamps genuinely
        # sampled during this test's compute, then treated as sparse evidence.
        timestamps = []
        for _ in range(7):
            deadline = time.monotonic_ns() + 300_000
            while time.monotonic_ns() < deadline:
                pass
            timestamps.append(time.monotonic_ns() // 1_000)
        self.assertTrue(all(b > a for a, b in zip(timestamps, timestamps[1:])))
        evidence = {"horizon_us": timestamps[-1], "events": [],
                    "samples": [sample(f"obs{i}", ts) for i, ts in enumerate(timestamps)]}
        result = analyze(evidence)
        self.assertEqual(result["os_sample_count"], 7)
        self.assertEqual(result["first_observed_us"], timestamps[0])
        self.assertEqual(result["window_span_us"], timestamps[-1] - timestamps[0])
        self.assertGreater(result["window_span_us"], 0)
        # Real observations bound nothing further: no mean, no downtime, no seconds.
        self.assertEqual(result["candidate_worker_seconds_us"], 0)
        self.assertEqual(result["unknown_gaps"], [[timestamps[0], timestamps[-1]]])
        self.assertEqual(result["mean_occupancy"], "UNKNOWN")
        self.assertEqual(result["downtime"], "UNKNOWN")
        self.assertEqual(result["peak_worker_lower_bound"], 1)
        self.assertTrue(result["peak_is_lower_bound"])

    def test_T09_empty_evidence_reports_nothing_invented(self):
        result = analyze({"horizon_us": 10, "events": [], "samples": []})
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["first_observed_us"], "UNKNOWN")
        self.assertEqual(result["window_span_us"], "UNKNOWN")
        self.assertEqual(result["unknown_gap_seconds_us"], "UNKNOWN")
        self.assertEqual(result["confirmed_intervals"], [])
        self.assertEqual(result["incomplete_attempts"], [])
        self.assertEqual(result["candidate_worker_seconds_us"], 0)
        self.assertEqual(result["peak_worker_lower_bound"], 0)

    def test_T10_output_has_no_dashboard_daemon_or_wait_reasons(self):
        evidence = {
            "horizon_us": 6 * US,
            "events": seq("A", "A", 0, 1 * US, 4 * US, 5 * US),
            "samples": [sample("s1", 0)],
        }
        serialized = json.dumps(analyze(evidence), sort_keys=True).lower()
        for forbidden in ("wait_reason", "dashboard", "daemon", "b165"):
            self.assertNotIn(forbidden, serialized)

    def test_T11_analyze_does_not_mutate_evidence(self):
        evidence = {
            "horizon_us": 6 * US,
            "events": seq("A", "A", 0, 1 * US, 4 * US, 5 * US),
            "samples": [sample("s1", 0, busy=1)],
        }
        frozen = copy.deepcopy(evidence)
        analyze(evidence)
        self.assertEqual(evidence, frozen)


class RefusedEvidence(unittest.TestCase):
    def assert_refused(self, evidence, code):
        with self.assertRaisesRegex(EvidenceError, code):
            analyze(evidence)

    def test_duplicate_event_id_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0), ev("e1", "start", "A", 1)],
            "samples": []}, "DUPLICATE_EVENT_ID")

    def test_sample_sharing_event_id_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [ev("e1", "admit", "A", 0)],
                             "samples": [sample("e1", 1)]},
                            "DUPLICATE_EVENT_ID")

    def test_duplicate_kind_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0), ev("e2", "start", "A", 1), ev("e3", "start", "A", 2)],
            "samples": []}, "DUPLICATE_KIND")

    def test_reused_attempt_after_settle_refused(self):
        self.assert_refused({"horizon_us": 100, "events": [
            *seq("A", "A", 0, 1, 2, 3), ev("x", "start", "A", 4)],
            "samples": []}, "REUSED_ATTEMPT")

    def test_future_timestamp_refused(self):
        self.assert_refused({"horizon_us": 5, "events": seq("A", "A", 0, 1, 2, 6),
                             "samples": []}, "FUTURE_TIMESTAMP")

    def test_future_sample_refused(self):
        self.assert_refused({"horizon_us": 5, "events": [],
                             "samples": [sample("s1", 6)]}, "FUTURE_TIMESTAMP")

    def test_host_mismatch_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0), ev("e2", "start", "A", 1),
            ev("e3", "end", "A", 2, host="h2"), ev("e4", "settle", "A", 3)],
            "samples": []}, "HOST_MISMATCH")

    def test_same_host_compact_overlap_refused(self):
        self.assert_refused({"horizon_us": 10 * US, "events": [
            *seq("A", "A", 0, 1 * US, 4 * US, 4 * US),
            *seq("B", "B", 1 * US, 3 * US, 5 * US, 5 * US)],
            "samples": []}, "OVERLAP")

    def test_same_host_lease_overlap_refused(self):
        self.assert_refused({"horizon_us": 10 * US, "events": [
            *seq("L1", "L1", 0, 1 * US, 4 * US, 4 * US, source="lease", model=None),
            *seq("L2", "L2", 1 * US, 3 * US, 5 * US, 5 * US, source="lease", model=None)],
            "samples": []}, "OVERLAP")

    def test_order_violation_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0), ev("e2", "start", "A", 2),
            ev("e3", "end", "A", 1), ev("e4", "settle", "A", 3)],
            "samples": []}, "ORDER_VIOLATION")

    def test_source_conflict_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0),
            ev("e2", "start", "A", 1, source="lease", model=None)],
            "samples": []}, "SOURCE_CONFLICT")

    def test_os_interval_event_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "start", "A", 1, source="os", model=None)],
            "samples": []}, "SOURCE_NOT_ALLOWED")

    def test_non_os_sample_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [],
                             "samples": [{"id": "s1", "host": "h1", "ts_us": 1,
                                          "source": "compact"}]},
                            "SOURCE_NOT_ALLOWED")

    def test_wait_reason_on_event_refused(self):
        event = ev("e1", "admit", "A", 0)
        event["wait_reason"] = "queue"
        self.assert_refused({"horizon_us": 10, "events": [event], "samples": []},
                            "WAIT_REASON_UNSUPPORTED")

    def test_wait_reason_on_sample_refused(self):
        record = sample("s1", 1)
        record["wait_reason"] = "queue"
        self.assert_refused({"horizon_us": 10, "events": [], "samples": [record]},
                            "WAIT_REASON_UNSUPPORTED")

    def test_os_counter_regression_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [],
                             "samples": [sample("s1", 1, busy=5), sample("s2", 2, busy=4)]},
                            "OS_COUNTER_REGRESSION")

    def test_missing_field_refused(self):
        broken = ev("e1", "admit", "A", 0)
        del broken["host"]
        self.assert_refused({"horizon_us": 10, "events": [broken], "samples": []},
                            "MALFORMED_EVENT")

    def test_lease_carrying_model_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0, source="lease", model="qwen")],
            "samples": []}, "MALFORMED_EVENT")

    def test_compact_without_model_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [
            ev("e1", "admit", "A", 0, model=None)],
            "samples": []}, "MALFORMED_EVENT")

    def test_negative_timestamp_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [ev("e1", "admit", "A", -1)],
                             "samples": []}, "MALFORMED_EVENT")

    def test_unknown_evidence_field_refused(self):
        self.assert_refused({"horizon_us": 10, "events": [], "samples": [], "db": "x"},
                            "MALFORMED_EVIDENCE")

    def test_negative_horizon_refused(self):
        self.assert_refused({"horizon_us": -1, "events": [], "samples": []},
                            "MALFORMED_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
