"""Tests for the V27 host-health -> release-readiness wiring module.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N nominal   -- healthy telemetry + PASS guard => ready=True, state READY;
                 audit carries source timestamps and guard status.
* N nominal   -- determinism: identical inputs => identical readiness_sha256;
                 canonical export round-trips; readiness_hash reproduces.
* X negative  -- "Stale or missing telemetry blocks readiness and reports
                 degraded state": None snapshot, UNKNOWN snapshots (missing
                 probe, collection-time stale), wiring-time stale snapshot.
* X negative  -- "A failing systemd drop-in guard cannot be masked by healthy
                 telemetry": BLOCK / WARN / REJECT verdicts with a fully
                 healthy snapshot keep ready=False (state BLOCKED) while the
                 health gate itself passes.
* X adversarial -- fabricated PASS guard verdict with dirty findings/counts,
                 count contradictions, and the symmetric telemetry masks
                 (OK+NOMINAL with unknown_reasons or breach-tier factors).
* M boundary  -- freshness exactly at stale_after_s, stale_after_s=0, default
                 wall clock (freshness cannot be bypassed by omitting now),
                 both gates failing together.
* X adversarial -- typed structural refusals (WireInputError stable reasons)
                 for invalid health/guard/options, strictly conformed guard
                 payloads (malformed/unknown counts, declared drift_codes).

DEV_CANDIDATE_ONLY: local fixture tests built with the REAL reference modules
(v27_host_health_telemetry, v27_systemd_dropin_guard), not hand-faked verdicts
except where a fabricated verdict is the attack under test. No filesystem
write, no network, no subprocess.
"""
import json
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_host_health_telemetry as hh  # noqa: E402
import v27_systemd_dropin_guard as dg  # noqa: E402
import v27_wire_host_health_release_readiness as wire  # noqa: E402

NOW = 1760000000.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
WARN_UNIT = "[Unit]\nDescription=warn\n\n[Service]\nWants=ok.service rogue.service\n"
BROKEN_UNIT = "this line has no equals sign\n"


