"""Tests for the V27 M01<->M02 context-health / abstention bridge.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- real M01 frontier + real NOMINAL telemetry => one HEALTHY
                  verdict, ``ready`` true, evidence digests bound.
* N  nominal   -- executive synthesis over an ANSWER decision, HEALTHY
                  verdict and a ready M01 readiness report => PASS; inputs are
                  never mutated (deep-copy equality, no list aliasing).
* X  negative  -- "Missing or stale telemetry must force abstention rather
                  than a green readiness verdict": missing feeds, UNKNOWN
                  status, stale / future / unreadable timestamps all ABSTAIN
                  with ``ready`` false.
* X  negative  -- "Synthesis view must not hide a failed M02 rubric": a real
                  stale-evidence ABSTAIN decision keeps every reason verbatim
                  and forbids PASS.
* X  negative  -- "Synthesis view must not downgrade a negative gate":
                  declared-not-ready, named blocking gates and a
                  self-contradictory ready=True report all force FAIL.
* M  boundary  -- age exactly at the bound (inclusive), tier-breach =>
                  DEGRADED (honest negative, not abstention), empty ADMISSIBLE
                  frontier, QUALIFIED_ANSWER qualifications rendered.
* X  adversarial -- typed BridgeInputError structural refusals with stable
                  reasons, unknown verdict literals, inconsistent abstained
                  flags (verdict wins, never downgraded).
* C  determinism -- same inputs => same verdict_sha256 / synthesis_sha256,
                  changed evidence changes the hash, canonical JSON export.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
No filesystem write, no network, no subprocess.
"""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import v27_m01_m02_context_health_abstention_bridge as bridge  # noqa: E402
from candidate_next.m01 import v27_context_budget_frontier as frontier_mod  # noqa: E402
from candidate_next.m01 import v27_host_health_telemetry as health_mod  # noqa: E402
from candidate_next.m02 import v27_adaptive_abstention_rubric as rubric  # noqa: E402

NOW = 1_000_000.0


def make_frontier(status_wanted="ok"):
    """Real v27_context_budget_frontier report."""
    if status_wanted == "ok":
        samples = [
            {"config_id": "ctx-8k", "context_tokens": 8192, "quality_score": 0.8,
             "peak_ram_mib": 4096.0, "latency_ms": 1200.0},
            {"config_id": "ctx-16k", "context_tokens": 16384, "quality_score": 0.9,
             "peak_ram_mib": 5120.0, "latency_ms": 2400.0},
        ]
    elif status_wanted == "none_admissible":
        samples = [
            {"config_id": "ctx-huge", "context_tokens": 131072, "quality_score": 0.9,
             "peak_ram_mib": 999_999.0, "latency_ms": 9000.0},
        ]
    else:  # pragma: no cover - guard against fixture typos
        raise AssertionError(f"unknown fixture {status_wanted!r}")
    return frontier_mod.evaluate_frontier(samples)


def make_snapshot(now=NOW, **overrides):
    """Real v27_host_health_telemetry snapshot (NOMINAL unless overridden)."""
    readings = {
        "mem_total_kib": 12211460,
        "mem_available_kib": 8_000_000,
        "load1": 0.2,
        "load5": 0.2,
        "load15": 0.2,
        "cpu_count": 2,
        "disk_free_bytes": 50_000_000_000,
        "disk_total_bytes": 100_000_000_000,
        "cgroup_mem_usage_bytes": 1_000_000_000,
        "cgroup_mem_limit_bytes": 4_000_000_000,
        "restarts": 0,
    }
    readings.update(overrides)
    return health_mod.build_snapshot(readings, now=now, source="bridge-test")


