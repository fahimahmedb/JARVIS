"""Tests for the V27-M01 host-health + drop-in-guard release guard.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- bound fresh NOMINAL telemetry + PASS guard => READY, with
                  telemetry and guard evidence bindings aggregated per gate;
                  Report objects and payload mappings give identical reports.
* M  boundary  -- telemetry age exactly at the release budget passes, one
                  millisecond beyond it blocks; ELEVATED exactly at the frozen
                  threshold blocks; upstream-stale and future-dated receipts
                  block even inside the release age budget.
* X  negative  -- "Missing telemetry receipt cannot be treated as healthy
                  readiness": None, fabricated unbound and tampered receipts.
* X  negative  -- "Dropin guard mismatch cannot be waived by release
                  readiness": WARN/BLOCK/REJECT drift, baseline mismatch and
                  explicit waivers that change nothing.
* X  adversarial -- typed structural refusals (ReleaseGuardError with stable
                  reasons) for junk telemetry, junk guard payloads and junk
                  clock/waiver inputs.
* C  determinism -- identical inputs => identical release_guard_sha256,
                  degraded input changes the hash, canonical JSON export
                  round-trips, projection vocabulary pinned against the
                  sibling readiness composer.
* W  wiring     -- assess_host_health_release drives the REAL sibling readiness
                  composer (module identity pinned): nominal composition is
                  READY with the composer's evidence-annotated inventory;
                  clock-stale or baseline-drifted evidence that the composer
                  alone would wave through is still blocked; the composer's
                  frontier gate blocks on its own; guard refusals fire before
                  the composer is reached.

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
import v27_host_health_release_guard as hrg  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_m01_context_health_release_readiness as ready  # noqa: E402
import v27_systemd_dropin_guard as dg  # noqa: E402

NOW = 1760000000.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
OTHER_CLEAN_UNIT = "[Unit]\nDescription=clean-two\nWants=network-online.target\n\n[Service]\nExecStart=/bin/echo ok\n"
BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
WARN_UNIT = "[Unit]\nDescription=warn\n\n[Service]\nWants=ok.service rogue.service\n"
BROKEN_UNIT = "this line has no equals sign\n"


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


def _health(**kwargs):
    overrides = {k: v for k, v in kwargs.items() if k in _readings()}
    readings_kwargs = {k: v for k, v in kwargs.items() if k not in _readings()}
    observed_at = readings_kwargs.pop("observed_at", None)
    stale_after_s = readings_kwargs.pop("stale_after_s", hh.DEFAULT_STALE_AFTER_S)
    return hh.build_snapshot(
        _readings(**overrides),
        now=NOW,
        source="unit-test",
        observed_at=observed_at,
        stale_after_s=stale_after_s,
    )


def _health_report(text=CLEAN_UNIT, allowed_units=None):
    return dg.analyze_unit_content(
        [("fixture.service", text)],
        name="fixture.service",
        allowed_units=allowed_units,
    )


def _guard(text=CLEAN_UNIT, allowed_units=None):
    return _health_report(text=text, allowed_units=allowed_units).to_payload()


def _evaluate(snapshot=_health(), guard=_guard(), **kwargs):
    kwargs.setdefault("now", NOW)
    return hrg.evaluate_release_guard(snapshot, guard, **kwargs)


def _rebind(snapshot):
    """Recompute the declared hash -- simulates a fully hash-crafted receipt."""
    snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
    return snapshot


_ART_A = b"artifact-a\n"
_ART_B = b"artifact-b\n"


def _manifest():
    entries = [
        {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
         "containment": "package-contained"},
        {"path": "ext/b.tgz", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
         "containment": "external-ref"},
    ]
    return {"source_version": "2026.12.27", "files": entries}


def _frontier():
    return cbf.evaluate_frontier([
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.80,
         "peak_ram_mib": 2048.0, "latency_ms": 400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.90,
         "peak_ram_mib": 4096.0, "latency_ms": 900.0},
    ])


def _frontier_none():
    """Every sample disqualified => no admissible frontier point."""
    return cbf.evaluate_frontier([
        {"config_id": "bad", "context_tokens": 0, "quality_score": 0.5,
         "peak_ram_mib": 100.0, "latency_ms": 50.0},
    ])


_DEFAULT = object()  # distinguishes "use nominal default" from "missing evidence"


def _compose(snapshot=_DEFAULT, guard=_DEFAULT, manifest=_DEFAULT, frontier=_DEFAULT, **kwargs):
    if snapshot is _DEFAULT:
        snapshot = _health()
    if guard is _DEFAULT:
        guard = _guard()
    if manifest is _DEFAULT:
        manifest = _manifest()
    if frontier is _DEFAULT:
        frontier = _frontier()
    kwargs.setdefault("now", NOW)
    return hrg.assess_host_health_release(
        manifest,
        frontier_report=frontier,
        telemetry_snapshot=snapshot,
        guard_report=guard,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Nominal aggregation
# ---------------------------------------------------------------------------
class NominalAggregationTests(unittest.TestCase):

    def test_nominal_ready_verdict(self):
        report = _evaluate()
        self.assertEqual(report["verdict"], hrg.VERDICT_READY)
        self.assertTrue(report["ready"])
        self.assertTrue(hrg.is_release_ready(report))
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["blocking_reasons"], [])
        self.assertTrue(report["gates"][hrg.GATE_TELEMETRY]["passed"])
        self.assertTrue(report["gates"][hrg.GATE_DROPIN_GUARD]["passed"])

    def test_aggregates_telemetry_binding(self):
        snapshot = _health()
        report = _evaluate(snapshot=snapshot)
        binding = report["gates"][hrg.GATE_TELEMETRY]["binding"]
        self.assertEqual(binding["status"], hh.STATUS_OK)
        self.assertEqual(binding["tier"], hh.TIER_NOMINAL)
        self.assertEqual(binding["snapshot_sha256"], snapshot["snapshot_sha256"])
        self.assertEqual(binding["observed_at"], snapshot["observed_at"])
        self.assertEqual(binding["age_s"], 0.0)

    def test_aggregates_guard_binding(self):
        guard = _guard()
        report = _evaluate(guard=guard)
        binding = report["gates"][hrg.GATE_DROPIN_GUARD]["binding"]
        self.assertEqual(binding["verdict"], dg.VERDICT_PASS)
        self.assertEqual(binding["systemctl_executed"], dg.SYSTEMCTL_EXECUTED)
        self.assertEqual(binding["drift_codes"], [])
        self.assertEqual(binding["counts"]["units"], 1)
        self.assertEqual(binding["guard_sha256"], hrg.guard_digest(guard))

    def test_report_object_accepted_like_payload(self):
        by_object = _evaluate(guard=_health_report())
        by_payload = _evaluate(guard=_guard())
        self.assertEqual(by_object["release_guard_sha256"], by_payload["release_guard_sha256"])
        self.assertTrue(hrg.is_release_ready(by_object))

    def test_guard_counts_recomputed_when_absent(self):
        payload = {"schema": dg.SCHEMA, "verdict": "PASS", "units": [{"name": "a.service"}],
                   "findings": [], "rejections": []}
        report = _evaluate(guard=payload)
        binding = report["gates"][hrg.GATE_DROPIN_GUARD]["binding"]
        self.assertEqual(binding["counts"], {"units": 1, "findings": 0, "blocks": 0,
                                             "warnings": 0, "rejections": 0})
        self.assertTrue(report["ready"])

    def test_export_json_round_trip(self):
        report = _evaluate()
        exported = json.loads(hrg.export_json(report))
        self.assertEqual(exported, json.loads(hrg.canonical(report)))
        self.assertEqual(exported["release_guard_sha256"], report["release_guard_sha256"])


# ---------------------------------------------------------------------------
# Telemetry gate -- stale / missing / unbound / breach
# ---------------------------------------------------------------------------
class TelemetryGateTests(unittest.TestCase):

    def test_missing_receipt_blocks(self):
        """Negative acceptance: missing telemetry receipt is never healthy."""
        report = _evaluate(snapshot=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertFalse(hrg.is_release_ready(report))
        gate = report["gates"][hrg.GATE_TELEMETRY]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], hrg.REASON_TELEMETRY_MISSING)
        self.assertIn("host_health_telemetry:TELEMETRY_MISSING", report["blocking_reasons"])

    def test_age_exactly_at_budget_passes(self):
        snapshot = _health(observed_at=NOW - 600.0, stale_after_s=3600.0)
        report = _evaluate(snapshot=snapshot, max_telemetry_age_s=600.0)
        self.assertTrue(report["ready"])

    def test_age_one_ms_beyond_budget_blocks(self):
        snapshot = _health(observed_at=NOW - 600.001, stale_after_s=3600.0)
        report = _evaluate(snapshot=snapshot, max_telemetry_age_s=600.0)
        self.assertFalse(report["ready"])
        gate = report["gates"][hrg.GATE_TELEMETRY]
        self.assertEqual(gate["reason"], hrg.REASON_TELEMETRY_STALE)
        self.assertIn("host_health_telemetry:TELEMETRY_STALE", report["blocking_reasons"])

    def test_future_dated_crafted_receipt_blocks(self):
        """Even a hash-crafted future receipt cannot prove freshness."""
        snapshot = _rebind({**_health(), "observed_at": NOW + 5.0})
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_STALE)

    def test_upstream_stale_probes_block(self):
        readings = _readings(**{name: {"value": value, "observed_at": NOW - 120.0}
                                for name, value in _readings().items()})
        snapshot = hh.build_snapshot(readings, now=NOW, source="unit-test")
        self.assertEqual(snapshot["status"], hh.STATUS_UNKNOWN)
        report = _evaluate(snapshot=snapshot, max_telemetry_age_s=600.0)
        self.assertFalse(report["ready"])
        gate = report["gates"][hrg.GATE_TELEMETRY]
        self.assertEqual(gate["reason"], hrg.REASON_TELEMETRY_UNKNOWN)
        self.assertIn("STALE_PROBE", gate["detail"])

    def test_missing_probe_unknown_blocks(self):
        readings = _readings()
        del readings[hh.RESTARTS]
        snapshot = hh.build_snapshot(readings, now=NOW, source="unit-test")
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_UNKNOWN)
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["binding"]["unknown_count"], 1)

    def test_tampered_receipt_is_unbound(self):
        snapshot = _health()
        snapshot["metrics"][hh.MEM_TOTAL_KIB]["value"] = 999
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_UNBOUND)

    def test_receipt_without_hash_is_unbound(self):
        snapshot = {k: v for k, v in _health().items() if k != "snapshot_sha256"}
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_UNBOUND)

    def test_non_string_hash_is_unbound(self):
        snapshot = {**_health(), "snapshot_sha256": 12345}
        report = _evaluate(snapshot=snapshot)
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_UNBOUND)

    def test_elevated_at_exact_threshold_blocks(self):
        snapshot = _health(**{hh.MEM_TOTAL_KIB: 1_000_000, hh.MEM_AVAILABLE_KIB: 250_000})
        self.assertEqual(snapshot["tier"], hh.TIER_ELEVATED)
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        gate = report["gates"][hrg.GATE_TELEMETRY]
        self.assertEqual(gate["reason"], hrg.REASON_TELEMETRY_THRESHOLD_BREACH)
        self.assertIn("memory", gate["detail"])

    def test_critical_tier_blocks(self):
        snapshot = _health(**{hh.MEM_TOTAL_KIB: 1_000_000, hh.MEM_AVAILABLE_KIB: 50_000})
        self.assertEqual(snapshot["tier"], hh.TIER_CRITICAL)
        report = _evaluate(snapshot=snapshot)
        self.assertIn("host_health_telemetry:TELEMETRY_THRESHOLD_BREACH", report["blocking_reasons"])

    def test_ok_status_without_tier_blocks(self):
        """A fabricated OK-without-tier receipt cannot claim a NOMINAL heartbeat."""
        snapshot = _rebind({**_health(), "tier": None})
        report = _evaluate(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][hrg.GATE_TELEMETRY]["reason"], hrg.REASON_TELEMETRY_UNKNOWN)

    def test_both_evidence_missing_blocks_both_gates(self):
        report = _evaluate(snapshot=None, guard=None)
        self.assertEqual(report["blocking_gates"], [hrg.GATE_TELEMETRY, hrg.GATE_DROPIN_GUARD])
        self.assertEqual(report["blocking_reasons"], sorted([
            "host_health_telemetry:TELEMETRY_MISSING",
            "systemd_dropin_guard:GUARD_MISSING",
        ]))


# ---------------------------------------------------------------------------
# Guard gate -- drift and baseline mismatch
# ---------------------------------------------------------------------------
class GuardGateTests(unittest.TestCase):

    def test_missing_guard_blocks(self):
        report = _evaluate(guard=None)
        self.assertFalse(report["ready"])
        gate = report["gates"][hrg.GATE_DROPIN_GUARD]
        self.assertEqual(gate["reason"], hrg.REASON_GUARD_MISSING)

    def test_forbidden_quant_dependency_blocks(self):
        report = _evaluate(guard=_guard(text=BLOCK_UNIT))
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        gate = report["gates"][hrg.GATE_DROPIN_GUARD]
        self.assertEqual(gate["reason"], hrg.REASON_GUARD_DRIFT)
        self.assertIn(dg.CODE_FORBIDDEN_DEPENDENCY, gate["binding"]["drift_codes"])
        self.assertIn("systemd_dropin_guard:GUARD_DRIFT", report["blocking_reasons"])

    def test_warn_verdict_is_drift(self):
        report = _evaluate(guard=_guard(text=WARN_UNIT, allowed_units={"ok.service"}))
        self.assertEqual(report["gates"][hrg.GATE_DROPIN_GUARD]["binding"]["verdict"], dg.VERDICT_WARN)
        self.assertEqual(report["gates"][hrg.GATE_DROPIN_GUARD]["reason"], hrg.REASON_GUARD_DRIFT)

    def test_reject_verdict_is_drift(self):
        report = _evaluate(guard=_guard(text=BROKEN_UNIT))
        gate = report["gates"][hrg.GATE_DROPIN_GUARD]
        self.assertEqual(gate["binding"]["verdict"], dg.VERDICT_REJECT)
        self.assertIn("REJECTION:" + dg.REASON_MALFORMED_LINE, gate["binding"]["drift_codes"])
        self.assertEqual(gate["reason"], hrg.REASON_GUARD_DRIFT)

    def test_baseline_match_passes(self):
        baseline = _guard()
        report = _evaluate(guard=_guard(), guard_baseline=baseline)
        self.assertTrue(report["ready"])
        binding = report["gates"][hrg.GATE_DROPIN_GUARD]["binding"]
        self.assertTrue(binding["baseline_configured"])
        self.assertTrue(binding["baseline_match"])

    def test_baseline_mismatch_blocks_even_at_pass_verdict(self):
        """Negative acceptance: dropin guard mismatch is never waivable."""
        baseline = _guard()
        drifted = _guard(text=OTHER_CLEAN_UNIT)
        self.assertEqual(drifted["verdict"], dg.VERDICT_PASS)  # PASS on its own...
        report = _evaluate(guard=drifted, guard_baseline=baseline)
        self.assertFalse(report["ready"])
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        gate = report["gates"][hrg.GATE_DROPIN_GUARD]
        self.assertIn(hrg.REASON_GUARD_MISMATCH, gate["reasons"])
        self.assertFalse(gate["binding"]["baseline_match"])
        self.assertIn("systemd_dropin_guard:GUARD_MISMATCH", report["blocking_reasons"])

    def test_drift_and_mismatch_stack(self):
        report = _evaluate(guard=_guard(text=BLOCK_UNIT), guard_baseline=_guard())
        gate = report["gates"][hrg.GATE_DROPIN_GUARD]
        self.assertEqual(gate["reasons"], sorted([hrg.REASON_GUARD_DRIFT, hrg.REASON_GUARD_MISMATCH]))

    def test_baseline_report_object_accepted(self):
        report = _evaluate(guard=_guard(), guard_baseline=_health_report())
        self.assertTrue(report["ready"])

    def test_lowercase_pass_verdict_is_drift(self):
        report = _evaluate(guard={"verdict": "pass", "findings": [], "rejections": [], "units": []})
        self.assertEqual(report["gates"][hrg.GATE_DROPIN_GUARD]["reason"], hrg.REASON_GUARD_DRIFT)


# ---------------------------------------------------------------------------
# Waivers -- logged, never applied
# ---------------------------------------------------------------------------
class WaiverTests(unittest.TestCase):

    def test_waiver_cannot_rescue_guard_drift(self):
        report = _evaluate(guard=_guard(text=BLOCK_UNIT),
                           waivers=(hrg.GATE_DROPIN_GUARD,))
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn("systemd_dropin_guard:GUARD_DRIFT", report["blocking_reasons"])
        self.assertEqual(report["waivers_ignored"],
                         [{"waiver": hrg.GATE_DROPIN_GUARD, "reason": hrg.REASON_NOT_WAIVABLE}])

    def test_waiver_cannot_rescue_baseline_mismatch(self):
        report = _evaluate(guard=_guard(text=OTHER_CLEAN_UNIT),
                           guard_baseline=_guard(),
                           waivers=[hrg.GATE_DROPIN_GUARD, "systemd_dropin_guard:GUARD_MISMATCH"])
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn("systemd_dropin_guard:GUARD_MISMATCH", report["blocking_reasons"])
        self.assertEqual(len(report["waivers_ignored"]), 2)

    def test_waiver_cannot_rescue_stale_telemetry(self):
        snapshot = _health(observed_at=NOW - 3600.0, stale_after_s=7200.0)
        report = _evaluate(snapshot=snapshot, waivers=(hrg.GATE_TELEMETRY,))
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn("host_health_telemetry:TELEMETRY_STALE", report["blocking_reasons"])

    def test_nominal_still_ready_but_waiver_logged(self):
        report = _evaluate(waivers=("anything",))
        self.assertTrue(report["ready"])
        self.assertEqual(report["waivers_ignored"],
                         [{"waiver": "anything", "reason": hrg.REASON_NOT_WAIVABLE}])

    def test_no_waivers_by_default(self):
        self.assertEqual(_evaluate()["waivers_ignored"], [])


# ---------------------------------------------------------------------------
# Structural refusals (adversarial junk inputs)
# ---------------------------------------------------------------------------
class StructuralRefusalTests(unittest.TestCase):

    def _expect(self, reason, thunk):
        with self.assertRaises(hrg.ReleaseGuardError) as ctx:
            thunk()
        self.assertEqual(ctx.exception.reason, reason)

    def test_junk_telemetry_rejected(self):
        self._expect(hrg.ERROR_INVALID_TELEMETRY,
                     lambda: _evaluate(snapshot="healthy, trust me"))

    def test_non_string_status_rejected(self):
        snapshot = _rebind({**_health(), "status": 1})
        self._expect(hrg.ERROR_INVALID_TELEMETRY, lambda: _evaluate(snapshot=snapshot))

    def test_non_string_tier_rejected(self):
        snapshot = _rebind({**_health(), "tier": 7})
        self._expect(hrg.ERROR_INVALID_TELEMETRY, lambda: _evaluate(snapshot=snapshot))

    def test_junk_guard_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD, lambda: _evaluate(guard=42))

    def test_guard_without_string_verdict_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD, lambda: _evaluate(guard={"findings": []}))

    def test_guard_non_list_findings_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD,
                     lambda: _evaluate(guard={"verdict": "PASS", "findings": "clean"}))

    def test_guard_finding_without_string_code_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD,
                     lambda: _evaluate(guard={"verdict": "PASS", "findings": [{"code": 1}]}))

    def test_guard_bad_systemctl_flag_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD,
                     lambda: _evaluate(guard={"verdict": "PASS", "systemctl_executed": "no"}))

    def test_to_payload_returning_junk_rejected(self):
        class Fake:
            def to_payload(self):
                return 42

        self._expect(hrg.ERROR_INVALID_GUARD, lambda: _evaluate(guard=Fake()))

    def test_junk_baseline_rejected(self):
        self._expect(hrg.ERROR_INVALID_GUARD, lambda: _evaluate(guard_baseline="baseline"))

    def test_junk_clock_rejected(self):
        for bad in ("now", None, float("nan"), True):
            self._expect(hrg.ERROR_INVALID_INPUT, lambda bad=bad: _evaluate(now=bad))

    def test_negative_age_budget_rejected(self):
        self._expect(hrg.ERROR_INVALID_INPUT, lambda: _evaluate(max_telemetry_age_s=-1.0))

    def test_junk_waivers_rejected(self):
        self._expect(hrg.ERROR_INVALID_INPUT, lambda: _evaluate(waivers=hrg.GATE_TELEMETRY))
        self._expect(hrg.ERROR_INVALID_INPUT, lambda: _evaluate(waivers=[3]))
        self._expect(hrg.ERROR_INVALID_INPUT, lambda: _evaluate(waivers=[1, 2, 3]))


# ---------------------------------------------------------------------------
# Projection into the sibling readiness composer's vocabulary
# ---------------------------------------------------------------------------
class ProjectionTests(unittest.TestCase):

    def test_gate_names_pinned_to_readiness_composer(self):
        self.assertEqual(hrg.READY_GATE_HOST_HEALTH, ready.GATE_HOST_HEALTH)
        self.assertEqual(hrg.READY_GATE_DROPIN_GUARD, ready.GATE_DROPIN_GUARD)

    def test_ready_report_projects_all_passed(self):
        projected = hrg.project_to_readiness_gates(_evaluate())
        self.assertTrue(projected[ready.GATE_HOST_HEALTH]["passed"])
        self.assertTrue(projected[ready.GATE_DROPIN_GUARD]["passed"])
        self.assertEqual(projected[ready.GATE_HOST_HEALTH]["reasons"], [])

    def test_telemetry_reasons_map_to_health_vocabulary(self):
        stale = _health(observed_at=NOW - 3600.0, stale_after_s=7200.0)
        breach = _health(**{hh.MEM_TOTAL_KIB: 1_000_000, hh.MEM_AVAILABLE_KIB: 50_000})
        for snapshot, expected in (
            (None, ready.REASON_MISSING_EVIDENCE),
            (stale, ready.REASON_HEALTH_UNKNOWN),
            (breach, ready.REASON_HEALTH_THRESHOLD_BREACH),
        ):
            projected = hrg.project_to_readiness_gates(_evaluate(snapshot=snapshot))
            self.assertFalse(projected[ready.GATE_HOST_HEALTH]["passed"])
            self.assertEqual(projected[ready.GATE_HOST_HEALTH]["reasons"], [expected])

    def test_guard_reasons_map_to_guard_vocabulary(self):
        for guard, baseline, expected in (
            (None, None, ready.REASON_MISSING_EVIDENCE),
            (_guard(text=BLOCK_UNIT), None, ready.REASON_GUARD_DRIFT),
            (_guard(text=OTHER_CLEAN_UNIT), _guard(), ready.REASON_GUARD_DRIFT),
        ):
            projected = hrg.project_to_readiness_gates(_evaluate(guard=guard, guard_baseline=baseline))
            self.assertFalse(projected[ready.GATE_DROPIN_GUARD]["passed"])
            self.assertEqual(projected[ready.GATE_DROPIN_GUARD]["reasons"], [expected])

    def test_projection_rejects_garbage_report(self):
        with self.assertRaises(hrg.ReleaseGuardError) as ctx:
            hrg.project_to_readiness_gates({"gates": "nope"})
        self.assertEqual(ctx.exception.reason, hrg.ERROR_INVALID_INPUT)


# ---------------------------------------------------------------------------
# Constants pinned against the real reference modules + determinism
# ---------------------------------------------------------------------------
class ConstantPinningTests(unittest.TestCase):

    def test_mirrored_telemetry_literals(self):
        self.assertEqual(hrg.HEALTH_STATUS_OK, hh.STATUS_OK)
        self.assertEqual(hrg.TIER_NOMINAL, hh.TIER_NOMINAL)
        self.assertEqual(hrg.TIER_ELEVATED, hh.TIER_ELEVATED)
        self.assertEqual(hrg.TIER_CRITICAL, hh.TIER_CRITICAL)
        self.assertEqual(hrg.BREACH_TIERS, (hh.TIER_ELEVATED, hh.TIER_CRITICAL))

    def test_mirrored_guard_literals(self):
        self.assertEqual(hrg.GUARD_VERDICT_PASS, dg.VERDICT_PASS)
        self.assertEqual(hrg.GUARD_SEVERITY_BLOCK, dg.SEVERITY_BLOCK)

    def test_mirrored_readiness_vocabulary(self):
        self.assertEqual(hrg.READY_REASON_MISSING_EVIDENCE, ready.REASON_MISSING_EVIDENCE)
        self.assertEqual(hrg.READY_REASON_HEALTH_UNKNOWN, ready.REASON_HEALTH_UNKNOWN)
        self.assertEqual(hrg.READY_REASON_HEALTH_THRESHOLD_BREACH, ready.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(hrg.READY_REASON_GUARD_DRIFT, ready.REASON_GUARD_DRIFT)

    def test_source_refs(self):
        self.assertIn("PRODUCT:F01", hrg.SOURCE_REFS)
        self.assertIn("PRODUCT:F03", hrg.SOURCE_REFS)


class DeterminismTests(unittest.TestCase):

    def test_same_inputs_same_hash(self):
        first = _evaluate()
        second = _evaluate()
        self.assertEqual(first["release_guard_sha256"], second["release_guard_sha256"])
        self.assertEqual(hrg.release_guard_hash(first), first["release_guard_sha256"])

    def test_degraded_telemetry_changes_hash(self):
        clean = _evaluate()
        breach = _evaluate(snapshot=_health(**{hh.MEM_TOTAL_KIB: 1_000_000, hh.MEM_AVAILABLE_KIB: 50_000}))
        self.assertNotEqual(clean["release_guard_sha256"], breach["release_guard_sha256"])

    def test_hash_excludes_itself(self):
        report = _evaluate()
        payload = {k: v for k, v in report.items() if k != "release_guard_sha256"}
        recomputed = hrg.digest(hrg.canonical(payload).encode("utf-8"))
        self.assertEqual(recomputed, report["release_guard_sha256"])

    def test_is_release_ready_requires_coherent_verdict(self):
        self.assertFalse(hrg.is_release_ready({"ready": True}))
        self.assertFalse(hrg.is_release_ready({"ready": True, "verdict": hrg.VERDICT_BLOCKED}))
        self.assertFalse(hrg.is_release_ready({}))


# ---------------------------------------------------------------------------
# Wired composition with the REAL sibling readiness composer
# ---------------------------------------------------------------------------
class WiredCompositionTests(unittest.TestCase):
    """assess_host_health_release drives the real composer, guard never waived."""

    def test_module_wires_the_real_composer(self):
        self.assertIs(hrg.readiness_composer, ready)

    def test_nominal_composition_ready(self):
        report = _compose()
        self.assertEqual(report["verdict"], hrg.VERDICT_READY)
        self.assertTrue(report["ready"])
        self.assertTrue(hrg.is_release_ready(report))
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["blocking_reasons"], [])
        self.assertEqual(sorted(report["gates"]), sorted(ready.GATES))
        self.assertEqual(report["readiness"]["schema"], ready.SCHEMA)
        self.assertEqual(report["release_guard"]["schema"], hrg.SCHEMA)

    def test_composition_reuses_composer_inventory_evidence(self):
        snapshot = _health()
        report = _compose(snapshot=snapshot)
        inventory = report["readiness"]["inventory"]
        self.assertEqual([f["path"] for f in inventory["files"]], ["bin/a.py", "ext/b.tgz"])
        for artifact in inventory["files"]:
            evidence = artifact["evidence"]
            self.assertEqual(evidence[ready.GATE_HOST_HEALTH]["snapshot_sha256"],
                             snapshot["snapshot_sha256"])
            self.assertEqual(evidence[ready.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_PASS)
        # The embedded report is genuine composer output: its own hash recomputes.
        embedded = report["readiness"]
        payload = {k: v for k, v in embedded.items() if k != "readiness_sha256"}
        self.assertEqual(ready.readiness_hash(payload), embedded["readiness_sha256"])

    def test_stale_telemetry_blocks_though_composer_alone_passes(self):
        """Negative acceptance end-to-end: the clock-blind composer alone waves
        a fresh-looking receipt through; the wired guard still blocks it."""
        snapshot = _health()
        solo = ready.assess_release_readiness(
            _manifest(), frontier_report=_frontier(), health_snapshot=snapshot, guard_report=_guard())
        self.assertTrue(solo["ready"])  # composer has no release clock
        report = _compose(snapshot=snapshot, now=NOW + 3600.0, max_telemetry_age_s=600.0)
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertFalse(report["ready"])
        self.assertIn(ready.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertIn("host_health:HEALTH_UNKNOWN", report["blocking_reasons"])
        self.assertIn("host_health_telemetry:TELEMETRY_STALE", report["guard_blocking_reasons"])
        self.assertEqual(report["release_guard"]["gates"][hrg.GATE_TELEMETRY]["reason"],
                         hrg.REASON_TELEMETRY_STALE)

    def test_guard_baseline_drift_blocks_though_guard_passes(self):
        """Negative acceptance end-to-end: a PASS guard that drifted from its
        pinned baseline passes the composer; the wired guard blocks it."""
        baseline = _guard()
        drifted = _guard(text=OTHER_CLEAN_UNIT)
        self.assertEqual(drifted["verdict"], dg.VERDICT_PASS)
        solo = ready.assess_release_readiness(
            _manifest(), frontier_report=_frontier(), health_snapshot=_health(), guard_report=drifted)
        self.assertTrue(solo["ready"])  # composer has no baseline concept
        report = _compose(guard=drifted, guard_baseline=baseline)
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn(ready.GATE_DROPIN_GUARD, report["blocking_gates"])
        self.assertIn("dropin_guard:GUARD_DRIFT", report["blocking_reasons"])
        self.assertIn("systemd_dropin_guard:GUARD_MISMATCH", report["guard_blocking_reasons"])

    def test_missing_telemetry_never_healthy_in_composition(self):
        report = _compose(snapshot=None)
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn(ready.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertIn("host_health:MISSING_EVIDENCE", report["blocking_reasons"])
        self.assertIn("host_health_telemetry:TELEMETRY_MISSING", report["guard_blocking_reasons"])

    def test_composer_frontier_gate_propagates(self):
        """The real composer's frontier gate blocks even with perfect evidence."""
        report = _compose(frontier=_frontier_none())
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertEqual(report["blocking_gates"], [ready.GATE_CONTEXT_BUDGET])
        self.assertIn("context_budget:FRONTIER_NOT_ADMISSIBLE", report["blocking_reasons"])
        self.assertTrue(report["release_guard"]["ready"])  # guard layer is clean

    def test_report_objects_compose_identically(self):
        by_object = _compose(guard=_health_report())
        by_payload = _compose(guard=_guard())
        self.assertEqual(by_object["composed_release_sha256"], by_payload["composed_release_sha256"])
        self.assertTrue(hrg.is_release_ready(by_object))

    def test_guard_refusal_precedes_composer(self):
        """Invalid evidence refuses before the manifest/composer is reached."""
        with self.assertRaises(hrg.ReleaseGuardError) as ctx:
            _compose(guard=42, manifest="junk", now=NOW)
        self.assertEqual(ctx.exception.reason, hrg.ERROR_INVALID_GUARD)

    def test_junk_clock_refused_first(self):
        with self.assertRaises(hrg.ReleaseGuardError) as ctx:
            hrg.assess_host_health_release(_manifest(), now="now")
        self.assertEqual(ctx.exception.reason, hrg.ERROR_INVALID_INPUT)

    def test_invalid_manifest_propagates_composer_refusal(self):
        with self.assertRaises(ready.ReadinessInputError) as ctx:
            _compose(manifest="junk")
        self.assertEqual(ctx.exception.reason, ready.ERROR_INVALID_MANIFEST)

    def test_inventory_error_propagates(self):
        broken = {"source_version": "2026.12.27",
                  "files": [{"path": "a.py", "size": 1, "containment": "package-contained"}]}
        with self.assertRaises(ri.InventoryError):
            _compose(manifest=broken)

    def test_waivers_cannot_rescue_composition(self):
        snapshot = _health(observed_at=NOW - 3600.0, stale_after_s=7200.0)
        report = _compose(snapshot=snapshot, waivers=(hrg.GATE_TELEMETRY, ready.GATE_HOST_HEALTH))
        self.assertEqual(report["verdict"], hrg.VERDICT_BLOCKED)
        self.assertIn("host_health:HEALTH_UNKNOWN", report["blocking_reasons"])
        self.assertEqual(len(report["waivers_ignored"]), 2)

    def test_ready_flag_matches_layers_and_gates(self):
        for kwargs in ({}, {"snapshot": None}, {"frontier": _frontier_none()},
                       {"guard": _guard(text=BLOCK_UNIT)}):
            report = _compose(**kwargs)
            composed_ready = (report["release_guard"]["ready"]
                              and report["readiness"]["ready"])
            self.assertEqual(report["ready"], composed_ready)
            self.assertEqual(report["ready"], not report["blocking_gates"])
            self.assertEqual(report["verdict"],
                             hrg.VERDICT_READY if report["ready"] else hrg.VERDICT_BLOCKED)

    def test_composition_determinism_and_hash_binding(self):
        first = _compose()
        second = _compose()
        self.assertEqual(first["composed_release_sha256"], second["composed_release_sha256"])
        payload = {k: v for k, v in first.items() if k != "composed_release_sha256"}
        self.assertEqual(hrg.composed_release_hash(payload), first["composed_release_sha256"])
        degraded = _compose(snapshot=_health(**{hh.MEM_TOTAL_KIB: 1_000_000,
                                                hh.MEM_AVAILABLE_KIB: 50_000}))
        self.assertEqual(degraded["verdict"], hrg.VERDICT_BLOCKED)
        self.assertNotEqual(first["composed_release_sha256"], degraded["composed_release_sha256"])
        self.assertEqual(json.loads(hrg.export_json(first)), json.loads(hrg.canonical(first)))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
