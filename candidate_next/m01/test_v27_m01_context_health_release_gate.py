"""Unittest suite for the V27-M01 context/health/release readiness gate.

Pure local DEV tests, stdlib only. No network, no subprocess, no production
mutation. Verifies nominal pass/fail determinism, evidence binding, inventory
mismatch/absence fail-closed behaviour and missing/stale telemetry blocking.
"""
from __future__ import annotations

import copy
import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_context_budget_frontier as cbf
import v27_host_health_telemetry as hh
import v27_m01_context_health_release_gate as gate


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


MODULE_SHAS = {
    gate.MODULE_CONTEXT_BUDGET: _sha("v27_context_budget_frontier"),
    gate.MODULE_HOST_HEALTH: _sha("v27_host_health_telemetry"),
    gate.MODULE_RELEASE_INVENTORY: _sha("release_inventory"),
}

NOW = 1_700_000_000.0


def make_frontier():
    samples = [
        {
            "config_id": "cfg-a",
            "context_tokens": 8192,
            "quality_score": 0.9,
            "peak_ram_mib": 1024.0,
            "latency_ms": 250.0,
        },
        {
            "config_id": "cfg-b",
            "context_tokens": 4096,
            "quality_score": 0.7,
            "peak_ram_mib": 512.0,
            "latency_ms": 120.0,
        },
    ]
    return cbf.evaluate_frontier(samples)


def make_readings(at: float = NOW):
    return {
        hh.MEM_TOTAL_KIB: 12_211_460,
        hh.MEM_AVAILABLE_KIB: 8_000_000,
        hh.LOAD1: 0.4,
        hh.LOAD5: 0.4,
        hh.LOAD15: 0.4,
        hh.CPU_COUNT: 2,
        hh.DISK_FREE_BYTES: 20_000_000_000,
        hh.DISK_TOTAL_BYTES: 40_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 2_000_000_000,
        hh.RESTARTS: 0,
    }


def make_health(now: float = NOW):
    return hh.build_snapshot(make_readings(now), now=now, source="test-host", observed_at=now)


def make_manifest(version: str = "v27-test-1"):
    files = []
    for name in (
        gate.MODULE_CONTEXT_BUDGET,
        gate.MODULE_HOST_HEALTH,
        gate.MODULE_RELEASE_INVENTORY,
    ):
        files.append({
            "path": f"candidate_next/m01/{name}",
            "sha256": MODULE_SHAS[name],
            "size": 1024,
            "source_version": version,
            "containment": "package-contained",
        })
    return {"source_version": version, "files": files}


def make_health_with_bad_factor(tier: str):
    snapshot = make_health()
    snapshot["tier"] = tier
    snapshot["factors"] = [
        {
            "dimension": "memory",
            "value": 0.95 if tier == hh.TIER_CRITICAL else 0.8,
            "elevated_at": hh.MEMORY_ELEVATED_AT,
            "critical_at": hh.MEMORY_CRITICAL_AT,
            "tier": tier,
        },
        {
            "dimension": "load",
            "value": 0.1,
            "elevated_at": hh.LOAD_ELEVATED_AT,
            "critical_at": hh.LOAD_CRITICAL_AT,
            "tier": hh.TIER_NOMINAL,
        },
    ]
    snapshot.pop("snapshot_sha256", None)
    snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
    return snapshot