def stale_snapshot(now=NOW):
    """Real snapshot whose probes are older than their stale bound."""
    readings = {
        "mem_total_kib": 12211460,
        "mem_available_kib": 8_000_000,
        "load1": 0.2, "load5": 0.2, "load15": 0.2, "cpu_count": 2,
        "disk_free_bytes": 50_000_000_000, "disk_total_bytes": 100_000_000_000,
        "cgroup_mem_usage_bytes": 1_000_000_000, "cgroup_mem_limit_bytes": 4_000_000_000,
        "restarts": 0,
    }
    aged = {
        name: {"value": value, "observed_at": now - 3600.0, "source": "old"}
        for name, value in readings.items()
    }
    # The snapshot itself stays OK (it judged its own clock); the bridge must
    # still abstain against the evaluation clock passed as ``now``.
    return health_mod.build_snapshot(aged, now=now - 3600.0 + 1.0, source="bridge-test-stale")


def answer_decision():
    return rubric.evaluate_candidate_answer(rubric.CandidateAnswer(
        text="Réponse nominale étayée",
        confidence=0.9,
        evidence_coverage=0.95,
        evidence=(rubric.EvidenceItem("src-a"),),
    ))


def abstain_decision():
    return rubric.evaluate_candidate_answer(rubric.CandidateAnswer(
        text="Réponse appuyée par une source périmée",
        confidence=0.9,
        evidence_coverage=0.95,
        evidence=(rubric.EvidenceItem("src-old", status=rubric.STALE),),
    ))


def ready_report():
    return {"ready": True, "blocking_gates": []}


class HealthVerdictNominalTests(unittest.TestCase):
    def test_healthy_verdict_from_real_feeds(self):
        report = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        self.assertEqual(report["verdict"], bridge.VERDICT_HEALTHY)
        self.assertTrue(report["ready"])
        self.assertEqual(report["reasons"], [])
        self.assertTrue(bridge.is_healthy(report))
        self.assertEqual(report["schema"], bridge.SCHEMA)
        self.assertEqual(
            report["source_refs"], ["PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F05"])

    def test_verdict_binds_both_evidence_digests(self):
        front, snap = make_frontier(), make_snapshot()
        report = bridge.health_verdict(front, snap, now=NOW)
        budget = report["gates"][bridge.GATE_CONTEXT_BUDGET]
        health = report["gates"][bridge.GATE_HOST_HEALTH]
        self.assertEqual(budget["frontier_sha256"], front["frontier_sha256"])
        self.assertEqual(health["snapshot_sha256"], snap["snapshot_sha256"])
        self.assertEqual(health["status"], "OK")
        self.assertEqual(health["tier"], "NOMINAL")
        self.assertAlmostEqual(health["age_s"], 0.0)

    def test_determinism_and_hash_binding(self):
        first = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        second = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        self.assertEqual(first["verdict_sha256"], second["verdict_sha256"])
        degraded = bridge.health_verdict(
            make_frontier("none_admissible"), make_snapshot(), now=NOW)
        self.assertNotEqual(first["verdict_sha256"], degraded["verdict_sha256"])
        # Hash is verifiable independently.
        self.assertEqual(first["verdict_sha256"], bridge.verdict_hash(first))
        json.loads(bridge.export_json(first))  # canonical export round-trips


