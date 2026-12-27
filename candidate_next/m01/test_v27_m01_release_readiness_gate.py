"""Tests for the V27-M01 release readiness gate (M01 x M02 integration).

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- real frontier report + honest NOMINAL snapshot + COMPLETE
                  judgment graph => exactly one PASS decision, upstream digests
                  bound into every gate record.
* N  smoke     -- cross-module end-to-end fixtures: healthy => PASS, degraded
                  => FAIL/TELEMETRY_DEGRADED, budget-exhausted =>
                  FAIL/BUDGET_EXHAUSTED, each with traceable reasons.
* X  negative  -- "Missing or stale telemetry must fail closed with an
                  explicit reason rather than defaulting to healthy": None
                  snapshot, upstream stale UNKNOWN snapshot, gate-clock stale
                  re-check, future-dated snapshot, UNKNOWN without breakdown.
* X  negative  -- "Budget exhaustion must not be masked by healthy host
                  telemetry or a permissive judgment gate result".
* X  negative  -- PARTIAL / UNKNOWN / invalid judgment decisions; ELEVATED,
                  CRITICAL and non-NOMINAL tiers; empty or bogus frontier.
* M  boundary  -- snapshot age exactly at the freshness budget, missing
                  observed_at at gate time, single-point frontier, empty claim
                  graphs.
* X  adversarial -- typed structural refusals (ReadinessGateError with stable
                  reasons) for malformed payloads and bad gate criteria.
* C  determinism -- identical inputs => identical gate_sha256, degraded input
                  changes the hash, canonical JSON export round-trips.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone
qualification. No filesystem write, no network, no subprocess.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m02"))

import v27_context_budget_frontier as cbf  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_m01_release_readiness_gate as gate  # noqa: E402
import v28_w7_judgment_gate as jg  # noqa: E402

NOW = 1760000000.0
BASE_SHA = "0" * 40
SOURCE_SHA = "a" * 64


# ---------------------------------------------------------------------------
# Real-module fixture builders (cross-module smoke: no hand-faked upstream
# reports except where an adversarial shape is the point under test).
# ---------------------------------------------------------------------------
def frontier_report_healthy():
    return cbf.evaluate_frontier([
        {"config_id": "ctx-8k", "context_tokens": 8192, "quality_score": 0.9,
         "peak_ram_mib": 4000.0, "latency_ms": 800.0},
    ])


def frontier_report_exhausted():
    # Peak RAM above the Oracle ARM ceiling: zero admissible points.
    return cbf.evaluate_frontier([
        {"config_id": "ctx-huge", "context_tokens": 131072, "quality_score": 0.95,
         "peak_ram_mib": 12000.0, "latency_ms": 9000.0},
    ])


def healthy_readings(**overrides):
    readings = {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,
        hh.LOAD1: 0.2,
        hh.LOAD5: 0.2,
        hh.LOAD15: 0.2,
        hh.CPU_COUNT: 2,
        hh.DISK_FREE_BYTES: 50_000_000_000,
        hh.DISK_TOTAL_BYTES: 100_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 2_000_000_000,
        hh.RESTARTS: 0,
    }
    readings.update(overrides)
    return readings


def snapshot_healthy(**kwargs):
    kwargs.setdefault("now", NOW)
    kwargs.setdefault("source", "test-fixture")
    return hh.build_snapshot(healthy_readings(), **kwargs)


def snapshot_degraded():
    # MemAvailable forces used/total ~= 0.796 >= 0.75 => ELEVATED tier.
    return hh.build_snapshot(
        healthy_readings(**{hh.MEM_AVAILABLE_KIB: 2_500_000}),
        now=NOW, source="test-fixture",
    )


def snapshot_stale_upstream():
    return hh.build_snapshot(
        healthy_readings(), now=NOW, source="test-fixture",
        observed_at=NOW - 120.0,  # every probe age 120s > 60s stale budget
    )


def judgment_envelope(claims, pins=None):
    return {
        "schema": jg.INPUT_SCHEMA,
        "project": "JARVIS",
        "base_sha": BASE_SHA,
        "claims": claims,
        "pins": pins if pins is not None else [
            {"source": "docs/spec.md", "project": "JARVIS", "base_sha": BASE_SHA, "sha256": SOURCE_SHA},
        ],
    }


def attested_claim(claim_id="claim-1"):
    return {"id": claim_id, "text": f"release claim {claim_id}",
            "evidence": [{"source": "docs/spec.md", "locator": "line:1", "sha256": SOURCE_SHA}]}


def bare_claim(claim_id="claim-2"):
    return {"id": claim_id, "text": f"release claim {claim_id}", "evidence": []}


def graph_complete():
    return jg.build_claim_provenance_graph(judgment_envelope([attested_claim()]))


def graph_partial():
    return jg.build_claim_provenance_graph(judgment_envelope([attested_claim(), bare_claim()]))


def graph_unknown():
    return jg.build_claim_provenance_graph(judgment_envelope([bare_claim()]))


def report_all_green(**kwargs):
    return gate.evaluate_release_readiness(
        frontier_report_healthy(), snapshot_healthy(), graph_complete(), **kwargs)


def reasons_of(report, reason):
    return [entry for entry in report["reasons"] if entry["reason"] == reason]


# ---------------------------------------------------------------------------
# Nominal composition.
# ---------------------------------------------------------------------------
class TestNominalComposition(unittest.TestCase):
    def test_all_green_emits_single_pass(self):
        report = report_all_green()
        self.assertEqual(report["decision"], gate.DECISION_PASS)
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["reasons"], [])
        self.assertTrue(gate.is_pass(report))
        self.assertEqual(set(report["gates"]), set(gate.GATES))
        for name in gate.GATES:
            self.assertTrue(report["gates"][name]["passed"], name)
            self.assertIsNone(report["gates"][name]["reason"])

    def test_upstream_digests_are_bound_into_gate_records(self):
        frontier, snapshot, graph = frontier_report_healthy(), snapshot_healthy(), graph_complete()
        report = gate.evaluate_release_readiness(frontier, snapshot, graph)
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["frontier_sha256"], frontier["frontier_sha256"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["snapshot_sha256"], snapshot["snapshot_sha256"])
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["graph_sha256"], graph["graph_sha256"])
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["claim_count"], 1)

    def test_report_is_canonical_json_and_hash_recomputes(self):
        report = report_all_green()
        text = gate.export_json(report)
        reparsed = json.loads(text)
        self.assertEqual(reparsed["decision"], gate.DECISION_PASS)
        self.assertEqual(text, gate.canonical(reparsed))
        self.assertEqual(report["gate_sha256"], gate.gate_hash(report))

    def test_source_refs_match_sfd(self):
        self.assertEqual(report_all_green()["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])


# ---------------------------------------------------------------------------
# Cross-module smoke: healthy / degraded / budget-exhausted end to end.
# ---------------------------------------------------------------------------
class TestCrossModuleSmoke(unittest.TestCase):
    def test_healthy_end_to_end_passes(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_complete(), now=NOW)
        self.assertEqual(report["decision"], gate.DECISION_PASS)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["tier"], "NOMINAL")

    def test_degraded_end_to_end_fails_with_traceable_reason(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_degraded(), graph_complete(), now=NOW)
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["blocking_gates"], [gate.GATE_HOST_HEALTH])
        entries = reasons_of(report, gate.REASON_TELEMETRY_DEGRADED)
        self.assertEqual(len(entries), 1)
        self.assertIn("memory", entries[0]["detail"])
        breaches = report["gates"][gate.GATE_HOST_HEALTH]["breaches"]
        self.assertEqual([b["dimension"] for b in breaches], ["memory"])
        self.assertEqual(breaches[0]["tier"], "ELEVATED")

    def test_budget_exhausted_end_to_end_fails_with_traceable_reason(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_healthy(), graph_complete(), now=NOW)
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["blocking_gates"], [gate.GATE_CONTEXT_BUDGET])
        entries = reasons_of(report, gate.REASON_BUDGET_EXHAUSTED)
        self.assertEqual(len(entries), 1)
        self.assertIn("must not mask budget exhaustion", entries[0]["detail"])
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["status"], "NO_ADMISSIBLE_POINT")

    def test_critical_restart_dimension_is_degraded(self):
        snapshot = hh.build_snapshot(
            healthy_readings(**{hh.RESTARTS: 5}), now=NOW, source="test-fixture")
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete())
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_DEGRADED)


# ---------------------------------------------------------------------------
# Negative: telemetry honesty (missing / stale never default to healthy).
# ---------------------------------------------------------------------------
class TestTelemetryFailsClosed(unittest.TestCase):
    def test_missing_snapshot_fails_closed(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), None, graph_complete())
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["blocking_gates"], [gate.GATE_HOST_HEALTH])
        entry = reasons_of(report, gate.REASON_TELEMETRY_MISSING)[0]
        self.assertIn("never a healthy heartbeat", entry["detail"])
        self.assertFalse(gate.is_pass(report))

    def test_upstream_stale_snapshot_fails_as_stale_not_healthy(self):
        snapshot = snapshot_stale_upstream()
        self.assertEqual(snapshot["status"], "UNKNOWN")  # upstream honesty
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete())
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        health = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(health["reason"], gate.REASON_TELEMETRY_STALE)
        self.assertEqual(sorted(health["stale_probes"]), sorted(hh.REQUIRED_PROBES))

    def test_unknown_snapshot_without_stale_fails_as_unknown(self):
        snapshot = hh.build_snapshot(
            healthy_readings(**{hh.LOAD1: None}), now=NOW, source="test-fixture")
        report = gate.evaluate_release_readiness(frontier_report_healthy(), snapshot, graph_complete())
        health = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(health["reason"], gate.REASON_TELEMETRY_UNKNOWN)
        self.assertEqual(health["stale_probes"], [])
        self.assertIn(hh.LOAD1, health["detail"])

    def test_gate_clock_reages_ok_snapshot(self):
        # A structurally OK snapshot handed to the gate long after its
        # observed_at must age out on the injected gate clock.
        snapshot = dict(snapshot_healthy())
        snapshot["observed_at"] = NOW - 3600.0
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete(), now=NOW)
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_STALE)

    def test_snapshot_without_observed_at_fails_when_now_given(self):
        snapshot = dict(snapshot_healthy())
        snapshot.pop("observed_at")
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete(), now=NOW)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_STALE)

    def test_future_observed_at_fails_closed(self):
        snapshot = dict(snapshot_healthy())
        snapshot["observed_at"] = NOW + 10.0
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete(), now=NOW)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_TELEMETRY_FUTURE_TIMESTAMP)

    def test_unrecognised_status_fails_closed(self):
        snapshot = dict(snapshot_healthy())
        snapshot["status"] = "PROBABLY_FINE"
        report = gate.evaluate_release_readiness(frontier_report_healthy(), snapshot, graph_complete())
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_UNKNOWN)

    def test_elevated_and_non_nominal_tiers_fail(self):
        for tier, reason in (("ELEVATED", gate.REASON_TELEMETRY_DEGRADED),
                             ("CRITICAL", gate.REASON_TELEMETRY_DEGRADED),
                             (None, gate.REASON_TELEMETRY_NOT_NOMINAL),
                             ("SKY_IS_BLUE", gate.REASON_TELEMETRY_NOT_NOMINAL)):
            snapshot = dict(snapshot_healthy())
            snapshot["tier"] = tier
            report = gate.evaluate_release_readiness(frontier_report_healthy(), snapshot, graph_complete())
            self.assertEqual(report["decision"], gate.DECISION_FAIL, tier)
            self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], reason, tier)


# ---------------------------------------------------------------------------
# Negative: budget exhaustion is never masked.
# ---------------------------------------------------------------------------
class TestBudgetExhaustionNeverMasked(unittest.TestCase):
    def test_healthy_telemetry_does_not_mask_exhaustion(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_healthy(), graph_complete(), now=NOW)
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertFalse(gate.is_pass(report))
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_BUDGET_EXHAUSTED)
        # The healthy evidence must not flip the decision on its own.
        self.assertTrue(report["gates"][gate.GATE_HOST_HEALTH]["passed"])

    def test_permissive_judgment_does_not_mask_exhaustion(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_healthy(), graph_complete())
        self.assertTrue(report["gates"][gate.GATE_JUDGMENT]["passed"])
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["blocking_gates"], [gate.GATE_CONTEXT_BUDGET])

    def test_no_admissible_point_with_empty_frontier_still_exhausted(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_healthy(), graph_complete())
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["frontier_size"], 0)
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_BUDGET_EXHAUSTED)

    def test_missing_frontier_fails_closed(self):
        report = gate.evaluate_release_readiness(None, snapshot_healthy(), graph_complete())
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_MISSING_FRONTIER)

    def test_bogus_frontier_status_fails_not_admissible(self):
        report = gate.evaluate_release_readiness(
            {"status": "ALMOST_ADMISSIBLE", "frontier": []}, snapshot_healthy(), graph_complete())
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"],
                         gate.REASON_FRONTIER_NOT_ADMISSIBLE)

    def test_admissible_status_with_empty_frontier_fails(self):
        report = gate.evaluate_release_readiness(
            {"status": "ADMISSIBLE", "frontier": []}, snapshot_healthy(), graph_complete())
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["reason"], gate.REASON_FRONTIER_EMPTY)


# ---------------------------------------------------------------------------
# Negative: judgment gate consumption.
# ---------------------------------------------------------------------------
class TestJudgmentGateConsumption(unittest.TestCase):
    def test_missing_graph_fails_closed(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), None)
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["reason"], gate.REASON_JUDGMENT_MISSING)

    def test_partial_graph_fails_with_pending_claims(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_partial())
        judgment = report["gates"][gate.GATE_JUDGMENT]
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(judgment["reason"], gate.REASON_JUDGMENT_PARTIAL)
        self.assertEqual(judgment["claim_count"], 2)
        self.assertEqual(judgment["unknown_count"], 1)

    def test_unknown_graph_fails(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_unknown())
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["reason"], gate.REASON_JUDGMENT_UNKNOWN)

    def test_empty_claims_graph_fails_as_unknown(self):
        graph = jg.build_claim_provenance_graph(judgment_envelope([]))
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph)
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["reason"], gate.REASON_JUDGMENT_UNKNOWN)
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["claim_count"], 0)

    def test_invalid_decision_literal_fails_closed(self):
        graph = dict(graph_complete())
        graph["decision"] = "ATTESTED_ALL_ALL"
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph)
        self.assertEqual(report["gates"][gate.GATE_JUDGMENT]["reason"],
                         gate.REASON_JUDGMENT_INVALID_DECISION)

    def test_judgment_failure_does_not_mask_healthy_gates(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_partial())
        self.assertTrue(report["gates"][gate.GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][gate.GATE_HOST_HEALTH]["passed"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_JUDGMENT])


# ---------------------------------------------------------------------------
# Combined failures and traceability.
# ---------------------------------------------------------------------------
class TestCombinedFailuresAreTraceable(unittest.TestCase):
    def test_everything_missing_fails_all_gates(self):
        report = gate.evaluate_release_readiness()
        self.assertEqual(report["decision"], gate.DECISION_FAIL)
        self.assertEqual(report["blocking_gates"], list(gate.GATES))
        self.assertEqual([entry["reason"] for entry in report["reasons"]],
                         [gate.REASON_MISSING_FRONTIER, gate.REASON_TELEMETRY_MISSING,
                          gate.REASON_JUDGMENT_MISSING])
        for entry in report["reasons"]:
            self.assertTrue(entry["detail"])

    def test_three_simultaneous_degradations_trace_every_reason(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_stale_upstream(), graph_partial())
        self.assertEqual(report["blocking_gates"], list(gate.GATES))
        self.assertEqual([entry["gate"] for entry in report["reasons"]], list(gate.GATES))
        self.assertEqual([entry["reason"] for entry in report["reasons"]],
                         [gate.REASON_BUDGET_EXHAUSTED, gate.REASON_TELEMETRY_STALE,
                          gate.REASON_JUDGMENT_PARTIAL])
        self.assertFalse(gate.is_pass(report))

    def test_blocking_gates_agree_with_gate_records(self):
        report = gate.evaluate_release_readiness(
            frontier_report_exhausted(), snapshot_degraded(), graph_complete())
        blocking = {name for name in gate.GATES if not report["gates"][name]["passed"]}
        self.assertEqual(set(report["blocking_gates"]), blocking)
        self.assertEqual({entry["reason"] for entry in report["reasons"]},
                         {gate.REASON_BUDGET_EXHAUSTED, gate.REASON_TELEMETRY_DEGRADED})


# ---------------------------------------------------------------------------
# Boundary cases.
# ---------------------------------------------------------------------------
class TestBoundaries(unittest.TestCase):
    def test_snapshot_age_exactly_at_freshness_budget_passes(self):
        snapshot = dict(snapshot_healthy(observed_at=NOW - 60.0))
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete(), now=NOW, stale_after_s=60.0)
        self.assertEqual(report["decision"], gate.DECISION_PASS)

    def test_snapshot_age_one_tick_over_budget_fails(self):
        snapshot = dict(snapshot_healthy(observed_at=NOW - 60.0001))
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete(), now=NOW, stale_after_s=60.0)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_TELEMETRY_STALE)

    def test_gate_clock_absent_skips_age_recheck(self):
        snapshot = dict(snapshot_healthy())
        snapshot["observed_at"] = NOW - 100000.0
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot, graph_complete())  # no now injected
        self.assertEqual(report["decision"], gate.DECISION_PASS)

    def test_single_admissible_frontier_point_passes(self):
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_complete())
        self.assertEqual(report["gates"][gate.GATE_CONTEXT_BUDGET]["frontier_size"], 1)

    def test_zero_freshness_budget_passes_only_at_age_zero(self):
        fresh = snapshot_healthy(observed_at=NOW)
        report = gate.evaluate_release_readiness(
            frontier_report_healthy(), fresh, graph_complete(), now=NOW, stale_after_s=0.0)
        self.assertEqual(report["decision"], gate.DECISION_PASS)

        old = hh.build_snapshot(healthy_readings(), now=NOW, source="test-fixture",
                                observed_at=NOW - 0.001, stale_after_s=0.0)
        self.assertEqual(old["status"], "UNKNOWN")  # collector: nothing escapes a zero budget
        stale_report = gate.evaluate_release_readiness(
            frontier_report_healthy(), old, graph_complete())
        self.assertEqual(stale_report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_TELEMETRY_STALE)


# ---------------------------------------------------------------------------
# Adversarial structural refusals.
# ---------------------------------------------------------------------------
class TestStructuralRefusals(unittest.TestCase):
    def _assert_refusal(self, err_reason, thunk):
        with self.assertRaises(gate.ReadinessGateError) as ctx:
            thunk()
        self.assertEqual(ctx.exception.reason, err_reason)

    def test_non_mapping_payloads_are_refused(self):
        for payload in ("snapshot", 7, ["x"]):
            self._assert_refusal(gate.ERROR_INVALID_HEALTH,
                                 lambda p=payload: gate.evaluate_release_readiness(
                                     frontier_report_healthy(), p, graph_complete()))
            self._assert_refusal(gate.ERROR_INVALID_FRONTIER,
                                 lambda p=payload: gate.evaluate_release_readiness(
                                     p, snapshot_healthy(), graph_complete()))
            self._assert_refusal(gate.ERROR_INVALID_JUDGMENT,
                                 lambda p=payload: gate.evaluate_release_readiness(
                                     frontier_report_healthy(), snapshot_healthy(), p))

    def test_non_string_status_fields_are_refused(self):
        self._assert_refusal(gate.ERROR_INVALID_HEALTH,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(), {"status": True, "tier": "NOMINAL"}, graph_complete()))
        self._assert_refusal(gate.ERROR_INVALID_FRONTIER,
                             lambda: gate.evaluate_release_readiness(
                                 {"status": 5}, snapshot_healthy(), graph_complete()))
        self._assert_refusal(gate.ERROR_INVALID_JUDGMENT,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(), snapshot_healthy(), {"decision": None}))

    def test_malformed_detail_fields_are_refused(self):
        self._assert_refusal(gate.ERROR_INVALID_HEALTH,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(),
                                 {"status": "OK", "tier": "NOMINAL", "factors": "hot"}, graph_complete()))
        self._assert_refusal(gate.ERROR_INVALID_HEALTH,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(),
                                 {"status": "OK", "tier": 3}, graph_complete()))
        self._assert_refusal(gate.ERROR_INVALID_HEALTH,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(),
                                 {"status": "OK", "tier": "NOMINAL", "observed_at": "yesterday"},
                                 graph_complete(), now=NOW))
        self._assert_refusal(gate.ERROR_INVALID_FRONTIER,
                             lambda: gate.evaluate_release_readiness(
                                 {"status": "ADMISSIBLE", "frontier": "one nice point"},
                                 snapshot_healthy(), graph_complete()))
        self._assert_refusal(gate.ERROR_INVALID_JUDGMENT,
                             lambda: gate.evaluate_release_readiness(
                                 frontier_report_healthy(), snapshot_healthy(),
                                 {"decision": "COMPLETE", "claims": "1"}))

    def test_bad_gate_criteria_are_refused(self):
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(now="1760000000"))
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(now=float("nan")))
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(now=float("inf")))
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(now=True))
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(stale_after_s=-1.0))
        self._assert_refusal(gate.ERROR_INVALID_CRITERIA,
                             lambda: gate.evaluate_release_readiness(stale_after_s=float("inf")))

    def test_refusals_never_default_to_a_decision(self):
        with self.assertRaises(ValueError):  # ReadinessGateError IS a ValueError
            gate.evaluate_release_readiness("junk", None, None)


# ---------------------------------------------------------------------------
# Determinism.
# ---------------------------------------------------------------------------
class TestDeterminism(unittest.TestCase):
    def test_same_inputs_same_hash(self):
        first = report_all_green()
        second = report_all_green()
        self.assertEqual(first["gate_sha256"], second["gate_sha256"])
        self.assertEqual(gate.export_json(first), gate.export_json(second))

    def test_degraded_input_changes_hash(self):
        green = report_all_green()
        degraded = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_degraded(), graph_complete())
        self.assertNotEqual(green["gate_sha256"], degraded["gate_sha256"])

    def test_judgment_graph_identity_changes_hash(self):
        complete = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), graph_complete())
        other = dict(graph_complete())
        other["claims"] = []  # same decision, different bound content
        different = gate.evaluate_release_readiness(
            frontier_report_healthy(), snapshot_healthy(), other)
        self.assertEqual(complete["decision"], different["decision"])
        self.assertNotEqual(complete["gate_sha256"], different["gate_sha256"])

    def test_is_pass_requires_explicit_pass_literal(self):
        self.assertFalse(gate.is_pass({}))
        self.assertFalse(gate.is_pass({"decision": "pass"}))
        self.assertFalse(gate.is_pass({"decision": gate.DECISION_FAIL}))
        self.assertTrue(gate.is_pass({"decision": gate.DECISION_PASS}))


if __name__ == "__main__":
    unittest.main()
