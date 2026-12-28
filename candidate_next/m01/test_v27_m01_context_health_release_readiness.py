"""Tests for the V27-M01 context-health-release readiness composer.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- frontier + nominal host health + clean guard => ready=True,
                  inventory records telemetry and guard evidence per artifact.
* N  nominal   -- "Context budget frontier gates release inventory when host
                  health or dropin guard degrades": ready flips to False with
                  ``blocking_gates`` naming the degraded gate(s).
* X  negative  -- "Must not mark release ready when systemd dropin guard
                  reports drift": BLOCK / WARN / REJECT verdicts.
* X  negative  -- "Must not ignore host health telemetry threshold breach":
                  CRITICAL, ELEVATED-at-threshold and UNKNOWN snapshots.
* X  negative  -- inadmissible / empty frontier never passes the gate.
* M  boundary  -- missing evidence fails closed, single admissible frontier
                  point and empty manifest boundaries.
* X  adversarial -- typed structural refusals (ReadinessInputError with stable
                  reasons) and release_inventory.InventoryError propagation.
* C  determinism -- identical inputs => identical readiness_sha256, artifact
                  order independence, degraded input changes the hash.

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

NOW = 1760000000.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
WARN_UNIT = "[Unit]\nDescription=warn\n\n[Service]\nWants=ok.service rogue.service\n"
BROKEN_UNIT = "this line has no equals sign\n"

_ART_A = b"artifact-a\n"
_ART_B = b"artifact-b\n"


# ---------------------------------------------------------------------------
# Fixture builders (real reference-module outputs, never hand-faked verdicts)
# ---------------------------------------------------------------------------
def _readings(**overrides):
    readings = {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,          # 34.5% used  -> NOMINAL
        hh.LOAD1: 0.4,
        hh.LOAD5: 0.3,
        hh.LOAD15: 0.2,
        hh.CPU_COUNT: 4,
        hh.DISK_FREE_BYTES: 900_000_000,        # 10% used    -> NOMINAL
        hh.DISK_TOTAL_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,  # 10% used    -> NOMINAL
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


def _guard(text=CLEAN_UNIT, allowed_units=None):
    report = dg.analyze_unit_content(
        [("fixture.service", text)],
        name="fixture.service",
        allowed_units=allowed_units,
    )
    return report.to_payload()


def _frontier():
    return cbf.evaluate_frontier([
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.80,
         "peak_ram_mib": 2048.0, "latency_ms": 400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.90,
         "peak_ram_mib": 4096.0, "latency_ms": 900.0},
    ])


def _frontier_single():
    return cbf.evaluate_frontier([
        {"config_id": "only", "context_tokens": 16384, "quality_score": 0.7,
         "peak_ram_mib": 1024.0, "latency_ms": 250.0},
    ])


def _frontier_none():
    """Every sample disqualified => NO_ADMISSIBLE_POINT with an empty frontier."""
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


def _assess(**kwargs):
    evidence = {
        "frontier_report": _frontier(),
        "health_snapshot": _health(),
        "guard_report": _guard(),
    }
    evidence.update(kwargs)
    return ready.assess_release_readiness(_manifest(), **evidence)


# ---------------------------------------------------------------------------
# N -- nominal acceptance
# ---------------------------------------------------------------------------
class NominalTests(unittest.TestCase):
    def test_N1_all_gates_pass_ready(self):
        report = _assess()
        self.assertTrue(report["ready"])
        self.assertTrue(ready.is_release_ready(report))
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["schema"], ready.SCHEMA)
        self.assertIn("PRODUCT:F01", report["source_refs"])
        for gate in ready.GATES:
            self.assertTrue(report["gates"][gate]["passed"], gate)
            self.assertIsNone(report["gates"][gate]["reason"])

    def test_N2_frontier_gate_records_status_size_and_sha(self):
        report = _assess()
        gate = report["gates"][ready.GATE_CONTEXT_BUDGET]
        self.assertEqual(gate["status"], cbf.STATUS_ADMISSIBLE)
        self.assertEqual(gate["frontier_size"], len(_frontier()["frontier"]))
        self.assertEqual(gate["frontier_sha256"], _frontier()["frontier_sha256"])
        self.assertEqual(gate["frontier_size"], 2)

    def test_N3_inventory_records_telemetry_and_guard_evidence_per_artifact(self):
        report = _assess()
        health = _health()
        guard = _guard()
        files = report["inventory"]["files"]
        self.assertEqual(len(files), 2)
        for record in files:
            evidence = record["evidence"]
            self.assertEqual(set(evidence), {ready.GATE_HOST_HEALTH, ready.GATE_DROPIN_GUARD})
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["status"], hh.STATUS_OK)
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["tier"], hh.TIER_NOMINAL)
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["snapshot_sha256"], health["snapshot_sha256"])
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["breaches"], [])
            self.assertEqual(evidence[ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_PASS)
            self.assertFalse(evidence[ready.GATE_DROPIN_GUARD]["systemctl_executed"])
            self.assertEqual(evidence[ready.GATE_DROPIN_GUARD]["drift_codes"], [])

    def test_N4_inventory_keeps_sorting_containment_and_hashes(self):
        report = _assess()
        inventory = report["inventory"]
        self.assertEqual([f["path"] for f in inventory["files"]], ["bin/a.py", "ext/b.tgz"])
        self.assertEqual(inventory["counts"],
                         {"total": 2, "package_contained": 1, "external_refs": 1})
        self.assertEqual([f["path"] for f in inventory["package_contained"]], ["bin/a.py"])
        self.assertEqual([f["path"] for f in inventory["external_refs"]], ["ext/b.tgz"])
        # base hash preserved, output hash binds the evidence-annotated files
        self.assertEqual(inventory["base_inventory_sha256"],
                         ri.build_inventory(_manifest())["inventory_sha256"])
        self.assertEqual(inventory["inventory_sha256"], ri.inventory_hash(inventory))
        self.assertNotEqual(inventory["inventory_sha256"], inventory["base_inventory_sha256"])

    def test_N5_frontier_gates_inventory_when_host_health_degrades(self):
        degraded = _assess(health_snapshot=_health(disk_free_bytes=50_000_000))
        self.assertFalse(degraded["ready"])
        self.assertIn(ready.GATE_HOST_HEALTH, degraded["blocking_gates"])
        self.assertNotIn(ready.GATE_CONTEXT_BUDGET, degraded["blocking_gates"])
        # the frontier gate itself still passes: the composer gates readiness,
        # and the degraded telemetry stays recorded, not hidden.
        self.assertEqual(degraded["gates"][ready.GATE_HOST_HEALTH]["reason"],
                         ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(len(degraded["inventory"]["files"]), 2)

    def test_N6_frontier_gates_inventory_when_dropin_guard_degrades(self):
        degraded = _assess(guard_report=_guard(BLOCK_UNIT))
        self.assertFalse(degraded["ready"])
        self.assertEqual(degraded["blocking_gates"], [ready.GATE_DROPIN_GUARD])
        self.assertEqual(degraded["gates"][ready.GATE_DROPIN_GUARD]["reason"],
                         ready.REASON_GUARD_DRIFT)
        self.assertEqual(degraded["gates"][ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_BLOCK)


# ---------------------------------------------------------------------------
# X -- negative acceptance: drop-in guard drift
# ---------------------------------------------------------------------------
class GuardDriftTests(unittest.TestCase):
    def test_X1_block_verdict_never_marks_ready(self):
        report = _assess(guard_report=_guard(BLOCK_UNIT))
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][ready.GATE_DROPIN_GUARD]["reason"],
                         ready.REASON_GUARD_DRIFT)
        self.assertIn(dg.CODE_FORBIDDEN_DEPENDENCY,
                      report["gates"][ready.GATE_DROPIN_GUARD]["drift_codes"])

    def test_X2_warn_verdict_is_drift_too(self):
        report = _assess(guard_report=_guard(WARN_UNIT, allowed_units={"ok.service"}))
        self.assertEqual(report["gates"][ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_WARN)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][ready.GATE_DROPIN_GUARD]["reason"],
                         ready.REASON_GUARD_DRIFT)
        self.assertIn(dg.CODE_UNEXPECTED_DEPENDENCY,
                      report["gates"][ready.GATE_DROPIN_GUARD]["drift_codes"])

    def test_X3_reject_verdict_never_marks_ready(self):
        report = _assess(guard_report=_guard(BROKEN_UNIT))
        self.assertEqual(report["gates"][ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_REJECT)
        self.assertFalse(report["ready"])
        self.assertTrue(
            any(code.startswith("REJECTION:") for code in
                report["gates"][ready.GATE_DROPIN_GUARD]["drift_codes"])
        )

    def test_X4_drift_evidence_recorded_per_artifact_even_when_not_ready(self):
        report = _assess(guard_report=_guard(BLOCK_UNIT))
        for record in report["inventory"]["files"]:
            evidence = record["evidence"][ready.GATE_DROPIN_GUARD]
            self.assertEqual(evidence["verdict"], dg.VERDICT_BLOCK)
            self.assertIn(dg.CODE_FORBIDDEN_DEPENDENCY, evidence["drift_codes"])
            self.assertGreaterEqual(evidence["counts"]["blocks"], 1)
        self.assertFalse(report["ready"])

    def test_X5_drift_fails_guard_gate_alone_without_touching_other_gates(self):
        report = _assess(guard_report=_guard(BLOCK_UNIT))
        self.assertTrue(report["gates"][ready.GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][ready.GATE_HOST_HEALTH]["passed"])
        self.assertEqual(report["blocking_gates"], [ready.GATE_DROPIN_GUARD])


# ---------------------------------------------------------------------------
# X -- negative acceptance: host health threshold breach / unknown telemetry
# ---------------------------------------------------------------------------
class HostHealthTests(unittest.TestCase):
    def test_X6_critical_memory_breach_is_recorded_and_blocks(self):
        report = _assess(health_snapshot=_health(mem_available_kib=1221146))  # 90% used
        gate = report["gates"][ready.GATE_HOST_HEALTH]
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(gate["tier"], hh.TIER_CRITICAL)
        self.assertEqual([b["dimension"] for b in gate["breaches"]], ["memory"])
        breach = gate["breaches"][0]
        self.assertEqual(breach["tier"], hh.TIER_CRITICAL)
        self.assertEqual(breach["elevated_at"], hh.MEMORY_ELEVATED_AT)
        self.assertEqual(breach["critical_at"], hh.MEMORY_CRITICAL_AT)

    def test_X7_single_dimension_breach_never_ignored(self):
        # every other dimension is perfectly nominal: only disk crosses.
        report = _assess(health_snapshot=_health(disk_free_bytes=50_000_000))
        gate = report["gates"][ready.GATE_HOST_HEALTH]
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual([b["dimension"] for b in gate["breaches"]], ["disk"])
        # ... and the breach is propagated into every artifact record.
        for record in report["inventory"]["files"]:
            breaches = record["evidence"][ready.GATE_HOST_HEALTH]["breaches"]
            self.assertEqual([b["dimension"] for b in breaches], ["disk"])

    def test_X8_elevated_at_exact_threshold_is_a_breach(self):
        # 75.00% memory used: exactly at MEMORY_ELEVATED_AT (>= boundary).
        report = _assess(health_snapshot=_health(mem_available_kib=3052865))
        gate = report["gates"][ready.GATE_HOST_HEALTH]
        self.assertEqual(hh.build_snapshot(_readings(mem_available_kib=3052865),
                                          now=NOW, source="t")["tier"], hh.TIER_ELEVATED)
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(gate["tier"], hh.TIER_ELEVATED)

    def test_X9_unknown_status_fails_the_gate(self):
        report = _assess(health_snapshot=_health_missing_probe())
        gate = report["gates"][ready.GATE_HOST_HEALTH]
        self.assertEqual(gate["status"], hh.STATUS_UNKNOWN)
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_HEALTH_UNKNOWN)
        self.assertIsNone(gate["tier"])
        reasons = [r["reason"] for r in report["gates"][ready.GATE_HOST_HEALTH].get("breaches", [])]
        self.assertNotIn(hh.REASON_MISSING_PROBE, reasons)  # soft UNKNOWN, not a breach

    def test_X10_elevated_evidence_still_recorded_on_each_artifact(self):
        report = _assess(health_snapshot=_health(mem_available_kib=3052865))
        for record in report["inventory"]["files"]:
            evidence = record["evidence"][ready.GATE_HOST_HEALTH]
            self.assertEqual(evidence["tier"], hh.TIER_ELEVATED)
            self.assertEqual([b["dimension"] for b in evidence["breaches"]], ["memory"])
            self.assertEqual(evidence["snapshot_sha256"], report["gates"][ready.GATE_HOST_HEALTH]["snapshot_sha256"])


# ---------------------------------------------------------------------------
# X -- negative acceptance: context budget frontier gate
# ---------------------------------------------------------------------------
class FrontierGateTests(unittest.TestCase):
    def test_X11_inadmissible_frontier_blocks_readiness(self):
        report = _assess(frontier_report=_frontier_none())
        gate = report["gates"][ready.GATE_CONTEXT_BUDGET]
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_FRONTIER_NOT_ADMISSIBLE)
        self.assertEqual(gate["status"], cbf.STATUS_NO_ADMISSIBLE_POINT)
        self.assertEqual(gate["frontier_size"], 0)
        self.assertEqual(report["blocking_gates"], [ready.GATE_CONTEXT_BUDGET])

    def test_X12_empty_frontier_with_admissible_status_still_blocks(self):
        report = _assess(frontier_report={"status": cbf.STATUS_ADMISSIBLE,
                                          "frontier": [], "frontier_sha256": "0" * 64})
        gate = report["gates"][ready.GATE_CONTEXT_BUDGET]
        self.assertFalse(report["ready"])
        self.assertEqual(gate["reason"], ready.REASON_FRONTIER_EMPTY)

    def test_X13_degraded_inputs_never_mark_ready_matrix(self):
        degraded = [
            {"guard_report": _guard(BLOCK_UNIT)},
            {"guard_report": _guard(WARN_UNIT, allowed_units={"ok.service"})},
            {"guard_report": _guard(BROKEN_UNIT)},
            {"guard_report": None},
            {"health_snapshot": _health(disk_free_bytes=50_000_000)},
            {"health_snapshot": _health(mem_available_kib=1221146)},
            {"health_snapshot": _health(mem_available_kib=3052865)},
            {"health_snapshot": _health_missing_probe()},
            {"health_snapshot": None},
            {"frontier_report": _frontier_none()},
            {"frontier_report": None},
        ]
        for index, overrides in enumerate(degraded):
            with self.subTest(index=index, overrides=sorted(overrides)):
                report = _assess(**overrides)
                self.assertFalse(report["ready"])
                self.assertFalse(ready.is_release_ready(report))
                self.assertTrue(report["blocking_gates"])


# ---------------------------------------------------------------------------
# M -- boundary: missing evidence fails closed, degenerate-but-valid inputs
# ---------------------------------------------------------------------------
class BoundaryTests(unittest.TestCase):
    def test_M1_missing_evidence_fails_every_gate_closed(self):
        report = ready.assess_release_readiness(_manifest())
        self.assertFalse(report["ready"])
        for gate_name in ready.GATES:
            gate = report["gates"][gate_name]
            self.assertFalse(gate["passed"])
            self.assertEqual(gate["reason"], ready.REASON_MISSING_EVIDENCE)
        self.assertEqual(report["blocking_gates"], list(ready.GATES))

    def test_M2_single_missing_evidence_fails_only_that_gate(self):
        report = _assess(guard_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [ready.GATE_DROPIN_GUARD])
        self.assertTrue(report["gates"][ready.GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][ready.GATE_HOST_HEALTH]["passed"])
        # no guard payload => guard evidence on artifacts stays explicit (None)
        for record in report["inventory"]["files"]:
            self.assertIsNone(record["evidence"][ready.GATE_DROPIN_GUARD]["verdict"])

    def test_M3_single_admissible_frontier_point_passes(self):
        report = _assess(frontier_report=_frontier_single())
        self.assertTrue(report["ready"])
        self.assertEqual(report["gates"][ready.GATE_CONTEXT_BUDGET]["frontier_size"], 1)

    def test_M4_empty_manifest_with_all_gates_nominal(self):
        report = ready.assess_release_readiness(
            {"source_version": "2026.12.26", "files": []},
            frontier_report=_frontier(),
            health_snapshot=_health(),
            guard_report=_guard(),
        )
        self.assertTrue(report["ready"])
        self.assertEqual(report["inventory"]["files"], [])
        self.assertEqual(report["inventory"]["counts"]["total"], 0)
        self.assertEqual(report["inventory"]["inventory_sha256"],
                         report["inventory"]["base_inventory_sha256"])

    def test_M5_only_one_file_manifest_keeps_evidence_per_artifact(self):
        manifest = {"source_version": "2026.12.26", "files": [
            {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
             "containment": "external-ref"},
        ]}
        report = ready.assess_release_readiness(
            manifest, frontier_report=_frontier(),
            health_snapshot=_health(), guard_report=_guard(),
        )
        self.assertTrue(report["ready"])
        self.assertEqual(len(report["inventory"]["external_refs"]), 1)
        self.assertIn("evidence", report["inventory"]["external_refs"][0])


# ---------------------------------------------------------------------------
# X -- adversarial: typed structural refusals, REUSE of InventoryError
# ---------------------------------------------------------------------------
class AdversarialInputTests(unittest.TestCase):
    def _nominal(self):
        return (_frontier(), _health(), _guard())

    def test_A1_manifest_not_a_mapping_refused(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness("bin/a.py", **_none_triple())
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_MANIFEST)

    def test_A2_duplicate_manifest_path_refused_by_reused_inventory(self):
        # identical duplicate => DUPLICATE_PATH; conflicting duplicate => the
        # reused builder refuses first with INCONSISTENT_DIGEST (A3 sibling).
        entry = {"path": "bin/a.py", "sha256": ri.digest(_ART_A),
                 "size": len(_ART_A), "containment": "package-contained"}
        with self.assertRaises(ri.InventoryError) as ctx:
            ready.assess_release_readiness(_manifest([entry, dict(entry)]), **_none_triple())
        self.assertEqual(ctx.exception.reason, ri.REASON_DUPLICATE_PATH)

    def test_A2b_conflicting_duplicate_refused_by_reused_inventory(self):
        files = [
            {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
             "containment": "package-contained"},
            {"path": "bin/a.py", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
             "containment": "package-contained"},
        ]
        with self.assertRaises(ri.InventoryError) as ctx:
            ready.assess_release_readiness(_manifest(files), **_none_triple())
        self.assertEqual(ctx.exception.reason, ri.REASON_INCONSISTENT_DIGEST)

    def test_A3_inconsistent_digest_refused_by_reused_inventory(self):
        files = [{"path": "bin/a.py", "sha256": "0" * 64, "size": len(_ART_A),
                  "content": _ART_A, "containment": "package-contained"}]
        with self.assertRaises(ri.InventoryError) as ctx:
            ready.assess_release_readiness(_manifest(files), **_none_triple())
        self.assertEqual(ctx.exception.reason, ri.REASON_INCONSISTENT_DIGEST)

    def test_A4_frontier_not_a_mapping_refused(self):
        frontier, health, guard = self._nominal()
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=[frontier],
                                            health_snapshot=health, guard_report=guard)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_FRONTIER)

    def test_A5_frontier_status_not_a_string_refused(self):
        frontier, health, guard = self._nominal()
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(
                _manifest(),
                frontier_report={"status": 3, "frontier": [], "frontier_sha256": None},
                health_snapshot=health, guard_report=guard)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_FRONTIER)

    def test_A6_frontier_frontier_not_a_list_refused(self):
        frontier, health, guard = self._nominal()
        broken = dict(frontier, frontier={"cfg": 1})
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=broken,
                                           health_snapshot=health, guard_report=guard)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_FRONTIER)

    def test_A7_health_not_a_mapping_refused(self):
        frontier, health, guard = self._nominal()
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot="healthy", guard_report=guard)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_HEALTH)

    def test_A8_health_tier_not_a_string_refused(self):
        frontier, health, guard = self._nominal()
        broken = dict(health, tier=["NOMINAL"])
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot=broken, guard_report=guard)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_HEALTH)

    def test_A9_guard_not_a_mapping_refused(self):
        frontier, health, guard = self._nominal()
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot=health, guard_report="PASS")
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_GUARD)

    def test_A10_guard_verdict_not_a_string_refused(self):
        frontier, health, guard = self._nominal()
        broken = dict(guard, verdict=["PASS"])
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot=health, guard_report=broken)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_GUARD)

    def test_A11_guard_findings_not_a_list_refused(self):
        frontier, health, guard = self._nominal()
        broken = dict(guard, findings={"code": "x"})
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot=health, guard_report=broken)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_GUARD)

    def test_A12_guard_finding_without_string_code_refused(self):
        frontier, health, guard = self._nominal()
        broken = dict(guard, findings=[{"code": 42}])
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                           health_snapshot=health, guard_report=broken)
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_GUARD)

    def test_A13_guard_counts_fall_back_when_absent(self):
        frontier, health, _guard_payload = self._nominal()
        minimal = {"verdict": dg.VERDICT_PASS, "findings": [], "rejections": [], "units": []}
        report = ready.assess_release_readiness(_manifest(), frontier_report=frontier,
                                                health_snapshot=health, guard_report=minimal)
        self.assertTrue(report["ready"])
        counts = report["gates"][ready.GATE_DROPIN_GUARD]["counts"]
        self.assertEqual(counts["findings"], 0)
        self.assertEqual(counts["rejections"], 0)


def _none_triple():
    """Structurally invalid evidence triplet for manifest-only refusals."""
    return {"frontier_report": None, "health_snapshot": None, "guard_report": None}


# ---------------------------------------------------------------------------
# C -- determinism and hash binding
# ---------------------------------------------------------------------------
class DeterminismTests(unittest.TestCase):
    def test_C1_identical_inputs_identical_report(self):
        first = _assess()
        second = _assess()
        self.assertEqual(ready.export_json(first), ready.export_json(second))
        self.assertEqual(first["readiness_sha256"], second["readiness_sha256"])
        self.assertEqual(first["inventory"]["inventory_sha256"],
                         second["inventory"]["inventory_sha256"])

    def test_C2_readiness_hash_excludes_itself_and_recomputes(self):
        report = _assess()
        self.assertEqual(ready.readiness_hash(report), report["readiness_sha256"])
        payload = json.loads(ready.export_json(report))
        self.assertEqual(payload["readiness_sha256"], report["readiness_sha256"])
        # the bound payload excludes exactly the hash field itself
        bound = payload.pop("readiness_sha256")
        self.assertEqual(ready.digest(ready.canonical(payload).encode("utf-8")), bound)

    def test_C3_artifact_input_order_is_irrelevant(self):
        forward = _assess()
        reversed_manifest = _manifest(list(reversed(_manifest()["files"])))
        backward = ready.assess_release_readiness(
            reversed_manifest,
            frontier_report=_frontier(),
            health_snapshot=_health(),
            guard_report=_guard(),
        )
        self.assertEqual(forward["inventory"]["inventory_sha256"],
                         backward["inventory"]["inventory_sha256"])
        self.assertEqual(forward["readiness_sha256"], backward["readiness_sha256"])

    def test_C4_changed_degraded_input_changes_the_hash(self):
        nominal = _assess()
        degraded = _assess(guard_report=_guard(BLOCK_UNIT))
        self.assertNotEqual(nominal["readiness_sha256"], degraded["readiness_sha256"])
        self.assertTrue(nominal["ready"])
        self.assertFalse(degraded["ready"])

    def test_C5_export_is_canonical_json(self):
        report = _assess()
        exported = ready.export_json(report)
        self.assertEqual(exported, ready.canonical(report))
        self.assertEqual(json.loads(exported)["ready"], True)


if __name__ == "__main__":  # pragma: no cover - discovery entry point
    unittest.main()