class HealthVerdictAbstentionTests(unittest.TestCase):
    """Negative acceptance: missing/stale telemetry forces abstention."""

    def _assert_not_green(self, report):
        self.assertEqual(report["verdict"], bridge.VERDICT_ABSTAIN)
        self.assertFalse(report["ready"])
        self.assertTrue(report["reasons"])

    def test_missing_health_snapshot_abstains(self):
        report = bridge.health_verdict(make_frontier(), None, now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_MISSING_HEALTH_TELEMETRY, report["reasons"])

    def test_missing_frontier_abstains(self):
        report = bridge.health_verdict(None, make_snapshot(), now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_MISSING_CONTEXT_BUDGET, report["reasons"])

    def test_both_missing_abstains_with_both_reasons(self):
        report = bridge.health_verdict(None, None, now=NOW)
        self._assert_not_green(report)
        self.assertEqual(
            report["reasons"],
            [bridge.REASON_MISSING_CONTEXT_BUDGET, bridge.REASON_MISSING_HEALTH_TELEMETRY],
        )

    def test_unknown_status_abstains(self):
        snapshot = make_snapshot(restarts=None)  # missing required probe
        self.assertEqual(snapshot["status"], health_mod.STATUS_UNKNOWN)
        report = bridge.health_verdict(make_frontier(), snapshot, now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_HEALTH_UNKNOWN, report["reasons"])

    def test_stale_telemetry_forces_abstention_not_green(self):
        snapshot = stale_snapshot()
        report = bridge.health_verdict(make_frontier(), snapshot, now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_STALE_HEALTH_TELEMETRY, report["reasons"])

    def test_future_telemetry_abstains(self):
        snapshot = make_snapshot()
        forged = dict(snapshot)
        forged["observed_at"] = NOW + 50.0  # after the evaluation clock
        report = bridge.health_verdict(make_frontier(), forged, now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_FUTURE_HEALTH_TELEMETRY, report["reasons"])

    def test_unreadable_timestamp_abstains(self):
        snapshot = make_snapshot()
        forged = dict(snapshot)
        forged["observed_at"] = "la semaine dernière"
        report = bridge.health_verdict(make_frontier(), forged, now=NOW)
        self._assert_not_green(report)
        self.assertIn(bridge.REASON_HEALTH_TIMESTAMP_UNREADABLE, report["reasons"])

    def test_age_exactly_at_bound_is_still_healthy(self):
        snapshot = make_snapshot()
        forged = dict(snapshot, observed_at=NOW - 300.0)
        report = bridge.health_verdict(make_frontier(), forged, now=NOW, max_age_s=300.0)
        self.assertEqual(report["verdict"], bridge.VERDICT_HEALTHY)
        forged = dict(snapshot, observed_at=NOW - 300.001)
        report = bridge.health_verdict(make_frontier(), forged, now=NOW, max_age_s=300.0)
        self.assertEqual(report["verdict"], bridge.VERDICT_ABSTAIN)
        self.assertIn(bridge.REASON_STALE_HEALTH_TELEMETRY, report["reasons"])


class HealthVerdictDegradedTests(unittest.TestCase):
    def test_threshold_breach_is_degraded_not_green(self):
        snapshot = make_snapshot(restarts=5)  # RESTARTS_CRITICAL_AT = 4
        self.assertEqual(snapshot["tier"], health_mod.TIER_CRITICAL)
        report = bridge.health_verdict(make_frontier(), snapshot, now=NOW)
        self.assertEqual(report["verdict"], bridge.VERDICT_DEGRADED)
        self.assertFalse(report["ready"])
        self.assertIn(bridge.REASON_HEALTH_THRESHOLD_BREACH, report["reasons"])
        breaches = report["gates"][bridge.GATE_HOST_HEALTH]["breaches"]
        self.assertEqual([b["dimension"] for b in breaches], ["restarts"])

    def test_no_admissible_frontier_is_degraded(self):
        report = bridge.health_verdict(make_frontier("none_admissible"), make_snapshot(), now=NOW)
        self.assertEqual(report["verdict"], bridge.VERDICT_DEGRADED)
        self.assertFalse(report["ready"])
        self.assertIn(bridge.REASON_FRONTIER_NOT_ADMISSIBLE, report["reasons"])

    def test_admissible_but_empty_frontier_is_degraded(self):
        front = make_frontier()
        front = dict(front, frontier=[])
        report = bridge.health_verdict(front, make_snapshot(), now=NOW)
        self.assertEqual(report["verdict"], bridge.VERDICT_DEGRADED)
        self.assertIn(bridge.REASON_FRONTIER_EMPTY, report["reasons"])

    def test_abstention_outranks_degradation(self):
        # Stale telemetry + inadmissible frontier: honest abstention wins.
        report = bridge.health_verdict(
            make_frontier("none_admissible"), stale_snapshot(), now=NOW)
        self.assertEqual(report["verdict"], bridge.VERDICT_ABSTAIN)
        self.assertIn(bridge.REASON_STALE_HEALTH_TELEMETRY, report["reasons"])
        self.assertIn(bridge.REASON_FRONTIER_NOT_ADMISSIBLE, report["reasons"])