# ---------------------------------------------------------------------------
# Fixture builders (real reference-module outputs)
# ---------------------------------------------------------------------------
def _readings(**overrides):
    readings = {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,           # 34.5% used -> NOMINAL
        hh.LOAD1: 0.4,
        hh.LOAD5: 0.3,
        hh.LOAD15: 0.2,
        hh.CPU_COUNT: 4,
        hh.DISK_FREE_BYTES: 900_000_000,         # 10% used   -> NOMINAL
        hh.DISK_TOTAL_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,  # 10% used   -> NOMINAL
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


# ---------------------------------------------------------------------------
# Nominal wiring + audit content
# ---------------------------------------------------------------------------
class TestNominalReadiness(unittest.TestCase):

    def setUp(self):
        self.health = _health()
        self.guard = _guard()
        self.report = wire.assess_host_health_release_readiness(
            self.health, self.guard, now=NOW)

    def test_aggregates_into_one_ready_verdict(self):
        self.assertTrue(self.report["ready"])
        self.assertEqual(self.report["state"], wire.STATE_READY)
        self.assertEqual(self.report["blocking_gates"], [])
        self.assertTrue(self.report["gates"][wire.GATE_HOST_HEALTH]["passed"])
        self.assertTrue(self.report["gates"][wire.GATE_DROPIN_GUARD]["passed"])
        self.assertTrue(wire.is_release_ready(self.report))

    def test_report_identity(self):
        self.assertEqual(self.report["schema"], wire.SCHEMA)
        self.assertEqual(self.report["source_refs"], ["PRODUCT:F01", "PRODUCT:F03"])

    def test_audit_carries_telemetry_timestamps_and_guard_status(self):
        audit = self.report["audit"]
        telemetry = audit["telemetry"]
        self.assertEqual(telemetry["observed_at"], self.health["observed_at"])
        self.assertEqual(telemetry["source"], "unit-test")
        self.assertEqual(telemetry["snapshot_sha256"], self.health["snapshot_sha256"])
        self.assertEqual(telemetry["status"], hh.STATUS_OK)
        self.assertEqual(telemetry["tier"], hh.TIER_NOMINAL)
        self.assertEqual(telemetry["age_s"], 0.0)
        self.assertEqual(audit["evaluated_at"], NOW)
        guard = audit["guard"]
        self.assertEqual(guard["verdict"], dg.VERDICT_PASS)
        self.assertIs(guard["systemctl_executed"], dg.SYSTEMCTL_EXECUTED)
        self.assertEqual(guard["drift_codes"], [])
        self.assertEqual(guard["counts"]["findings"], 0)
        self.assertEqual(guard["counts"]["rejections"], 0)

    def test_omitted_clock_uses_wall_clock_never_a_bypass(self):
        # now=None is NOT a freshness bypass: it falls back to the system
        # clock, so the fixed aged fixture snapshot must fail closed STALE.
        before = time.time()
        report = wire.assess_host_health_release_readiness(self.health, self.guard)
        after = time.time()
        self.assertGreaterEqual(report["audit"]["evaluated_at"], before)
        self.assertLessEqual(report["audit"]["evaluated_at"], after)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_STALE)
        self.assertGreater(gate["age_s"], report["audit"]["stale_after_s"])

    def test_fresh_snapshot_without_injected_clock_is_ready(self):
        # Collected at the real wall clock and assessed without an injected
        # clock: the fallback clock keeps it inside the freshness window.
        health = hh.build_snapshot(_readings(), now=time.time(), source="unit-test")
        report = wire.assess_host_health_release_readiness(health, self.guard)
        self.assertTrue(report["ready"])
        self.assertEqual(report["state"], wire.STATE_READY)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertLessEqual(gate["age_s"], report["audit"]["stale_after_s"])

    def test_deterministic_hash_and_export(self):
        other = wire.assess_host_health_release_readiness(_health(), _guard(), now=NOW)
        self.assertEqual(self.report["readiness_sha256"], other["readiness_sha256"])
        self.assertEqual(wire.readiness_hash(self.report), self.report["readiness_sha256"])
        exported = wire.export_json(self.report)
        self.assertEqual(json.loads(exported), json.loads(wire.export_json(other)))
        self.assertEqual(exported, wire.canonical(self.report))

    def test_degraded_input_changes_hash(self):
        degraded = wire.assess_host_health_release_readiness(None, _guard())
        self.assertNotEqual(degraded["readiness_sha256"], self.report["readiness_sha256"])


# ---------------------------------------------------------------------------
# Negative: stale or missing telemetry blocks readiness, reports DEGRADED
# ---------------------------------------------------------------------------
class TestTelemetryBlocksReadiness(unittest.TestCase):

    def setUp(self):
        self.guard = _guard()

    def test_missing_telemetry_fails_closed(self):
        report = wire.assess_host_health_release_readiness(None, self.guard)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        self.assertEqual(report["blocking_gates"], [wire.GATE_HOST_HEALTH])
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_MISSING_TELEMETRY)
        self.assertFalse(report["audit"]["telemetry"]["provided"])

    def test_missing_probe_reports_degraded_state(self):
        report = wire.assess_host_health_release_readiness(_health_missing_probe(), self.guard)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_UNKNOWN)
        reasons = [item.get("reason") for item in gate["unknown_reasons"]]
        self.assertIn(hh.REASON_MISSING_PROBE, reasons)

    def test_collection_time_stale_telemetry_is_degraded(self):
        stale = hh.build_snapshot(_readings(), now=NOW + 3600.0, observed_at=NOW,
                                  source="unit-test")
        self.assertEqual(stale["status"], hh.STATUS_UNKNOWN)
        report = wire.assess_host_health_release_readiness(stale, self.guard,
                                                           now=NOW + 3600.0)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_UNKNOWN)
        reasons = [item.get("reason") for item in gate["unknown_reasons"]]
        self.assertIn(hh.REASON_STALE_PROBE, reasons)

    def test_wiring_time_stale_ok_snapshot_is_blocked(self):
        report = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                           now=NOW + 300.0)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_STALE)
        self.assertEqual(gate["age_s"], 300.0)

    def test_age_exactly_at_window_still_passes(self):
        report = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                           now=NOW + 60.0)
        self.assertTrue(report["ready"])

    def test_age_barely_over_window_is_stale(self):
        report = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                           now=NOW + 60.5)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["reason"],
                         wire.REASON_HEALTH_STALE)

    def test_custom_stale_window_shrinks_readiness(self):
        report = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                           now=NOW + 5.0,
                                                           stale_after_s=1.0)
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["reason"],
                         wire.REASON_HEALTH_STALE)

    def test_zero_stale_window_rejects_any_age(self):
        fresh = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                          now=NOW, stale_after_s=0.0)
        self.assertTrue(fresh["ready"])
        aged = wire.assess_host_health_release_readiness(_health(), self.guard,
                                                         now=NOW + 0.001,
                                                         stale_after_s=0.0)
        self.assertFalse(aged["ready"])

    def test_threshold_breaches_degrade_readiness(self):
        mem_total = 12211460
        elevated = _health(mem_available_kib=mem_total * 0.20)  # 80% used
        report = wire.assess_host_health_release_readiness(elevated, self.guard)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual([b["dimension"] for b in gate["breaches"]], ["memory"])
        critical = _health(mem_available_kib=mem_total * 0.05, restarts=9)
        report = wire.assess_host_health_release_readiness(critical, self.guard)
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["tier"], hh.TIER_CRITICAL)
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["reason"],
                         wire.REASON_HEALTH_THRESHOLD_BREACH)


