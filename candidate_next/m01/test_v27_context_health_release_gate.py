"""Tests for the V27 context-health release readiness gate (M01 x M02).

Nominal, boundary and adversarial/negative coverage for
``v27_context_health_release_gate``:

* nominal: real frontier + real telemetry -> READY judgment decision with
  evidence refs, inventory recording both evidences for the same base SHA;
* negative: missing/UNKNOWN/ELEVATED health blocks readiness (never a default
  pass), over-budget context evidence is rejected and a waiver never helps;
* adversarial: structural refusals (typed ``GateInputError`` reasons), stale
  base pins refused, deterministic output/hash behaviour.

Zero skipped tests: every case is executed under
``python3 -m unittest discover -s candidate_next/m01
-p test_v27_context_health_release_gate.py``.
"""
import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_context_budget_frontier as frontier_mod
import v27_host_health_telemetry as health_mod
from v27_context_health_release_gate import (
    DECISION_BLOCKED,
    DECISION_READY,
    ERROR_EVIDENCE_BASE_MISMATCH,
    ERROR_INVALID_BASE_SHA,
    ERROR_INVALID_CONTEXT,
    ERROR_INVALID_HEALTH,
    ERROR_INVALID_MANIFEST,
    GATE_CONTEXT_BUDGET,
    GATE_HOST_HEALTH,
    GateInputError,
    REASON_CONTEXT_FRONTIER_EMPTY,
    REASON_CONTEXT_OVER_BUDGET,
    REASON_HEALTH_THRESHOLD_BREACH,
    REASON_HEALTH_UNKNOWN,
    REASON_MISSING_CONTEXT,
    REASON_MISSING_HEALTH,
    REASON_WAIVER_REFUSED,
    evaluate_release_gate,
    export_json,
    gate_hash,
    is_ready,
)

NOW = 1_700_000_000.0
BASE_SHA = "6b9fa7bf04d6121a093a9f0106e4ebe4adcc097f"
OTHER_BASE_SHA = "a8c6b0a4b0a2af0c3cb02bc7570ea6530cc58399"


# ---------------------------------------------------------------------------
# Fixtures built through the REAL sibling producers (REUSE, no mocks).
# ---------------------------------------------------------------------------
def healthy_readings() -> dict:
    """All readings well below the frozen ELEVATED thresholds."""
    return {
        health_mod.MEM_TOTAL_KIB: 8_000_000,
        health_mod.MEM_AVAILABLE_KIB: 6_000_000,       # used 0.25 < 0.75
        health_mod.LOAD1: 0.4,                          # 0.4/2 = 0.2 < 1.0
        health_mod.LOAD5: 0.3,
        health_mod.LOAD15: 0.2,
        health_mod.CPU_COUNT: 2,
        health_mod.DISK_FREE_BYTES: 500,                # used 0.50 < 0.85
        health_mod.DISK_TOTAL_BYTES: 1000,
        health_mod.CGROUP_MEM_USAGE_BYTES: 100,         # 100/1000 = 0.10
        health_mod.CGROUP_MEM_LIMIT_BYTES: 1000,
        health_mod.RESTARTS: 0,
    }


def healthy_snapshot(**overrides) -> dict:
    readings = dict(healthy_readings())
    for key, value in overrides.items():
        if value is None:
            readings.pop(key, None)
        else:
            readings[key] = value
    return health_mod.build_snapshot(readings, now=NOW, source="test")


def admissible_samples() -> list:
    return [
        {"config_id": "ctx-8k", "context_tokens": 8192, "quality_score": 70.0,
         "peak_ram_mib": 1024.0, "latency_ms": 400.0},
        {"config_id": "ctx-32k", "context_tokens": 32768, "quality_score": 85.0,
         "peak_ram_mib": 2048.0, "latency_ms": 900.0},
    ]


def over_budget_samples() -> list:
    # Every point exceeds the RAM ceiling -> status NO_ADMISSIBLE_POINT.
    return [
        {"config_id": "huge-1", "context_tokens": 131072, "quality_score": 99.0,
         "peak_ram_mib": 9_000_000.0, "latency_ms": 5000.0},
        {"config_id": "huge-2", "context_tokens": 262144, "quality_score": 99.5,
         "peak_ram_mib": 9_500_000.0, "latency_ms": 6000.0},
    ]


def context_report(samples=None) -> dict:
    return frontier_mod.evaluate_frontier(samples if samples is not None else admissible_samples())


