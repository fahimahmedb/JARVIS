"""Unit tests for the M01 context-health -> adaptive-abstention integration.

Covers nominal (healthy), degraded, critical and budget-exhausted paths, plus
the adversarial/negative acceptance guarantees: no abstention decision without
fresh context-health evidence, and no silent fallback when telemetry is
missing, stale, future-dated, UNKNOWN or tampered.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_context_health_abstention_integration as integ  # noqa: E402
import v27_context_budget_frontier as fb  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    ABSTAIN,
    ANSWER,
    QUALIFIED_ANSWER,
    CandidateAnswer,
    EvidenceItem,
    RubricThresholds,
    evaluate_candidate_answer,
)


NOW = 1_000_000.0


def nominal_readings() -> dict:
    return {
        hh.MEM_TOTAL_KIB: 1_000_000,
        hh.MEM_AVAILABLE_KIB: 500_000,      # used .50 -> NOMINAL
        hh.LOAD1: 0.5,
        hh.LOAD5: 0.4,
        hh.LOAD15: 0.3,
        hh.CPU_COUNT: 4,                     # load/cpu .125 -> NOMINAL
        hh.DISK_FREE_BYTES: 500_000,         # used .50 -> NOMINAL
        hh.DISK_TOTAL_BYTES: 1_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 500_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 1_000_000,
        hh.RESTARTS: 0,
    }


def elevated_readings() -> dict:
    readings = nominal_readings()
    readings[hh.MEM_AVAILABLE_KIB] = 200_000  # used .80 -> ELEVATED
    return readings


def critical_readings() -> dict:
    readings = nominal_readings()
    readings[hh.MEM_AVAILABLE_KIB] = 50_000   # used .95 -> CRITICAL
    return readings


def admissible_sample() -> dict:
    return {
        "config_id": "ctx-8k",
        "context_tokens": 8192,
        "quality_score": 0.90,
        "peak_ram_mib": 512.0,
        "latency_ms": 120.0,
    }


def snapshot_for(readings: dict, *, now: float = NOW, observed_at=None, **kwargs) -> dict:
    return hh.build_snapshot(
        readings,
        now=now,
        source="unit-test-host",
        observed_at=observed_at,
        **kwargs,
    )


def frontier_for(samples=None, ceilings=None) -> dict:
    if samples is None:
        samples = [admissible_sample()]
    return fb.evaluate_frontier(samples, ceilings)


def exhausted_frontier() -> dict:
    # Single sample fails the RAM ceiling -> NO_ADMISSIBLE_POINT.
    return fb.evaluate_frontier(
        [{
            "config_id": "ctx-8k",
            "context_tokens": 8192,
            "quality_score": 0.90,
            "peak_ram_mib": 2_000_000.0,
            "latency_ms": 120.0,
        }]
    )


def strong_candidate() -> CandidateAnswer:
    return CandidateAnswer(
        text="Paris is the capital of France.",
        confidence=0.95,
        evidence_coverage=0.98,
        evidence=(EvidenceItem("src-1"),),
    )


def qualified_candidate() -> CandidateAnswer:
    return CandidateAnswer(
        text="Paris is likely the capital of France.",
        confidence=0.60,
        evidence_coverage=0.70,
        evidence=(EvidenceItem("src-1"),),
    )


def weak_candidate() -> CandidateAnswer:
    return CandidateAnswer(
        text="Maybe Paris?",
        confidence=0.20,
        evidence_coverage=0.30,
        evidence=(EvidenceItem("src-1"),),
    )


class HealthyPathTests(unittest.TestCase):
    def test_healthy_preserves_answer_verdict(self):
        self.assertEqual(evaluate_candidate_answer(strong_candidate()).verdict, ANSWER)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )
        self.assertEqual(report["verdict"], ANSWER)
        self.assertEqual(report["base_verdict"], ANSWER)
        self.assertEqual(report["context_state"], integ.STATE_HEALTHY)
        self.assertTrue(report["healthy"])
        self.assertFalse(report["degraded"])
        self.assertTrue(report["answered"])
        self.assertFalse(report["abstained"])
        self.assertNotIn(integ.REASON_HEALTH_ELEVATED, report["reasons"])
        self.assertNotIn(integ.REASON_HEALTH_CRITICAL, report["reasons"])
        self.assertNotIn(integ.REASON_BUDGET_EXHAUSTED, report["reasons"])

    def test_healthy_preserves_qualified_and_abstain(self):
        fresh = snapshot_for(nominal_readings())
        frontier = frontier_for()
        q = integ.evaluate_context_health_abstention(
            qualified_candidate(), frontier_report=frontier, health_snapshot=fresh, now=NOW
        )
        self.assertEqual(q["verdict"], QUALIFIED_ANSWER)
        self.assertEqual(q["context_state"], integ.STATE_HEALTHY)
        a = integ.evaluate_context_health_abstention(
            weak_candidate(), frontier_report=frontier, health_snapshot=fresh, now=NOW
        )
        self.assertEqual(a["verdict"], ABSTAIN)
        self.assertTrue(a["abstained"])
        self.assertEqual(a["context_state"], integ.STATE_HEALTHY)

    def test_report_metadata_and_digest_binding(self):
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )
        self.assertEqual(report["schema"], integ.SCHEMA)
        self.assertEqual(report["source_refs"], list(integ.SOURCE_REFS))
        self.assertEqual(report["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])
        expected = hashlib.sha256(
            json.dumps(
                {k: v for k, v in report.items() if k != "decision_sha256"},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(report["decision_sha256"], expected)
        self.assertEqual(integ.decision_hash(report), expected)
        self.assertEqual(report["health"]["age_s"], 0.0)
        self.assertEqual(report["health"]["snapshot_sha256"],
                         report["health"]["snapshot_sha256"])
        self.assertIsInstance(report["budget"]["frontier_sha256"], str)
        self.assertEqual(report["budget"]["frontier_size"], 1)
        self.assertEqual(report["budget"]["best_config_id"], "ctx-8k")

    def test_deterministic_replay_and_export(self):
        kwargs = dict(
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )
        first = integ.evaluate_context_health_abstention(strong_candidate(), **kwargs)
        second = integ.evaluate_context_health_abstention(strong_candidate(), **kwargs)
        self.assertEqual(integ.canonical(first), integ.canonical(second))
        self.assertEqual(first["decision_sha256"], second["decision_sha256"])
        self.assertEqual(integ.export_json(first), integ.canonical(first))
        self.assertEqual(json.loads(integ.export_json(first))["verdict"], ANSWER)

    def test_build_context_evidence_helper_integrates(self):
        evidence = integ.build_context_evidence(
            [admissible_sample()],
            nominal_readings(),
            now=NOW,
            source="helper-test",
        )
        self.assertIn("frontier_report", evidence)
        self.assertIn("health_snapshot", evidence)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(), now=NOW, **evidence
        )
        self.assertEqual(report["verdict"], ANSWER)
        self.assertEqual(report["context_state"], integ.STATE_HEALTHY)

    def test_clock_falls_back_to_snapshot_now_when_now_is_none(self):
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings(), now=NOW),
        )
        self.assertEqual(report["health"]["evaluated_at"], NOW)
        self.assertEqual(report["verdict"], ANSWER)

    def test_freshness_boundary_age_equal_to_stale_after_is_accepted(self):
        snap = snapshot_for(nominal_readings(), now=NOW)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW + integ.DEFAULT_STALE_AFTER_S,
        )
        self.assertEqual(report["health"]["age_s"], integ.DEFAULT_STALE_AFTER_S)
        self.assertEqual(report["verdict"], ANSWER)


class DegradedPathTests(unittest.TestCase):
    def test_elevated_caps_answer_to_qualified(self):
        snap = snapshot_for(elevated_readings())
        self.assertEqual(snap["tier"], hh.TIER_ELEVATED)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )
        self.assertEqual(report["base_verdict"], ANSWER)
        self.assertEqual(report["verdict"], QUALIFIED_ANSWER)
        self.assertEqual(report["context_state"], integ.STATE_DEGRADED)
        self.assertFalse(report["healthy"])
        self.assertTrue(report["degraded"])
        self.assertTrue(report["answered"])
        self.assertEqual(report["reasons"], [integ.REASON_HEALTH_ELEVATED])

    def test_elevated_keeps_qualified_and_abstain(self):
        snap = snapshot_for(elevated_readings())
        q = integ.evaluate_context_health_abstention(
            qualified_candidate(), frontier_report=frontier_for(), health_snapshot=snap, now=NOW
        )
        self.assertEqual(q["verdict"], QUALIFIED_ANSWER)
        self.assertIn(integ.REASON_HEALTH_ELEVATED, q["reasons"])
        a = integ.evaluate_context_health_abstention(
            weak_candidate(), frontier_report=frontier_for(), health_snapshot=snap, now=NOW
        )
        self.assertEqual(a["verdict"], ABSTAIN)
        self.assertIn(integ.REASON_HEALTH_ELEVATED, a["reasons"])

    def test_elevated_with_budget_exhausted_forces_abstain(self):
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=exhausted_frontier(),
            health_snapshot=snapshot_for(elevated_readings()),
            now=NOW,
        )
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertEqual(report["context_state"], integ.STATE_BUDGET_EXHAUSTED)
        self.assertIn(integ.REASON_HEALTH_ELEVATED, report["reasons"])
        self.assertIn(integ.REASON_BUDGET_EXHAUSTED, report["reasons"])


class CriticalPathTests(unittest.TestCase):
    def test_critical_forces_abstain_even_from_answer(self):
        snap = snapshot_for(critical_readings())
        self.assertEqual(snap["tier"], hh.TIER_CRITICAL)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )
        self.assertEqual(report["base_verdict"], ANSWER)
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertTrue(report["abstained"])
        self.assertFalse(report["answered"])
        self.assertEqual(report["context_state"], integ.STATE_CRITICAL)
        self.assertIn(integ.REASON_HEALTH_CRITICAL, report["reasons"])

    def test_critical_forces_abstain_even_from_qualified(self):
        report = integ.evaluate_context_health_abstention(
            qualified_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(critical_readings()),
            now=NOW,
        )
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertEqual(report["base_verdict"], QUALIFIED_ANSWER)

    def test_budget_exhausted_precedes_critical_in_state(self):
        # Documented precedence: BUDGET_EXHAUSTED > CRITICAL > DEGRADED > HEALTHY.
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=exhausted_frontier(),
            health_snapshot=snapshot_for(critical_readings()),
            now=NOW,
        )
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertEqual(report["context_state"], integ.STATE_BUDGET_EXHAUSTED)
        self.assertIn(integ.REASON_HEALTH_CRITICAL, report["reasons"])
        self.assertIn(integ.REASON_BUDGET_EXHAUSTED, report["reasons"])


class BudgetExhaustedPathTests(unittest.TestCase):
    def test_budget_exhausted_forces_abstain_even_when_nominal(self):
        frontier = exhausted_frontier()
        self.assertEqual(frontier["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )
        self.assertEqual(report["base_verdict"], ANSWER)
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertTrue(report["abstained"])
        self.assertEqual(report["context_state"], integ.STATE_BUDGET_EXHAUSTED)
        self.assertTrue(report["budget"]["budget_exhausted"])
        self.assertEqual(report["budget"]["frontier_size"], 0)
        self.assertIsNone(report["budget"]["best_config_id"])
        self.assertEqual(report["reasons"], [integ.REASON_BUDGET_EXHAUSTED])

    def test_budget_exhausted_keeps_rubric_reasons_before_policy_reason(self):
        report = integ.evaluate_context_health_abstention(
            weak_candidate(),
            frontier_report=exhausted_frontier(),
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )
        self.assertEqual(report["verdict"], ABSTAIN)
        self.assertEqual(report["reasons"][-1], integ.REASON_BUDGET_EXHAUSTED)
        self.assertIn("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD", report["reasons"])


class MissingOrInvalidEvidenceTests(unittest.TestCase):
    def _assert_refusal(self, reason, **kwargs):
        candidate = kwargs.pop("candidate", strong_candidate())
        with self.assertRaises(integ.ContextHealthRefusal) as ctx:
            integ.evaluate_context_health_abstention(candidate, **kwargs)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertIn(reason, str(ctx.exception))

    def test_missing_health_snapshot_refused(self):
        self._assert_refusal(
            integ.REASON_MISSING_EVIDENCE,
            frontier_report=frontier_for(),
            health_snapshot=None,
            now=NOW,
        )

    def test_missing_frontier_refused(self):
        self._assert_refusal(
            integ.REASON_MISSING_EVIDENCE,
            frontier_report=None,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_both_missing_refused_without_decision(self):
        self._assert_refusal(integ.REASON_MISSING_EVIDENCE, now=NOW)

    def test_unknown_health_snapshot_refused(self):
        readings = nominal_readings()
        del readings[hh.LOAD1]
        snap = snapshot_for(readings)
        self.assertEqual(snap["status"], hh.STATUS_UNKNOWN)
        self._assert_refusal(
            integ.REASON_UNKNOWN_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_stale_snapshot_refused(self):
        self._assert_refusal(
            integ.REASON_STALE_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings(), now=NOW),
            now=NOW + integ.DEFAULT_STALE_AFTER_S + 0.001,
        )

    def test_stale_probe_snapshot_is_unknown_and_refused(self):
        readings = nominal_readings()
        readings[hh.LOAD1] = {
            "value": 0.5,
            "observed_at": NOW - 30.0,
            "source": "probe",
        }
        snap = hh.build_snapshot(readings, now=NOW, source="unit-test-host",
                                 observed_at=NOW - 30.0, stale_after_s=10.0)
        self.assertEqual(snap["status"], hh.STATUS_UNKNOWN)
        self._assert_refusal(
            integ.REASON_UNKNOWN_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_future_snapshot_refused(self):
        snap = snapshot_for(nominal_readings(), now=NOW)
        self._assert_refusal(
            integ.REASON_FUTURE_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW - 0.001,
        )

    def test_custom_stale_after_honoured(self):
        # Snapshot age 5s is fresh under default 60s but stale under 1s.
        self._assert_refusal(
            integ.REASON_STALE_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings(), now=NOW),
            now=NOW + 5.0,
            stale_after_s=1.0,
        )

    def test_invalid_stale_after_refused(self):
        snap = snapshot_for(nominal_readings())
        for bad in (-1.0, float("nan"), float("inf"), True, "60", None):
            with self.subTest(bad=bad):
                self._assert_refusal(
                    integ.REASON_INVALID_TELEMETRY,
                    frontier_report=frontier_for(),
                    health_snapshot=snap,
                    now=NOW,
                    stale_after_s=bad,
                )

    def test_health_snapshot_wrong_type_refused(self):
        for bad in ("snapshot", 42, [], True):
            with self.subTest(bad=bad):
                self._assert_refusal(
                    integ.REASON_INVALID_TELEMETRY,
                    frontier_report=frontier_for(),
                    health_snapshot=bad,
                    now=NOW,
                )

    def test_health_snapshot_bad_status_refused(self):
        snap = snapshot_for(nominal_readings())
        snap["status"] = "HEALTHY"
        self._assert_refusal(
            integ.REASON_INVALID_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_health_snapshot_bad_tier_refused(self):
        snap = snapshot_for(nominal_readings())
        snap["tier"] = "GREEN"
        snap["snapshot_sha256"] = hh.snapshot_hash(snap)
        self._assert_refusal(
            integ.REASON_INVALID_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_tampered_health_snapshot_refused(self):
        snap = snapshot_for(nominal_readings())
        snap["tier"] = hh.TIER_CRITICAL  # hash no longer matches
        self._assert_refusal(
            integ.REASON_INVALID_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_non_string_snapshot_hash_refused(self):
        snap = snapshot_for(nominal_readings())
        snap["snapshot_sha256"] = 123
        self._assert_refusal(
            integ.REASON_INVALID_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )

    def test_snapshot_without_hash_is_still_validated(self):
        snap = snapshot_for(nominal_readings())
        del snap["snapshot_sha256"]
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=NOW,
        )
        self.assertEqual(report["verdict"], ANSWER)
        self.assertIsNone(report["health"]["snapshot_sha256"])

    def test_invalid_observed_at_refused(self):
        for bad in (None, True, "0", float("nan"), float("inf")):
            with self.subTest(bad=bad):
                snap = snapshot_for(nominal_readings())
                snap["observed_at"] = bad
                del snap["snapshot_sha256"]
                self._assert_refusal(
                    integ.REASON_INVALID_TELEMETRY,
                    frontier_report=frontier_for(),
                    health_snapshot=snap,
                    now=NOW,
                )

    def test_invalid_evaluation_clock_refused(self):
        snap = snapshot_for(nominal_readings())
        for bad in (True, "1000", float("nan"), float("inf")):
            with self.subTest(bad=bad):
                self._assert_refusal(
                    integ.REASON_INVALID_TELEMETRY,
                    frontier_report=frontier_for(),
                    health_snapshot=snap,
                    now=bad,
                )

    def test_snapshot_clock_missing_without_now_refused(self):
        snap = snapshot_for(nominal_readings())
        snap["now"] = None
        del snap["snapshot_sha256"]
        self._assert_refusal(
            integ.REASON_INVALID_TELEMETRY,
            frontier_report=frontier_for(),
            health_snapshot=snap,
            now=None,
        )

    def test_invalid_frontier_report_refused(self):
        snap = snapshot_for(nominal_readings())
        for bad in ("frontier", 7, []):
            with self.subTest(bad=bad):
                self._assert_refusal(
                    integ.REASON_INVALID_FRONTIER,
                    frontier_report=bad,
                    health_snapshot=snap,
                    now=NOW,
                )

    def test_frontier_unknown_status_refused(self):
        report = frontier_for()
        report["status"] = "UNKNOWN"
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_admissible_status_with_empty_frontier_refused(self):
        report = frontier_for()
        report["frontier"] = []
        del report["frontier_sha256"]
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_frontier_non_list_frontier_refused(self):
        report = frontier_for()
        report["frontier"] = {"ctx-8k": 1}
        del report["frontier_sha256"]
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_tampered_frontier_hash_refused(self):
        report = frontier_for()
        report["frontier"][0]["quality_score"] = 0.99
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_frontier_hash_without_ceilings_refused(self):
        report = frontier_for()
        del report["ceilings"]
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_non_mapping_frontier_entry_refused(self):
        report = frontier_for()
        report["frontier"] = ["ctx-8k"]
        del report["frontier_sha256"]
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_frontier_entry_bad_config_id_refused(self):
        report = frontier_for()
        report["frontier"][0]["config_id"] = 7
        del report["frontier_sha256"]
        self._assert_refusal(
            integ.REASON_INVALID_FRONTIER,
            frontier_report=report,
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
        )

    def test_refusal_happens_before_rubric_evaluation(self):
        # An unanswerable candidate still refuses when evidence is missing,
        # proving no decision payload/fallback is produced.
        self._assert_refusal(
            integ.REASON_MISSING_EVIDENCE,
            candidate=weak_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=None,
            now=NOW,
        )


class ArgumentTypeTests(unittest.TestCase):
    def test_candidate_must_be_candidate_answer(self):
        with self.assertRaises(TypeError):
            integ.evaluate_context_health_abstention(
                {"text": "x"},
                frontier_report=frontier_for(),
                health_snapshot=snapshot_for(nominal_readings()),
                now=NOW,
            )

    def test_thresholds_must_be_rubric_thresholds(self):
        with self.assertRaises(TypeError):
            integ.evaluate_context_health_abstention(
                strong_candidate(),
                frontier_report=frontier_for(),
                health_snapshot=snapshot_for(nominal_readings()),
                now=NOW,
                thresholds={"answer_confidence": 0.5},
            )

    def test_custom_thresholds_feed_rubric(self):
        thresholds = RubricThresholds(
            answer_confidence=0.99,
            qualified_confidence=0.40,
            answer_coverage=0.99,
            qualified_coverage=0.50,
        )
        report = integ.evaluate_context_health_abstention(
            strong_candidate(),
            frontier_report=frontier_for(),
            health_snapshot=snapshot_for(nominal_readings()),
            now=NOW,
            thresholds=thresholds,
        )
        self.assertEqual(report["base_verdict"], QUALIFIED_ANSWER)
        self.assertEqual(report["verdict"], QUALIFIED_ANSWER)


class HelpersTests(unittest.TestCase):
    def test_canonical_rejects_nan(self):
        with self.assertRaises(ValueError):
            integ.canonical({"x": float("nan")})

    def test_canonical_is_sorted_and_compact(self):
        self.assertEqual(integ.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')

    def test_digest_is_sha256_hex(self):
        self.assertEqual(
            integ.digest(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_is_finite_number_helper(self):
        self.assertTrue(integ._is_finite_number(1))
        self.assertTrue(integ._is_finite_number(1.5))
        self.assertFalse(integ._is_finite_number(True))
        self.assertFalse(integ._is_finite_number(float("nan")))
        self.assertFalse(integ._is_finite_number(float("inf")))
        self.assertFalse(integ._is_finite_number("1"))

    def test_decision_hash_ignores_existing_digest(self):
        base = {"a": 1}
        with_sha = {"a": 1, "decision_sha256": "stale"}
        self.assertEqual(integ.decision_hash(base), integ.decision_hash(with_sha))

    def test_refusal_is_value_error(self):
        err = integ.ContextHealthRefusal(integ.REASON_MISSING_EVIDENCE, "detail")
        self.assertIsInstance(err, ValueError)
        self.assertEqual(err.reason, integ.REASON_MISSING_EVIDENCE)
        self.assertEqual(err.detail, "detail")


if __name__ == "__main__":
    unittest.main()
