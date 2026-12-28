import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))

from v27_m01_release_readiness_gate import (  # noqa: E402
    DECISION_PASS,
    ReadinessGateError,
    evaluate_release_readiness,
    is_pass,
)
from v27_m05_finish_evidence_pack import (  # noqa: E402
    REQUIRED_ITEMS,
    Refusal,
    build as build_evidence_pack,
)
from journey_f01_a1c7123ec5 import (  # noqa: E402
    JOURNEY_INVALID_REPORT,
    JOURNEY_REFUSED,
    journey_evaluate_then_build,
    readiness_to_pack,
)


def _pass_inputs():
    """Inputs matching the real upstream payload shapes for a PASS gate."""
    now = 1000000000.0
    frontier = {
        "status": "ADMISSIBLE",
        "frontier": [{"point": 0, "budget_used": 0, "budget_limit": 100}],
        "frontier_sha256": "a" * 64,
    }
    health = {
        "status": "OK",
        "tier": "NOMINAL",
        "observed_at": now,
        "snapshot_sha256": "b" * 64,
        "factors": [],
    }
    judgment = {
        "decision": "COMPLETE",
        "claims": [{"id": "c1"}],
        "unknowns": [],
        "graph_sha256": "c" * 64,
    }
    return frontier, health, judgment, now


class TestNominal(unittest.TestCase):
    def test_full_journey_pass(self):
        frontier, health, judgment, now = _pass_inputs()
        report, evidence = journey_evaluate_then_build(frontier, health, judgment, now=now)
        self.assertTrue(is_pass(report))
        self.assertEqual(report["decision"], DECISION_PASS)
        self.assertEqual(report["blocking_gates"], [])
        self.assertTrue(evidence.complete)
        self.assertEqual(set(evidence.criteria), set(REQUIRED_ITEMS))
        self.assertEqual(len(evidence.qualified), len(REQUIRED_ITEMS))
        self.assertIn(report["gate_sha256"], evidence.render())
        for entry in evidence.entries:
            self.assertTrue(entry.qualified)
            self.assertEqual(entry.result, "pass")
            self.assertIn(report["gate_sha256"], entry.observed)
            self.assertTrue(entry.receipt_sha256)

    def test_adapter_produces_pack_accepted_by_real_builder(self):
        frontier, health, judgment, now = _pass_inputs()
        report = evaluate_release_readiness(frontier, health, judgment, now=now)
        self.assertTrue(is_pass(report))
        pack = readiness_to_pack(report)
        self.assertEqual(set(pack), {"items", "receipts"})
        self.assertEqual(len(pack["items"]), len(REQUIRED_ITEMS))
        evidence = build_evidence_pack(pack)
        self.assertTrue(evidence.complete)
        self.assertEqual(set(evidence.criteria), set(REQUIRED_ITEMS))

    def test_evidence_entries_all_qualified_and_traceable(self):
        frontier, health, judgment, now = _pass_inputs()
        report, evidence = journey_evaluate_then_build(frontier, health, judgment, now=now)
        self.assertEqual(len(evidence.qualified), len(REQUIRED_ITEMS))
        self.assertIn("PRODUCT:F05", evidence.render())
        self.assertIn("PRODUCT:F06", evidence.render())
        self.assertIn("PRODUCT:F07", evidence.render())
        self.assertIn(report["gate_sha256"], evidence.render())


class TestBoundary(unittest.TestCase):
    def test_boundary_stale_telemetry_refused(self):
        frontier, health, judgment, now = _pass_inputs()
        health["observed_at"] = now  # pass at gate
        # Exercise the exact freshness budget boundary: exactly stale_after_s is fresh.
        report, _ = journey_evaluate_then_build(
            frontier, health, judgment, now=now + 60.0, stale_after_s=60.0
        )
        self.assertTrue(is_pass(report))
        # One tick past the boundary must fail closed and never build a pack.
        report_fail = evaluate_release_readiness(
            frontier, health, judgment, now=now + 60.001, stale_after_s=60.0
        )
        self.assertFalse(is_pass(report_fail))
        self.assertEqual(report_fail["blocking_gates"], ["host_health"])
        with self.assertRaises(ReadinessGateError):
            journey_evaluate_then_build(
                frontier, health, judgment, now=now + 60.001, stale_after_s=60.0
            )

    def test_stale_unknown_telemetry_refused(self):
        frontier, health, judgment, now = _pass_inputs()
        health["status"] = "UNKNOWN"
        health["unknown_reasons"] = [{"probe": "cpu", "reason": "STALE_PROBE"}]
        with self.assertRaises(ReadinessGateError) as ctx:
            journey_evaluate_then_build(frontier, health, judgment, now=now)
        self.assertEqual(ctx.exception.reason, JOURNEY_REFUSED)

    def test_empty_report_refused_by_adapter(self):
        with self.assertRaises(ReadinessGateError) as ctx:
            readiness_to_pack({})
        self.assertEqual(ctx.exception.reason, JOURNEY_REFUSED)


