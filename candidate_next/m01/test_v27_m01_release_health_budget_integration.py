"""Tests for v27_m01_release_health_budget_integration (DEV candidate, M01).

Nominal, boundary and adversarial coverage for the SFD
V27-AI-M01-M01-RELEASE-HEALTH-BUDGET acceptance:

* deterministic consumption of both the context budget frontier report and the
  host health telemetry snapshot,
* an explicit pass/block reason recorded for each integrated signal,
* missing host health telemetry fails closed (never passes),
* context budget overrun blocks readiness even with healthy host telemetry.

Wiring dimensions (tour 2):

* live pipeline -- ``run_readiness_pipeline`` executes the real upstream
  evaluators and equals the explicit composition by construction,
* release-flow hookup -- ``assess_with_release_flow`` reuses the existing
  ``v27_m01_context_health_release_readiness.assess_release_readiness``
  unmodified (real hashes recomputed), cross-checks the shared views and
  fails the composite closed on guard drift, degraded health or a
  integration/flow divergence,
* stdio entry point -- ``run_stream`` exit codes 0 (ready) / 1 (blocked,
  fail-closed report still emitted) / 2 (refused request), deterministic
  canonical output.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_context_budget_frontier as frontier_mod
import v27_host_health_telemetry as health_mod
import v27_m01_context_health_release_readiness as flow_mod
import v27_m01_release_health_budget_integration as integ
import v27_systemd_dropin_guard as guard_mod


def make_budget_report(samples=None, ceilings=None):
    """Real frontier report from the upstream evaluator."""
    if samples is None:
        samples = [
            {"config_id": "ctx-a", "context_tokens": 4096, "quality_score": 0.82,
             "peak_ram_mib": 6000.0, "latency_ms": 120.0},
            {"config_id": "ctx-b", "context_tokens": 8192, "quality_score": 0.91,
             "peak_ram_mib": 8000.0, "latency_ms": 260.0},
        ]
    return frontier_mod.evaluate_frontier(samples, ceilings)


def healthy_readings():
    """All required probes at clearly NOMINAL pressure levels."""
    return {
        "mem_total_kib": 12211460,
        "mem_available_kib": 6105730,
        "load1": 0.5,
        "load5": 0.4,
        "load15": 0.3,
        "cpu_count": 2,
        "disk_free_bytes": 60 * 10**9,
        "disk_total_bytes": 100 * 10**9,
        "cgroup_mem_usage_bytes": 100 * 10**6,
        "cgroup_mem_limit_bytes": 10**9,
        "restarts": 0,
    }


def make_health_snapshot(**overrides):
    readings = healthy_readings()
    readings.update(overrides)
    return health_mod.build_snapshot(readings, now=1000.0, source="unit-test")


class NominalIntegrationTests(unittest.TestCase):
    def test_ready_when_both_signals_healthy(self):
        report = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        self.assertTrue(report["ready"])
        self.assertEqual(report["blocking_signals"], [])
        self.assertTrue(integ.is_release_ready(report))
        self.assertEqual(report["schema"], integ.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])

    def test_records_both_signals_with_explicit_pass_reasons(self):
        report = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        self.assertEqual(set(report["signals"]), set(integ.SIGNALS))
        for name in integ.SIGNALS:
            record = report["signals"][name]
            self.assertTrue(record["passed"], name)
            self.assertIsNone(record["reason"], name)
            self.assertIsInstance(record["detail"], str)
            self.assertTrue(record["detail"], f"{name} must record an explicit pass detail")

    def test_budget_signal_binds_frontier_output(self):
        budget_report = make_budget_report()
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        record = report["signals"][integ.SIGNAL_CONTEXT_BUDGET]
        self.assertEqual(record["status"], "ADMISSIBLE")
        self.assertEqual(record["frontier_size"], len(budget_report["frontier"]))
        self.assertEqual(record["frontier_sha256"], budget_report["frontier_sha256"])
        self.assertEqual(report["bindings"]["context_budget"], budget_report["frontier_sha256"])

    def test_health_signal_binds_snapshot_output(self):
        snapshot = make_health_snapshot()
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        record = report["signals"][integ.SIGNAL_HOST_HEALTH]
        self.assertEqual(record["status"], "OK")
        self.assertEqual(record["tier"], "NOMINAL")
        self.assertEqual(record["snapshot_sha256"], snapshot["snapshot_sha256"])
        self.assertEqual(record["breaches"], [])
        self.assertEqual(report["bindings"]["host_health"], snapshot["snapshot_sha256"])

    def test_deterministic_identical_inputs_identical_report(self):
        first = integ.export_json(integ.build_release_readiness(
            make_budget_report(), make_health_snapshot()))
        second = integ.export_json(integ.build_release_readiness(
            make_budget_report(), make_health_snapshot()))
        self.assertEqual(first, second)

    def test_deterministic_under_frontier_sample_reordering(self):
        samples_a = [
            {"config_id": "ctx-a", "context_tokens": 4096, "quality_score": 0.9,
             "peak_ram_mib": 6000.0, "latency_ms": 100.0},
            {"config_id": "ctx-b", "context_tokens": 8192, "quality_score": 0.8,
             "peak_ram_mib": 5000.0, "latency_ms": 200.0},
        ]
        report_a = integ.export_json(integ.build_release_readiness(
            make_budget_report(samples_a), make_health_snapshot()))
        report_b = integ.export_json(integ.build_release_readiness(
            make_budget_report(list(reversed(samples_a))), make_health_snapshot()))
        self.assertEqual(report_a, report_b)

    def test_integration_hash_is_exact_and_reproducible(self):
        report = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        sha = report["integration_sha256"]
        self.assertRegex(sha, r"\A[0-9a-f]{64}\Z")
        self.assertEqual(sha, integ.integration_hash(report))
        payload = {k: v for k, v in report.items() if k != "integration_sha256"}
        expected = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")).hexdigest()
        self.assertEqual(sha, expected)

    def test_hash_changes_when_health_degrades(self):
        healthy = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        stressed = integ.build_release_readiness(
            make_budget_report(), make_health_snapshot(mem_available_kib=1_000_000))
        self.assertNotEqual(healthy["integration_sha256"], stressed["integration_sha256"])

    def test_export_json_is_canonical_and_round_trips(self):
        report = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        text = integ.export_json(report)
        self.assertEqual(text, json.dumps(json.loads(text), sort_keys=True,
                                          separators=(",", ":"), ensure_ascii=False))


class MissingTelemetryFailClosedTests(unittest.TestCase):
    def test_missing_health_snapshot_blocks_readiness(self):
        report = integ.build_release_readiness(make_budget_report(), None)
        self.assertFalse(report["ready"])
        self.assertFalse(integ.is_release_ready(report))
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_HOST_HEALTH])
        record = report["signals"][integ.SIGNAL_HOST_HEALTH]
        self.assertFalse(record["passed"])
        self.assertEqual(record["reason"], integ.REASON_MISSING_HEALTH_EVIDENCE)
        self.assertTrue(record["detail"])

    def test_budget_still_passes_while_health_missing(self):
        report = integ.build_release_readiness(make_budget_report(), None)
        self.assertTrue(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["passed"])
        self.assertFalse(report["ready"])

    def test_both_missing_fails_closed_with_two_block_reasons(self):
        report = integ.build_release_readiness(None, None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], list(integ.SIGNALS))
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_MISSING_BUDGET_EVIDENCE)
        self.assertEqual(report["signals"][integ.SIGNAL_HOST_HEALTH]["reason"],
                         integ.REASON_MISSING_HEALTH_EVIDENCE)

    def test_defaults_are_missing_evidence_not_pass(self):
        report = integ.build_release_readiness()
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], list(integ.SIGNALS))

    def test_unknown_health_status_fails_closed(self):
        readings = healthy_readings()
        del readings["load5"]  # missing probe -> honest UNKNOWN snapshot upstream
        snapshot = health_mod.build_snapshot(readings, now=1000.0, source="unit-test")
        self.assertEqual(snapshot["status"], "UNKNOWN")
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        self.assertFalse(report["ready"])
        record = report["signals"][integ.SIGNAL_HOST_HEALTH]
        self.assertEqual(record["reason"], integ.REASON_HEALTH_UNKNOWN)
        self.assertIn("MISSING_PROBE", record["detail"])

    def test_ok_status_without_tier_is_not_a_heartbeat(self):
        snapshot = make_health_snapshot()
        snapshot["tier"] = None  # crafted inconsistency
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_HOST_HEALTH]["reason"],
                         integ.REASON_HEALTH_UNKNOWN)

    def test_ok_nominal_snapshot_without_binding_blocks(self):
        snapshot = make_health_snapshot()
        del snapshot["snapshot_sha256"]
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_HOST_HEALTH]["reason"],
                         integ.REASON_HEALTH_UNBOUND)

    def test_is_release_ready_fail_closed_on_garbage(self):
        self.assertFalse(integ.is_release_ready({}))
        self.assertFalse(integ.is_release_ready({"ready": "yes"}))
        self.assertFalse(integ.is_release_ready({"ready": 1}))


class ContextBudgetOverrunTests(unittest.TestCase):
    def test_ram_ceiling_overrun_blocks_despite_healthy_host(self):
        snapshot = make_health_snapshot()
        self.assertTrue(health_mod.is_heartbeat_ok(snapshot))
        samples = [{"config_id": "fat-config", "context_tokens": 200_000,
                    "quality_score": 0.99, "peak_ram_mib": 12000.0, "latency_ms": 50.0}]
        budget_report = make_budget_report(samples)
        self.assertEqual(budget_report["status"], "NO_ADMISSIBLE_POINT")
        report = integ.build_release_readiness(budget_report, snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_CONTEXT_BUDGET])
        record = report["signals"][integ.SIGNAL_CONTEXT_BUDGET]
        self.assertEqual(record["reason"], integ.REASON_CONTEXT_BUDGET_OVERRUN)
        self.assertEqual(record["overrun_points"], 1)
        self.assertTrue(report["signals"][integ.SIGNAL_HOST_HEALTH]["passed"])

    def test_headroom_overrun_blocks_despite_healthy_host(self):
        ceiling = frontier_mod.ORACLE_ARM_MEM_TOTAL_MIB
        samples = [{"config_id": "tight-config", "context_tokens": 32768,
                    "quality_score": 0.9, "peak_ram_mib": ceiling - 100.0,
                    "latency_ms": 80.0}]
        budget_report = make_budget_report(samples)
        self.assertEqual(budget_report["evaluated"][0]["reason"],
                         "INSUFFICIENT_HEADROOM")
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)

    def test_custom_tight_ceiling_overrun_blocks(self):
        ceilings = {"ram_ceiling_mib": 1000.0, "min_memory_headroom_mib": 100.0}
        samples = [{"config_id": "small", "context_tokens": 1024,
                    "quality_score": 0.5, "peak_ram_mib": 950.0, "latency_ms": 10.0}]
        report = integ.build_release_readiness(
            make_budget_report(samples, ceilings), make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)

    def test_tampered_frontier_point_exceeding_ceiling_blocks(self):
        budget_report = make_budget_report()
        budget_report["frontier"][0]["peak_ram_mib"] = 99_999_999.0
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertFalse(report["ready"])
        record = report["signals"][integ.SIGNAL_CONTEXT_BUDGET]
        self.assertEqual(record["reason"], integ.REASON_CONTEXT_BUDGET_OVERRUN)
        self.assertIn("exceeds", record["detail"])

    def test_tampered_frontier_point_below_headroom_margin_blocks(self):
        budget_report = make_budget_report()
        budget_report["frontier"][0]["memory_headroom_mib"] = -42.0
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)

    def test_no_admissible_without_overrun_gets_its_own_reason(self):
        samples = [{"config_id": "no-latency", "context_tokens": 4096,
                    "quality_score": 0.7, "peak_ram_mib": 4000.0, "latency_ms": None}]
        budget_report = make_budget_report(samples)
        self.assertEqual(budget_report["status"], "NO_ADMISSIBLE_POINT")
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertFalse(report["ready"])
        record = report["signals"][integ.SIGNAL_CONTEXT_BUDGET]
        self.assertEqual(record["reason"], integ.REASON_BUDGET_NO_ADMISSIBLE_POINT)
        self.assertEqual(record["overrun_points"], 0)

    def test_admissible_status_with_empty_frontier_blocks(self):
        crafted = {"status": "ADMISSIBLE", "frontier": [],
                   "frontier_sha256": "0" * 64, "ceilings": {}}
        report = integ.build_release_readiness(crafted, make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_BUDGET_FRONTIER_EMPTY)

    def test_admissible_report_without_binding_blocks(self):
        budget_report = make_budget_report()
        budget_report["frontier_sha256"] = None
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_BUDGET_UNBOUND)

    def test_mixed_disqualifications_do_not_fake_an_overrun(self):
        samples = [
            {"config_id": "ok", "context_tokens": 4096, "quality_score": 0.9,
             "peak_ram_mib": 5000.0, "latency_ms": 100.0},
            {"config_id": "too-fat", "context_tokens": 200_000, "quality_score": 0.95,
             "peak_ram_mib": 12000.0, "latency_ms": 150.0},
        ]
        budget_report = make_budget_report(samples)
        self.assertEqual(budget_report["status"], "ADMISSIBLE")
        report = integ.build_release_readiness(budget_report, make_health_snapshot())
        self.assertTrue(report["ready"])
        record = report["signals"][integ.SIGNAL_CONTEXT_BUDGET]
        self.assertTrue(record["passed"])
        self.assertEqual(record["overrun_points"], 1)  # recorded, but budget is met


class BoundaryTests(unittest.TestCase):
    def test_point_exactly_at_mandatory_headroom_margin_passes(self):
        ceiling = frontier_mod.ORACLE_ARM_MEM_TOTAL_MIB
        margin = frontier_mod.DEFAULT_MIN_MEMORY_HEADROOM_MIB
        samples = [{"config_id": "edge", "context_tokens": 4096,
                    "quality_score": 0.5, "peak_ram_mib": ceiling - margin,
                    "latency_ms": 10.0}]
        report = integ.build_release_readiness(make_budget_report(samples),
                                               make_health_snapshot())
        self.assertTrue(report["ready"])

    def test_point_one_byte_above_ceiling_overruns(self):
        ceiling = frontier_mod.ORACLE_ARM_MEM_TOTAL_MIB
        samples = [{"config_id": "edge", "context_tokens": 4096,
                    "quality_score": 0.5, "peak_ram_mib": ceiling + 1e-9,
                    "latency_ms": 10.0}]
        report = integ.build_release_readiness(make_budget_report(samples),
                                               make_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)

    def test_elevated_memory_tier_blocks_with_recorded_breach(self):
        # used fraction 0.80 >= frozen 0.75 ELEVATED threshold.
        snapshot = make_health_snapshot(mem_available_kib=int(12211460 * 0.20))
        self.assertEqual(snapshot["tier"], "ELEVATED")
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        self.assertFalse(report["ready"])
        record = report["signals"][integ.SIGNAL_HOST_HEALTH]
        self.assertEqual(record["reason"], integ.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual([b["dimension"] for b in record["breaches"]], ["memory"])

    def test_critical_load_tier_blocks(self):
        snapshot = make_health_snapshot(load1=5.0, load5=4.0, load15=3.0)  # 2.5/cpu
        self.assertEqual(snapshot["tier"], "CRITICAL")
        report = integ.build_release_readiness(make_budget_report(), snapshot)
        self.assertFalse(report["ready"])
        record = report["signals"][integ.SIGNAL_HOST_HEALTH]
        self.assertEqual(record["reason"], integ.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual([b["dimension"] for b in record["breaches"]], ["load"])

    def test_both_signals_blocking_lists_both_in_stable_order(self):
        fat = [{"config_id": "fat", "context_tokens": 4096, "quality_score": 0.5,
                "peak_ram_mib": 12000.0, "latency_ms": 10.0}]
        stressed = make_health_snapshot(mem_available_kib=100_000)
        report = integ.build_release_readiness(make_budget_report(fat), stressed)
        self.assertEqual(report["blocking_signals"], list(integ.SIGNALS))
        self.assertFalse(report["ready"])


class StructuralRefusalTests(unittest.TestCase):
    def assert_refusal(self, call, reason):
        with self.assertRaises(integ.IntegrationInputError) as ctx:
            call()
        self.assertEqual(ctx.exception.reason, reason)

    def test_non_mapping_budget_report_refused(self):
        self.assert_refusal(lambda: integ.build_release_readiness("frontier", make_health_snapshot()),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_non_mapping_health_snapshot_refused(self):
        self.assert_refusal(lambda: integ.build_release_readiness(make_budget_report(), 42),
                            integ.ERROR_INVALID_HEALTH_SNAPSHOT)

    def test_budget_report_without_string_status_refused(self):
        bad = make_budget_report()
        bad["status"] = 7
        self.assert_refusal(lambda: integ.evaluate_context_budget(bad),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_budget_report_with_non_list_frontier_refused(self):
        bad = make_budget_report()
        bad["frontier"] = {"config_id": "ctx-a"}
        self.assert_refusal(lambda: integ.evaluate_context_budget(bad),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_budget_report_with_non_mapping_ceilings_refused(self):
        bad = make_budget_report()
        bad["ceilings"] = [1, 2, 3]
        self.assert_refusal(lambda: integ.evaluate_context_budget(bad),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_budget_report_with_bool_peak_refused(self):
        bad = make_budget_report()
        bad["frontier"][0]["peak_ram_mib"] = True
        self.assert_refusal(lambda: integ.evaluate_context_budget(bad),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_budget_report_with_non_list_evaluated_refused(self):
        bad = make_budget_report()
        bad["evaluated"] = "all-good"
        self.assert_refusal(lambda: integ.evaluate_context_budget(bad),
                            integ.ERROR_INVALID_BUDGET_REPORT)

    def test_health_snapshot_with_non_string_status_refused(self):
        bad = make_health_snapshot()
        bad["status"] = None
        self.assert_refusal(lambda: integ.evaluate_host_health(bad),
                            integ.ERROR_INVALID_HEALTH_SNAPSHOT)

    def test_health_snapshot_with_non_list_factors_refused(self):
        bad = make_health_snapshot()
        bad["factors"] = {"dimension": "memory"}
        self.assert_refusal(lambda: integ.evaluate_host_health(bad),
                            integ.ERROR_INVALID_HEALTH_SNAPSHOT)

    def test_refusals_are_fail_closed_value_errors(self):
        self.assertTrue(issubclass(integ.IntegrationInputError, ValueError))


class ReasonCoverageTests(unittest.TestCase):
    def test_every_declared_block_reason_is_stable_uppercase(self):
        for reason in integ.BLOCK_REASONS:
            self.assertRegex(reason, r"\A[A-Z][A-Z_]*\Z")
        self.assertEqual(len(set(integ.BLOCK_REASONS)), len(integ.BLOCK_REASONS))

    def test_evaluators_return_standalone_records(self):
        budget_record = integ.evaluate_context_budget(make_budget_report())
        health_record = integ.evaluate_host_health(make_health_snapshot())
        self.assertTrue(budget_record["passed"])
        self.assertTrue(health_record["passed"])
        self.assertNotIn("signals", budget_record)
        self.assertNotIn("signals", health_record)

    def test_report_is_json_serializable_without_mutation(self):
        report = integ.build_release_readiness(make_budget_report(), make_health_snapshot())
        before = copy.deepcopy(report)
        text = integ.export_json(report)
        self.assertEqual(report, before)
        self.assertEqual(json.loads(text)["ready"], True)


# ---------------------------------------------------------------------------
# Wiring fixtures -- real outputs of every existing module in the flow.
# ---------------------------------------------------------------------------
CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
QUANT_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
_ARTIFACT = b"artifact-a\n"


def make_guard_payload(text=CLEAN_UNIT):
    """Real guard payload from the existing systemd drop-in guard module."""
    return guard_mod.analyze_unit_content(
        [("fixture.service", text)], name="fixture.service").to_payload()


def make_manifest():
    """Valid release manifest consumable by the reused release_inventory."""
    return {"source_version": "2026.12.27", "files": [
        {"path": "bin/a.py", "sha256": ri.digest(_ARTIFACT), "size": len(_ARTIFACT),
         "containment": "package-contained"},
    ]}


class LivePipelineWiringTests(unittest.TestCase):
    """run_readiness_pipeline drives the real upstream evaluators."""

    def test_pipeline_equals_explicit_composition_of_real_outputs(self):
        samples = [
            {"config_id": "ctx-a", "context_tokens": 4096, "quality_score": 0.9,
             "peak_ram_mib": 5000.0, "latency_ms": 100.0},
        ]
        readings = healthy_readings()
        pipeline = integ.export_json(integ.run_readiness_pipeline(
            samples, readings, now=1000.0, source="pipeline-test"))
        explicit = integ.export_json(integ.build_release_readiness(
            frontier_mod.evaluate_frontier(samples),
            health_mod.build_snapshot(readings, now=1000.0, source="pipeline-test")))
        self.assertEqual(pipeline, explicit)

    def test_pipeline_nominal_ready_binds_real_upstream_hashes(self):
        report = integ.run_readiness_pipeline(
            [
                {"config_id": "ctx-a", "context_tokens": 4096, "quality_score": 0.82,
                 "peak_ram_mib": 6000.0, "latency_ms": 120.0},
                {"config_id": "ctx-b", "context_tokens": 8192, "quality_score": 0.91,
                 "peak_ram_mib": 8000.0, "latency_ms": 260.0},
            ],
            healthy_readings(), now=1000.0, source="pipeline-test")
        self.assertTrue(report["ready"])
        snapshot = health_mod.build_snapshot(healthy_readings(), now=1000.0,
                                             source="pipeline-test")
        self.assertEqual(report["bindings"]["host_health"], snapshot["snapshot_sha256"])
        self.assertRegex(report["bindings"]["context_budget"], r"\A[0-9a-f]{64}\Z")

    def test_pipeline_budget_overrun_blocks_with_healthy_readings(self):
        fat = [{"config_id": "fat", "context_tokens": 200_000, "quality_score": 0.99,
                "peak_ram_mib": 12000.0, "latency_ms": 50.0}]
        report = integ.run_readiness_pipeline(fat, healthy_readings(),
                                              now=1000.0, source="pipeline-test")
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_CONTEXT_BUDGET])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)

    def test_pipeline_missing_probe_fails_closed_end_to_end(self):
        readings = healthy_readings()
        del readings["restarts"]  # upstream emits an honest UNKNOWN snapshot
        report = integ.run_readiness_pipeline(
            [{"config_id": "ctx-a", "context_tokens": 4096, "quality_score": 0.9,
              "peak_ram_mib": 5000.0, "latency_ms": 100.0}],
            readings, now=1000.0, source="pipeline-test")
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_HOST_HEALTH]["reason"],
                         integ.REASON_HEALTH_UNKNOWN)

    def test_pipeline_custom_ceilings_flow_through_to_verdict(self):
        ceilings = {"ram_ceiling_mib": 1000.0, "min_memory_headroom_mib": 100.0}
        samples = [{"config_id": "small", "context_tokens": 1024,
                    "quality_score": 0.5, "peak_ram_mib": 950.0, "latency_ms": 10.0}]
        report = integ.run_readiness_pipeline(samples, healthy_readings(),
                                              now=1000.0, source="pipeline-test",
                                              ceilings=ceilings)
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_CONTEXT_BUDGET]["reason"],
                         integ.REASON_CONTEXT_BUDGET_OVERRUN)


class ReleaseFlowWiringTests(unittest.TestCase):
    """assess_with_release_flow reuses the existing readiness flow unmodified."""

    _OMITTED = object()  # distinguishes an explicit None from an omitted argument

    def _flow_report(self, budget_report=_OMITTED, health_snapshot=_OMITTED,
                     guard_report=_OMITTED, manifest=_OMITTED):
        defaults = {
            "budget_report": make_budget_report,
            "health_snapshot": make_health_snapshot,
            "guard_report": make_guard_payload,
            "manifest": make_manifest,
        }
        given = {"budget_report": budget_report, "health_snapshot": health_snapshot,
                 "guard_report": guard_report, "manifest": manifest}
        resolved = {name: (defaults[name]() if value is self._OMITTED else value)
                    for name, value in given.items()}
        return integ.assess_with_release_flow(
            resolved["manifest"], resolved["budget_report"],
            resolved["health_snapshot"], resolved["guard_report"])

    def test_nominal_composite_ready_and_reuses_existing_flow(self):
        report = self._flow_report()
        self.assertTrue(report["ready"])
        self.assertEqual(report["schema"], integ.FLOW_SCHEMA)
        self.assertEqual(report["blocking_signals"], [])
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["consistency"], {integ.SIGNAL_CONTEXT_BUDGET: "MATCH",
                                                 integ.SIGNAL_HOST_HEALTH: "MATCH"})

    def test_existing_flow_output_is_genuine_not_reimplemented(self):
        report = self._flow_report()
        flow = report["release_flow"]
        # The embedded report hashes exactly with the EXISTING module's own
        # hash function: the flow was reused, not re-simulated.
        self.assertEqual(flow["readiness_sha256"], flow_mod.readiness_hash(flow))
        self.assertEqual(flow["schema"], flow_mod.SCHEMA)
        self.assertEqual(
            flow["inventory"]["base_inventory_sha256"],
            ri.build_inventory(make_manifest())["inventory_sha256"])

    def test_composite_binds_both_hashes_and_is_reproducible(self):
        report = self._flow_report()
        self.assertEqual(report["flow_bindings"]["integration_sha256"],
                         report["integrated"]["integration_sha256"])
        self.assertEqual(report["flow_bindings"]["readiness_sha256"],
                         report["release_flow"]["readiness_sha256"])
        self.assertEqual(report["flow_sha256"], integ.flow_hash(report))
        self.assertEqual(integ.export_json(report),
                         integ.export_json(self._flow_report()))

    def test_guard_drift_blocks_composite_through_existing_flow_only(self):
        report = self._flow_report(guard_report=make_guard_payload(QUANT_UNIT))
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [flow_mod.GATE_DROPIN_GUARD])
        self.assertEqual(report["blocking_signals"], [])  # both integrated signals pass
        self.assertEqual(report["consistency"], {integ.SIGNAL_CONTEXT_BUDGET: "MATCH",
                                                 integ.SIGNAL_HOST_HEALTH: "MATCH"})

    def test_missing_guard_evidence_blocks_composite_fail_closed(self):
        report = self._flow_report(guard_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [flow_mod.GATE_DROPIN_GUARD])
        self.assertEqual(report["release_flow"]["gates"][flow_mod.GATE_DROPIN_GUARD]["reason"],
                         flow_mod.REASON_MISSING_EVIDENCE)

    def test_degraded_health_blocks_both_views_consistently(self):
        stressed = make_health_snapshot(mem_available_kib=int(12211460 * 0.20))
        report = self._flow_report(health_snapshot=stressed)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_HOST_HEALTH])
        self.assertEqual(report["blocking_gates"], [flow_mod.GATE_HOST_HEALTH])
        self.assertEqual(report["consistency"][integ.SIGNAL_HOST_HEALTH], "MATCH")

    def test_integration_flow_divergence_fails_composite_closed(self):
        # A tampered frontier passes the existing gate (ADMISSIBLE, non-empty)
        # but violates its ceilings: the stricter integrated signal blocks and
        # the composite must fail closed on the divergence.
        tampered = make_budget_report()
        tampered["frontier"][0]["peak_ram_mib"] = 99_999_999.0
        report = self._flow_report(budget_report=tampered)
        self.assertFalse(report["ready"])
        self.assertEqual(report["consistency"][integ.SIGNAL_CONTEXT_BUDGET], "MISMATCH")
        self.assertEqual(report["consistency_mismatches"], [integ.SIGNAL_CONTEXT_BUDGET])
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_CONTEXT_BUDGET])

    def test_hash_changes_when_manifest_changes(self):
        other = make_manifest()
        other["files"][0]["path"] = "bin/b.py"
        self.assertNotEqual(self._flow_report()["flow_sha256"],
                            self._flow_report(manifest=other)["flow_sha256"])

    def test_manifest_refusal_propagates_reused_inventory_error(self):
        entry = make_manifest()["files"][0]
        bad = {"source_version": "2026.12.27", "files": [entry, dict(entry)]}
        with self.assertRaises(ri.InventoryError) as ctx:
            self._flow_report(manifest=bad)
        self.assertEqual(ctx.exception.reason, ri.REASON_DUPLICATE_PATH)


class EntryPointTests(unittest.TestCase):
    """run_stream: deterministic stdio entry point with fail-closed exits."""

    def _request(self, **overrides):
        payload = {
            "samples": [{"config_id": "ctx-a", "context_tokens": 4096,
                         "quality_score": 0.9, "peak_ram_mib": 5000.0,
                         "latency_ms": 100.0}],
            "readings": healthy_readings(),
            "now": 1000.0,
            "source": "entry-point-test",
        }
        payload.update(overrides)
        return json.dumps(payload)

    def test_nominal_without_manifest_exits_ready(self):
        code, out = integ.run_stream(self._request())
        self.assertEqual(code, integ.EXIT_READY)
        report = json.loads(out)
        self.assertTrue(report["ready"])
        self.assertEqual(report["schema"], integ.SCHEMA)

    def test_nominal_with_manifest_composes_existing_release_flow(self):
        request = json.loads(self._request())
        request["manifest"] = make_manifest()
        request["guard_report"] = make_guard_payload()
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_READY)
        report = json.loads(out)
        self.assertEqual(report["schema"], integ.FLOW_SCHEMA)
        self.assertTrue(report["ready"])
        self.assertIn("release_flow", report)
        self.assertEqual(report["release_flow"]["gates"][flow_mod.GATE_DROPIN_GUARD]["verdict"],
                         "PASS")

    def test_budget_overrun_exits_blocked_with_fail_closed_report(self):
        request = json.loads(self._request())
        request["samples"] = [{"config_id": "fat", "context_tokens": 200_000,
                               "quality_score": 0.9, "peak_ram_mib": 12000.0,
                               "latency_ms": 10.0}]
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_BLOCKED)
        report = json.loads(out)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_signals"], [integ.SIGNAL_CONTEXT_BUDGET])

    def test_missing_health_probe_exits_blocked_never_ready(self):
        request = json.loads(self._request())
        del request["readings"]["restarts"]
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_BLOCKED)
        report = json.loads(out)
        self.assertFalse(report["ready"])
        self.assertEqual(report["signals"][integ.SIGNAL_HOST_HEALTH]["reason"],
                         integ.REASON_HEALTH_UNKNOWN)

    def test_malformed_json_is_refused_not_blocked(self):
        code, out = integ.run_stream("{not json")
        self.assertEqual(code, integ.EXIT_REFUSED)
        self.assertEqual(json.loads(out)["error"], integ.ERROR_INVALID_JSON)

    def test_non_object_request_is_refused(self):
        for text in ("null", "3", '"text"', "[1,2]"):
            code, out = integ.run_stream(text)
            self.assertEqual(code, integ.EXIT_REFUSED, text)
            self.assertEqual(json.loads(out)["error"], integ.ERROR_INVALID_REQUEST)

    def test_missing_required_keys_are_refused(self):
        code, out = integ.run_stream(json.dumps({"samples": []}))
        self.assertEqual(code, integ.EXIT_REFUSED)
        error = json.loads(out)
        self.assertEqual(error["error"], integ.ERROR_MISSING_KEYS)
        for key in ("readings", "now", "source"):
            self.assertIn(key, error["detail"])

    def test_unknown_keys_are_refused(self):
        request = json.loads(self._request())
        request["sudo"] = True
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_REFUSED)
        self.assertIn("sudo", json.loads(out)["detail"])

    def test_upstream_hard_refusals_map_to_exit_refused(self):
        request = json.loads(self._request())
        duplicate = dict(request["samples"][0])
        request["samples"].append(duplicate)  # duplicate config_id upstream
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_REFUSED)
        self.assertEqual(json.loads(out)["error"], "DUPLICATE_CONFIG_ID")

        request = json.loads(self._request())
        request["now"] = "yesterday"  # non-numeric clock: upstream hard refusal
        code, out = integ.run_stream(json.dumps(request))
        self.assertEqual(code, integ.EXIT_REFUSED)
        self.assertEqual(json.loads(out)["error"], "INVALID_READING")

    def test_output_is_canonical_and_reproducible(self):
        first_code, first = integ.run_stream(self._request())
        second_code, second = integ.run_stream(self._request())
        self.assertEqual((first_code, first), (second_code, second))
        self.assertEqual(first, json.dumps(json.loads(first), sort_keys=True,
                                           separators=(",", ":"), ensure_ascii=False) + "\n")

    def test_exit_codes_are_distinct(self):
        self.assertEqual(
            len({integ.EXIT_READY, integ.EXIT_BLOCKED, integ.EXIT_REFUSED}), 3)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
