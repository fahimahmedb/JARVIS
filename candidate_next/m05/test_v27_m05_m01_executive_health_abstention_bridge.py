"""Nominal, boundary and adversarial tests for the M05/M01 bridge.

All health, frontier and abstention fixtures are produced by the real reference
modules.  Tests use a fixed clock and in-memory data only; none is skipped.
"""
from __future__ import annotations

import copy
import inspect
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from candidate_next.m01 import v27_context_budget_frontier as cbf  # noqa: E402
from candidate_next.m01 import v27_host_health_telemetry as hh  # noqa: E402
from candidate_next.m02 import v27_adaptive_abstention_rubric as rubric  # noqa: E402
import v27_executive_synthesis_view as executive  # noqa: E402
import v27_m05_m01_executive_health_abstention_bridge as bridge  # noqa: E402

NOW = 1_766_700_000.0
SHA = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"


def _readings(**overrides):
    readings = {
        hh.MEM_TOTAL_KIB: 12_211_460,
        hh.MEM_AVAILABLE_KIB: 8_000_000,
        hh.LOAD1: 0.4,
        hh.LOAD5: 0.3,
        hh.LOAD15: 0.2,
        hh.CPU_COUNT: 4,
        hh.DISK_FREE_BYTES: 900_000_000,
        hh.DISK_TOTAL_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
        hh.RESTARTS: 0,
    }
    readings.update(overrides)
    return readings


def _health(*, at=NOW, readings=None):
    return hh.build_snapshot(
        _readings() if readings is None else readings,
        now=at,
        source="unit-test",
    )


def _frontier():
    return cbf.evaluate_frontier(
        [
            {
                "config_id": "cfg-8k",
                "context_tokens": 8192,
                "quality_score": 0.8,
                "peak_ram_mib": 2048.0,
                "latency_ms": 400.0,
            },
            {
                "config_id": "cfg-32k",
                "context_tokens": 32768,
                "quality_score": 0.9,
                "peak_ram_mib": 4096.0,
                "latency_ms": 900.0,
            },
        ]
    )


def _empty_frontier():
    return cbf.evaluate_frontier(
        [
            {
                "config_id": "bad",
                "context_tokens": 0,
                "quality_score": 0.5,
                "peak_ram_mib": 100.0,
                "latency_ms": 50.0,
            }
        ]
    )


def _candidate(confidence=0.9, coverage=0.95, with_evidence=True):
    evidence = (
        (rubric.EvidenceItem(source_id="receipt", status=rubric.CURRENT),)
        if with_evidence
        else ()
    )
    return rubric.CandidateAnswer(
        text="candidate executive claim",
        confidence=confidence,
        evidence_coverage=coverage,
        evidence=evidence,
    )


def _decision():
    return rubric.evaluate_candidate_answer(_candidate())


def _qualified_decision():
    return rubric.evaluate_candidate_answer(_candidate(0.7, 0.8))


def _abstain_decision():
    return rubric.evaluate_candidate_answer(
        _candidate(0.2, 0.2, with_evidence=False)
    )


def _view():
    return executive.project(
        {
            "snapshot_id": "ledger-test",
            "source_sha": SHA,
            "freshness_seconds": 3600,
            "items": [
                {
                    "criterion": "R13",
                    "kind": "verified",
                    "text": "fait exécutif vérifié",
                    "observed_at": NOW - 10,
                    "source_sha": SHA,
                }
            ],
        },
        NOW,
    )


def _integrate(synthesis=None, **overrides):
    kwargs = {
        "health_snapshot": _health(),
        "frontier_report": _frontier(),
        "abstention_decision": _decision(),
        "now": NOW,
    }
    kwargs.update(overrides)
    return bridge.integrate_executive_synthesis(
        _view() if synthesis is None else synthesis,
        **kwargs,
    )


