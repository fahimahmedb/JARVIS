"""Unittests for v27_context_health_judgment_release_gate (M01 DEV candidate).

The fixtures are built with the REAL producer modules found in the repository
(``v27_context_budget_frontier``, ``v27_host_health_telemetry`` and
``candidate_next/m02/v28_w7_judgment_gate``), so the gate is exercised against
the interfaces it will actually consume, not hand-guessed payloads.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import socket
import subprocess
import sys
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_M02_DIR = str(pathlib.Path(__file__).resolve().parents[1] / "m02")
if _M02_DIR not in sys.path:
    sys.path.insert(0, _M02_DIR)

import release_inventory as ri
import v27_context_budget_frontier as frontier_mod
import v27_context_health_judgment_release_gate as gate
import v27_host_health_telemetry as health_mod
import v27_m01_context_health_release_readiness as readiness_mod
import v27_systemd_dropin_guard as guard_mod
import v28_w7_judgment_gate as judgment_mod

BASE_SHA = "527acf6262726463641c7149b698bf893e519408"
OTHER_BASE_SHA = "29e736fafd164581df6dbc023291eb300acc0934"
SOURCE_SHA = "ab" * 32
NOW = 1_000.0


def make_frontier_report(samples=None, ceilings=None):
    if samples is None:
        samples = [{
            "config_id": "ctx-8k",
            "context_tokens": 8192,
            "quality_score": 0.9,
            "peak_ram_mib": 1024.0,
            "latency_ms": 120.0,
        }]
    return frontier_mod.evaluate_frontier(samples, ceilings)


def nominal_readings(**overrides):
    readings = {
        "mem_total_kib": 12_211_460,
        "mem_available_kib": 8_000_000,
        "load1": 0.4,
        "load5": 0.3,
        "load15": 0.2,
        "cpu_count": 2,
        "disk_free_bytes": 40_000_000_000,
        "disk_total_bytes": 50_000_000_000,
        "cgroup_mem_usage_bytes": 200_000_000,
        "cgroup_mem_limit_bytes": 1_000_000_000,
        "restarts": 0,
    }
    readings.update(overrides)
    return readings


def make_health_snapshot(readings=None, *, now=NOW, source="unit-test"):
    return health_mod.build_snapshot(nominal_readings(**(readings or {})), now=now, source=source)


def make_stale_health_snapshot(*, now=NOW):
    readings = nominal_readings()
    readings["load1"] = {"value": 0.4, "observed_at": now - 3600.0}  # >> stale_after 60 s
    return health_mod.build_snapshot(readings, now=now, source="unit-test")


def make_graph(base_sha=BASE_SHA, claims=None, pins=None):
    if claims is None:
        claims = [{
            "id": "claim-1",
            "text": "Release candidate passes the declared checks",
            "evidence": [{"source": "src/core.py", "locator": "line:42", "sha256": SOURCE_SHA}],
        }]
    if pins is None:
        pins = [{"source": "src/core.py", "project": "JARVIS", "base_sha": base_sha, "sha256": SOURCE_SHA}]
    envelope = {
        "schema": judgment_mod.INPUT_SCHEMA,
        "project": "JARVIS",
        "base_sha": base_sha,
        "claims": claims,
        "pins": pins,
    }
    return judgment_mod.build_claim_provenance_graph(envelope)


def nominal_report(**kwargs):
    kwargs.setdefault("frontier", make_frontier_report())
    kwargs.setdefault("health", make_health_snapshot())
    kwargs.setdefault("graph", make_graph())
    return gate.assess_judgment_release_readiness(
        kwargs["frontier"], kwargs["health"], kwargs["graph"], base_sha=kwargs.pop("base_sha", BASE_SHA),
    )


GUARD_CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
GUARD_BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
ARTIFACT_BYTES = b"artifact-a\n"


def make_guard_payload(text=GUARD_CLEAN_UNIT):
    """Real v27_systemd_dropin_guard payload (content analysis, no systemctl)."""
    return guard_mod.analyze_unit_content(
        [("fixture.service", text)], name="fixture.service",
    ).to_payload()


def make_manifest():
    return {
        "source_version": "2026.12.26",
        "files": [{
            "path": "bin/a.py",
            "sha256": ri.digest(ARTIFACT_BYTES),
            "size": len(ARTIFACT_BYTES),
            "containment": ri.CONTAINMENT_PACKAGE,
        }],
    }


def composed_report(frontier=None, health=None, graph=None, manifest=None, guard_report=None):
    """assess_judgment_release_readiness with the REAL readiness composer wired."""
    return gate.assess_judgment_release_readiness(
        make_frontier_report() if frontier is None else frontier,
        make_health_snapshot() if health is None else health,
        make_graph() if graph is None else graph,
        base_sha=BASE_SHA,
        manifest=make_manifest() if manifest is None else manifest,
        guard_report=make_guard_payload() if guard_report is None else guard_report,
    )


class NominalCompositionTests(unittest.TestCase):
    def test_all_evidence_passes_and_ready_is_true(self):
        report = nominal_report()
        self.assertTrue(report["ready"])
        self.assertIs(gate.is_release_ready(report), True)
        self.assertEqual(report["blocking_gates"], [])
        for name in gate.GATES:
            self.assertTrue(report["gates"][name]["passed"], name)

    def test_decision_reason_records_pass(self):
        report = nominal_report()
        self.assertTrue(report["decision_reason"].startswith(gate.REASON_ALL_GATES_PASS))

    def test_decision_reason_records_every_blocker(self):
        report = gate.assess_judgment_release_readiness(None, None, None, base_sha=BASE_SHA)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], list(gate.GATES))
        self.assertIn("context_budget=MISSING_BUDGET_EVIDENCE", report["decision_reason"])
        self.assertIn("host_health=MISSING_HEALTH_EVIDENCE", report["decision_reason"])
        self.assertIn("judgment=MISSING_JUDGMENT_EVIDENCE", report["decision_reason"])

    def test_report_binds_frontier_and_health_digests_verbatim(self):
        frontier = make_frontier_report()
        health = make_health_snapshot()
        report = nominal_report(frontier=frontier, health=health)
        self.assertEqual(report["gates"]["context_budget"]["frontier_sha256"], frontier["frontier_sha256"])
        self.assertEqual(report["gates"]["context_budget"]["frontier_size"], 1)
        self.assertEqual(report["gates"]["host_health"]["snapshot_sha256"], health["snapshot_sha256"])
        self.assertEqual(report["gates"]["host_health"]["tier"], health_mod.TIER_NOMINAL)

    def test_report_binds_judgment_graph_digest(self):
        graph = make_graph()
        report = nominal_report(graph=graph)
        self.assertEqual(report["gates"]["judgment"]["graph_sha256"], graph["graph_sha256"])
        self.assertEqual(report["gates"]["judgment"]["decision"], judgment_mod.COMPLETE)
        self.assertEqual(report["gates"]["judgment"]["base_sha"], BASE_SHA)

    def test_report_is_deterministic_across_rebuilds(self):
        first = gate.export_json(nominal_report())
        second = gate.export_json(nominal_report())
        self.assertEqual(first, second)

    def test_gate_sha256_reproducible_and_sensitive(self):
        report = nominal_report()
        self.assertEqual(report["gate_sha256"], gate.gate_hash(report))
        degraded = nominal_report()  # identical fresh evidence
        self.assertEqual(report["gate_sha256"], degraded["gate_sha256"])
        stale = nominal_report(graph=make_graph(claims=[]))
        self.assertNotEqual(report["gate_sha256"], stale["gate_sha256"])

    def test_report_is_canonical_json_roundtrip(self):
        report = nominal_report()
        exported = gate.export_json(report)
        self.assertEqual(json.loads(exported), json.loads(gate.export_json(json.loads(exported))))

    def test_inputs_are_never_mutated(self):
        frontier = make_frontier_report()
        health = make_health_snapshot()
        graph = make_graph()
        frozen = copy.deepcopy({"f": frontier, "h": health, "g": graph})
        gate.assess_judgment_release_readiness(frontier, health, graph, base_sha=BASE_SHA)
        self.assertEqual(frozen["f"], frontier)
        self.assertEqual(frozen["h"], health)
        self.assertEqual(frozen["g"], graph)

    def test_report_records_module_versions_matching_real_producers(self):
        report = nominal_report()
        versions = report["module_versions"]
        self.assertEqual(versions["gate"]["module"], gate.MODULE)
        self.assertEqual(versions["gate"]["version"], gate.MODULE_VERSION)
        consumed = versions["consumed"]
        self.assertEqual(consumed["v27_context_budget_frontier"]["expected_schema"], frontier_mod.SCHEMA)
        self.assertEqual(consumed["v27_host_health_telemetry"]["expected_schema"], health_mod.SCHEMA)
        self.assertEqual(consumed["v28_w7_judgment_gate"]["expected_schema"], judgment_mod.GRAPH_SCHEMA)
        self.assertEqual(consumed["v27_context_budget_frontier"]["observed_schema"], frontier_mod.SCHEMA)
        self.assertEqual(consumed["v27_host_health_telemetry"]["observed_schema"], health_mod.SCHEMA)
        self.assertEqual(consumed["v28_w7_judgment_gate"]["observed_schema"], judgment_mod.GRAPH_SCHEMA)
        self.assertEqual(gate.DEPENDENCY_SCHEMAS["v27_context_budget_frontier"], frontier_mod.SCHEMA)
        self.assertEqual(gate.DEPENDENCY_SCHEMAS["v27_host_health_telemetry"], health_mod.SCHEMA)
        self.assertEqual(gate.DEPENDENCY_SCHEMAS["v28_w7_judgment_gate"], judgment_mod.GRAPH_SCHEMA)

    def test_missing_evidence_records_null_observed_schema(self):
        report = gate.assess_judgment_release_readiness(None, None, None, base_sha=BASE_SHA)
        for entry in report["module_versions"]["consumed"].values():
            self.assertIsNone(entry["observed_schema"])

    def test_report_declares_no_external_effects(self):
        report = nominal_report()
        self.assertEqual(report["external_effects"], "NONE")
        self.assertIs(report["judgment_override_allowed"], False)


class MissingEvidenceFailClosedTests(unittest.TestCase):
    def test_missing_budget_evidence_blocks(self):
        report = nominal_report(frontier=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["context_budget"])
        self.assertEqual(report["gates"]["context_budget"]["reason"], gate.REASON_MISSING_BUDGET_EVIDENCE)

    def test_missing_health_evidence_blocks(self):
        report = nominal_report(health=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["host_health"])
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_MISSING_HEALTH_EVIDENCE)

    def test_missing_judgment_evidence_blocks(self):
        report = nominal_report(graph=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["judgment"])
        self.assertEqual(report["gates"]["judgment"]["reason"], gate.REASON_MISSING_JUDGMENT_EVIDENCE)

    def test_all_missing_evidence_blocks_every_gate(self):
        report = gate.assess_judgment_release_readiness(None, None, None, base_sha=BASE_SHA)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], list(gate.GATES))


class HealthDegradationTests(unittest.TestCase):
    def test_stale_probe_is_marked_stale_by_producer(self):
        snapshot = make_stale_health_snapshot()
        self.assertEqual(snapshot["status"], health_mod.STATUS_UNKNOWN)
        self.assertIn(health_mod.REASON_STALE_PROBE,
                      [entry["reason"] for entry in snapshot["unknown_reasons"]])

    def test_judgment_gate_cannot_override_stale_health(self):
        report = nominal_report(health=make_stale_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertTrue(report["gates"]["judgment"]["passed"])  # judgment passes...
        self.assertEqual(report["blocking_gates"], ["host_health"])  # ...health still blocks
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_STALE)
        self.assertIn("load1", report["gates"]["host_health"]["stale_probes"])
        self.assertIs(report["judgment_override_allowed"], False)

    def test_elevated_health_blocks_with_breach_binding(self):
        snapshot = make_health_snapshot(readings={"load1": 3.0})  # 3.0/2 CPUs = 1.5 ELEVATED
        self.assertEqual(snapshot["tier"], health_mod.TIER_ELEVATED)
        report = nominal_report(health=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertTrue(report["gates"]["judgment"]["passed"])
        dimensions = [breach["dimension"] for breach in report["gates"]["host_health"]["breaches"]]
        self.assertEqual(dimensions, ["load"])

    def test_critical_health_blocks(self):
        snapshot = make_health_snapshot(readings={"load1": 5.0})  # 2.5 per CPU -> CRITICAL
        self.assertEqual(snapshot["tier"], health_mod.TIER_CRITICAL)
        report = nominal_report(health=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["host_health"]["tier"], health_mod.TIER_CRITICAL)
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_THRESHOLD_BREACH)

    def test_missing_probe_makes_health_unknown_and_blocks(self):
        snapshot = health_mod.build_snapshot(
            {"mem_total_kib": 12_211_460},  # one probe only -> ten MISSING_PROBE
            now=NOW, source="unit-test",
        )
        report = nominal_report(health=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_UNKNOWN)

    def test_boundary_elevated_threshold_inclusive_blocks(self):
        # used fraction exactly 0.75 == MEMORY_ELEVATED_AT -> ELEVATED, blocks.
        snapshot = make_health_snapshot(readings={"mem_total_kib": 1_000_000, "mem_available_kib": 250_000})
        self.assertEqual(snapshot["tier"], health_mod.TIER_ELEVATED)
        report = nominal_report(health=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_THRESHOLD_BREACH)

    def test_boundary_just_below_elevated_threshold_passes(self):
        snapshot = make_health_snapshot(readings={"mem_total_kib": 1_000_000, "mem_available_kib": 250_001})
        self.assertEqual(snapshot["tier"], health_mod.TIER_NOMINAL)
        report = nominal_report(health=snapshot)
        self.assertTrue(report["ready"])

    def test_ok_status_without_nominal_tier_is_not_a_heartbeat(self):
        snapshot = make_health_snapshot()
        forged = {**snapshot, "tier": None}
        # Keep the digest binding coherent so the structural layer accepts the
        # mapping and the gate logic (not tamper detection) must refuse it.
        forged["snapshot_sha256"] = health_mod.snapshot_hash(forged)
        report = nominal_report(health=forged)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["host_health"]["reason"], gate.REASON_HEALTH_UNKNOWN)


class BudgetDegradationTests(unittest.TestCase):
    def test_no_admissible_point_blocks(self):
        samples = [{
            "config_id": "ctx-huge",
            "context_tokens": 131072,
            "quality_score": 0.95,
            "peak_ram_mib": 20_000.0,  # above the Oracle ARM ceiling
            "latency_ms": 80.0,
        }]
        report_f = make_frontier_report(samples=samples)
        self.assertEqual(report_f["status"], frontier_mod.STATUS_NO_ADMISSIBLE_POINT)
        report = nominal_report(frontier=report_f)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["context_budget"])
        self.assertEqual(report["gates"]["context_budget"]["reason"], gate.REASON_FRONTIER_NOT_ADMISSIBLE)

    def test_admissible_status_with_empty_frontier_blocks(self):
        # Digest-coherent hollow report (real ceilings, empty frontier, digest
        # recomputed exactly as the producer would): the structural layer must
        # accept it and the gate logic -- not tamper detection -- must refuse.
        ceilings = make_frontier_report()["ceilings"]
        hollow = {
            "schema": frontier_mod.SCHEMA,
            "status": frontier_mod.STATUS_ADMISSIBLE,
            "ceilings": ceilings,
            "frontier": [],
        }
        hollow["frontier_sha256"] = frontier_mod.digest(
            frontier_mod.canonical({
                "schema": frontier_mod.SCHEMA, "ceilings": ceilings, "frontier": [],
            }).encode("utf-8"),
        )
        report = nominal_report(frontier=hollow)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["context_budget"]["reason"], gate.REASON_FRONTIER_EMPTY)


class JudgmentDegradationTests(unittest.TestCase):
    def test_partial_provenance_blocks(self):
        claims = [
            {"id": "claim-attested", "text": "Backed claim",
             "evidence": [{"source": "src/core.py", "locator": "line:1", "sha256": SOURCE_SHA}]},
            {"id": "claim-bare", "text": "Unevidenced claim", "evidence": []},
        ]
        graph = make_graph(claims=claims)
        self.assertEqual(graph["decision"], judgment_mod.PARTIAL)
        report = nominal_report(graph=graph)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["judgment"])
        self.assertEqual(report["gates"]["judgment"]["reason"], gate.REASON_JUDGMENT_INCOMPLETE)

    def test_empty_claims_unknown_decision_blocks(self):
        graph = make_graph(claims=[])
        self.assertEqual(graph["decision"], judgment_mod.UNKNOWN)
        report = nominal_report(graph=graph)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["judgment"]["reason"], gate.REASON_JUDGMENT_INCOMPLETE)

    def test_graph_pinned_to_other_base_sha_blocks(self):
        graph = make_graph(base_sha=OTHER_BASE_SHA)
        report = nominal_report(graph=graph)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"]["judgment"]["reason"], gate.REASON_JUDGMENT_STALE_BASE)
        self.assertEqual(report["gates"]["judgment"]["base_sha"], OTHER_BASE_SHA)

    def test_judgment_cannot_compensate_any_other_blocker(self):
        # Judgment is COMPLETE while both other evidences are absent.
        report = gate.assess_judgment_release_readiness(None, None, make_graph(), base_sha=BASE_SHA)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], ["context_budget", "host_health"])
        self.assertTrue(report["gates"]["judgment"]["passed"])


class StructuralRefusalTests(unittest.TestCase):
    def assert_refused(self, reason, **kwargs):
        with self.assertRaises(gate.JudgmentGateInputError) as ctx:
            nominal_report(**kwargs)
        self.assertEqual(ctx.exception.reason, reason)

    def test_non_mapping_evidence_refused(self):
        self.assert_refused(gate.ERROR_INVALID_FRONTIER, frontier=42)
        self.assert_refused(gate.ERROR_INVALID_HEALTH, health="snapshot")
        self.assert_refused(gate.ERROR_INVALID_JUDGMENT, graph=[{"schema": gate.JUDGMENT_GRAPH_SCHEMA}])

    def test_foreign_schemas_refused(self):
        self.assert_refused(gate.ERROR_INVALID_FRONTIER, frontier={**make_frontier_report(), "schema": "other/0"})
        self.assert_refused(gate.ERROR_INVALID_HEALTH, health={**make_health_snapshot(), "schema": "other/0"})
        self.assert_refused(gate.ERROR_INVALID_JUDGMENT, graph={**make_graph(), "schema": "other/0"})

    def test_invalid_release_base_sha_refused(self):
        with self.assertRaises(gate.JudgmentGateInputError) as ctx:
            nominal_report(base_sha="527acf62")
        self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_BASE_SHA)
        with self.assertRaises(gate.JudgmentGateInputError) as ctx:
            nominal_report(base_sha=None)
        self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_BASE_SHA)

    def test_health_snapshot_without_digest_refused(self):
        snapshot = {k: v for k, v in make_health_snapshot().items() if k != "snapshot_sha256"}
        self.assert_refused(gate.ERROR_INVALID_HEALTH, health=snapshot)

    def test_tampered_graph_digest_refused(self):
        graph = make_graph()
        tampered = {**graph, "claims": [{**graph["claims"][0], "text": "silently rewritten claim"}]}
        # graph_sha256 still binds the ORIGINAL body: digest mismatch.
        self.assert_refused(gate.ERROR_JUDGMENT_DIGEST_MISMATCH, graph=tampered)

    def test_tampered_frontier_ceilings_refused(self):
        report_f = make_frontier_report()
        ceilings = {**report_f["ceilings"]}
        key = next(name for name in sorted(ceilings) if isinstance(ceilings[name], (int, float)))
        ceilings[key] = ceilings[key] + 1_000_000.0  # raise a ceiling after the fact
        tampered = {**report_f, "ceilings": ceilings}
        # frontier_sha256 still binds the ORIGINAL ceilings: digest mismatch.
        self.assert_refused(gate.ERROR_FRONTIER_DIGEST_MISMATCH, frontier=tampered)

    def test_tampered_health_factor_refused(self):
        snapshot = make_health_snapshot()
        factors = [dict(factor) for factor in snapshot["factors"]]
        factors[0]["value"] = factors[0]["value"] + 1.0  # rewrite one reading
        tampered = {**snapshot, "factors": factors}
        # snapshot_sha256 still binds the ORIGINAL payload: digest mismatch.
        self.assert_refused(gate.ERROR_HEALTH_DIGEST_MISMATCH, health=tampered)

    def test_graph_without_digest_refused(self):
        graph = {k: v for k, v in make_graph().items() if k != "graph_sha256"}
        self.assert_refused(gate.ERROR_INVALID_JUDGMENT, graph=graph)

    def test_fabricated_truth_status_refused(self):
        self.assert_refused(gate.ERROR_JUDGMENT_TRUTH_FABRICATED, graph={**make_graph(), "truth_status": "ATTESTED"})

    def test_fabricated_authority_grant_refused(self):
        self.assert_refused(gate.ERROR_JUDGMENT_AUTHORITY_FABRICATED, graph={**make_graph(), "authority_granted": True})

    def test_unknown_decision_literal_refused(self):
        self.assert_refused(gate.ERROR_INVALID_JUDGMENT, graph={**make_graph(), "decision": "BLESSED"})

    def test_missing_structural_lists_refused(self):
        self.assert_refused(gate.ERROR_INVALID_FRONTIER,
                            frontier={"schema": frontier_mod.SCHEMA, "status": "ADMISSIBLE"})
        snapshot = make_health_snapshot()
        self.assert_refused(gate.ERROR_INVALID_HEALTH,
                            health={k: v for k, v in snapshot.items() if k != "unknown_reasons"})
        graph = make_graph()
        self.assert_refused(gate.ERROR_INVALID_JUDGMENT,
                            graph={k: v for k, v in graph.items() if k != "unknowns"})


class ComposerWiringTests(unittest.TestCase):
    """A supplied manifest joins the REAL readiness-composer verdict as a gate."""

    def test_unwired_without_manifest(self):
        report = nominal_report()
        self.assertIs(report["release_readiness"]["wired"], False)
        self.assertIsNone(report["release_readiness"]["readiness_sha256"])
        self.assertIsNone(report["release_readiness"]["composer_ready"])
        self.assertNotIn(gate.COMPOSER_GATE, report["gates"])
        self.assertEqual(report["blocking_gates"], [])
        self.assertIsNone(
            report["module_versions"]["consumed"]["v27_m01_context_health_release_readiness"]["observed_schema"],
        )

    def test_composer_ready_with_manifest_clean_guard_and_healthy_evidence(self):
        report = composed_report()
        self.assertTrue(report["ready"])
        self.assertIs(report["release_readiness"]["wired"], True)
        self.assertIs(report["release_readiness"]["composer_ready"], True)
        self.assertEqual(report["release_readiness"]["composer_blocking_gates"], [])
        self.assertTrue(report["gates"][gate.COMPOSER_GATE]["passed"])
        self.assertEqual(set(report["gates"]), set(gate.GATES) | {gate.COMPOSER_GATE})
        self.assertEqual(
            report["module_versions"]["consumed"]["v27_m01_context_health_release_readiness"]["observed_schema"],
            gate.READINESS_SCHEMA,
        )

    def test_report_binds_real_composer_hashes(self):
        frontier = make_frontier_report()
        health = make_health_snapshot()
        graph = make_graph()
        manifest = make_manifest()
        guard = make_guard_payload()
        report = gate.assess_judgment_release_readiness(
            frontier, health, graph, base_sha=BASE_SHA, manifest=manifest, guard_report=guard,
        )
        direct = readiness_mod.assess_release_readiness(
            manifest, frontier_report=frontier, health_snapshot=health, guard_report=guard,
        )
        self.assertEqual(report["release_readiness"]["readiness_sha256"], direct["readiness_sha256"])
        self.assertEqual(
            report["gates"][gate.COMPOSER_GATE]["inventory_sha256"],
            direct["inventory"]["inventory_sha256"],
        )

    def test_guard_drift_blocks_composer_despite_every_judgment_gate_passing(self):
        guard = make_guard_payload(GUARD_BLOCK_UNIT)
        self.assertEqual(guard["verdict"], guard_mod.VERDICT_BLOCK)
        report = composed_report(guard_report=guard)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.COMPOSER_GATE])
        self.assertEqual(report["gates"][gate.COMPOSER_GATE]["reason"], gate.REASON_READINESS_COMPOSER_BLOCKED)
        for name in gate.GATES:  # the three judgment gates all pass...
            self.assertTrue(report["gates"][name]["passed"], name)
        self.assertIn("dropin_guard", report["release_readiness"]["composer_blocking_gates"])
        self.assertIn("release_readiness=READINESS_COMPOSER_BLOCKED", report["decision_reason"])
        self.assertIs(report["judgment_override_allowed"], False)

    def test_missing_guard_evidence_blocks_composer(self):
        report = gate.assess_judgment_release_readiness(
            make_frontier_report(), make_health_snapshot(), make_graph(),
            base_sha=BASE_SHA, manifest=make_manifest(),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.COMPOSER_GATE])
        self.assertIn("dropin_guard", report["release_readiness"]["composer_blocking_gates"])

    def test_degraded_health_blocks_health_gate_and_composer_together(self):
        report = composed_report(health=make_stale_health_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_HOST_HEALTH, gate.COMPOSER_GATE])
        self.assertTrue(report["gates"]["judgment"]["passed"])  # judgment cannot compensate
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"], gate.REASON_HEALTH_STALE)

    def test_malformed_manifest_refusal_propagates_unchanged(self):
        with self.assertRaises(readiness_mod.ReadinessInputError) as ctx:
            composed_report(manifest=42)
        self.assertEqual(ctx.exception.reason, readiness_mod.ERROR_INVALID_MANIFEST)

    def test_inventory_error_propagates_unchanged(self):
        bad = {"source_version": "2026.12.26", "files": [
            {"path": "bin/a.py", "sha256": "not-hex", "size": 1, "containment": ri.CONTAINMENT_PACKAGE},
        ]}
        with self.assertRaises(ri.InventoryError):
            composed_report(manifest=bad)

    def test_composer_wiring_is_deterministic(self):
        first = gate.export_json(composed_report())
        second = gate.export_json(composed_report())
        self.assertEqual(first, second)
        drifted = gate.export_json(composed_report(guard_report=make_guard_payload(GUARD_BLOCK_UNIT)))
        self.assertNotEqual(first, drifted)


class NoExternalEffectTests(unittest.TestCase):
    def _arm_tripwires(self):
        tripwires = (
            "builtins.open",
            "os.open",
            "os.remove",
            "os.rename",
            "os.makedirs",
            "socket.socket",
            "subprocess.Popen",
            "urllib.request.urlopen",
        )
        for target in tripwires:
            patcher = mock.patch(target, side_effect=AssertionError(f"external effect during evaluation: {target}"))
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_evaluation_performs_no_io_and_no_external_calls(self):
        frontier = make_frontier_report()
        health = make_health_snapshot()
        graph = make_graph()
        self._arm_tripwires()
        report = gate.assess_judgment_release_readiness(frontier, health, graph, base_sha=BASE_SHA)
        self.assertTrue(report["ready"])
        gate.export_json(report)

    def test_composer_wiring_performs_no_io_and_no_external_calls(self):
        # Fixtures built BEFORE the tripwires: the evaluation itself (including
        # the composed release_inventory path) must then be pure.
        frontier = make_frontier_report()
        health = make_health_snapshot()
        graph = make_graph()
        manifest = make_manifest()
        guard = make_guard_payload()
        self._arm_tripwires()
        report = gate.assess_judgment_release_readiness(
            frontier, health, graph, base_sha=BASE_SHA, manifest=manifest, guard_report=guard,
        )
        self.assertTrue(report["ready"])
        self.assertIs(report["release_readiness"]["wired"], True)
        gate.export_json(report)


if __name__ == "__main__":
    unittest.main()
