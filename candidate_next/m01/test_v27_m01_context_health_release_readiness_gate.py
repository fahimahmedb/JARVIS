"""Tests for the M01 context-budget + host-health + release-inventory gate.

Nominal, boundary and adversarial coverage for
``v27_m01_context_health_release_readiness_gate``: real inputs are built with
the actual sibling candidates (``v27_context_budget_frontier``,
``v27_host_health_telemetry``, ``release_inventory``) so the gate is exercised
against the interfaces it will really consume.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_context_budget_frontier as bf
import v27_host_health_telemetry as ht
import v27_m01_context_health_release_readiness_gate as gate


def make_frontier_samples() -> list:
    return [
        {"config_id": "ctx-large", "context_tokens": 32768, "quality_score": 0.9,
         "peak_ram_mib": 4000.0, "latency_ms": 800.0},
        {"config_id": "ctx-small", "context_tokens": 8192, "quality_score": 0.6,
         "peak_ram_mib": 2000.0, "latency_ms": 500.0},
    ]


def make_frontier_report(count: int = 2) -> dict:
    """A real admissible frontier report (non-dominating trade-off points)."""
    return bf.evaluate_frontier(make_frontier_samples()[:count])


def make_health_readings() -> dict:
    return {
        "mem_total_kib": 12211460,
        "mem_available_kib": 8000000,
        "load1": 0.5,
        "load5": 0.6,
        "load15": 0.7,
        "cpu_count": 2,
        "disk_free_bytes": 60000000000,
        "disk_total_bytes": 100000000000,
        "cgroup_mem_usage_bytes": 200000000,
        "cgroup_mem_limit_bytes": 1000000000,
        "restarts": 0,
    }


def make_health_snapshot() -> dict:
    return ht.build_snapshot(make_health_readings(), now=1000.0, source="test-host")


def make_manifest(count: int = 2) -> dict:
    files = [
        {"path": "pkg/alpha.py", "sha256": "a" * 64, "size": 120,
         "containment": "package-contained"},
        {"path": "ext/beta.bin", "sha256": "b" * 64, "size": 480,
         "containment": "external-ref"},
    ][:count]
    return {"source_version": "v27-test-1", "files": files}


def make_inventory(count: int = 2) -> dict:
    return ri.build_inventory(make_manifest(count))


def ready_inputs() -> dict:
    return {
        "frontier_report": make_frontier_report(),
        "health_snapshot": make_health_snapshot(),
        "release_inventory": make_inventory(),
    }


class ReadyNominalTests(unittest.TestCase):
    def test_all_healthy_inputs_are_ready(self):
        report = gate.assess_readiness(**ready_inputs())
        self.assertTrue(report["ready"])
        self.assertEqual(report["status"], gate.STATUS_READY)
        self.assertEqual(report["blocking_reasons"], [])
        self.assertEqual(report["counts"], {"ok": 3, "missing": 0, "unhealthy": 0, "unreadable": 0})
        self.assertEqual(report["schema"], gate.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01", "PRODUCT:F03"])

    def test_report_records_each_input_status(self):
        report = gate.assess_readiness(**ready_inputs())
        self.assertEqual(sorted(report["inputs"]), sorted(gate.GATES))
        for name in gate.GATES:
            record = report["inputs"][name]
            self.assertEqual(record["gate"], name)
            self.assertEqual(record["status"], gate.INPUT_STATUS_OK)
            self.assertIsNone(record["reason"])
            self.assertIsInstance(record["detail"], str)
            self.assertIsInstance(record["binding"], dict)
        self.assertEqual(
            report["inputs"]["context_budget"]["binding"]["frontier_sha256"],
            make_frontier_report()["frontier_sha256"],
        )
        self.assertEqual(
            report["inputs"]["host_health"]["binding"]["snapshot_sha256"],
            make_health_snapshot()["snapshot_sha256"],
        )
        self.assertEqual(
            report["inputs"]["release_inventory"]["binding"]["files"], 2,
        )

    def test_output_is_deterministic_across_rebuilds(self):
        first = gate.assess_readiness(**ready_inputs())
        second = gate.assess_readiness(**ready_inputs())
        self.assertEqual(first, second)
        self.assertEqual(gate.export_json(first), gate.export_json(second))

    def test_gate_hash_binds_report(self):
        report = gate.assess_readiness(**ready_inputs())
        self.assertEqual(gate.gate_hash(report), report["gate_sha256"])
        tampered = dict(report)
        tampered["ready"] = False
        self.assertNotEqual(gate.gate_hash(tampered), report["gate_sha256"])

    def test_export_json_round_trip_preserves_hash(self):
        report = gate.assess_readiness(**ready_inputs())
        reloaded = json.loads(gate.export_json(report))
        self.assertEqual(reloaded, report)
        self.assertEqual(gate.gate_hash(reloaded), report["gate_sha256"])

    def test_canonical_json_text_inputs_accepted(self):
        inputs = ready_inputs()
        report = gate.assess_readiness(
            frontier_report=bf.export_json(inputs["frontier_report"]),
            health_snapshot=ht.canonical(inputs["health_snapshot"]),
            release_inventory=ri.canonical(inputs["release_inventory"]),
        )
        self.assertTrue(report["ready"])

    def test_bytes_inputs_accepted(self):
        inputs = ready_inputs()
        report = gate.assess_readiness(
            frontier_report=bf.export_json(inputs["frontier_report"]).encode("utf-8"),
            health_snapshot=ht.canonical(inputs["health_snapshot"]).encode("utf-8"),
            release_inventory=ri.canonical(inputs["release_inventory"]).encode("utf-8"),
        )
        self.assertTrue(report["ready"])

    def test_loader_callables_accepted(self):
        inputs = ready_inputs()
        report = gate.assess_readiness(
            frontier_report=lambda: inputs["frontier_report"],
            health_snapshot=lambda: inputs["health_snapshot"],
            release_inventory=lambda: inputs["release_inventory"],
        )
        self.assertTrue(report["ready"])

    def test_boundary_single_frontier_point_and_single_artifact(self):
        report = gate.assess_readiness(
            frontier_report=make_frontier_report(count=1),
            health_snapshot=make_health_snapshot(),
            release_inventory=make_inventory(count=1),
        )
        self.assertTrue(report["ready"])
        self.assertEqual(report["inputs"]["context_budget"]["binding"]["frontier_size"], 1)
        self.assertEqual(report["inputs"]["release_inventory"]["binding"]["files"], 1)

    def test_handcrafted_frontier_report_without_digest_blocks_fail_closed(self):
        # An unsigned, hand-forged report is not bound to the evaluator.
        report = gate.assess_readiness(
            frontier_report={"status": "ADMISSIBLE", "frontier": [{"config_id": "solo"}]},
            health_snapshot=make_health_snapshot(),
            release_inventory=make_inventory(),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_FRONTIER_DIGEST_MISSING])
        record = report["inputs"]["context_budget"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_UNREADABLE)
        self.assertIsNone(record["binding"]["frontier_sha256"])

    def test_handcrafted_frontier_report_with_valid_digest_is_accepted(self):
        # Payload + matching digest is trusted whatever its origin: the gate
        # verifies the binding with the evaluator's own digest function.
        ceilings = bf.Ceilings()
        points = [{"config_id": "solo", "context_tokens": 8192, "quality_score": 0.5,
                   "peak_ram_mib": 1000.0, "latency_ms": 200.0, "memory_headroom_mib": 1000.0}]
        report = gate.assess_readiness(
            **{**ready_inputs(), "frontier_report": {
                "status": "ADMISSIBLE",
                "ceilings": ceilings.as_dict(),
                "frontier": points,
                "frontier_sha256": bf._frontier_digest(ceilings, points),
            }}
        )
        self.assertTrue(report["ready"])
        self.assertEqual(report["inputs"]["context_budget"]["binding"]["frontier_size"], 1)


class MissingInputTests(unittest.TestCase):
    def test_missing_frontier_blocks_with_explicit_reason(self):
        report = gate.assess_readiness(**{**ready_inputs(), "frontier_report": None})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_MISSING_CONTEXT_BUDGET])
        record = report["inputs"]["context_budget"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_MISSING)

    def test_missing_health_blocks_with_explicit_reason(self):
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": None})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_MISSING_HEALTH])
        self.assertEqual(report["inputs"]["host_health"]["status"], gate.INPUT_STATUS_MISSING)

    def test_missing_release_inventory_blocks_with_explicit_reason(self):
        report = gate.assess_readiness(**{**ready_inputs(), "release_inventory": None})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_MISSING_INVENTORY])
        record = report["inputs"]["release_inventory"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_MISSING)
        self.assertIn("release inventory", record["detail"])

    def test_all_missing_blocks_every_gate_in_fixed_order(self):
        report = gate.assess_readiness()
        self.assertFalse(report["ready"])
        self.assertEqual(report["status"], gate.STATUS_BLOCKED)
        self.assertEqual(
            report["blocking_reasons"],
            [gate.REASON_MISSING_CONTEXT_BUDGET, gate.REASON_MISSING_HEALTH,
             gate.REASON_MISSING_INVENTORY],
        )
        self.assertEqual(report["counts"]["missing"], 3)

    def test_loader_returning_none_counts_as_missing(self):
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": lambda: None})
        self.assertEqual(report["inputs"]["host_health"]["status"], gate.INPUT_STATUS_MISSING)
        self.assertEqual(report["blocking_reasons"], [gate.REASON_MISSING_HEALTH])


class UnhealthySignalTests(unittest.TestCase):
    def test_frontier_without_admissible_point_blocks(self):
        bad = bf.evaluate_frontier([
            {"config_id": "greedy", "context_tokens": 131072, "quality_score": 0.9,
             "peak_ram_mib": 20000.0, "latency_ms": 900.0},
        ])
        self.assertEqual(bad["status"], bf.STATUS_NO_ADMISSIBLE_POINT)
        report = gate.assess_readiness(**{**ready_inputs(), "frontier_report": bad})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_FRONTIER_NOT_ADMISSIBLE])
        self.assertEqual(report["inputs"]["context_budget"]["status"], gate.INPUT_STATUS_UNHEALTHY)

    def test_admissible_status_with_empty_frontier_blocks(self):
        # Properly digest-bound so the semantic emptiness check is reached.
        ceilings = bf.Ceilings()
        report = gate.assess_readiness(
            **{**ready_inputs(), "frontier_report": {
                "status": "ADMISSIBLE",
                "ceilings": ceilings.as_dict(),
                "frontier": [],
                "frontier_sha256": bf._frontier_digest(ceilings, []),
            }}
        )
        self.assertEqual(report["blocking_reasons"], [gate.REASON_FRONTIER_EMPTY])

    def test_elevated_host_telemetry_blocks_with_explicit_reason(self):
        readings = make_health_readings()
        readings["restarts"] = 2  # >= ELEVATED_AT (1), < CRITICAL_AT (4)
        snapshot = ht.build_snapshot(readings, now=1000.0, source="test-host")
        self.assertEqual(snapshot["tier"], ht.TIER_ELEVATED)
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": snapshot})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])
        record = report["inputs"]["host_health"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_UNHEALTHY)
        self.assertIn("restarts", record["detail"])
        dimensions = [b["dimension"] for b in record["binding"]["breaches"]]
        self.assertEqual(dimensions, ["restarts"])

    def test_critical_host_telemetry_blocks(self):
        readings = make_health_readings()
        readings["mem_available_kib"] = 100000  # ~99% used -> CRITICAL
        snapshot = ht.build_snapshot(readings, now=1000.0, source="test-host")
        self.assertEqual(snapshot["tier"], ht.TIER_CRITICAL)
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": snapshot})
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])
        breaches = report["inputs"]["host_health"]["binding"]["breaches"]
        self.assertIn("memory", [b["dimension"] for b in breaches])

    def test_unknown_host_telemetry_blocks(self):
        readings = make_health_readings()
        del readings["disk_free_bytes"]
        snapshot = ht.build_snapshot(readings, now=1000.0, source="test-host")
        self.assertEqual(snapshot["status"], ht.STATUS_UNKNOWN)
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": snapshot})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_UNKNOWN])
        self.assertEqual(report["inputs"]["host_health"]["binding"]["unknown_count"], 1)

    def test_ok_status_without_nominal_tier_blocks(self):
        # Digest-bound forged snapshot: only the semantic tier check can catch it.
        forged = {"status": "OK", "tier": None}
        forged["snapshot_sha256"] = ht.snapshot_hash(forged)
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": forged})
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_UNKNOWN])

    def test_unsigned_health_snapshot_blocks_fail_closed(self):
        tampered = dict(make_health_snapshot())
        tampered.pop("snapshot_sha256")
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": tampered})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_DIGEST_MISSING])
        self.assertEqual(
            report["inputs"]["host_health"]["status"], gate.INPUT_STATUS_UNREADABLE
        )

    def test_hidden_breach_under_nominal_tier_blocks(self):
        # Re-hash the forged payload so only the semantic breach scan -- not
        # the digest -- can catch the hidden CRITICAL factor.
        snapshot = make_health_snapshot()
        tampered = dict(snapshot)
        tampered.pop("snapshot_sha256")
        tampered["factors"] = list(snapshot["factors"]) + [
            {"dimension": "memory", "value": 0.95, "tier": "CRITICAL"},
        ]
        tampered["snapshot_sha256"] = ht.snapshot_hash(tampered)
        self.assertEqual(tampered["tier"], ht.TIER_NOMINAL)
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": tampered})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])
        breaches = report["inputs"]["host_health"]["binding"]["breaches"]
        self.assertIn("memory", [b["dimension"] for b in breaches])

    def test_empty_release_inventory_blocks(self):
        empty = ri.build_inventory(make_manifest(count=0))
        report = gate.assess_readiness(**{**ready_inputs(), "release_inventory": empty})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_INVENTORY_EMPTY])
        self.assertEqual(report["inputs"]["release_inventory"]["status"], gate.INPUT_STATUS_UNHEALTHY)

    def test_only_the_degraded_input_blocks(self):
        readings = make_health_readings()
        readings["restarts"] = 5
        degraded = ht.build_snapshot(readings, now=1000.0, source="test-host")
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": degraded})
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])
        self.assertEqual(report["inputs"]["context_budget"]["status"], gate.INPUT_STATUS_OK)
        self.assertEqual(report["inputs"]["release_inventory"]["status"], gate.INPUT_STATUS_OK)
        self.assertEqual(report["counts"], {"ok": 2, "missing": 0, "unhealthy": 1, "unreadable": 0})


class UnreadableInputTests(unittest.TestCase):
    def test_garbage_text_fails_closed_per_gate(self):
        garbage = "{not json at all"
        for name, reason in (
            ("frontier_report", gate.REASON_UNREADABLE_CONTEXT_BUDGET),
            ("health_snapshot", gate.REASON_UNREADABLE_HEALTH),
            ("release_inventory", gate.REASON_UNREADABLE_INVENTORY),
        ):
            with self.subTest(gate=name):
                report = gate.assess_readiness(**{**ready_inputs(), name: garbage})
                self.assertFalse(report["ready"])
                self.assertEqual(report["blocking_reasons"], [reason])
                self.assertEqual(
                    next(iter(r for r in report["inputs"].values() if r["reason"] == reason))["status"],
                    gate.INPUT_STATUS_UNREADABLE,
                )

    def test_invalid_utf8_bytes_fails_closed(self):
        report = gate.assess_readiness(**{**ready_inputs(), "frontier_report": b"\xff\xfe\x00"})
        self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_CONTEXT_BUDGET])

    def test_loader_exception_fails_closed_without_raising(self):
        def boom():
            raise RuntimeError("device offline")

        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": boom})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_HEALTH])
        self.assertIn("device offline", report["inputs"]["host_health"]["detail"])

    def test_non_mapping_values_are_unreadable(self):
        for value in (42, ["list"], True):
            with self.subTest(value=value):
                report = gate.assess_readiness(**{**ready_inputs(), "release_inventory": value})
                self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_INVENTORY])

    def test_empty_structures_fail_closed_on_required_fields(self):
        report = gate.assess_readiness(
            frontier_report={}, health_snapshot={}, release_inventory={}
        )
        self.assertEqual(
            report["blocking_reasons"],
            [gate.REASON_UNREADABLE_CONTEXT_BUDGET, gate.REASON_UNREADABLE_HEALTH,
             gate.REASON_UNREADABLE_INVENTORY],
        )
        self.assertEqual(report["counts"]["unreadable"], 3)

    def test_wrong_field_types_fail_closed(self):
        report = gate.assess_readiness(
            **{**ready_inputs(),
               "frontier_report": {"status": True, "frontier": [{}]},
               "health_snapshot": {"status": 3, "tier": None},
               "release_inventory": {"schema": 1, "source_version": "x",
                                     "inventory_sha256": "z" * 64, "files": []}}
        )
        self.assertEqual(
            report["blocking_reasons"],
            [gate.REASON_UNREADABLE_CONTEXT_BUDGET, gate.REASON_UNREADABLE_HEALTH,
             gate.REASON_UNREADABLE_INVENTORY],
        )

    def test_frontier_must_carry_mapping_points(self):
        report = gate.assess_readiness(
            **{**ready_inputs(), "frontier_report": {"status": "ADMISSIBLE", "frontier": ["oops"]}}
        )
        self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_CONTEXT_BUDGET])

    def test_tampered_frontier_digest_blocks(self):
        real = make_frontier_report()
        forged_points = [dict(p) for p in real["frontier"]]
        forged_points[0]["peak_ram_mib"] = 1.0
        tampered = {**real, "frontier": forged_points}
        report = gate.assess_readiness(**{**ready_inputs(), "frontier_report": tampered})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_FRONTIER_DIGEST_MISMATCH])

    def test_frontier_digest_binding_with_broken_ceilings_blocks(self):
        real = make_frontier_report()
        tampered = {**real, "ceilings": {"ram_ceiling_mib": "not-a-number"}}
        report = gate.assess_readiness(**{**ready_inputs(), "frontier_report": tampered})
        self.assertEqual(report["blocking_reasons"], [gate.REASON_FRONTIER_DIGEST_MISMATCH])

    def test_tampered_health_digest_blocks(self):
        # An honest UNKNOWN snapshot relabelled healthy AFTER its hash was set.
        broken = ht.build_snapshot(
            {k: v for k, v in make_health_readings().items() if k != "restarts"},
            now=1000.0, source="test-host",
        )
        self.assertEqual(broken["status"], ht.STATUS_UNKNOWN)
        tampered = {**broken, "tier": "NOMINAL"}
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": tampered})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_DIGEST_MISMATCH])

    def test_tampered_inventory_digest_blocks(self):
        inventory = make_inventory()
        tampered = dict(inventory)
        tampered["source_version"] = "attacker-version"
        report = gate.assess_readiness(**{**ready_inputs(), "release_inventory": tampered})
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_INVENTORY_DIGEST_MISMATCH])

    def test_nan_payload_fails_closed_and_never_escapes(self):
        snapshot = make_health_snapshot()
        tampered = dict(snapshot)
        tampered.pop("snapshot_sha256")
        tampered["factors"] = [{"dimension": "disk", "value": float("nan"), "tier": "ELEVATED"}]
        tampered["snapshot_sha256"] = "f" * 64
        report = gate.assess_readiness(**{**ready_inputs(), "health_snapshot": tampered})
        self.assertFalse(report["ready"])
        # NaN makes the canonical digest uncomputable: the gate fails closed
        # on verification instead of trusting the payload.
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_DIGEST_MISMATCH])
        record = report["inputs"]["host_health"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_UNREADABLE)
        breaches = record["binding"]["breaches"]
        self.assertIsNone(breaches[0]["value"])  # NaN sanitized, never embedded
        # The exported report stays strict canonical JSON.
        json.loads(gate.export_json(report))

    def test_nan_json_text_fails_closed(self):
        report = gate.assess_readiness(
            **{**ready_inputs(), "health_snapshot": '{"status": NaN, "tier": "NOMINAL"}'}
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_HEALTH])


class WiredPipelineTests(unittest.TestCase):
    """run_readiness_gate: raw inputs through the three real M01 producers."""

    def test_wired_pipeline_composes_the_three_real_producers(self):
        samples = [
            {"config_id": "ctx-large", "context_tokens": 32768, "quality_score": 0.9,
             "peak_ram_mib": 4000.0, "latency_ms": 800.0},
            {"config_id": "ctx-small", "context_tokens": 8192, "quality_score": 0.6,
             "peak_ram_mib": 2000.0, "latency_ms": 500.0},
        ]
        report = gate.run_readiness_gate(
            samples=samples,
            readings=make_health_readings(),
            now=1000.0,
            manifest=make_manifest(),
        )
        self.assertTrue(report["ready"])
        # Bindings carry exactly what the real producers emitted.
        self.assertEqual(
            report["inputs"]["context_budget"]["binding"]["frontier_sha256"],
            bf.evaluate_frontier(samples)["frontier_sha256"],
        )
        self.assertEqual(
            report["inputs"]["host_health"]["binding"]["snapshot_sha256"],
            ht.build_snapshot(make_health_readings(), now=1000.0,
                              source="readiness-pipeline")["snapshot_sha256"],
        )
        self.assertEqual(
            report["inputs"]["release_inventory"]["binding"]["inventory_sha256"],
            ri.build_inventory(make_manifest())["inventory_sha256"],
        )

    def test_wired_pipeline_is_deterministic(self):
        kwargs = dict(samples=make_frontier_samples(), readings=make_health_readings(),
                      now=1000.0, manifest=make_manifest())
        self.assertEqual(gate.run_readiness_gate(**kwargs), gate.run_readiness_gate(**kwargs))

    def test_refusing_producer_becomes_unreadable_gate_without_raising(self):
        report = gate.run_readiness_gate(
            samples=None,  # evaluate_frontier refuses non-iterable samples
            readings=make_health_readings(),
            now=1000.0,
            manifest=make_manifest(),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_CONTEXT_BUDGET])
        record = report["inputs"]["context_budget"]
        self.assertEqual(record["status"], gate.INPUT_STATUS_UNREADABLE)
        self.assertIn("evaluate_frontier", record["detail"])
        # The two producers fed with valid raw inputs still assess OK.
        self.assertEqual(report["inputs"]["host_health"]["status"], gate.INPUT_STATUS_OK)
        self.assertEqual(report["inputs"]["release_inventory"]["status"], gate.INPUT_STATUS_OK)

    def test_all_producers_refusing_blocks_every_gate(self):
        report = gate.run_readiness_gate()  # every raw input omitted
        self.assertEqual(report["counts"]["unreadable"], 3)
        self.assertFalse(report["ready"])

    def test_wired_pipeline_degraded_host_blocks(self):
        readings = make_health_readings()
        readings["restarts"] = 2
        report = gate.run_readiness_gate(
            samples=make_frontier_samples(), readings=readings,
            now=1000.0, manifest=make_manifest(),
        )
        self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])


class CliTests(unittest.TestCase):
    """main(): three caller-supplied JSON files, read-only, exit codes 0/1/4."""

    def _write(self, directory, name, payload):
        path = pathlib.Path(directory) / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def _healthy_files(self, directory):
        return (
            self._write(directory, "frontier.json", make_frontier_report()),
            self._write(directory, "health.json", make_health_snapshot()),
            self._write(directory, "inventory.json", make_inventory()),
        )

    def test_cli_ready_exits_zero_with_canonical_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._healthy_files(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = gate.main(paths)
            self.assertEqual(rc, 0)
            report = json.loads(out.getvalue())
            self.assertTrue(report["ready"])
            self.assertEqual(gate.gate_hash(report), report["gate_sha256"])

    def test_cli_blocked_exits_one_with_explicit_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            frontier, _, inventory = self._healthy_files(tmp)
            readings = make_health_readings()
            readings["restarts"] = 5
            health = self._write(tmp, "health.json",
                                 ht.build_snapshot(readings, now=1000.0, source="cli-test"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = gate.main([frontier, health, inventory])
            self.assertEqual(rc, 1)
            report = json.loads(out.getvalue())
            self.assertEqual(report["blocking_reasons"], [gate.REASON_HEALTH_THRESHOLD_BREACH])

    def test_cli_missing_file_fails_closed_exit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            frontier, health, _ = self._healthy_files(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = gate.main([frontier, health, str(pathlib.Path(tmp) / "absent.json")])
            self.assertEqual(rc, 1)
            report = json.loads(out.getvalue())
            self.assertEqual(report["blocking_reasons"], [gate.REASON_UNREADABLE_INVENTORY])

    def test_cli_usage_error_exits_four(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = gate.main(["only-one.json"])
        self.assertEqual(rc, 4)
        self.assertEqual(err.getvalue().strip(), gate.USAGE)


class PurityAndHelperTests(unittest.TestCase):
    def test_report_bindings_do_not_alias_inputs(self):
        inputs = ready_inputs()
        before = copy.deepcopy(inputs)
        report = gate.assess_readiness(**inputs)
        report["inputs"]["host_health"]["binding"]["breaches"].append({"dimension": "x"})
        report["inputs"]["host_health"]["binding"]["status"] = "FORGED"
        report["inputs"]["release_inventory"]["binding"]["files"] = 9999
        self.assertEqual(inputs, before)
        rebuilt = gate.assess_readiness(**inputs)
        self.assertTrue(rebuilt["ready"])
        self.assertNotEqual(rebuilt["inputs"]["host_health"]["binding"]["status"], "FORGED")
        self.assertEqual(rebuilt["inputs"]["release_inventory"]["binding"]["files"], 2)

    def test_gate_never_mutates_its_inputs_on_unreadable_paths(self):
        inputs = ready_inputs()
        before = copy.deepcopy(inputs)
        gate.assess_readiness(**{**inputs, "health_snapshot": "{broken"})
        self.assertEqual(inputs, before)

    def test_is_ready_helper_is_strict(self):
        report = gate.assess_readiness(**ready_inputs())
        self.assertTrue(gate.is_ready(report))
        self.assertFalse(gate.is_ready({}))
        self.assertFalse(gate.is_ready({"ready": 1}))
        self.assertFalse(gate.is_ready({"ready": "true"}))
        self.assertFalse(gate.is_ready("not a report"))
        self.assertFalse(gate.is_ready(None))

    def test_all_blocking_reasons_are_stable_strings(self):
        self.assertEqual(len(set(gate.BLOCKING_REASONS)), len(gate.BLOCKING_REASONS))
        for reason in gate.BLOCKING_REASONS:
            self.assertIsInstance(reason, str)
            self.assertTrue(reason.isupper() or "_" in reason)

    def test_missing_detail_is_explicit_and_actionable(self):
        report = gate.assess_readiness(
            frontier_report=None, health_snapshot=None, release_inventory=None
        )
        for record in report["inputs"].values():
            self.assertIn(record["reason"], gate.BLOCKING_REASONS)
            self.assertTrue(len(record["detail"]) > 10)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