class HealthVerdictStructuralTests(unittest.TestCase):
    def _assert_refusal(self, reason, **kwargs):
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.health_verdict(**kwargs)
        self.assertEqual(ctx.exception.reason, reason)

    def test_non_mapping_feeds_refused(self):
        self._assert_refusal(bridge.ERROR_INVALID_HEALTH,
                             frontier_report=make_frontier(), health_snapshot="green", now=NOW)
        self._assert_refusal(bridge.ERROR_INVALID_FRONTIER,
                             frontier_report=["admissible"], health_snapshot=make_snapshot(), now=NOW)

    def test_missing_or_bad_status_refused(self):
        bad = make_snapshot()
        del_key = {k: v for k, v in bad.items() if k != "status"}
        self._assert_refusal(bridge.ERROR_INVALID_HEALTH,
                             frontier_report=make_frontier(), health_snapshot=del_key, now=NOW)
        front = dict(make_frontier(), status=None)
        self._assert_refusal(bridge.ERROR_INVALID_FRONTIER,
                             frontier_report=front, health_snapshot=make_snapshot(), now=NOW)

    def test_clock_validation(self):
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.health_verdict(make_frontier(), make_snapshot(), now=True)
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_CLOCK)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.health_verdict(make_frontier(), make_snapshot(), now=float("nan"))
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_CLOCK)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW, max_age_s=-1.0)
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_CLOCK)


