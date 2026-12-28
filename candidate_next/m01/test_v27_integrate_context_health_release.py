"""Tests for the V27-M01 context-health-release integration layer.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N nominal   -- nominal telemetry + admissible frontier + clean guard => ready;
                 the report consumes telemetry/frontier outputs verbatim without
                 recomputing thresholds; inventory carries evidence.
* X negative  -- degraded telemetry blocks readiness with a deterministic
                 reason code (threshold breach, unknown heartbeat).
* X negative  -- missing or mismatched telemetry receipt fails closed and never
                 emits a ready status.
* X negative  -- budget frontier overflow is never masked by readiness
                 aggregation (RAM ceiling, headroom, latency ceiling), even when
                 the frontier status is ADMISSIBLE.
* M boundary  -- single admissible point, empty manifest, missing guard/frontier.
* X adversarial -- typed structural refusals propagate; fragment hashes caught.
* C determinism -- identical inputs => identical integration_sha256; ordering
                 independence; JSON export is NaN-free and round-trips.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone
qualification. No filesystem write, no network, no subprocess.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_context_budget_frontier as cbf  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_systemd_dropin_guard as dg  # noqa: E402
import v27_m01_context_health_release_readiness as ready  # noqa: E402
import v27_integrate_context_health_release as integ  # noqa: E402

NOW = 1760000000.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"

_ART_A = b"artifact-a\n"
_ART_B = b"artifact-b\n"


# ---------------------------------------------------------------------------
# Fixture builders (real target-module outputs, never hand-faked verdicts)
# ---------------------------------------------------------------------------
def _readings(**overrides):
    readings = {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,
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


def _health(**overrides):
    return hh.build_snapshot(_readings(**overrides), now=NOW, source="unit-test")


def _health_missing_probe():
    readings = _readings()
    del readings[hh.RESTARTS]
    return hh.build_snapshot(readings, now=NOW, source="unit-test")


def _guard(text=CLEAN_UNIT):
    report = dg.analyze_unit_content(
        [("fixture.service", text)],
        name="fixture.service",
    )
    return report.to_payload()


def _samples():
    return [
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.80,
         "peak_ram_mib": 2048.0, "latency_ms": 400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.90,
         "peak_ram_mib": 4096.0, "latency_ms": 900.0},
    ]


def _frontier(ceilings=None):
    return cbf.evaluate_frontier(_samples(), ceilings)


def _frontier_mixed_ram_overflow():
    samples = _samples() + [
        {"config_id": "cfg-over", "context_tokens": 131072, "quality_score": 0.99,
         "peak_ram_mib": 999999.0, "latency_ms": 100.0},
    ]
    return cbf.evaluate_frontier(samples)


def _frontier_mixed_headroom_overflow():
    samples = _samples() + [
        {"config_id": "cfg-tight", "context_tokens": 65536, "quality_score": 0.95,
         "peak_ram_mib": cbf.ORACLE_ARM_MEM_TOTAL_MIB - 100.0, "latency_ms": 100.0},
    ]
    return cbf.evaluate_frontier(samples)


def _frontier_mixed_latency_overflow():
    ceilings = cbf.Ceilings(
        ram_ceiling_mib=8000.0,
        min_memory_headroom_mib=512.0,
        max_latency_ms=1000.0,
    )
    samples = _samples() + [
        {"config_id": "cfg-slow", "context_tokens": 8192, "quality_score": 0.70,
         "peak_ram_mib": 1024.0, "latency_ms": 1000.001},
    ]
    return cbf.evaluate_frontier(samples, ceilings)


def _frontier_none():
    return cbf.evaluate_frontier([
        {"config_id": "bad", "context_tokens": 0, "quality_score": 0.5,
         "peak_ram_mib": 100.0, "latency_ms": 50.0},
    ])


def _manifest(files=None):
    entries = files if files is not None else [
        {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
         "containment": "package-contained"},
        {"path": "ext/b.tgz", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
         "containment": "external-ref"},
    ]
    return {"source_version": "2026.12.26", "files": entries}


def _integrate(**kwargs):
    evidence = {
        "frontier_report": _frontier(),
        "health_snapshot": _health(),
        "guard_report": _guard(),
    }
    evidence.update(kwargs)
    return integ.integrate_release_readiness(_manifest(), **evidence)


# ---------------------------------------------------------------------------
# N -- nominal acceptance
# ---------------------------------------------------------------------------
class NominalTests(unittest.TestCase):
    def test_N1_all_gates_pass_ready(self):
        report = _integrate()
        self.assertTrue(report["ready"])
        self.assertTrue(integ.is_release_ready(report))
        self.assertEqual(report["schema"], integ.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01"])
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["blocking_reasons"], [])
        self.assertTrue(report["readiness"]["ready"])
        for gate_name in integ.INTEGRATION_GATES:
            gate = report["integration_gates"][gate_name]
            self.assertTrue(gate["passed"], gate_name)
            self.assertIsNone(gate["reason"])

    def test_N2_consumes_telemetry_and_frontier_outputs_verbatim(self):
        snapshot = _health()
        frontier = _frontier()
        report = integ.integrate_release_readiness(
            _manifest(), frontier_report=frontier,
            health_snapshot=snapshot, guard_report=_guard(),
        )
        # Telemetry summary mirrors the collector output without recomputation.
        telemetry = report["telemetry"]
        self.assertTrue(telemetry["present"])
        self.assertEqual(telemetry["status"], snapshot["status"])
        self.assertEqual(telemetry["tier"], snapshot["tier"])
        self.assertEqual(telemetry["snapshot_sha256"], snapshot["snapshot_sha256"])
        self.assertEqual(telemetry["observed_at"], snapshot["observed_at"])
        self.assertEqual(telemetry["unknown_reasons"], [])
        self.assertEqual(hh.snapshot_hash(snapshot), snapshot["snapshot_sha256"])
        # Frontier summary mirrors the frontier output without recomputation.
        summary = report["frontier"]
        self.assertTrue(summary["present"])
        self.assertEqual(summary["status"], frontier["status"])
        self.assertEqual(summary["counts"], frontier["counts"])
        self.assertEqual(summary["frontier_sha256"], frontier["frontier_sha256"])
        self.assertEqual(summary["frontier_size"], len(frontier["frontier"]))
        self.assertEqual(summary["frontier_ids"],
                         sorted(row["config_id"] for row in frontier["frontier"]))
        # The reused readiness report is embedded unchanged.
        self.assertEqual(report["readiness"]["gates"][ready.GATE_HOST_HEALTH]["tier"],
                         snapshot["tier"])
        self.assertEqual(report["readiness"]["gates"][ready.GATE_CONTEXT_BUDGET]["status"],
                         frontier["status"])
        self.assertEqual(report["readiness"]["readiness_sha256"],
                         ready.readiness_hash(report["readiness"]))

    def test_N3_inventory_evidence_preserved_through_integration(self):
        report = _integrate()
        files = report["readiness"]["inventory"]["files"]
        self.assertEqual([f["path"] for f in files], ["bin/a.py", "ext/b.tgz"])
        for record in files:
            evidence = record["evidence"]
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["status"], hh.STATUS_OK)
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["tier"], hh.TIER_NOMINAL)
            self.assertEqual(evidence[ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_PASS)

    def test_N4_end_to_end_from_raw_readings_and_samples(self):
        report = integ.integrate_from_inputs(
            _manifest(),
            readings=_readings(),
            now=NOW,
            source="unit-test",
            samples=_samples(),
            guard_report=_guard(),
        )
        self.assertTrue(report["ready"])
        self.assertEqual(report["telemetry"]["status"], hh.STATUS_OK)
        self.assertEqual(report["telemetry"]["tier"], hh.TIER_NOMINAL)
        self.assertEqual(report["frontier"]["status"], cbf.STATUS_ADMISSIBLE)
        self.assertEqual(report["blocking_gates"], [])

    def test_N5_guard_drift_still_blocks_through_readiness_passthrough(self):
        report = _integrate(guard_report=_guard(BLOCK_UNIT))
        self.assertFalse(report["ready"])
        self.assertIn(ready.GATE_DROPIN_GUARD, report["blocking_gates"])
        self.assertIn(ready.REASON_GUARD_DRIFT, report["blocking_reasons"])


# ---------------------------------------------------------------------------
# X -- negative acceptance: degraded telemetry blocks deterministically
# ---------------------------------------------------------------------------
class DegradedTelemetryTests(unittest.TestCase):
    def test_X1_critical_memory_breach_blocks_with_deterministic_reason(self):
        report = _integrate(health_snapshot=_health(mem_available_kib=1221146))
        self.assertFalse(report["ready"])
        self.assertFalse(integ.is_release_ready(report))
        self.assertIn(ready.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertIn(ready.REASON_HEALTH_THRESHOLD_BREACH, report["blocking_reasons"])
        gate = report["readiness"]["gates"][ready.GATE_HOST_HEALTH]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(gate["tier"], hh.TIER_CRITICAL)
        # Deterministic reason code repeated across rebuilds.
        again = _integrate(health_snapshot=_health(mem_available_kib=1221146))
        self.assertEqual(report["blocking_reasons"], again["blocking_reasons"])
        self.assertEqual(report["integration_sha256"], again["integration_sha256"])

    def test_X2_single_elevated_dimension_blocks(self):
        # 90% disk used: above ELEVATED (0.85), below CRITICAL (0.95).
        report = _integrate(health_snapshot=_health(disk_free_bytes=100_000_000))
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [ready.GATE_HOST_HEALTH])
        self.assertEqual(report["blocking_reasons"], [ready.REASON_HEALTH_THRESHOLD_BREACH])
        self.assertEqual(report["readiness"]["gates"][ready.GATE_HOST_HEALTH]["tier"],
                         hh.TIER_ELEVATED)

    def test_X3_elevated_exact_threshold_blocks(self):
        snapshot = _health(mem_available_kib=3052865)
        self.assertEqual(snapshot["tier"], hh.TIER_ELEVATED)
        report = _integrate(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [ready.REASON_HEALTH_THRESHOLD_BREACH])

    def test_X4_unknown_heartbeat_blocks(self):
        report = _integrate(health_snapshot=_health_missing_probe())
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [ready.REASON_HEALTH_UNKNOWN])
        self.assertEqual(report["telemetry"]["status"], hh.STATUS_UNKNOWN)
        self.assertIn(
            {"probe": hh.RESTARTS, "reason": hh.REASON_MISSING_PROBE},
            report["telemetry"]["unknown_reasons"],
        )

    def test_X5_telemetry_receipt_gate_passes_for_genuine_snapshot(self):
        report = _integrate()
        gate = report["integration_gates"][integ.GATE_TELEMETRY_RECEIPT]
        self.assertTrue(gate["passed"])
        self.assertTrue(gate["receipt_valid"])


# ---------------------------------------------------------------------------
# X -- negative acceptance: missing telemetry receipt fails closed
# ---------------------------------------------------------------------------
class MissingTelemetryReceiptTests(unittest.TestCase):
    def test_X6_none_telemetry_never_ready(self):
        report = _integrate(health_snapshot=None)
        self.assertFalse(report["ready"])
        self.assertIn(integ.GATE_TELEMETRY_RECEIPT, report["blocking_gates"])
        gate = report["integration_gates"][integ.GATE_TELEMETRY_RECEIPT]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], integ.REASON_MISSING_TELEMETRY_RECEIPT)
        self.assertIn(integ.REASON_MISSING_TELEMETRY_RECEIPT, report["blocking_reasons"])
        self.assertFalse(report["telemetry"]["present"])

    def test_X7_snapshot_without_receipt_field_never_ready(self):
        snapshot = dict(_health())
        del snapshot["snapshot_sha256"]
        # The reused readiness composer alone would accept this fabricated dict.
        self.assertTrue(ready.assess_release_readiness(
            _manifest(), frontier_report=_frontier(),
            health_snapshot=snapshot, guard_report=_guard())["ready"])
        report = _integrate(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [integ.GATE_TELEMETRY_RECEIPT])
        self.assertEqual(report["blocking_reasons"], [integ.REASON_MISSING_TELEMETRY_RECEIPT])

    def test_X8_empty_or_non_string_receipt_never_ready(self):
        for bad in ("", None):
            with self.subTest(bad=bad):
                snapshot = dict(_health())
                snapshot["snapshot_sha256"] = bad
                report = _integrate(health_snapshot=snapshot)
                self.assertFalse(report["ready"])
                self.assertIn(integ.REASON_MISSING_TELEMETRY_RECEIPT,
                              report["blocking_reasons"])
        for bad in (123, ["0" * 64]):
            with self.subTest(bad=bad):
                snapshot = dict(_health())
                snapshot["snapshot_sha256"] = bad
                with self.assertRaises(ready.ReadinessInputError) as ctx:
                    _integrate(health_snapshot=snapshot)
                self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_HEALTH)

    def test_X9_tampered_snapshot_receipt_mismatch_never_ready(self):
        snapshot = dict(_health())
        snapshot["tier"] = hh.TIER_NOMINAL  # tamper payload after receipt issued
        snapshot["status"] = hh.STATUS_OK
        snapshot["snapshot_sha256"] = "0" * 64
        report = _integrate(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        gate = report["integration_gates"][integ.GATE_TELEMETRY_RECEIPT]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], integ.REASON_TELEMETRY_RECEIPT_MISMATCH)
        self.assertIn(integ.REASON_TELEMETRY_RECEIPT_MISMATCH, report["blocking_reasons"])
        self.assertEqual(gate["expected_sha256"], hh.snapshot_hash(snapshot))

    def test_X10_tampered_receipt_only_mismatch(self):
        snapshot = dict(_health())
        snapshot["snapshot_sha256"] = "f" * 64
        report = _integrate(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [integ.GATE_TELEMETRY_RECEIPT])
        self.assertEqual(report["blocking_reasons"], [integ.REASON_TELEMETRY_RECEIPT_MISMATCH])

    def test_X11_non_mapping_telemetry_refused_structurally(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            _integrate(health_snapshot="healthy")
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_HEALTH)


# ---------------------------------------------------------------------------
# X -- negative acceptance: budget frontier overflow never masked
# ---------------------------------------------------------------------------
class FrontierOverflowTests(unittest.TestCase):
    def test_X12_ram_overflow_not_masked_by_admissible_frontier(self):
        frontier = _frontier_mixed_ram_overflow()
        self.assertEqual(frontier["status"], cbf.STATUS_ADMISSIBLE)
        self.assertTrue(frontier["frontier"])
        # The reused readiness composer alone masks the overflow point.
        masked = ready.assess_release_readiness(
            _manifest(), frontier_report=frontier,
            health_snapshot=_health(), guard_report=_guard(),
        )
        self.assertTrue(masked["ready"])
        self.assertTrue(masked["gates"][ready.GATE_CONTEXT_BUDGET]["passed"])
        # Integration refuses to mask it.
        report = _integrate(frontier_report=frontier)
        self.assertFalse(report["ready"])
        self.assertFalse(integ.is_release_ready(report))
        self.assertEqual(report["blocking_gates"], [integ.GATE_FRONTIER_OVERFLOW])
        self.assertEqual(report["blocking_reasons"], [integ.REASON_BUDGET_FRONTIER_OVERFLOW])
        gate = report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], integ.REASON_BUDGET_FRONTIER_OVERFLOW)
        self.assertEqual(gate["overflow_reasons"], [cbf.REASON_RAM_CEILING_EXCEEDED])
        self.assertEqual([p["config_id"] for p in gate["overflow_points"]], ["cfg-over"])

    def test_X13_headroom_overflow_not_masked(self):
        frontier = _frontier_mixed_headroom_overflow()
        self.assertEqual(frontier["status"], cbf.STATUS_ADMISSIBLE)
        report = _integrate(frontier_report=frontier)
        self.assertFalse(report["ready"])
        gate = report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]
        self.assertEqual(gate["reason"], integ.REASON_BUDGET_FRONTIER_OVERFLOW)
        self.assertEqual(gate["overflow_reasons"], [cbf.REASON_INSUFFICIENT_HEADROOM])

    def test_X14_latency_overflow_not_masked(self):
        frontier = _frontier_mixed_latency_overflow()
        self.assertEqual(frontier["status"], cbf.STATUS_ADMISSIBLE)
        report = _integrate(frontier_report=frontier)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_reasons"], [integ.REASON_BUDGET_FRONTIER_OVERFLOW])
        gate = report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]
        self.assertEqual(gate["overflow_reasons"], [cbf.REASON_LATENCY_CEILING_EXCEEDED])

    def test_X15_inadmissible_frontier_still_blocks(self):
        report = _integrate(frontier_report=_frontier_none())
        self.assertFalse(report["ready"])
        self.assertIn(ready.GATE_CONTEXT_BUDGET, report["blocking_gates"])
        self.assertIn(ready.REASON_FRONTIER_NOT_ADMISSIBLE, report["blocking_reasons"])
        # No overflow point emitted (the only point failed context_tokens).
        self.assertTrue(report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]["passed"])

    def test_X16_all_overflow_kinds_reported_together(self):
        samples = [
            {"config_id": "a-good", "context_tokens": 8192, "quality_score": 0.8,
             "peak_ram_mib": 2048.0, "latency_ms": 400.0},
            {"config_id": "z-ram", "context_tokens": 8192, "quality_score": 0.9,
             "peak_ram_mib": 99999.0, "latency_ms": 100.0},
            {"config_id": "m-tight", "context_tokens": 8192, "quality_score": 0.9,
             "peak_ram_mib": cbf.ORACLE_ARM_MEM_TOTAL_MIB - 10.0, "latency_ms": 100.0},
        ]
        frontier = cbf.evaluate_frontier(samples)
        report = _integrate(frontier_report=frontier)
        gate = report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["overflow_reasons"],
                         sorted([cbf.REASON_RAM_CEILING_EXCEEDED,
                                 cbf.REASON_INSUFFICIENT_HEADROOM]))
        self.assertEqual([p["config_id"] for p in gate["overflow_points"]],
                         ["m-tight", "z-ram"])


# ---------------------------------------------------------------------------
# M -- boundary cases
# ---------------------------------------------------------------------------
class BoundaryTests(unittest.TestCase):
    def test_M1_empty_manifest_with_nominal_evidence(self):
        report = integ.integrate_release_readiness(
            {"source_version": "2026.12.26", "files": []},
            frontier_report=_frontier(),
            health_snapshot=_health(),
            guard_report=_guard(),
        )
        self.assertTrue(report["ready"])
        self.assertEqual(report["readiness"]["inventory"]["files"], [])

    def test_M2_single_frontier_point_passes(self):
        frontier = cbf.evaluate_frontier([
            {"config_id": "only", "context_tokens": 16384, "quality_score": 0.7,
             "peak_ram_mib": 1024.0, "latency_ms": 250.0},
        ])
        report = _integrate(frontier_report=frontier)
        self.assertTrue(report["ready"])
        self.assertEqual(report["frontier"]["frontier_size"], 1)

    def test_M3_missing_frontier_fails_closed(self):
        report = _integrate(frontier_report=None)
        self.assertFalse(report["ready"])
        self.assertIn(ready.GATE_CONTEXT_BUDGET, report["blocking_gates"])
        self.assertIn(integ.GATE_FRONTIER_OVERFLOW, report["blocking_gates"])
        self.assertFalse(report["frontier"]["present"])

    def test_M4_missing_guard_blocks_but_integration_gates_pass(self):
        report = _integrate(guard_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [ready.GATE_DROPIN_GUARD])
        self.assertTrue(report["integration_gates"][integ.GATE_TELEMETRY_RECEIPT]["passed"])
        self.assertTrue(report["integration_gates"][integ.GATE_FRONTIER_OVERFLOW]["passed"])

    def test_M5_frontier_overflow_on_top_of_missing_telemetry_reports_both(self):
        report = _integrate(
            frontier_report=_frontier_mixed_ram_overflow(),
            health_snapshot=None,
        )
        self.assertFalse(report["ready"])
        self.assertIn(integ.GATE_FRONTIER_OVERFLOW, report["blocking_gates"])
        self.assertIn(integ.GATE_TELEMETRY_RECEIPT, report["blocking_gates"])
        self.assertIn(ready.REASON_MISSING_EVIDENCE, report["blocking_reasons"])
        self.assertIn(integ.REASON_MISSING_TELEMETRY_RECEIPT, report["blocking_reasons"])
        self.assertIn(integ.REASON_BUDGET_FRONTIER_OVERFLOW, report["blocking_reasons"])


# ---------------------------------------------------------------------------
# X -- adversarial input refusals
# ---------------------------------------------------------------------------
class AdversarialTests(unittest.TestCase):
    def test_A1_invalid_manifest_refused(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            integ.integrate_release_readiness("not-a-mapping")
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_MANIFEST)

    def test_A2_duplicate_manifest_path_refused_by_reused_inventory(self):
        entry = {"path": "bin/a.py", "sha256": ri.digest(_ART_A),
                 "size": len(_ART_A), "containment": "package-contained"}
        with self.assertRaises(ri.InventoryError) as ctx:
            integ.integrate_release_readiness(_manifest([entry, dict(entry)]))
        self.assertEqual(ctx.exception.reason, ri.REASON_DUPLICATE_PATH)

    def test_A3_frontier_not_a_mapping_refused(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            _integrate(frontier_report=[_frontier()])
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_FRONTIER)

    def test_A4_guard_not_a_mapping_refused(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            _integrate(guard_report="PASS")
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_GUARD)

    def test_A5_telemetry_hard_rejection_propagates_from_collector(self):
        readings = _readings(mem_available_kib=99_999_999)
        with self.assertRaises(hh.TelemetryError) as ctx:
            integ.integrate_from_inputs(
                _manifest(), readings=readings, now=NOW, source="unit-test",
                samples=_samples(), guard_report=_guard(),
            )
        self.assertEqual(ctx.exception.reason, hh.REASON_INCONSISTENT_MEMORY)

    def test_A6_duplicate_config_id_propagates_from_frontier(self):
        samples = _samples() + [
            {"config_id": "cfg-8k", "context_tokens": 4096, "quality_score": 0.5,
             "peak_ram_mib": 1000.0, "latency_ms": 10.0},
        ]
        with self.assertRaises(cbf.FrontierInputError) as ctx:
            integ.integrate_from_inputs(
                _manifest(), readings=_readings(), now=NOW, source="unit-test",
                samples=samples, guard_report=_guard(),
            )
        self.assertEqual(ctx.exception.reason, cbf.ERROR_DUPLICATE_CONFIG_ID)

    def test_A7_forged_minimal_frontier_without_evaluated_is_not_ready_when_empty(self):
        forged = {"status": cbf.STATUS_ADMISSIBLE, "frontier": [],
                  "frontier_sha256": "0" * 64}
        report = _integrate(frontier_report=forged)
        self.assertFalse(report["ready"])
        self.assertIn(ready.REASON_FRONTIER_EMPTY, report["blocking_reasons"])


# ---------------------------------------------------------------------------
# C -- determinism and hash binding
# ---------------------------------------------------------------------------
class DeterminismTests(unittest.TestCase):
    def test_C1_identical_inputs_identical_hash_and_json_roundtrip(self):
        first = _integrate()
        second = _integrate()
        self.assertEqual(first["integration_sha256"], second["integration_sha256"])
        self.assertEqual(integ.export_json(first), integ.export_json(second))
        self.assertRegex(first["integration_sha256"], r"^[0-9a-f]{64}$")
        parsed = json.loads(integ.export_json(first))
        self.assertEqual(parsed, first)
        self.assertNotIn("NaN", integ.export_json(first))

    def test_C2_hash_recomputes_and_excludes_own_field(self):
        report = _integrate()
        payload = {k: v for k, v in report.items() if k != "integration_sha256"}
        expected = ri.digest(ri.canonical(payload).encode("utf-8"))
        self.assertEqual(report["integration_sha256"], expected)
        self.assertEqual(integ.integration_hash(report), expected)
        tampered = dict(report, ready=False)
        self.assertNotEqual(integ.integration_hash(tampered), expected)

    def test_C3_degraded_input_changes_hash(self):
        nominal = _integrate()
        degraded = _integrate(health_snapshot=_health(disk_free_bytes=50_000_000))
        self.assertNotEqual(nominal["integration_sha256"], degraded["integration_sha256"])
        overflow = _integrate(frontier_report=_frontier_mixed_ram_overflow())
        self.assertNotEqual(nominal["integration_sha256"], overflow["integration_sha256"])

    def test_C4_fixture_order_independence(self):
        manifest_a = _manifest()
        manifest_b = _manifest(list(reversed(manifest_a["files"])))
        a = integ.integrate_release_readiness(
            manifest_a, frontier_report=_frontier(),
            health_snapshot=_health(), guard_report=_guard(),
        )
        b = integ.integrate_release_readiness(
            manifest_b, frontier_report=_frontier(),
            health_snapshot=_health(), guard_report=_guard(),
        )
        self.assertEqual(a["integration_sha256"], b["integration_sha256"])

    def test_C5_blocking_gates_and_reasons_are_stable_ordered(self):
        report = _integrate(
            frontier_report=_frontier_mixed_ram_overflow(),
            health_snapshot=_health_missing_probe(),
            guard_report=_guard(BLOCK_UNIT),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [
            ready.GATE_HOST_HEALTH,
            ready.GATE_DROPIN_GUARD,
            integ.GATE_FRONTIER_OVERFLOW,
        ])
        self.assertEqual(report["blocking_reasons"], sorted(report["blocking_reasons"]))
        for code in (
            ready.REASON_HEALTH_UNKNOWN,
            ready.REASON_GUARD_DRIFT,
            integ.REASON_BUDGET_FRONTIER_OVERFLOW,
        ):
            self.assertIn(code, report["blocking_reasons"])


if __name__ == "__main__":
    unittest.main()