# ---------------------------------------------------------------------------
# Negative: a failing guard cannot be masked by healthy telemetry
# ---------------------------------------------------------------------------
class TestGuardCannotBeMasked(unittest.TestCase):

    def setUp(self):
        self.health = _health()

    def _assert_blocked(self, guard, verdict):
        report = wire.assess_host_health_release_readiness(self.health, guard, now=NOW)
        self.assertFalse(report["ready"], f"verdict {verdict} must never pass readiness")
        self.assertEqual(report["state"], wire.STATE_BLOCKED)
        self.assertEqual(report["blocking_gates"], [wire.GATE_DROPIN_GUARD])
        gate = report["gates"][wire.GATE_DROPIN_GUARD]
        self.assertEqual(gate["reason"], wire.REASON_GUARD_NOT_PASS)
        self.assertEqual(gate["verdict"], verdict)
        # Healthy telemetry stayed healthy -- it did not fail, and it could not
        # rescue the guard gate either.
        self.assertTrue(report["gates"][wire.GATE_HOST_HEALTH]["passed"])
        return report

    def test_block_verdict_with_healthy_telemetry(self):
        report = self._assert_blocked(_guard(BLOCK_UNIT), dg.VERDICT_BLOCK)
        self.assertIn(dg.CODE_FORBIDDEN_DEPENDENCY,
                      report["gates"][wire.GATE_DROPIN_GUARD]["drift_codes"])

    def test_warn_verdict_blocks_readiness(self):
        self._assert_blocked(_guard(WARN_UNIT, allowed_units={"ok.service"}),
                             dg.VERDICT_WARN)

    def test_reject_verdict_blocks_readiness(self):
        report = self._assert_blocked(_guard(BROKEN_UNIT), dg.VERDICT_REJECT)
        self.assertIn(f"REJECTION:{dg.REASON_MALFORMED_LINE}",
                      report["audit"]["guard"]["drift_codes"])

    def test_missing_guard_fails_closed(self):
        report = wire.assess_host_health_release_readiness(self.health, None, now=NOW)
        self.assertFalse(report["ready"])
        self.assertEqual(report["state"], wire.STATE_BLOCKED)
        self.assertEqual(report["gates"][wire.GATE_DROPIN_GUARD]["reason"],
                         wire.REASON_MISSING_GUARD)
        self.assertFalse(report["audit"]["guard"]["provided"])

    def test_fabricated_pass_with_dirty_findings_is_refused(self):
        payload = dict(_guard(), findings=[{
            "code": dg.CODE_FORBIDDEN_DEPENDENCY, "severity": dg.SEVERITY_BLOCK,
            "path": "fixture.service", "detail": "hidden"},
            {"code": dg.CODE_CONTINUED_PULLIN, "severity": dg.SEVERITY_BLOCK,
             "path": "fixture.service", "detail": "hidden"}])
        report = wire.assess_host_health_release_readiness(self.health, payload, now=NOW)
        self.assertFalse(report["ready"])
        gate = report["gates"][wire.GATE_DROPIN_GUARD]
        self.assertEqual(gate["reason"], wire.REASON_GUARD_MASKED_FAILURE)
        self.assertEqual(gate["verdict"], dg.VERDICT_PASS)
        self.assertEqual(gate["drift_codes"],
                         sorted([dg.CODE_CONTINUED_PULLIN, dg.CODE_FORBIDDEN_DEPENDENCY]))

    def test_fabricated_clean_counts_are_refused(self):
        payload = dict(_guard(), counts={"units": 1, "findings": 3, "blocks": 3,
                                         "warnings": 0, "rejections": 0})
        report = wire.assess_host_health_release_readiness(self.health, payload, now=NOW)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][wire.GATE_DROPIN_GUARD]["reason"],
                         wire.REASON_GUARD_MASKED_FAILURE)

    def test_rejection_under_pass_verdict_is_refused(self):
        payload = dict(_guard(), rejections=[{
            "code": dg.REASON_SYMLINK_DROPIN, "path": "x.d/10.conf", "detail": "hidden"}])
        report = wire.assess_host_health_release_readiness(self.health, payload, now=NOW)
        self.assertEqual(report["gates"][wire.GATE_DROPIN_GUARD]["reason"],
                         wire.REASON_GUARD_MASKED_FAILURE)

    def test_real_clean_guard_payload_still_passes_mask_check(self):
        # The consistency checks must not reject honest guard payloads.
        report = wire.assess_host_health_release_readiness(self.health, _guard(), now=NOW)
        self.assertTrue(report["ready"])