class NominalIntegrationTests(unittest.TestCase):
    def test_nominal_view_contains_health_context_and_abstention(self):
        report = _integrate()
        self.assertEqual(report["status"], bridge.STATUS_EMITTED)
        self.assertTrue(report["output_allowed"])
        self.assertTrue(bridge.is_output_allowed(report))
        self.assertEqual(report["blocking_reasons"], [])
        self.assertEqual(report["source_refs"], list(bridge.SOURCE_REFS))

        health = report["health_telemetry"]
        self.assertTrue(health["available"])
        self.assertTrue(health["usable"])
        self.assertEqual(health["status"], hh.STATUS_OK)
        self.assertEqual(health["tier"], hh.TIER_NOMINAL)
        self.assertEqual(health["observed_at"], NOW)
        self.assertEqual(health["age_s"], 0.0)
        self.assertEqual(health["snapshot_sha256"], _health()["snapshot_sha256"])

        context = report["context_budget"]
        self.assertEqual(context["status"], cbf.STATUS_ADMISSIBLE)
        self.assertEqual(context["frontier_size"], 2)
        self.assertTrue(context["admissible"])
        self.assertEqual(context["frontier_sha256"], _frontier()["frontier_sha256"])

        abstention = report["abstention"]
        self.assertEqual(abstention["verdict"], rubric.ANSWER)
        self.assertFalse(abstention["abstained"])
        self.assertIn("permits ANSWER", abstention["rationale"])
        self.assertIn("no rationale codes", abstention["rationale"])

    def test_real_executive_view_is_reused_and_rendered_with_telemetry(self):
        report = _integrate()
        self.assertEqual(report["executive_synthesis"]["snapshot_id"], "ledger-test")
        self.assertEqual(
            report["executive_synthesis"]["facts"][0]["text"],
            "fait exécutif vérifié",
        )
        output = report["executive_output"]
        self.assertIn("Synthèse dirigeant", output)
        self.assertIn("fait exécutif vérifié", output)
        self.assertIn("Health telemetry · status OK · tier NOMINAL", output)
        self.assertIn("Context budget · status ADMISSIBLE", output)
        self.assertIn("Abstention rubric · ANSWER", output)
        self.assertIn(_health()["snapshot_sha256"], output)
        self.assertIn(_frontier()["frontier_sha256"], output)

    def test_qualified_answer_is_emitted_with_explicit_qualifications(self):
        report = _integrate(abstention_decision=_qualified_decision())
        self.assertTrue(report["output_allowed"])
        self.assertEqual(report["abstention"]["verdict"], rubric.QUALIFIED_ANSWER)
        self.assertIn("MODERATE_CONFIDENCE", report["abstention"]["reasons"])
        self.assertIn("MODERATE_EVIDENCE_COVERAGE", report["abstention"]["reasons"])
        self.assertIn("MODERATE_CONFIDENCE", report["abstention"]["rationale"])
        self.assertIn("QUALIFIED_ANSWER", report["executive_output"])

    def test_decision_as_dict_matches_dataclass_consumer(self):
        from_dataclass = _integrate()
        from_mapping = _integrate(abstention_decision=_decision().as_dict())
        self.assertEqual(from_mapping["abstention"], from_dataclass["abstention"])
        self.assertEqual(from_mapping["bridge_sha256"], from_dataclass["bridge_sha256"])

    def test_text_and_structured_synthesis_are_supported(self):
        text = _integrate("Synthèse textuelle")
        self.assertEqual(text["executive_synthesis"], {"text": "Synthèse textuelle"})
        self.assertTrue(text["executive_output"].endswith("Synthèse textuelle"))
        structured = _integrate({"title": "Vue dirigeant", "items": [1, 2]})
        self.assertEqual(structured["executive_synthesis"]["title"], "Vue dirigeant")
        self.assertIn('"items":[1,2]', structured["executive_output"])

    def test_pressure_and_empty_frontier_are_surfaced_not_hidden(self):
        degraded = _health(readings=_readings(mem_available_kib=1_221_146))
        self.assertEqual(degraded["tier"], hh.TIER_CRITICAL)
        report = _integrate(health_snapshot=degraded, frontier_report=_empty_frontier())
        self.assertTrue(report["output_allowed"])
        self.assertEqual(report["health_telemetry"]["tier"], hh.TIER_CRITICAL)
        self.assertEqual(
            report["context_budget"]["status"], cbf.STATUS_NO_ADMISSIBLE_POINT
        )
        self.assertFalse(report["context_budget"]["admissible"])
        self.assertIn("tier CRITICAL", report["executive_output"])
        self.assertIn("NO_ADMISSIBLE_POINT", report["executive_output"])

    def test_missing_context_budget_is_explicit_unknown(self):
        report = _integrate(frontier_report=None)
        self.assertTrue(report["output_allowed"])
        self.assertFalse(report["context_budget"]["available"])
        self.assertIsNone(report["context_budget"]["status"])
        self.assertIsNone(report["context_budget"]["frontier_size"])
        self.assertIn("Context budget · status UNAVAILABLE", report["executive_output"])


