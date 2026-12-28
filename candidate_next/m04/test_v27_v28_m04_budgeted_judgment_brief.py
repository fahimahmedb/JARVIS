"""Tests for the budgeted judgment-gated multitool brief pipeline (DEV candidate).

Covers V27-AI-M04-V28-M04-BUDGETED-JUDGMENT:
  * nominal   -- composes M04 grounded brief, M02 provenance judgment gate,
                 M01 context budget frontier and M04 tool broker with
                 deterministic in-memory fixtures; budget is evaluated before
                 broker dispatch and the judgment decision is recorded.
  * negative  -- missing/stale source freshness fails closed without emitting a
                 brief; judgment ABSTAIN or exhausted budget frontier rejects
                 tool dispatch; malformed envelopes refuse cleanly.
  * boundary  -- exact freshness max-age/validity boundaries, required context
                 token selection, optional broker and optional ceilings.
  * adversarial -- broker UNKNOWN/REFUSE propagation, hostile shapes, no
                 network or filesystem effect, input immutability.

Run: python3 -m unittest discover -s candidate_next/m04 -p test_v27_v28_m04_budgeted_judgment_brief.py
Scope: local bounded fixtures only, no model call, no tool/network call, no
external effect, zero skipped tests.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import grounded_multitool_brief as gmb  # noqa: E402
import v27_v28_m04_budgeted_judgment_brief as pj  # noqa: E402
import v28_w1_tool_broker as broker  # noqa: E402
import v28_w7_judgment_gate as gate  # noqa: E402
import v27_context_budget_frontier as frontier  # noqa: E402

NOW = 1766100000
MAX_AGE = 3600
PROJECT = "JARVIS"
BASE_SHA = "9187b4693b97c2dd921e7cfee92d95c3524cc757"
SOURCE_SHA = "a" * 64
PUBLIC_IP = "93.184.216.34"


def sha(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Fixture builders reusing real target interfaces
# ---------------------------------------------------------------------------


def brief_request(minimum: int = 1, all_topics: bool = False) -> dict:
    return {
        "schema": gmb.REQUEST,
        "mission": "mission-demo",
        "topics": [
            {"topic": "deploy", "question": "Quel etat de deploiement ?",
             "decision_critical": True},
            {"topic": "cost", "question": "Quel cout mensuel ?",
             "decision_critical": False},
        ],
        "threshold": {
            "min_explicit_sources_per_topic": minimum,
            "all_topics_required": all_topics,
        },
    }


def gmb_claim(topic: str = "deploy", value: str = "stopped") -> dict:
    return {
        "topic": topic,
        "statement": "Le service est arrete.",
        "basis": "EXPLICIT",
        "value": value,
        "status": "ADMITTED",
        "citation": {"path": "run.log", "line": 3, "quote": "Le service est arrete."},
    }


def gmb_source(name: str = "S1", tool: str = "F10",
               claims: list | None = None) -> dict:
    return {
        "source": name,
        "tool": tool,
        "receipt_sha256": sha(name),
        "status": "ADMITTED",
        "claims": list(claims) if claims is not None else [gmb_claim()],
    }


def evidence() -> list:
    return [
        gmb_source("S1", "F10", [gmb_claim("deploy", "stopped")]),
        gmb_source("S3", "F15", [gmb_claim("cost", 1200)]),
    ]


def freshness(over: dict | None = None, sources: dict | None = None) -> dict:
    doc = {
        "reference_time_epoch": NOW,
        "max_age_seconds": MAX_AGE,
        "sources": sources if sources is not None else {
            "S1": {"observed_at_epoch": NOW - 100, "valid_at_epoch": NOW + 600},
            "S3": {"observed_at_epoch": NOW - 100, "valid_at_epoch": NOW + 600},
        },
    }
    doc.update(over or {})
    return doc


def gate_evidence() -> dict:
    return {"source": "docs/a.md", "locator": "L1-L2", "sha256": SOURCE_SHA}


def gate_claim(claim_id: str = "claim:1", with_evidence: bool = True) -> dict:
    return {
        "id": claim_id,
        "text": "A synthetic claim.",
        "evidence": [gate_evidence()] if with_evidence else [],
    }


def gate_pin() -> dict:
    return {
        "source": "docs/a.md",
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "sha256": SOURCE_SHA,
    }


def judgment(claims: list | None = None) -> dict:
    return {
        "schema": gate.INPUT_SCHEMA,
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "claims": [gate_claim()] if claims is None else claims,
        "pins": [gate_pin()],
    }


def partial_judgment() -> dict:
    return judgment([gate_claim("claim:1", True), gate_claim("claim:2", False)])


def unknown_judgment() -> dict:
    return judgment([])


def frontier_samples() -> list:
    return [
        {"config_id": "cfg-64k", "context_tokens": 65536, "quality_score": 0.86,
         "peak_ram_mib": 9900.0, "latency_ms": 5100.0},
        {"config_id": "cfg-32k-slow", "context_tokens": 32768, "quality_score": 0.84,
         "peak_ram_mib": 6200.0, "latency_ms": 3400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.84,
         "peak_ram_mib": 6200.0, "latency_ms": 2950.0},
        {"config_id": "cfg-16k", "context_tokens": 16384, "quality_score": 0.72,
         "peak_ram_mib": 4100.0, "latency_ms": 1520.0},
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.61,
         "peak_ram_mib": 3200.0, "latency_ms": 840.0},
    ]


def disqualified_samples() -> list:
    return [
        {"config_id": "too-big", "context_tokens": 8192, "quality_score": 0.9,
         "peak_ram_mib": 99999.0, "latency_ms": 100.0},
        {"config_id": "no-latency", "context_tokens": 8192, "quality_score": 0.9,
         "peak_ram_mib": 1000.0},
    ]


def broker_policy(over: dict | None = None) -> dict:
    doc = {
        "schema": broker.POLICY,
        "projects": ["jarvis"],
        "revision": 3,
        "issued_at_epoch": NOW - 3600,
        "max_age_seconds": MAX_AGE,
        "schemes": ["https"],
        "tools": ["F07"],
        "allowed_hosts": ["example.org"],
        "blocked_host_suffixes": [".corp.example"],
        "blocked_cidrs": ["192.168.100.0/24"],
        "allowed_ports": [443],
        "allow_ip_literals": False,
    }
    doc.update(over or {})
    doc["manifest_sha256"] = broker.manifest_digest(doc)
    return doc


def broker_call(addresses=(PUBLIC_IP,), receipt: str = "receipt-1",
                observed: int = NOW - 30, call_id: str = "c1") -> dict:
    ev = {"addresses": list(addresses), "receipt_sha256": sha(receipt),
          "observed_at_epoch": observed}
    return {"id": call_id, "tool": "F07",
            "url": "https://example.org/docs/a?x=1", "resolution_evidence": ev}


def broker_envelope(calls: list | None = None,
                    pol_over: dict | None = None,
                    req_over: dict | None = None) -> dict:
    pol = broker_policy(pol_over)
    pin = {"sha256": pol["manifest_sha256"], "revision": pol["revision"],
           "observed_at_epoch": NOW - 60}
    req = {"schema": broker.REQUEST, "project": "jarvis",
           "calls": list(calls) if calls is not None else [broker_call()],
           "pin": pin, "now_epoch": NOW}
    req.update(req_over or {})
    return {"request": req, "policy": pol}


def envelope(**over) -> dict:
    doc = {
        "schema": pj.REQUEST_SCHEMA,
        "brief_request": brief_request(),
        "evidence": evidence(),
        "freshness": freshness(),
        "judgment": judgment(),
        "frontier_samples": frontier_samples(),
        "broker": broker_envelope(),
    }
    doc.update(over)
    return doc


def run(env: dict) -> dict:
    return pj.assess_budgeted_judgment_brief(env)


# ---------------------------------------------------------------------------
# Nominal composition
# ---------------------------------------------------------------------------


class NominalIntegrationTests(unittest.TestCase):
    def test_nominal_end_to_end_emits_brief_and_grants_dispatch(self):
        env = envelope()
        doc = run(env)
        self.assertEqual(doc["schema"], pj.SCHEMA)
        self.assertEqual(doc["source_refs"], ["PRODUCT:F02", "PRODUCT:F05"])
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        self.assertTrue(doc["brief_emitted"])
        self.assertIsNone(doc["refused_reason"])
        self.assertIsNone(doc["refused_detail"])

        # Brief comes verbatim from grounded_multitool_brief.
        self.assertEqual(doc["brief"]["schema"], gmb.OUTPUT)
        self.assertEqual(doc["brief"]["mission"], "mission-demo")
        self.assertEqual(
            doc["brief"], gmb.compile_brief(brief_request(), evidence())
        )

        # Freshness recorded.
        self.assertTrue(doc["freshness"]["ok"])
        self.assertEqual(
            [row["source"] for row in doc["freshness"]["sources"]], ["S1", "S3"]
        )

        # Judgment gate decision recorded from M02 provenance graph.
        jg = doc["judgment_gate"]
        self.assertEqual(jg["decision"], gate.COMPLETE)
        self.assertEqual(jg["outcome"], pj.JUDGMENT_PROCEED)
        self.assertFalse(jg["abstain"])
        self.assertEqual(jg["graph_sha256"], gate.build_claim_provenance_graph(judgment())["graph_sha256"])
        self.assertEqual(jg["attested_claims"], 1)
        self.assertEqual(jg["total_claims"], 1)

        # Budget frontier evaluated from M01 before dispatch.
        bf = doc["budget_frontier"]
        self.assertEqual(bf["status"], frontier.STATUS_ADMISSIBLE)
        self.assertFalse(bf["exhausted"])
        self.assertEqual(bf["frontier_size"], 4)
        self.assertEqual(bf["selected_config_id"], "cfg-64k")
        self.assertEqual(bf["selected_context_tokens"], 65536)
        self.assertEqual(
            bf["frontier_sha256"],
            frontier.evaluate_frontier(frontier_samples())["frontier_sha256"],
        )

        # Broker dispatch granted.
        disp = doc["dispatch"]
        self.assertTrue(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_GRANTED)
        self.assertEqual(disp["broker_decision"], broker.GRANT)
        self.assertEqual(disp["granted_calls"], ["c1"])
        self.assertEqual(disp["refused_calls"], [])
        self.assertEqual(disp["reasons"], [])
        self.assertIsNotNone(disp["envelope_sha256"])
        self.assertEqual(doc["limits"], pj.LIMITS)

    def test_result_digest_and_canonical_export_are_reproducible(self):
        doc = run(envelope())
        self.assertEqual(doc["result_sha256"], pj.result_digest(doc))
        self.assertEqual(pj.export_json(doc), pj.canonical(doc))
        again = run(envelope())
        self.assertEqual(doc, again)
        self.assertEqual(doc["result_sha256"], again["result_sha256"])
        self.assertEqual(json.loads(pj.export_json(doc)), doc)

    def test_input_is_not_mutated(self):
        env = envelope()
        snapshot = copy.deepcopy(env)
        run(env)
        self.assertEqual(env, snapshot)

    def test_aliases_point_to_same_pipeline(self):
        self.assertIs(pj.assess, pj.assess_budgeted_judgment_brief)
        self.assertIs(pj.run_budgeted_judgment_brief, pj.assess_budgeted_judgment_brief)
        self.assertIs(pj.compile_budgeted_judgment_brief, pj.assess_budgeted_judgment_brief)
        self.assertEqual(run(envelope()), pj.assess(envelope()))

    def test_budget_frontier_is_evaluated_before_broker_dispatch(self):
        order = []
        real_frontier = pj.m01_frontier.evaluate_frontier
        real_broker = pj.m04_broker.assess

        def spy_frontier(samples, ceilings=None):
            order.append("frontier")
            return real_frontier(samples, ceilings)

        def spy_broker(env):
            order.append("broker")
            return real_broker(env)

        with mock.patch.object(pj.m01_frontier, "evaluate_frontier", side_effect=spy_frontier), \
                mock.patch.object(pj.m04_broker, "assess", side_effect=spy_broker):
            doc = run(envelope())
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        self.assertEqual(order, ["frontier", "broker"])

    def test_broker_is_never_called_when_gate_or_budget_refuses(self):
        with mock.patch.object(pj.m04_broker, "assess",
                               side_effect=AssertionError("broker must not run")) as spy:
            abstain = run(envelope(judgment=partial_judgment()))
            exhausted = run(envelope(frontier_samples=disqualified_samples()))
        self.assertFalse(abstain["dispatch"]["attempted"])
        self.assertFalse(exhausted["dispatch"]["attempted"])
        self.assertEqual(spy.call_count, 0)

    def test_no_network_or_socket_effect(self):
        with mock.patch.object(socket, "socket",
                               side_effect=AssertionError("no socket allowed")):
            doc = run(envelope())
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)


# ---------------------------------------------------------------------------
# Freshness gates (fail closed, no brief emitted)
# ---------------------------------------------------------------------------


class FreshnessNegativeTests(unittest.TestCase):
    def assert_refused(self, env: dict, reason: str):
        doc = run(env)
        self.assertEqual(doc["status"], pj.STATUS_REFUSED)
        self.assertEqual(doc["refused_reason"], reason)
        self.assertIsNone(doc["brief"])
        self.assertFalse(doc["brief_emitted"])
        self.assertFalse(doc["dispatch"]["attempted"])
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
        self.assertIn(reason, doc["dispatch"]["reasons"])
        self.assertEqual(doc["result_sha256"], pj.result_digest(doc))
        return doc

    def test_missing_freshness_block_refuses_without_brief(self):
        for bad in (None, "x", 5, [], {}):
            with self.subTest(bad=type(bad).__name__):
                self.assert_refused(envelope(freshness=bad), pj.REASON_FRESHNESS_MISSING)

    def test_missing_source_metadata_refuses_without_brief(self):
        table = {"S1": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10}}
        doc = self.assert_refused(
            envelope(freshness=freshness(sources=table)),
            pj.REASON_FRESHNESS_MISSING,
        )
        self.assertIn("S3", doc["refused_detail"])

    def test_unknown_extra_source_metadata_refuses(self):
        table = {
            "S1": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10},
            "S3": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10},
            "UNKNOWN": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10},
        }
        self.assert_refused(envelope(freshness=freshness(sources=table)),
                            pj.REASON_FRESHNESS_MISSING)

    def test_malformed_freshness_shapes_refuse(self):
        good = {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10}
        cases = [
            freshness(over={"extra": 1}),
            freshness(over={"reference_time_epoch": True}),
            freshness(over={"reference_time_epoch": -1}),
            freshness(over={"max_age_seconds": 0}),
            freshness(over={"max_age_seconds": 10 ** 9}),
            freshness(over={"max_age_seconds": True}),
            freshness(sources={"S1": good, "S3": {"observed_at_epoch": NOW - 10}}),
            freshness(sources={"S1": good, "S3": {"observed_at_epoch": True, "valid_at_epoch": NOW + 10}}),
            freshness(sources={"S1": good, "S3": {"observed_at_epoch": -1, "valid_at_epoch": NOW + 10}}),
        ]
        for bad in cases:
            with self.subTest(bad=json.dumps(bad, sort_keys=True)):
                self.assert_refused(envelope(freshness=bad), pj.REASON_FRESHNESS_MISSING)

    def test_stale_future_observation_refuses_without_brief(self):
        table = {
            "S1": {"observed_at_epoch": NOW + 1, "valid_at_epoch": NOW + 600},
            "S3": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 600},
        }
        doc = self.assert_refused(envelope(freshness=freshness(sources=table)),
                                  pj.REASON_FRESHNESS_STALE)
        self.assertIn("FUTURE_OBSERVATION", doc["refused_detail"])

    def test_stale_too_old_observation_refuses_without_brief(self):
        table = {
            "S1": {"observed_at_epoch": NOW - MAX_AGE - 1, "valid_at_epoch": NOW + 600},
            "S3": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 600},
        }
        doc = self.assert_refused(envelope(freshness=freshness(sources=table)),
                                  pj.REASON_FRESHNESS_STALE)
        self.assertIn("OBSERVATION_TOO_OLD", doc["refused_detail"])

    def test_expired_validity_cutoff_refuses_without_brief(self):
        table = {
            "S1": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW - 1},
            "S3": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 600},
        }
        doc = self.assert_refused(envelope(freshness=freshness(sources=table)),
                                  pj.REASON_FRESHNESS_STALE)
        self.assertIn("VALIDITY_CUTOFF_PASSED", doc["refused_detail"])

    def test_exact_boundary_is_fresh(self):
        table = {
            "S1": {"observed_at_epoch": NOW - MAX_AGE, "valid_at_epoch": NOW},
            "S3": {"observed_at_epoch": NOW, "valid_at_epoch": NOW},
        }
        doc = run(envelope(freshness=freshness(sources=table)))
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        self.assertTrue(doc["freshness"]["ok"])

    def test_check_source_freshness_direct_reports_sorted_sources(self):
        report = pj.check_source_freshness(freshness(), ["S3", "S1", "S1"])
        self.assertTrue(report["ok"])
        self.assertEqual([row["source"] for row in report["sources"]], ["S1", "S3"])
        self.assertEqual(report["reference_time_epoch"], NOW)
        self.assertEqual(report["max_age_seconds"], MAX_AGE)


# ---------------------------------------------------------------------------
# Judgment gate (M02) and budget frontier (M01) reject dispatch
# ---------------------------------------------------------------------------


class JudgmentGateTests(unittest.TestCase):
    def test_partial_judgment_abstains_and_rejects_dispatch(self):
        doc = run(envelope(judgment=partial_judgment()))
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        self.assertTrue(doc["brief_emitted"])
        jg = doc["judgment_gate"]
        self.assertEqual(jg["decision"], gate.PARTIAL)
        self.assertEqual(jg["outcome"], pj.JUDGMENT_ABSTAIN)
        self.assertTrue(jg["abstain"])
        self.assertEqual(jg["attested_claims"], 1)
        self.assertEqual(jg["total_claims"], 2)
        disp = doc["dispatch"]
        self.assertFalse(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
        self.assertEqual(disp["reasons"], [pj.REASON_JUDGMENT_ABSTAIN])
        self.assertEqual(disp["granted_calls"], [])

    def test_unknown_judgment_abstains_and_rejects_dispatch(self):
        doc = run(envelope(judgment=unknown_judgment()))
        jg = doc["judgment_gate"]
        self.assertEqual(jg["decision"], gate.UNKNOWN)
        self.assertEqual(jg["outcome"], pj.JUDGMENT_ABSTAIN)
        self.assertTrue(jg["abstain"])
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
        self.assertIn(pj.REASON_JUDGMENT_ABSTAIN, doc["dispatch"]["reasons"])
        self.assertFalse(doc["dispatch"]["attempted"])

    def test_malformed_judgment_records_gate_refusal_as_abstain(self):
        corrupted = judgment()
        corrupted["pins"][0]["sha256"] = "b" * 64  # stale pin vs evidence
        doc = run(envelope(judgment=corrupted))
        jg = doc["judgment_gate"]
        self.assertEqual(jg["decision"], pj.JUDGMENT_ABSTAIN)
        self.assertEqual(jg["outcome"], pj.JUDGMENT_ABSTAIN)
        self.assertTrue(jg["abstain"])
        self.assertEqual(jg["reason"], "STALE_SOURCE_SHA_PIN")
        self.assertIsNone(jg["graph_sha256"])
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
        self.assertFalse(doc["dispatch"]["attempted"])
        self.assertIn(pj.REASON_JUDGMENT_ABSTAIN, doc["dispatch"]["reasons"])

    def test_non_complete_gate_decisions_always_abstain(self):
        self.assertEqual(pj.GATE_DECISIONS_PROCEED, frozenset({gate.COMPLETE}))
        for decision in (gate.PARTIAL, gate.UNKNOWN, "ABSTAIN"):
            self.assertIn(decision, pj.GATE_DECISIONS_ABSTAIN)


class BudgetFrontierTests(unittest.TestCase):
    def test_disqualified_samples_exhaust_budget_and_reject_dispatch(self):
        doc = run(envelope(frontier_samples=disqualified_samples()))
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        bf = doc["budget_frontier"]
        self.assertEqual(bf["status"], frontier.STATUS_NO_ADMISSIBLE_POINT)
        self.assertTrue(bf["exhausted"])
        self.assertEqual(bf["reason"], pj.REASON_BUDGET_EXHAUSTED)
        self.assertEqual(bf["frontier_size"], 0)
        self.assertIsNone(bf["selected_config_id"])
        disp = doc["dispatch"]
        self.assertFalse(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
        self.assertEqual(disp["reasons"], [pj.REASON_BUDGET_EXHAUSTED])

    def test_empty_samples_exhaust_budget(self):
        doc = run(envelope(frontier_samples=[]))
        self.assertTrue(doc["budget_frontier"]["exhausted"])
        self.assertEqual(doc["dispatch"]["reasons"], [pj.REASON_BUDGET_EXHAUSTED])

    def test_required_context_tokens_selects_admissible_point(self):
        doc = run(envelope(required_context_tokens=16384))
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        bf = doc["budget_frontier"]
        self.assertFalse(bf["exhausted"])
        self.assertEqual(bf["selected_config_id"], "cfg-64k")
        self.assertEqual(bf["selected_context_tokens"], 65536)
        self.assertEqual(bf["required_context_tokens"], 16384)
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_GRANTED)

    def test_required_context_tokens_above_frontier_rejects_dispatch(self):
        doc = run(envelope(required_context_tokens=131072))
        bf = doc["budget_frontier"]
        self.assertTrue(bf["exhausted"])
        self.assertEqual(bf["reason"], pj.REASON_CONTEXT_TOKENS_INSUFFICIENT)
        self.assertIsNone(bf["selected_config_id"])
        disp = doc["dispatch"]
        self.assertFalse(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
        self.assertEqual(disp["reasons"], [pj.REASON_CONTEXT_TOKENS_INSUFFICIENT])

    def test_required_context_tokens_boundary_values(self):
        for bad in (0, -1, True, "16384", 1.5, 10 ** 12 + 1):
            with self.subTest(bad=bad):
                doc = run(envelope(required_context_tokens=bad))
                self.assertEqual(doc["status"], pj.STATUS_REFUSED)
                self.assertEqual(doc["refused_reason"], pj.REASON_INPUT_MALFORMED)
                self.assertIsNone(doc["brief"])
                self.assertFalse(doc["brief_emitted"])
                self.assertFalse(doc["dispatch"]["attempted"])

    def test_invalid_or_injected_frontier_input_exhausts_and_rejects(self):
        for samples in ("not-a-list", 42, [{"config_id": "dup", "context_tokens": 1,
                                            "quality_score": 1, "peak_ram_mib": 1,
                                            "latency_ms": 1}] * 2):
            with self.subTest(samples=type(samples).__name__):
                doc = run(envelope(frontier_samples=samples))
                self.assertTrue(doc["budget_frontier"]["exhausted"])
                self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
                self.assertFalse(doc["dispatch"]["attempted"])

    def test_invalid_ceilings_exhausts_and_rejects_dispatch(self):
        doc = run(envelope(ceilings={"ram_ceiling_mib": -5}))
        self.assertEqual(doc["budget_frontier"]["status"], "ERROR")
        self.assertTrue(doc["budget_frontier"]["exhausted"])
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
        self.assertFalse(doc["dispatch"]["attempted"])

    def test_custom_ceilings_can_disqualify_everything(self):
        doc = run(envelope(ceilings={"ram_ceiling_mib": 1200.0,
                                     "min_memory_headroom_mib": 100.0}))
        self.assertTrue(doc["budget_frontier"]["exhausted"])
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)

    def test_judgment_and_budget_refusals_are_both_recorded(self):
        doc = run(envelope(judgment=unknown_judgment(),
                           frontier_samples=disqualified_samples()))
        self.assertEqual(
            doc["dispatch"]["reasons"],
            sorted([pj.REASON_JUDGMENT_ABSTAIN, pj.REASON_BUDGET_EXHAUSTED]),
        )
        self.assertFalse(doc["dispatch"]["attempted"])


# ---------------------------------------------------------------------------
# Tool broker dispatch propagation and optional broker
# ---------------------------------------------------------------------------


class BrokerDispatchTests(unittest.TestCase):
    def test_missing_broker_is_not_dispatched(self):
        env = envelope()
        del env["broker"]
        doc = run(env)
        self.assertEqual(doc["status"], pj.STATUS_EMITTED)
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_NOT_ATTEMPTED)
        self.assertFalse(doc["dispatch"]["attempted"])
        self.assertEqual(doc["dispatch"]["granted_calls"], [])

    def test_null_broker_is_not_dispatched(self):
        doc = run(envelope(broker=None))
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_NOT_ATTEMPTED)
        self.assertFalse(doc["dispatch"]["attempted"])

    def test_broker_unknown_resolution_evidence_propagates_unknown(self):
        call = broker_call(addresses=())
        doc = run(envelope(broker=broker_envelope(calls=[call])))
        disp = doc["dispatch"]
        self.assertTrue(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_UNKNOWN)
        self.assertEqual(disp["broker_decision"], broker.UNKNOWN)
        self.assertEqual(disp["granted_calls"], [])
        self.assertIn("RESOLUTION_EVIDENCE_ABSENT", disp["reasons"])

    def test_broker_refuse_blocked_address_propagates_refuse(self):
        call = broker_call(addresses=("10.0.0.5",))
        doc = run(envelope(broker=broker_envelope(calls=[call])))
        disp = doc["dispatch"]
        self.assertTrue(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
        self.assertEqual(disp["broker_decision"], broker.REFUSE)
        self.assertEqual(disp["granted_calls"], [])
        self.assertIn("RESOLUTION_EVIDENCE_BLOCKED", disp["reasons"])

    def test_broker_malformed_envelope_fails_closed(self):
        for bad in ("nope", {}, {"request": {}, "policy": {}}):
            with self.subTest(bad=repr(bad)[:40]):
                doc = run(envelope(broker=bad))
                disp = doc["dispatch"]
                self.assertTrue(disp["attempted"])
                self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
                self.assertEqual(disp["granted_calls"], [])
                self.assertEqual(doc["status"], pj.STATUS_EMITTED)

    def test_broker_exception_fails_closed(self):
        with mock.patch.object(pj.m04_broker, "assess",
                               side_effect=RuntimeError("boom")):
            doc = run(envelope())
        disp = doc["dispatch"]
        self.assertTrue(disp["attempted"])
        self.assertEqual(disp["decision"], pj.DISPATCH_REFUSED)
        self.assertIn(pj.REASON_INPUT_MALFORMED, disp["reasons"])
        self.assertEqual(disp["granted_calls"], [])


# ---------------------------------------------------------------------------
# Envelope / brief malformed input and refusal documents
# ---------------------------------------------------------------------------


class EnvelopeNegativeTests(unittest.TestCase):
    def assert_malformed(self, env, reason=pj.REASON_INPUT_MALFORMED):
        doc = run(env)
        self.assertEqual(doc["status"], pj.STATUS_REFUSED)
        self.assertEqual(doc["refused_reason"], reason)
        self.assertIsNone(doc["brief"])
        self.assertFalse(doc["brief_emitted"])
        self.assertFalse(doc["dispatch"]["attempted"])
        self.assertEqual(doc["result_sha256"], pj.result_digest(doc))
        return doc

    def test_non_dict_envelope(self):
        for bad in (None, [], "x", 3):
            with self.subTest(bad=repr(bad)):
                self.assert_malformed(bad)

    def test_missing_and_unexpected_keys(self):
        env = envelope()
        del env["judgment"]
        self.assert_malformed(env)
        env2 = envelope()
        env2["injected"] = True
        self.assert_malformed(env2)

    def test_schema_mismatch(self):
        self.assert_malformed(envelope(schema="wrong/1"))

    def test_evidence_shape_invalid(self):
        self.assert_malformed(envelope(evidence="x"))
        self.assert_malformed(envelope(evidence=["not-a-dict"]))
        self.assert_malformed(envelope(evidence=[{"source": 5}]))

    def test_brief_compile_refusal_emits_no_brief(self):
        bad_evidence = [
            gmb_source("S1", "F99", [gmb_claim()]),  # tool not admitted
        ]
        table = {"S1": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10}}
        doc = self.assert_malformed(
            envelope(evidence=bad_evidence, freshness=freshness(sources=table)),
            reason=pj.REASON_BRIEF_REFUSED,
        )
        self.assertIsNone(doc["brief"])
        self.assertFalse(doc["brief_emitted"])

    def test_refusal_document_shape_and_digest(self):
        doc = run(envelope(freshness=None))
        self.assertEqual(doc["schema"], pj.SCHEMA)
        self.assertEqual(doc["source_refs"], ["PRODUCT:F02", "PRODUCT:F05"])
        self.assertEqual(doc["dispatch"]["attempted"], False)
        self.assertEqual(doc["dispatch"]["decision"], pj.DISPATCH_REFUSED)
        self.assertEqual(doc["limits"], pj.LIMITS)
        self.assertEqual(pj.result_digest(doc), doc["result_sha256"])
        self.assertEqual(pj.export_json(doc), pj.canonical(doc))

    def test_canonical_and_digest_helpers(self):
        self.assertEqual(pj.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')
        self.assertEqual(pj.digest(b"abc"), hashlib.sha256(b"abc").hexdigest())
        self.assertEqual(pj.digest_value({"a": 1}),
                         hashlib.sha256(b'{"a":1}').hexdigest())
        with self.assertRaises(ValueError):
            pj.canonical({"x": float("nan")})

    def test_unlabelled_result_never_emits_brief_on_any_refusal(self):
        cases = [
            envelope(freshness=None),
            envelope(freshness=freshness(sources={
                "S1": {"observed_at_epoch": NOW - 9999, "valid_at_epoch": NOW + 10},
                "S3": {"observed_at_epoch": NOW - 10, "valid_at_epoch": NOW + 10},
            })),
            envelope(brief_request={"schema": "bad"}),
            envelope(schema="bad"),
        ]
        for env in cases:
            with self.subTest():
                doc = run(env)
                self.assertEqual(doc["status"], pj.STATUS_REFUSED)
                self.assertIsNone(doc["brief"])
                self.assertFalse(doc["brief_emitted"])
                self.assertFalse(doc["dispatch"]["attempted"])


if __name__ == "__main__":
    unittest.main()