# ---------------------------------------------------------------------------
# Symmetric telemetry masks + combined failures
# ---------------------------------------------------------------------------
class TestTelemetryMasksAndCombos(unittest.TestCase):

    def setUp(self):
        self.guard = _guard()

    def test_ok_status_with_unknown_reasons_is_inconsistent(self):
        masked = dict(_health(), unknown_reasons=[
            {"probe": hh.LOAD1, "reason": hh.REASON_STALE_PROBE}])
        report = wire.assess_host_health_release_readiness(masked, self.guard, now=NOW)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["reason"],
                         wire.REASON_HEALTH_INCONSISTENT)

    def test_nominal_tier_with_breach_factor_is_inconsistent(self):
        snapshot = _health()
        masked = dict(snapshot, factors=snapshot["factors"] + [{
            "dimension": "memory", "value": 0.97,
            "elevated_at": hh.MEMORY_ELEVATED_AT,
            "critical_at": hh.MEMORY_CRITICAL_AT, "tier": hh.TIER_CRITICAL}])
        report = wire.assess_host_health_release_readiness(masked, self.guard, now=NOW)
        self.assertFalse(report["ready"])
        gate = report["gates"][wire.GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], wire.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual([b["dimension"] for b in gate["breaches"]], ["memory"])

    def test_ok_status_without_known_tier_never_passes(self):
        masked = dict(_health(), tier=None)
        report = wire.assess_host_health_release_readiness(masked, self.guard, now=NOW)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][wire.GATE_HOST_HEALTH]["reason"],
                         wire.REASON_HEALTH_UNKNOWN)

    def test_both_gates_fail_reports_all_blockers(self):
        report = wire.assess_host_health_release_readiness(None, _guard(BLOCK_UNIT))
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"],
                         [wire.GATE_HOST_HEALTH, wire.GATE_DROPIN_GUARD])
        self.assertEqual(report["state"], wire.STATE_DEGRADED)

    def test_is_release_ready_requires_ready_and_ready_state(self):
        self.assertFalse(wire.is_release_ready({"ready": True, "state": wire.STATE_DEGRADED}))
        self.assertFalse(wire.is_release_ready({"ready": "yes", "state": wire.STATE_READY}))
        self.assertFalse(wire.is_release_ready({}))