class NominalGateTests(unittest.TestCase):
    def test_full_ready_pass(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["schema"], gate.SCHEMA)
        self.assertEqual(report["verdict"], "PASS")
        self.assertTrue(report["ready"])
        self.assertEqual(report["blocking_gates"], [])
        self.assertTrue(gate.is_gate_pass(report))
        for name in gate.GATES:
            record = report["gates"][name]
            self.assertTrue(record["passed"], name)
            self.assertIsNone(record["reason"])
            self.assertTrue(record["evidence"])
            self.assertTrue(record["decision_sha256"])
            self.assertEqual(record["module"], gate.REQUIRED_MODULES[name])
            self.assertEqual(record["module_version"], "v27-test-1")
            self.assertEqual(record["module_sha256"], MODULE_SHAS[record["module"]])
            self.assertEqual(record["module_schema"], gate.MODULE_SCHEMAS[name])

    def test_deterministic_repeat_and_reordered_manifest(self):
        first = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        second = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(gate.export_json(first), gate.export_json(second))
        self.assertEqual(first["gate_sha256"], second["gate_sha256"])
        self.assertEqual(first["gate_sha256"], gate.gate_hash(first))

        reordered = make_manifest()
        reordered["files"] = list(reversed(reordered["files"]))
        third = gate.evaluate_gate(
            reordered,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        # Inventory hash is order-independent; per-module bindings stay stable.
        self.assertEqual(third["inventory"]["inventory_sha256"], first["inventory"]["inventory_sha256"])
        for name in gate.GATES:
            self.assertEqual(third["gates"][name]["module_sha256"], first["gates"][name]["module_sha256"])
            self.assertEqual(third["gates"][name]["decision_sha256"], first["gates"][name]["decision_sha256"])
        self.assertEqual(third["verdict"], "PASS")

    def test_gate_inventory_records_versions_and_hashes(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        inventory = report["gate_inventory"]
        self.assertEqual([item["gate"] for item in inventory], list(gate.GATES))
        for item in inventory:
            self.assertTrue(item["passed"])
            self.assertEqual(item["module"], gate.REQUIRED_MODULES[item["gate"]])
            self.assertEqual(item["module_version"], "v27-test-1")
            self.assertEqual(item["module_sha256"], MODULE_SHAS[item["module"]])
            self.assertTrue(item["decision_sha256"])
            self.assertTrue(item["module_path"].endswith(item["module"]))

    def test_expected_inventory_sha_and_modules_match(self):
        manifest = make_manifest()
        inv_sha = ri.build_inventory(manifest)["inventory_sha256"]
        report = gate.evaluate_gate(
            manifest,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
            expected_inventory_sha256=inv_sha,
            expected_modules={
                gate.MODULE_CONTEXT_BUDGET: {"sha256": MODULE_SHAS[gate.MODULE_CONTEXT_BUDGET], "version": "v27-test-1"},
                gate.MODULE_HOST_HEALTH: MODULE_SHAS[gate.MODULE_HOST_HEALTH],
                f"candidate_next/m01/{gate.MODULE_RELEASE_INVENTORY}": {"module_sha256": MODULE_SHAS[gate.MODULE_RELEASE_INVENTORY]},
            },
        )
        self.assertEqual(report["verdict"], "PASS")

    def test_without_now_still_passes_on_ok_snapshot(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
        )
        self.assertEqual(report["verdict"], "PASS")
        self.assertIsNone(report["gates"][gate.GATE_HOST_HEALTH]["evidence"]["age_s"])

    def test_decision_hash_excludes_itself_and_is_stable(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        for name, record in report["gates"].items():
            recomputed = gate._decision_hash(record)
            self.assertEqual(recomputed, record["decision_sha256"], name)

    def test_telemetry_age_boundary_exactly_at_max_age_passes(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW + gate.DEFAULT_MAX_TELEMETRY_AGE_S,
            max_telemetry_age_s=gate.DEFAULT_MAX_TELEMETRY_AGE_S,
        )
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(
            report["gates"][gate.GATE_HOST_HEALTH]["evidence"]["age_s"],
            gate.DEFAULT_MAX_TELEMETRY_AGE_S,
        )


class NegativeTelemetryTests(unittest.TestCase):
    def test_missing_health_snapshot_blocks(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=None,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertFalse(report["ready"])
        self.assertIn(gate.GATE_HOST_HEALTH, report["blocking_gates"])
        record = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertFalse(record["passed"])
        self.assertEqual(record["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertFalse(gate.is_gate_pass(report))

    def test_unknown_health_snapshot_blocks(self):
        readings = make_readings()
        del readings[hh.MEM_AVAILABLE_KIB]
        snapshot = hh.build_snapshot(readings, now=NOW, source="test-host", observed_at=NOW)
        self.assertEqual(snapshot["status"], hh.STATUS_UNKNOWN)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(record["reason"], gate.REASON_TELEMETRY_UNKNOWN)
        self.assertTrue(record["evidence"]["unknown_reasons"])
        self.assertIn(gate.GATE_HOST_HEALTH, report["blocking_gates"])

    def test_stale_probe_unknown_snapshot_reason(self):
        readings = make_readings()
        readings[hh.LOAD1] = {"value": 0.4, "observed_at": NOW - 120.0, "source": "probe"}
        snapshot = hh.build_snapshot(readings, now=NOW, source="test-host", observed_at=NOW)
        self.assertEqual(snapshot["status"], hh.STATUS_UNKNOWN)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_STALE)

    def test_snapshot_age_exceeds_max_blocks(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW + 61.0,
            max_telemetry_age_s=60.0,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(record["reason"], gate.REASON_TELEMETRY_STALE)
        self.assertGreater(record["evidence"]["age_s"], 60.0)

    def test_snapshot_with_future_observed_at_blocks(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW - 1.0,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_UNKNOWN)

    def test_snapshot_without_observed_at_blocks_when_clock_supplied(self):
        snapshot = make_health()
        snapshot["observed_at"] = None
        snapshot.pop("snapshot_sha256", None)
        snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_UNKNOWN)

    def test_ok_snapshot_without_valid_hash_blocks(self):
        snapshot = make_health()
        snapshot["snapshot_sha256"] = "not-a-hash"
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_MISSING_EVIDENCE)

    def test_elevated_and_critical_tier_breach_blocks(self):
        for tier in (hh.TIER_ELEVATED, hh.TIER_CRITICAL):
            with self.subTest(tier=tier):
                report = gate.evaluate_gate(
                    make_manifest(),
                    frontier_report=make_frontier(),
                    health_snapshot=make_health_with_bad_factor(tier),
                    now=NOW,
                )
                self.assertEqual(report["verdict"], "FAIL")
                record = report["gates"][gate.GATE_HOST_HEALTH]
                self.assertEqual(record["reason"], gate.REASON_HEALTH_THRESHOLD_BREACH)
                self.assertEqual([b["dimension"] for b in record["evidence"]["breaches"]], ["memory"])

    def test_ok_status_with_unknown_reasons_contradiction_blocks(self):
        snapshot = make_health()
        snapshot["unknown_reasons"] = [{"probe": hh.LOAD1, "reason": hh.REASON_INVALID_PROBE}]
        snapshot.pop("snapshot_sha256", None)
        snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_UNKNOWN)

    def test_ok_status_without_tier_blocks(self):
        snapshot = make_health()
        snapshot["tier"] = None
        snapshot.pop("snapshot_sha256", None)
        snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=snapshot,
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_UNKNOWN)


class NegativeContextBudgetTests(unittest.TestCase):
    def test_missing_frontier_blocks(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=None,
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_CONTEXT_BUDGET]
        self.assertEqual(record["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertIn(gate.GATE_CONTEXT_BUDGET, report["blocking_gates"])

    def test_no_admissible_point_blocks(self):
        frontier = cbf.evaluate_frontier([
            {
                "config_id": "over-ram",
                "context_tokens": 4096,
                "quality_score": 0.9,
                "peak_ram_mib": 1_000_000.0,
                "latency_ms": 100.0,
            }
        ])
        self.assertEqual(frontier["status"], cbf.STATUS_NO_ADMISSIBLE_POINT)
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=frontier,
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_FRONTIER_NOT_ADMISSIBLE)

    def test_empty_frontier_with_admissible_status_blocks(self):
        frontier = make_frontier()
        frontier["frontier"] = []
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=frontier,
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_FRONTIER_EMPTY)

    def test_missing_or_invalid_frontier_hash_blocks(self):
        for bad in (None, "", "deadbeef"):
            with self.subTest(bad=bad):
                frontier = make_frontier()
                frontier["frontier_sha256"] = bad
                report = gate.evaluate_gate(
                    make_manifest(),
                    frontier_report=frontier,
                    health_snapshot=make_health(),
                    now=NOW,
                )
                self.assertEqual(report["verdict"], "FAIL")
                self.assertEqual(
                    report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"],
                    gate.REASON_MISSING_EVIDENCE,
                )


class NegativeReleaseInventoryTests(unittest.TestCase):
    def test_missing_manifest_fails_closed(self):
        report = gate.evaluate_gate(
            None,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertEqual(
            record["evidence"]["missing_modules"],
            list(gate.REQUIRED_MODULES.values()),
        )
        self.assertIsNone(report["inventory"])
        # Other gates still evaluated independently.
        self.assertTrue(report["gates"][gate.GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][gate.GATE_HOST_HEALTH]["passed"])

    def test_manifest_without_files_fails_closed(self):
        report = gate.evaluate_gate(
            {"source_version": "v27-test-1", "files": []},
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertEqual(record["evidence"]["source_version"], "v27-test-1")

    def test_absent_required_module_fails_closed(self):
        manifest = make_manifest()
        manifest["files"] = [
            item for item in manifest["files"]
            if not item["path"].endswith(gate.MODULE_HOST_HEALTH)
        ]
        report = gate.evaluate_gate(
            manifest,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_INVENTORY_ABSENT_MODULE)
        self.assertEqual(record["evidence"]["missing_modules"], [gate.MODULE_HOST_HEALTH])
        # Host-health gate itself passed but carries no module binding.
        self.assertTrue(report["gates"][gate.GATE_HOST_HEALTH]["passed"])
        self.assertIsNone(report["gates"][gate.GATE_HOST_HEALTH]["module_version"])
        self.assertIsNone(report["gates"][gate.GATE_HOST_HEALTH]["module_sha256"])

    def test_ambiguous_module_records_fail_closed(self):
        manifest = make_manifest()
        manifest["files"].append({
            "path": f"other/dir/{gate.MODULE_CONTEXT_BUDGET}",
            "sha256": _sha("duplicate-module"),
            "size": 10,
            "source_version": "v27-test-1",
            "containment": "package-contained",
        })
        report = gate.evaluate_gate(
            manifest,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_INVENTORY_MISMATCH)
        self.assertIn("ambiguous", record["detail"])

    def test_malformed_manifest_entry_reports_inventory_error_reason(self):
        manifest = make_manifest()
        manifest["files"][0]["path"] = "../escape.py"
        report = gate.evaluate_gate(
            manifest,
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], ri.REASON_INVALID_PATH)
        self.assertIn("release inventory refused manifest", record["detail"])

    def test_expected_inventory_hash_mismatch_fails_closed(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
            expected_inventory_sha256=_sha("wrong-inventory"),
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_INVENTORY_MISMATCH)
        self.assertIn("inventory_sha256", record["detail"])
        # Holdings still bound even on mismatch.
        for name in gate.GATES:
            self.assertEqual(
                report["gates"][name]["module_sha256"],
                MODULE_SHAS[gate.REQUIRED_MODULES[name]],
            )

    def test_expected_module_hash_mismatch_fails_closed(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
            expected_modules={gate.MODULE_HOST_HEALTH: _sha("other")},
        )
        self.assertEqual(report["verdict"], "FAIL")
        record = report["gates"][gate.GATE_RELEASE_INVENTORY]
        self.assertEqual(record["reason"], gate.REASON_INVENTORY_MISMATCH)
        self.assertIn("sha256", record["detail"])

    def test_expected_module_version_mismatch_fails_closed(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
            expected_modules={gate.MODULE_CONTEXT_BUDGET: {"version": "other-version"}},
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(
            report["gates"][gate.GATE_RELEASE_INVENTORY]["reason"],
            gate.REASON_INVENTORY_MISMATCH,
        )

    def test_expected_module_absent_fails_closed(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
            expected_modules={"something_else.py": _sha("other")},
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(
            report["gates"][gate.GATE_RELEASE_INVENTORY]["reason"],
            gate.REASON_INVENTORY_MISMATCH,
        )


class StructuralInputRefusalTests(unittest.TestCase):
    def test_invalid_frontier_types_raise(self):
        for bad in ([], "x", 42):
            with self.subTest(bad=bad):
                with self.assertRaises(gate.GateInputError) as ctx:
                    gate.evaluate_gate(
                        make_manifest(),
                        frontier_report=bad,
                        health_snapshot=make_health(),
                        now=NOW,
                    )
                self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_FRONTIER)

    def test_invalid_health_types_raise(self):
        for bad in ([], "x", 42):
            with self.subTest(bad=bad):
                with self.assertRaises(gate.GateInputError) as ctx:
                    gate.evaluate_gate(
                        make_manifest(),
                        frontier_report=make_frontier(),
                        health_snapshot=bad,
                        now=NOW,
                    )
                self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_HEALTH)

    def test_invalid_manifest_type_raises(self):
        with self.assertRaises(gate.GateInputError) as ctx:
            gate.evaluate_gate(
                [],
                frontier_report=make_frontier(),
                health_snapshot=make_health(),
                now=NOW,
            )
        self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_MANIFEST)

    def test_invalid_clock_and_expectations_raise(self):
        cases = [
            ({"now": True}, gate.ERROR_INVALID_CLOCK),
            ({"now": float("nan")}, gate.ERROR_INVALID_CLOCK),
            ({"max_telemetry_age_s": -1}, gate.ERROR_INVALID_CLOCK),
            ({"max_telemetry_age_s": float("inf")}, gate.ERROR_INVALID_CLOCK),
            ({"expected_inventory_sha256": "short"}, gate.ERROR_INVALID_EXPECTATIONS),
            ({"expected_modules": ["not", "a", "mapping"]}, gate.ERROR_INVALID_EXPECTATIONS),
            ({"expected_modules": {"x.py": "nothex"}}, gate.ERROR_INVALID_EXPECTATIONS),
            ({"expected_modules": {"x.py": {}}}, gate.ERROR_INVALID_EXPECTATIONS),
            ({"expected_modules": {"x.py": {"version": "  "}}}, gate.ERROR_INVALID_EXPECTATIONS),
        ]
        for kwargs, reason in cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(gate.GateInputError) as ctx:
                    gate.evaluate_gate(
                        make_manifest(),
                        frontier_report=make_frontier(),
                        health_snapshot=make_health(),
                        **kwargs,
                    )
                self.assertEqual(ctx.exception.reason, reason)

    def test_is_gate_pass_rejects_degraded_reports(self):
        self.assertFalse(gate.is_gate_pass({}))
        self.assertFalse(gate.is_gate_pass({"ready": True, "verdict": "FAIL"}))
        self.assertFalse(gate.is_gate_pass({"ready": False, "verdict": "PASS"}))
        self.assertFalse(gate.is_gate_pass({"ready": 1, "verdict": "PASS"}))

    def test_failure_does_not_mutate_inputs(self):
        manifest = make_manifest()
        frontier = make_frontier()
        health = make_health()
        snapshot_before = copy.deepcopy((manifest, frontier, health))
        gate.evaluate_gate(
            manifest,
            frontier_report=frontier,
            health_snapshot=health,
            now=NOW,
        )
        self.assertEqual((manifest, frontier, health), snapshot_before)

    def test_hash_fields_excluded_from_reported_hashes(self):
        report = gate.evaluate_gate(
            make_manifest(),
            frontier_report=make_frontier(),
            health_snapshot=make_health(),
            now=NOW,
        )
        recomputed_gate = gate.gate_hash(report)
        self.assertEqual(recomputed_gate, report["gate_sha256"])
        self.assertTrue(recomputed_gate)


if __name__ == "__main__":
    unittest.main()