def over_budget_report() -> dict:
    report = context_report(over_budget_samples())
    assert report["status"] == frontier_mod.STATUS_NO_ADMISSIBLE_POINT
    return report


def manifest(files=None) -> dict:
    if files is None:
        files = [
            ("candidate_next/m01/v27_context_health_release_gate.py", b"gate bytes v27", "package-contained"),
            ("candidate_next/m01/v27_context_budget_frontier.py", b"frontier bytes v27", "external-ref"),
        ]
    entries = []
    for path, content, containment in files:
        entries.append({
            "path": path,
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
            "containment": containment,
            "content": content,
        })
    return {"source_version": "v27-dev", "files": entries}


def ready_report(**kwargs) -> dict:
    kwargs.setdefault("base_sha", BASE_SHA)
    kwargs.setdefault("context_report", context_report())
    kwargs.setdefault("health_snapshot", healthy_snapshot())
    return evaluate_release_gate(manifest(), **kwargs)


# ---------------------------------------------------------------------------
# Nominal acceptance.
# ---------------------------------------------------------------------------
class TestNominalReady(unittest.TestCase):
    def test_ready_decision_emits_evidence_refs(self):
        report = ready_report()
        self.assertTrue(report["ready"])
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["decision"]["status"], DECISION_READY)
        self.assertEqual(report["decision"]["blocking_gates"], [])
        refs = report["decision"]["evidence_refs"]
        self.assertEqual([r["kind"] for r in refs],
                         ["context_budget", "host_health", "release_inventory"])
        for ref in refs:
            self.assertEqual(ref["base_sha"], BASE_SHA)
            self.assertRegex(ref["sha256"], r"^[0-9a-f]{64}$")
        self.assertTrue(report["gates"][GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][GATE_HOST_HEALTH]["passed"])

    def test_gates_consume_context_and_health_evidence(self):
        report = ready_report()
        ctx = report["gates"][GATE_CONTEXT_BUDGET]
        self.assertEqual(ctx["status"], "ADMISSIBLE")
        self.assertEqual(ctx["frontier_size"], 2)
        self.assertRegex(ctx["frontier_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(ctx["evidence_sha256"], r"^[0-9a-f]{64}$")
        health = report["gates"][GATE_HOST_HEALTH]
        self.assertEqual(health["status"], "OK")
        self.assertEqual(health["tier"], "NOMINAL")
        self.assertEqual(health["breaches"], [])

    def test_inventory_records_both_evidences_same_base_revision(self):
        report = ready_report()
        inventory = report["inventory"]
        self.assertEqual(inventory["base_sha"], BASE_SHA)
        self.assertEqual(report["base_sha"], BASE_SHA)
        self.assertEqual(inventory["counts"]["total"], 2)
        for record in inventory["files"]:
            evidence = record["evidence"]
            self.assertEqual(evidence["base_sha"], BASE_SHA)
            self.assertIn("context_budget", evidence)
            self.assertIn("host_health", evidence)
            self.assertEqual(evidence["context_budget"]["status"], "ADMISSIBLE")
            self.assertEqual(evidence["host_health"]["status"], "OK")
            self.assertEqual(evidence["host_health"]["tier"], "NOMINAL")
            self.assertRegex(evidence["context_budget"]["evidence_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(evidence["host_health"]["evidence_sha256"], r"^[0-9a-f]{64}$")

    def test_inventory_evidence_hashes_bind_real_inputs(self):
        report = ready_report()
        expected_ctx = hashlib.sha256(ri.canonical(context_report()).encode("utf-8")).hexdigest()
        expected_health = hashlib.sha256(ri.canonical(healthy_snapshot()).encode("utf-8")).hexdigest()
        first = report["inventory"]["files"][0]["evidence"]
        self.assertEqual(first["context_budget"]["evidence_sha256"], expected_ctx)
        self.assertEqual(first["host_health"]["evidence_sha256"], expected_health)

    def test_inventory_hash_recomputable(self):
        report = ready_report()
        inventory = report["inventory"]
        self.assertEqual(ri.inventory_hash(inventory), inventory["inventory_sha256"])
        self.assertRegex(inventory["inventory_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(inventory["base_inventory_sha256"], r"^[0-9a-f]{64}$")
        self.assertNotEqual(inventory["base_inventory_sha256"],
                            inventory["inventory_sha256"])

    def test_decision_refs_match_gate_evidence(self):
        report = ready_report()
        refs = {r["kind"]: r for r in report["decision"]["evidence_refs"]}
        self.assertEqual(refs["context_budget"]["sha256"],
                         report["gates"][GATE_CONTEXT_BUDGET]["evidence_sha256"])
        self.assertEqual(refs["host_health"]["sha256"],
                         report["gates"][GATE_HOST_HEALTH]["evidence_sha256"])
        self.assertEqual(refs["release_inventory"]["sha256"],
                         report["inventory"]["inventory_sha256"])

    def test_report_is_deterministic(self):
        self.assertEqual(ready_report(), ready_report())

    def test_gate_hash_and_export(self):
        report = ready_report()
        self.assertEqual(gate_hash(report), report["gate_sha256"])
        stripped = {k: v for k, v in report.items() if k != "gate_sha256"}
        self.assertEqual(gate_hash(report), hashlib.sha256(ri.canonical(stripped).encode("utf-8")).hexdigest())
        self.assertEqual(export_json(report), ri.canonical(report))

    def test_is_ready_and_limits(self):
        report = ready_report()
        self.assertTrue(is_ready(report))
        self.assertFalse(is_ready({"ready": False}))
        self.assertEqual(report["decision"]["authority_granted"], False)
        self.assertEqual(report["decision"]["external_effects"], "NONE")
        self.assertEqual(len(report["decision"]["limits"]), 3)

    def test_waiver_absent_is_none(self):
        self.assertIsNone(ready_report()["waiver"])


# ---------------------------------------------------------------------------
# Negative acceptance: missing health telemetry blocks (never a default pass).
# ---------------------------------------------------------------------------
class TestMissingHealthBlocks(unittest.TestCase):
    def test_none_health_blocks_readiness(self):
        report = ready_report(health_snapshot=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["decision"]["status"], DECISION_BLOCKED)
        self.assertEqual(report["blocking_gates"], [GATE_HOST_HEALTH])
        gate = report["gates"][GATE_HOST_HEALTH]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], REASON_MISSING_HEALTH)
        self.assertIsNone(gate["status"])
        self.assertIsNone(gate["tier"])
        self.assertIsNone(gate["snapshot_sha256"])

    def test_missing_health_keeps_context_gate_independent(self):
        report = ready_report(health_snapshot=None)
        self.assertTrue(report["gates"][GATE_CONTEXT_BUDGET]["passed"])

    def test_unknown_health_blocks(self):
        snapshot = healthy_snapshot(**{health_mod.MEM_AVAILABLE_KIB: None})  # probe absent
        self.assertEqual(snapshot["status"], health_mod.STATUS_UNKNOWN)
        report = ready_report(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][GATE_HOST_HEALTH]["reason"], REASON_HEALTH_UNKNOWN)

    def test_elevated_tier_blocks_with_threshold_reason(self):
        # used fraction exactly 0.75 -> ELEVATED at the frozen threshold.
        snapshot = healthy_snapshot(**{health_mod.MEM_TOTAL_KIB: 1_000_000,
                                        health_mod.MEM_AVAILABLE_KIB: 250_000})
        self.assertEqual(snapshot["status"], "OK")
        self.assertEqual(snapshot["tier"], "ELEVATED")
        report = ready_report(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        gate = report["gates"][GATE_HOST_HEALTH]
        self.assertEqual(gate["reason"], REASON_HEALTH_THRESHOLD_BREACH)
        self.assertTrue(any(b["dimension"] == "memory" for b in gate["breaches"]))

    def test_critical_tier_blocks(self):
        snapshot = healthy_snapshot(**{health_mod.MEM_TOTAL_KIB: 1_000_000,
                                        health_mod.MEM_AVAILABLE_KIB: 10_000})
        self.assertEqual(snapshot["tier"], "CRITICAL")
        report = ready_report(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][GATE_HOST_HEALTH]["reason"], REASON_HEALTH_THRESHOLD_BREACH)

    def test_restart_boundary_blocks(self):
        # RESTARTS_ELEVATED_AT == 1: a single restart is already a breach.
        snapshot = healthy_snapshot(**{health_mod.RESTARTS: 1})
        report = ready_report(health_snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][GATE_HOST_HEALTH]["reason"], REASON_HEALTH_THRESHOLD_BREACH)

    def test_missing_health_cannot_be_waived(self):
        report = ready_report(health_snapshot=None, waiver={"reason": "urgent release"})
        self.assertFalse(report["ready"])
        self.assertEqual(report["decision"]["status"], DECISION_BLOCKED)
        self.assertEqual(report["waiver"]["accepted"], False)
        self.assertEqual(report["waiver"]["reason"], REASON_WAIVER_REFUSED)

    def test_inventory_still_records_both_evidences_when_blocked(self):
        report = ready_report(health_snapshot=None)
        for record in report["inventory"]["files"]:
            evidence = record["evidence"]
            self.assertEqual(evidence["base_sha"], BASE_SHA)
            self.assertIn("context_budget", evidence)
            self.assertIn("host_health", evidence)
            self.assertIsNone(evidence["host_health"]["evidence_sha256"])

    def test_both_missing_blocks_both_gates(self):
        report = ready_report(context_report=None, health_snapshot=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH])
        self.assertEqual(report["gates"][GATE_CONTEXT_BUDGET]["reason"], REASON_MISSING_CONTEXT)
        self.assertEqual(report["gates"][GATE_HOST_HEALTH]["reason"], REASON_MISSING_HEALTH)


# ---------------------------------------------------------------------------
# Negative acceptance: over-budget context evidence is rejected, never waived.
# ---------------------------------------------------------------------------
class TestOverBudgetRejected(unittest.TestCase):
    def test_over_budget_status_blocks(self):
        report = ready_report(context_report=over_budget_report())
        self.assertFalse(report["ready"])
        self.assertEqual(report["decision"]["status"], DECISION_BLOCKED)
        self.assertEqual(report["blocking_gates"], [GATE_CONTEXT_BUDGET])
        gate = report["gates"][GATE_CONTEXT_BUDGET]
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["reason"], REASON_CONTEXT_OVER_BUDGET)
        self.assertEqual(gate["frontier_size"], 0)

    def test_over_budget_health_gate_stays_independent(self):
        report = ready_report(context_report=over_budget_report())
        self.assertTrue(report["gates"][GATE_HOST_HEALTH]["passed"])

    def test_over_budget_cannot_be_waived(self):
        for waiver in ({"reason": "ship it"}, "override", True, 1):
            report = ready_report(context_report=over_budget_report(), waiver=waiver)
            self.assertFalse(report["ready"], f"waiver {waiver!r} must not force readiness")
            self.assertEqual(report["decision"]["status"], DECISION_BLOCKED)
            self.assertEqual(report["waiver"]["accepted"], False)
            self.assertEqual(report["waiver"]["reason"], REASON_WAIVER_REFUSED)
            self.assertEqual(report["waiver"]["requested"], True)
            self.assertEqual(report["gates"][GATE_CONTEXT_BUDGET]["reason"], REASON_CONTEXT_OVER_BUDGET)

    def test_admissible_status_with_empty_frontier_blocks(self):
        report = ready_report(context_report={"status": "ADMISSIBLE", "frontier": []})
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][GATE_CONTEXT_BUDGET]["reason"], REASON_CONTEXT_FRONTIER_EMPTY)

    def test_waiver_on_healthy_run_is_recorded_but_refused(self):
        report = ready_report(waiver={"reason": "formality"})
        self.assertEqual(report["waiver"]["accepted"], False)
        self.assertEqual(report["waiver"]["reason"], REASON_WAIVER_REFUSED)

    def test_missing_context_blocks(self):
        report = ready_report(context_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][GATE_CONTEXT_BUDGET]["reason"], REASON_MISSING_CONTEXT)