# ---------------------------------------------------------------------------
# Structural refusals (typed, stable reasons)
# ---------------------------------------------------------------------------
class TestStructuralRefusals(unittest.TestCase):

    def _refusal(self, reason, health=_health(), guard=_guard(), **kwargs):
        with self.assertRaises(wire.WireInputError) as ctx:
            wire.assess_host_health_release_readiness(health, guard, **kwargs)
        self.assertEqual(ctx.exception.reason, reason)
        return ctx.exception

    def test_health_wrong_type(self):
        self._refusal(wire.ERROR_INVALID_HEALTH, health="healthy")

    def test_health_without_status(self):
        self._refusal(wire.ERROR_INVALID_HEALTH, health={})

    def test_health_non_string_status_and_tier(self):
        self._refusal(wire.ERROR_INVALID_HEALTH, health={"status": 1, "observed_at": NOW})
        self._refusal(wire.ERROR_INVALID_HEALTH,
                      health={"status": "OK", "tier": True, "observed_at": NOW})

    def test_ok_heartbeat_without_audit_timestamp_is_refused(self):
        self._refusal(wire.ERROR_INVALID_HEALTH,
                      health={"status": "OK", "tier": "NOMINAL"})
        self._refusal(wire.ERROR_INVALID_HEALTH,
                      health={"status": "OK", "tier": "NOMINAL", "observed_at": float("nan")})

    def test_unknown_reasons_must_be_a_list(self):
        self._refusal(wire.ERROR_INVALID_HEALTH,
                      health={"status": "UNKNOWN", "observed_at": NOW,
                              "unknown_reasons": "everything is fine"})

    def test_future_dated_snapshot_is_refused(self):
        health = dict(_health(), observed_at=NOW + 5.0)
        self._refusal(wire.ERROR_HEALTH_FUTURE, health=health, now=NOW)
        unknown = dict(_health_missing_probe(), observed_at=NOW + 5.0)
        self._refusal(wire.ERROR_HEALTH_FUTURE, health=unknown, now=NOW)

    def test_future_tolerance_admits_small_skew(self):
        health = dict(_health(), observed_at=NOW + 2.0)
        report = wire.assess_host_health_release_readiness(health, _guard(),
                                                           now=NOW,
                                                           future_tolerance_s=2.0)
        self.assertTrue(report["ready"])

    def test_guard_wrong_type_and_missing_verdict(self):
        self._refusal(wire.ERROR_INVALID_GUARD, guard=[])
        self._refusal(wire.ERROR_INVALID_GUARD, guard={"verdict": None})
        self._refusal(wire.ERROR_INVALID_GUARD, guard={"verdict": 7})

    def test_guard_content_shape_checks(self):
        self._refusal(wire.ERROR_INVALID_GUARD, guard={"verdict": "PASS", "findings": {}})
        self._refusal(wire.ERROR_INVALID_GUARD,
                      guard={"verdict": "PASS", "findings": ["not-a-mapping"]})
        self._refusal(wire.ERROR_INVALID_GUARD,
                      guard={"verdict": "PASS", "findings": [{"code": 5}]})
        self._refusal(wire.ERROR_INVALID_GUARD,
                      guard={"verdict": "BLOCK", "rejections": [{"detail": "no code"}]})
        self._refusal(wire.ERROR_INVALID_GUARD,
                      guard={"verdict": "PASS", "counts": "0 findings, trust me"})
        self._refusal(wire.ERROR_INVALID_GUARD,
                      guard={"verdict": "PASS", "systemctl_executed": "yes"})

    def test_options_validation(self):
        for bad_now in ("clock", float("nan"), float("inf"), True):
            self._refusal(wire.ERROR_INVALID_OPTIONS, now=bad_now)
        self._refusal(wire.ERROR_INVALID_OPTIONS, stale_after_s=-1.0)
        self._refusal(wire.ERROR_INVALID_OPTIONS, stale_after_s=float("nan"))
        self._refusal(wire.ERROR_INVALID_OPTIONS, future_tolerance_s=-0.5)

    def test_bool_guard_verdict_is_not_a_string(self):
        self._refusal(wire.ERROR_INVALID_GUARD, guard={"verdict": True})


if __name__ == "__main__":  # pragma: no cover - unittest entry point
    unittest.main()