class TestNegative(unittest.TestCase):
    def test_budget_exhaustion_not_masked_by_healthy_and_complete(self):
        frontier, health, judgment, now = _pass_inputs()
        frontier = {"status": "NO_ADMISSIBLE_POINT", "ceilings": {"ram_kio": 12211460}}
        report = evaluate_release_readiness(frontier, health, judgment, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["decision"], "FAIL")
        self.assertEqual(report["blocking_gates"], ["context_budget"])
        self.assertEqual(report["reasons"][0]["reason"], "BUDGET_EXHAUSTED")
        # Downstream refusal: no pack built from the failed report.
        with self.assertRaises(ReadinessGateError) as ctx:
            readiness_to_pack(report)
        self.assertEqual(ctx.exception.reason, JOURNEY_REFUSED)
        with self.assertRaises(ReadinessGateError):
            journey_evaluate_then_build(frontier, health, judgment, now=now)

    def test_fail_report_never_builds_pack(self):
        report = {
            "decision": "FAIL",
            "gates": {},
            "blocking_gates": ["a"],
            "reasons": [],
            "gate_sha256": "0" * 64,
        }
        with self.assertRaises(ReadinessGateError):
            readiness_to_pack(report)

    def test_tampered_pass_report_rejected(self):
        frontier, health, judgment, now = _pass_inputs()
        report = evaluate_release_readiness(frontier, health, judgment, now=now)
        report["gate_sha256"] = "f" * 64
        with self.assertRaises(ReadinessGateError) as ctx:
            readiness_to_pack(report)
        self.assertEqual(ctx.exception.reason, JOURNEY_INVALID_REPORT)

    def test_pass_report_missing_gate_hash_rejected(self):
        frontier, health, judgment, now = _pass_inputs()
        report = evaluate_release_readiness(frontier, health, judgment, now=now)
        del report["gate_sha256"]
        with self.assertRaises(ReadinessGateError) as ctx:
            readiness_to_pack(report)
        self.assertEqual(ctx.exception.reason, JOURNEY_INVALID_REPORT)

    def test_malformed_report_rejected(self):
        for bad in ("not-a-dict", [], 42, None):
            with self.assertRaises(ReadinessGateError):
                readiness_to_pack(bad)

    def test_none_inputs_produce_fail_not_pass(self):
        report = evaluate_release_readiness(None, None, None)
        self.assertFalse(is_pass(report))
        self.assertEqual(
            set(report["blocking_gates"]),
            {"context_budget", "host_health", "judgment"},
        )
        with self.assertRaises(ReadinessGateError):
            journey_evaluate_then_build(None, None, None)

    def test_empty_frontier_and_missing_decision_fail(self):
        frontier, health, judgment, now = _pass_inputs()
        empty_frontier = {"status": "ADMISSIBLE", "frontier": []}
        report = evaluate_release_readiness(empty_frontier, health, judgment, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["reasons"][0]["reason"], "FRONTIER_EMPTY")

        malformed_judgment = {"claims": []}  # no decision string
        with self.assertRaises(ReadinessGateError):
            journey_evaluate_then_build(
                frontier, health, malformed_judgment, now=now
            )

        partial = {"decision": "PARTIAL", "claims": [], "unknowns": [{"id": "u1"}]}
        report = evaluate_release_readiness(frontier, health, partial, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["reasons"][0]["reason"], "JUDGMENT_PARTIAL")

    def test_no_partial_success_on_bad_inputs(self):
        frontier, health, judgment, now = _pass_inputs()
        # One good input never compensates a missing/stale one.
        report = evaluate_release_readiness(None, health, judgment, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["blocking_gates"], ["context_budget"])
        with self.assertRaises(ReadinessGateError):
            readiness_to_pack(report)

        health_future = dict(health, observed_at=now + 1.0)
        report = evaluate_release_readiness(frontier, health_future, judgment, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["blocking_gates"], ["host_health"])

        health_missing_ts = {k: v for k, v in health.items() if k != "observed_at"}
        report = evaluate_release_readiness(frontier, health_missing_ts, judgment, now=now)
        self.assertFalse(is_pass(report))
        self.assertEqual(report["blocking_gates"], ["host_health"])

    def test_adapter_output_is_accepted_and_pack_builder_refuses_missing_item(self):
        frontier, health, judgment, now = _pass_inputs()
        report = evaluate_release_readiness(frontier, health, judgment, now=now)
        pack = readiness_to_pack(report)
        pack["items"] = pack["items"][:1]
        with self.assertRaises(Refusal) as ctx:
            build_evidence_pack(pack)
        self.assertEqual(ctx.exception.reason, "MISSING_ITEM")


if __name__ == "__main__":
    unittest.main()