class HealthFreshnessTests(unittest.TestCase):
    def test_missing_health_rejects_synthesis(self):
        report = _integrate(health_snapshot=None)
        self.assertEqual(report["status"], bridge.STATUS_BLOCKED)
        self.assertFalse(report["output_allowed"])
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_MISSING_HEALTH])
        self.assertIsNone(report["executive_output"])
        self.assertIsNone(report["executive_synthesis"])
        self.assertFalse(report["health_telemetry"]["available"])
        self.assertIn("No host-health snapshot", report["rationale"])

    def test_previously_fresh_snapshot_becomes_stale_at_evaluation(self):
        old = _health(at=NOW - 61)
        self.assertEqual(old["status"], hh.STATUS_OK)
        report = _integrate(health_snapshot=old)
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_STALE_HEALTH])
        self.assertTrue(report["health_telemetry"]["stale"])
        self.assertEqual(report["health_telemetry"]["age_s"], 61.0)
        self.assertIsNone(report["executive_output"])

    def test_exact_freshness_boundary_is_admitted(self):
        report = _integrate(health_snapshot=_health(at=NOW - 60))
        self.assertEqual(report["health_telemetry"]["age_s"], 60.0)
        self.assertFalse(report["health_telemetry"]["stale"])
        self.assertTrue(report["output_allowed"])

    def test_one_second_beyond_boundary_is_stale(self):
        report = _integrate(health_snapshot=_health(at=NOW - 61))
        self.assertIn(bridge.REASON_STALE_HEALTH, report["blocking_reasons"])
        self.assertFalse(report["output_allowed"])

    def test_oldest_probe_timestamp_is_checked_not_only_snapshot_timestamp(self):
        readings = _readings()
        readings[hh.RESTARTS] = {"value": 0, "observed_at": NOW - 61}
        old_probe = _health(at=NOW - 30, readings=readings)
        self.assertEqual(old_probe["status"], hh.STATUS_OK)
        self.assertEqual(old_probe["observed_at"], NOW - 30)
        report = _integrate(health_snapshot=old_probe)
        self.assertEqual(report["health_telemetry"]["age_s"], 61.0)
        self.assertEqual(report["health_telemetry"]["oldest_observed_at"], NOW - 61)
        self.assertIn(bridge.REASON_STALE_HEALTH, report["blocking_reasons"])

    def test_upstream_stale_reason_cannot_be_waived_by_fresh_timestamp(self):
        stale = _health(at=NOW - 61)
        stale = hh.build_snapshot(
            _readings(), now=NOW, source="unit-test", observed_at=NOW - 61
        )
        forged = copy.deepcopy(stale)
        forged["observed_at"] = NOW
        for metric in forged["metrics"].values():
            if metric["observed_at"] is not None:
                metric["observed_at"] = NOW
        report = _integrate(health_snapshot=forged)
        self.assertIn(hh.REASON_STALE_PROBE, [u["reason"] for u in forged["unknown_reasons"]])
        self.assertIn(bridge.REASON_STALE_HEALTH, report["blocking_reasons"])
        self.assertIsNone(report["executive_output"])

    def test_missing_probe_unknown_health_blocks(self):
        readings = _readings()
        del readings[hh.RESTARTS]
        report = _integrate(health_snapshot=_health(readings=readings))
        self.assertEqual(report["health_telemetry"]["status"], hh.STATUS_UNKNOWN)
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_UNKNOWN_HEALTH])
        self.assertIsNone(report["executive_output"])

    def test_future_health_timestamp_blocks(self):
        future = dict(_health(), observed_at=NOW + 1)
        report = _integrate(health_snapshot=future)
        self.assertTrue(report["health_telemetry"]["future_dated"])
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_FUTURE_HEALTH])
        self.assertIsNone(report["executive_output"])

    def test_zero_freshness_bound_is_exact(self):
        exact = _integrate(max_health_age_s=0)
        self.assertTrue(exact["output_allowed"])
        older = _integrate(health_snapshot=_health(at=NOW - 0.1), max_health_age_s=0)
        self.assertIn(bridge.REASON_STALE_HEALTH, older["blocking_reasons"])