# ---------------------------------------------------------------------------
# Base revision binding (same base revision for context + health evidence).
# ---------------------------------------------------------------------------
class TestBaseRevisionBinding(unittest.TestCase):
    def test_valid_base_sha_accepted(self):
        report = ready_report()
        self.assertEqual(report["base_sha"], BASE_SHA)
        self.assertEqual(report["decision"]["base_sha"], BASE_SHA)

    def test_invalid_base_sha_refused(self):
        for bad in ("", "short", "6B9FA7BF04D6121A093A9F0106E4EBE4ADCC097F",
                    "6b9fa7bf04d6121a093a9f0106e4ebe4adcc097", "not-a-sha"):
            with self.assertRaises(GateInputError) as ctx:
                ready_report(base_sha=bad)
            self.assertEqual(ctx.exception.reason, ERROR_INVALID_BASE_SHA)

    def test_stale_context_base_refused(self):
        stale = dict(context_report())
        stale["base_sha"] = OTHER_BASE_SHA
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report=stale)
        self.assertEqual(ctx.exception.reason, ERROR_EVIDENCE_BASE_MISMATCH)

    def test_stale_health_base_refused(self):
        stale = dict(healthy_snapshot())
        stale["base_sha"] = OTHER_BASE_SHA
        with self.assertRaises(GateInputError) as ctx:
            ready_report(health_snapshot=stale)
        self.assertEqual(ctx.exception.reason, ERROR_EVIDENCE_BASE_MISMATCH)

    def test_matching_evidence_base_accepted(self):
        ctx = dict(context_report())
        ctx["base_sha"] = BASE_SHA
        health = dict(healthy_snapshot())
        health["base_sha"] = BASE_SHA
        report = ready_report(context_report=ctx, health_snapshot=health)
        self.assertTrue(report["ready"])

    def test_non_string_evidence_base_refused(self):
        stale = dict(context_report())
        stale["base_sha"] = 123
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report=stale)
        self.assertEqual(ctx.exception.reason, ERROR_EVIDENCE_BASE_MISMATCH)