class SynthesisNominalTests(unittest.TestCase):
    def _full_inputs(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        return answer_decision(), health, ready_report()

    def test_pass_over_all_positive_feeds(self):
        decision, health, readiness = self._full_inputs()
        view = bridge.render_executive_synthesis(decision, health, readiness_report=readiness)
        self.assertEqual(view["overall"], bridge.OVERALL_PASS)
        self.assertEqual(view["overall_reasons"], [])
        self.assertIn("verdict global PASS", view["text"])
        self.assertIn("verdict ANSWER", view["text"])
        self.assertIn("verdict HEALTHY", view["text"])

    def test_renders_rubric_rationale_and_context_health(self):
        decision, health, readiness = self._full_inputs()
        view = bridge.render_executive_synthesis(decision, health, readiness_report=readiness)
        self.assertEqual(view["sections"]["rubric"]["verdict"], rubric.ANSWER)
        self.assertEqual(view["sections"]["context_health"]["verdict"], bridge.VERDICT_HEALTHY)
        self.assertEqual(view["sections"]["context_health"]["telemetry"]["tier"], "NOMINAL")
        self.assertIn("Rubrique M02", view["text"])
        self.assertIn("Santé du contexte", view["text"])

    def test_inputs_are_never_mutated(self):
        decision, health, readiness = self._full_inputs()
        decision_before = decision.as_dict()
        health_before = copy.deepcopy(health)
        readiness_before = copy.deepcopy(readiness)
        view = bridge.render_executive_synthesis(decision, health, readiness_report=readiness)
        self.assertEqual(decision.as_dict(), decision_before)
        self.assertEqual(health, health_before)
        self.assertEqual(readiness, readiness_before)
        # Returned lists never alias the inputs: mutating the view is inert.
        view["sections"]["context_health"]["reasons"].append("X")
        view["sections"]["readiness"]["blocking_gates"].append("gate")
        self.assertEqual(health, health_before)
        self.assertEqual(readiness, readiness_before)

    def test_determinism_and_hash(self):
        decision, health, readiness = self._full_inputs()
        first = bridge.render_executive_synthesis(decision, health, readiness_report=readiness)
        second = bridge.render_executive_synthesis(decision, health, readiness_report=readiness)
        self.assertEqual(first["synthesis_sha256"], second["synthesis_sha256"])
        self.assertEqual(first["synthesis_sha256"], bridge.synthesis_hash(first))


class SynthesisNegativeTests(unittest.TestCase):
    """Negative acceptance: failed rubric hidden, negative gates downgraded."""

    def _healthy_bundle(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        return health, ready_report()

    def test_failed_rubric_is_never_hidden(self):
        health, readiness = self._healthy_bundle()
        decision = abstain_decision()
        self.assertTrue(decision.abstained)
        view = bridge.render_executive_synthesis(
            decision, health, readiness_report=readiness)
        self.assertNotEqual(view["overall"], bridge.OVERALL_PASS)
        self.assertEqual(view["overall"], bridge.OVERALL_ABSTAIN)
        self.assertIn(bridge.REASON_RUBRIC_ABSTAINED, view["overall_reasons"])
        # Every real rubric reason renders verbatim.
        for reason in decision.reasons:
            self.assertIn(reason, view["text"])
            self.assertIn(reason, view["sections"]["rubric"]["reasons"])
        self.assertIn(bridge.REASON_RUBRIC_ABSTAINED, view["text"])

    def test_negative_readiness_gate_forces_fail(self):
        health, _ = self._healthy_bundle()
        negative = {"ready": False, "blocking_gates": ["host_health", "dropin_guard"]}
        view = bridge.render_executive_synthesis(
            answer_decision(), health, readiness_report=negative)
        self.assertEqual(view["overall"], bridge.OVERALL_FAIL)
        self.assertIn(bridge.REASON_READINESS_GATE_NEGATIVE, view["overall_reasons"])
        self.assertIn("host_health", view["text"])
        self.assertIn("dropin_guard", view["text"])

    def test_degraded_telemetry_forces_fail_even_if_everything_else_passes(self):
        degraded = bridge.health_verdict(
            make_frontier(), make_snapshot(restarts=5), now=NOW)
        self.assertEqual(degraded["verdict"], bridge.VERDICT_DEGRADED)
        view = bridge.render_executive_synthesis(
            answer_decision(), degraded, readiness_report=ready_report())
        self.assertEqual(view["overall"], bridge.OVERALL_FAIL)
        self.assertIn(bridge.REASON_HEALTH_DEGRADED, view["overall_reasons"])
        self.assertIn("restarts", view["text"])  # breach dimension rendered

    def test_contradictory_ready_report_is_not_downgraded(self):
        health, _ = self._healthy_bundle()
        contradictory = {"ready": True, "blocking_gates": ["context_budget"]}
        view = bridge.render_executive_synthesis(
            answer_decision(), health, readiness_report=contradictory)
        self.assertEqual(view["overall"], bridge.OVERALL_FAIL)
        self.assertIn(bridge.REASON_READINESS_GATE_NEGATIVE, view["overall_reasons"])
        self.assertIn(bridge.REASON_READINESS_REPORT_CONTRADICTION, view["overall_reasons"])
        self.assertFalse(view["sections"]["readiness"]["ready_effective"])

    def test_abstinent_telemetry_forbids_pass_even_with_answer(self):
        missing = bridge.health_verdict(make_frontier(), None, now=NOW)
        view = bridge.render_executive_synthesis(
            answer_decision(), missing, readiness_report=ready_report())
        self.assertEqual(view["overall"], bridge.OVERALL_ABSTAIN)
        self.assertIn(bridge.REASON_HEALTH_ABSTAINED, view["overall_reasons"])
        self.assertIn(bridge.REASON_MISSING_HEALTH_TELEMETRY, view["text"])

    def test_missing_readiness_report_fails_closed(self):
        health, _ = self._healthy_bundle()
        view = bridge.render_executive_synthesis(answer_decision(), health)
        self.assertEqual(view["overall"], bridge.OVERALL_ABSTAIN)
        self.assertIn(bridge.REASON_MISSING_READINESS_REPORT, view["overall_reasons"])
        self.assertIn("rapport non fourni", view["text"])

    def test_negative_readiness_outranks_rubric_abstention(self):
        health, _ = self._healthy_bundle()
        negative = {"ready": False, "blocking_gates": ["host_health"]}
        view = bridge.render_executive_synthesis(abstain_decision(), health, readiness_report=negative)
        self.assertEqual(view["overall"], bridge.OVERALL_FAIL)
        # The rubric section stays fully rendered even under FAIL.
        self.assertTrue(view["sections"]["rubric"]["abstained"])
        for reason in abstain_decision().reasons:
            self.assertIn(reason, view["text"])


class SynthesisBoundaryTests(unittest.TestCase):
    def test_qualified_answer_passes_with_qualifications_rendered(self):
        decision = rubric.evaluate_candidate_answer(rubric.CandidateAnswer(
            text="Réponse prudente", confidence=0.6, evidence_coverage=0.7,
            evidence=(rubric.EvidenceItem("src-a"),),
        ))
        self.assertEqual(decision.verdict, rubric.QUALIFIED_ANSWER)
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        view = bridge.render_executive_synthesis(
            decision, health, readiness_report=ready_report())
        self.assertEqual(view["overall"], bridge.OVERALL_PASS)
        for qualification in decision.reasons:
            self.assertIn(qualification, view["text"])

    def test_decision_mapping_and_object_agree(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        decision = answer_decision()
        from_object = bridge.render_executive_synthesis(
            decision, health, readiness_report=ready_report())
        from_mapping = bridge.render_executive_synthesis(
            decision.as_dict(), health, readiness_report=ready_report())
        self.assertEqual(from_object["synthesis_sha256"], from_mapping["synthesis_sha256"])


class SynthesisAdversarialTests(unittest.TestCase):
    def test_inconsistent_abstained_flag_never_downgrades(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        sneaky = {
            "verdict": rubric.ABSTAIN,
            "confidence": 0.9,
            "evidence_coverage": 0.95,
            "reasons": ["MISSING_EVIDENCE"],
            "abstained": False,  # contradiction: the literal verdict wins
        }
        view = bridge.render_executive_synthesis(
            sneaky, health, readiness_report=ready_report())
        self.assertTrue(view["sections"]["rubric"]["abstained"])
        self.assertNotEqual(view["overall"], bridge.OVERALL_PASS)
        self.assertEqual(view["overall"], bridge.OVERALL_ABSTAIN)

    def test_unknown_rubric_verdict_refused(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        fake = {"verdict": "DEFINITELY_SURE", "confidence": 1, "evidence_coverage": 1, "reasons": []}
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis(fake, health)
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_DECISION)

    def test_malformed_decision_and_feeds_refused(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis("just a string", health)
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_DECISION)
        bad_reasons = {"verdict": rubric.ABSTAIN, "confidence": 0.1,
                       "evidence_coverage": 0.1, "reasons": "MISSING_EVIDENCE"}
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis(bad_reasons, health)
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_DECISION)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis(answer_decision(), {"verdict": "GREEN", "ready": True})
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_HEALTH)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis(
                answer_decision(), health, readiness_report={"ready": "yes"})
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_READINESS)
        with self.assertRaises(bridge.BridgeInputError) as ctx:
            bridge.render_executive_synthesis(
                answer_decision(), health, readiness_report={"ready": True, "blocking_gates": "none"})
        self.assertEqual(ctx.exception.reason, bridge.ERROR_INVALID_READINESS)

    def test_synthesis_hash_detects_hidden_rubric_reasons(self):
        health = bridge.health_verdict(make_frontier(), make_snapshot(), now=NOW)
        full = bridge.render_executive_synthesis(
            abstain_decision(), health, readiness_report=ready_report())
        silenced = dict(abstain_decision().as_dict(), reasons=[])
        stripped = bridge.render_executive_synthesis(
            silenced, health, readiness_report=ready_report())
        self.assertNotEqual(full["synthesis_sha256"], stripped["synthesis_sha256"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