class AbstentionNegativeTests(unittest.TestCase):
    def test_abstain_blocks_output_and_surfaces_all_rubric_reasons(self):
        decision = _abstain_decision()
        self.assertEqual(decision.verdict, rubric.ABSTAIN)
        report = _integrate(abstention_decision=decision)
        self.assertEqual(report["status"], bridge.STATUS_BLOCKED)
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_ABSTENTION_REQUIRED])
        self.assertIsNone(report["executive_output"])
        self.assertIsNone(report["executive_synthesis"])
        self.assertTrue(report["abstention"]["abstained"])
        self.assertEqual(report["abstention"]["reasons"], list(decision.reasons))
        self.assertIn("MISSING_EVIDENCE", report["abstention"]["rationale"])
        self.assertIn("UNGROUNDED_ANSWER", report["abstention"]["rationale"])
        self.assertIn("executive output is blocked", report["abstention"]["rationale"])

    def test_blocked_candidate_content_is_not_copied_into_report(self):
        report = _integrate(
            {"text": "SECRET-CANDIDATE-TEXT"},
            abstention_decision=_abstain_decision(),
        )
        self.assertIsNone(report["executive_output"])
        self.assertNotIn("SECRET-CANDIDATE-TEXT", bridge.export_json(report))

    def test_abstain_does_not_even_invoke_candidate_projection(self):
        class ForbiddenProjection:
            def to_dict(self):
                raise AssertionError("blocked candidate must not be projected")

        report = _integrate(
            ForbiddenProjection(), abstention_decision=_abstain_decision()
        )
        self.assertFalse(report["output_allowed"])

    def test_missing_abstention_decision_blocks(self):
        report = _integrate(abstention_decision=None)
        self.assertEqual(report["blocking_reasons"], [bridge.REASON_MISSING_ABSTENTION])
        self.assertFalse(report["abstention"]["available"])
        self.assertIsNone(report["executive_output"])
        self.assertIn("No abstention decision", report["abstention"]["rationale"])

    def test_health_and_abstention_blockers_are_both_preserved(self):
        report = _integrate(
            health_snapshot=None,
            abstention_decision=_abstain_decision(),
        )
        self.assertEqual(
            report["blocking_reasons"],
            [bridge.REASON_MISSING_HEALTH, bridge.REASON_ABSTENTION_REQUIRED],
        )
        self.assertIn("No host-health", report["rationale"])
        self.assertIn("ABSTAIN", report["rationale"])

    def test_forged_abstained_false_cannot_override_abstain_verdict(self):
        forged = _abstain_decision().as_dict()
        forged["abstained"] = False
        with self.assertRaises(bridge.BridgeInputError) as caught:
            _integrate(abstention_decision=forged)
        self.assertEqual(caught.exception.reason, bridge.ERROR_INVALID_ABSTENTION)