# ---------------------------------------------------------------------------
# Adversarial / structural refusals.
# ---------------------------------------------------------------------------
class TestAdversarialRefusals(unittest.TestCase):
    def test_context_report_not_a_mapping_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report=["not", "a", "mapping"])
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_CONTEXT)

    def test_context_status_not_a_string_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report={"status": 7, "frontier": []})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_CONTEXT)

    def test_context_frontier_not_a_list_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report={"status": "ADMISSIBLE", "frontier": "x"})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_CONTEXT)

    def test_context_frontier_sha_not_a_string_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(context_report={"status": "ADMISSIBLE",
                                         "frontier": [{"config_id": "a"}],
                                         "frontier_sha256": 42})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_CONTEXT)

    def test_health_snapshot_not_a_mapping_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(health_snapshot="healthy")
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_HEALTH)

    def test_health_status_not_a_string_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(health_snapshot={"status": None, "tier": None})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_HEALTH)

    def test_health_tier_not_a_string_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(health_snapshot={"status": "OK", "tier": 3})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_HEALTH)

    def test_health_snapshot_sha_not_a_string_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            ready_report(health_snapshot={"status": "OK", "tier": "NOMINAL", "snapshot_sha256": 5})
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_HEALTH)

    def test_manifest_not_a_mapping_refused(self):
        with self.assertRaises(GateInputError) as ctx:
            evaluate_release_gate(["nope"], base_sha=BASE_SHA,
                                   context_report=context_report(),
                                   health_snapshot=healthy_snapshot())
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_MANIFEST)

    def test_inventory_duplicate_path_refused(self):
        bad = manifest(files=[("dup/file.py", b"one", "package-contained"),
                               ("dup/file.py", b"two", "package-contained")])
        with self.assertRaises(ri.InventoryError):
            evaluate_release_gate(bad, base_sha=BASE_SHA,
                                  context_report=context_report(),
                                  health_snapshot=healthy_snapshot())

    def test_inventory_bad_digest_refused(self):
        bad = manifest()
        bad["files"][0]["sha256"] = "zz"
        with self.assertRaises(ri.InventoryError) as ctx:
            evaluate_release_gate(bad, base_sha=BASE_SHA,
                                  context_report=context_report(),
                                  health_snapshot=healthy_snapshot())
        self.assertEqual(ctx.exception.reason, "INCONSISTENT_DIGEST")

    def test_unrepresentable_evidence_fails_closed(self):
        poisoned = dict(context_report())
        poisoned["extra"] = {1, 2}  # not JSON-representable
        with self.assertRaises(TypeError):
            ready_report(context_report=poisoned)

    def test_blocked_report_hash_is_still_exact(self):
        report = ready_report(health_snapshot=None, context_report=over_budget_report())
        self.assertEqual(gate_hash(report), report["gate_sha256"])
        self.assertEqual(export_json(report), ri.canonical(report))

    def test_path_traversal_manifest_refused(self):
        bad = {"source_version": "v27-dev",
               "files": [{"path": "../escape.py", "sha256": "ab" * 32,
                          "size": 1, "containment": "package-contained"}]}
        with self.assertRaises(ri.InventoryError):
            evaluate_release_gate(bad, base_sha=BASE_SHA,
                                  context_report=context_report(),
                                  health_snapshot=healthy_snapshot())


if __name__ == "__main__":  # pragma: no cover - direct execution path
    unittest.main()