class ValidationTests(unittest.TestCase):
    def test_now_and_freshness_bound_are_validated(self):
        for bad in (None, True, "now", float("nan"), float("inf")):
            with self.subTest(now=bad):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    _integrate(now=bad)
                self.assertEqual(caught.exception.reason, bridge.ERROR_INVALID_NOW)
        for bad in (-1, True, "60", float("nan"), float("inf")):
            with self.subTest(bound=bad):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    _integrate(max_health_age_s=bad)
                self.assertEqual(
                    caught.exception.reason, bridge.ERROR_INVALID_FRESHNESS_BOUND
                )

    def test_malformed_health_shapes_raise_typed_refusal(self):
        cases = (
            ("healthy", bridge.ERROR_INVALID_HEALTH),
            ({"observed_at": NOW}, bridge.ERROR_INVALID_HEALTH),
            (dict(_health(), observed_at=None), bridge.ERROR_INVALID_HEALTH),
            (dict(_health(), unknown_reasons={}), bridge.ERROR_INVALID_HEALTH),
            (dict(_health(), unknown_reasons=[{"reason": 3}]), bridge.ERROR_INVALID_HEALTH),
            (dict(_health(), factors={}), bridge.ERROR_INVALID_HEALTH),
            (dict(_health(), metrics=[]), bridge.ERROR_INVALID_HEALTH),
        )
        for snapshot, reason in cases:
            with self.subTest(reason=reason, snapshot_type=type(snapshot).__name__):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    _integrate(health_snapshot=snapshot)
                self.assertEqual(caught.exception.reason, reason)

    def test_malformed_frontier_shapes_raise_typed_refusal(self):
        cases = (
            "ADMISSIBLE",
            {"status": 3, "frontier": []},
            {"status": cbf.STATUS_ADMISSIBLE, "frontier": {}},
            dict(_frontier(), counts=[]),
            dict(_frontier(), ceilings=[]),
            dict(_frontier(), counts={"evaluated": float("nan")}),
        )
        for frontier in cases:
            with self.subTest(frontier=type(frontier).__name__):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    _integrate(frontier_report=frontier)
                self.assertEqual(caught.exception.reason, bridge.ERROR_INVALID_FRONTIER)

    def test_malformed_abstention_shapes_raise_typed_refusal(self):
        valid = _decision().as_dict()
        cases = (
            "ANSWER",
            dict(valid, verdict="YES"),
            dict(valid, abstained="no"),
            dict(valid, reasons="NONE"),
            dict(valid, reasons=[""]),
            dict(valid, confidence=True),
            dict(valid, confidence=1.1),
            dict(valid, evidence_coverage=float("nan")),
        )
        for decision in cases:
            with self.subTest(decision=type(decision).__name__):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    _integrate(abstention_decision=decision)
                self.assertEqual(caught.exception.reason, bridge.ERROR_INVALID_ABSTENTION)

    def test_malformed_synthesis_is_refused_only_when_otherwise_emittable(self):
        for bad in (None, "", 3, {"text": ""}, {"text": 4}, {"x": float("nan")}):
            with self.subTest(bad=repr(bad)[:20]):
                with self.assertRaises(bridge.BridgeInputError) as caught:
                    bridge.integrate_executive_synthesis(
                        bad,
                        health_snapshot=_health(),
                        frontier_report=_frontier(),
                        abstention_decision=_decision(),
                        now=NOW,
                    )
                self.assertIn(
                    caught.exception.reason,
                    (bridge.ERROR_INVALID_SYNTHESIS, bridge.ERROR_INVALID_ENCODING),
                )

    def test_synthesis_text_size_bound(self):
        with self.assertRaises(bridge.BridgeInputError) as caught:
            _integrate("x" * (bridge.MAX_SYNTHESIS_TEXT + 1))
        self.assertEqual(caught.exception.reason, bridge.ERROR_INVALID_SYNTHESIS)


class DeterminismAndPurityTests(unittest.TestCase):
    def test_identical_inputs_have_identical_hash_and_export(self):
        first = _integrate()
        second = _integrate()
        self.assertEqual(first, second)
        self.assertEqual(first["bridge_sha256"], second["bridge_sha256"])
        self.assertEqual(bridge.export_json(first), bridge.export_json(second))

    def test_hash_recomputes_and_binds_degraded_outcome(self):
        nominal = _integrate()
        self.assertEqual(bridge.bridge_hash(nominal), nominal["bridge_sha256"])
        payload = json.loads(bridge.export_json(nominal))
        digest = payload.pop("bridge_sha256")
        self.assertEqual(
            bridge.digest(bridge.canonical(payload).encode("utf-8")), digest
        )
        blocked = _integrate(abstention_decision=_abstain_decision())
        self.assertNotEqual(nominal["bridge_sha256"], blocked["bridge_sha256"])

    def test_inputs_are_not_mutated(self):
        health = _health()
        frontier = _frontier()
        decision = _decision().as_dict()
        synthesis = {"text": "stable", "nested": {"items": [1, 2]}}
        originals = copy.deepcopy((health, frontier, decision, synthesis))
        first = bridge.integrate_executive_synthesis(
            synthesis,
            health_snapshot=health,
            frontier_report=frontier,
            abstention_decision=decision,
            now=NOW,
        )
        second = bridge.integrate_executive_synthesis(
            synthesis,
            health_snapshot=health,
            frontier_report=frontier,
            abstention_decision=decision,
            now=NOW,
        )
        self.assertEqual((health, frontier, decision, synthesis), originals)
        self.assertEqual(first, second)
        first["executive_synthesis"]["nested"]["items"].append(3)
        self.assertEqual(synthesis["nested"]["items"], [1, 2])

    def test_output_allowed_helper_rejects_forged_boolean(self):
        forged = dict(_integrate(abstention_decision=_abstain_decision()))
        forged["output_allowed"] = True
        self.assertFalse(bridge.is_output_allowed(forged))

    def test_module_has_no_io_network_or_process_dependencies(self):
        source = inspect.getsource(bridge)
        for banned in (
            "import os",
            "import socket",
            "import urllib",
            "import subprocess",
            "import requests",
            "open(",
        ):
            self.assertNotIn(banned, source)


if __name__ == "__main__":
    unittest.main()
