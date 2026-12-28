"""Tests for the M04 grounded brief + judgment gate + context budget integration.

Covers nominal integration, deterministic budget truncation with preserved
citation lineage, and adversarial/negative fail-closed paths.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import grounded_multitool_brief as gmb  # noqa: E402
import v27_grounded_brief_judgment_budget as m  # noqa: E402

PROJECT = "JARVIS"
BASE_SHA = "e8848257fa045a577bd9311d6f9997c395abd8d6"
SHA1 = "1" * 64
SHA2 = "2" * 64
LINEAGE_KEYS = {"source", "tool", "receipt_sha256", "path", "line", "quote_sha256"}


def make_request(*, all_topics_required=True, min_explicit=1):
    return {
        "schema": gmb.REQUEST,
        "mission": "m04-grounded-brief",
        "topics": [
            {"topic": "alpha", "question": "What is the alpha value?", "decision_critical": True},
            {"topic": "beta", "question": "What is the beta value?", "decision_critical": False},
        ],
        "threshold": {
            "min_explicit_sources_per_topic": min_explicit,
            "all_topics_required": all_topics_required,
        },
    }


def claim(topic, statement, value, path, line, quote, basis="EXPLICIT"):
    return {
        "topic": topic,
        "statement": statement,
        "basis": basis,
        "value": value,
        "status": "ADMITTED",
        "citation": {"path": path, "line": line, "quote": quote},
    }


def make_evidence():
    return [{
        "source": "s1",
        "tool": "F03",
        "receipt_sha256": SHA1,
        "status": "ADMITTED",
        "claims": [
            claim("alpha", "Alpha value is ok.", "ok", "docs/a.md", 10, "alpha is ok"),
            claim("beta", "Beta value is ok.", "ok", "docs/b.md", 20, "beta is ok"),
        ],
    }]


def make_multi_evidence():
    return [
        {
            "source": "s1",
            "tool": "F03",
            "receipt_sha256": SHA1,
            "status": "ADMITTED",
            "claims": [
                claim("alpha", "Alpha value from source one.", "ok", "docs/a.md", 10, "alpha one"),
                claim("beta", "Beta value from source one.", "ok", "docs/b.md", 20, "beta one"),
            ],
        },
        {
            "source": "s2",
            "tool": "F09",
            "receipt_sha256": SHA2,
            "status": "ADMITTED",
            "claims": [
                claim("alpha", "Alpha value from source two.", "ok", "docs/c.md", 30, "alpha two"),
            ],
        },
    ]


def sample(context_tokens, *, config_id="cfg-a", quality=0.9, ram=1024.0, latency=120.0):
    return {
        "config_id": config_id,
        "context_tokens": context_tokens,
        "quality_score": quality,
        "peak_ram_mib": ram,
        "latency_ms": latency,
    }


def independent_cost(entry):
    raw = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return max(1, (len(raw) + 3) // 4)


def resign(verdict):
    graph = copy.deepcopy(verdict)
    body = {key: value for key, value in graph.items() if key != "graph_sha256"}
    graph["graph_sha256"] = hashlib.sha256(
        m.canonical(body).encode("utf-8")
    ).hexdigest()
    return graph


class FixtureMixin:
    def setUp(self):
        self.request = make_request()
        self.evidence = make_evidence()
        self.project = PROJECT
        self.base_sha = BASE_SHA

    def verdict(self, request=None, evidence=None, project=None, base_sha=None):
        return m.build_judgment_gate_verdict(
            self.request if request is None else request,
            self.evidence if evidence is None else evidence,
            project=self.project if project is None else project,
            base_sha=self.base_sha if base_sha is None else base_sha,
        )

    def compile(self, samples, verdict="auto", *, request=None, evidence=None,
                project=None, base_sha=None, ceilings=None):
        req = self.request if request is None else request
        ev = self.evidence if evidence is None else evidence
        proj = self.project if project is None else project
        base = self.base_sha if base_sha is None else base_sha
        if verdict == "auto":
            verdict = self.verdict(req, ev, proj, base)
        return m.compile_grounded_brief(
            req, ev, samples, verdict,
            project=proj, base_sha=base, ceilings=ceilings,
        )

    def assert_refusal(self, code, func, *args, **kwargs):
        with self.assertRaises(m.Refusal) as caught:
            func(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class NominalIntegrationTests(FixtureMixin, unittest.TestCase):
    def test_full_brief_consumes_gate_verdict_and_emits_cited_claims(self):
        verdict = self.verdict()
        self.assertEqual(verdict["decision"], "COMPLETE")
        self.assertEqual(len(verdict["claims"]), 2)
        result = self.compile([sample(10000)], verdict=verdict)
        self.assertEqual(result["schema"], m.SCHEMA_OUT)
        self.assertEqual(result["mission"], "m04-grounded-brief")
        self.assertEqual(len(result["claims"]), 2)
        self.assertFalse(result["budget"]["truncated"])
        self.assertEqual(result["budget"]["omitted_claim_count"], 0)
        self.assertEqual(result["budget"]["retained_claim_count"], 2)
        self.assertEqual(result["budget"]["tokens_omitted"], 0)
        self.assertEqual(result["budget"]["selection"], "DETERMINISTIC_PREFIX")
        for emitted in result["claims"]:
            self.assertEqual(set(emitted["citation"]), LINEAGE_KEYS)
        self.assertTrue(result["sufficiency"]["met"])
        self.assertEqual(result["sufficiency"]["decision"], "BRIEF_USABLE")
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["judgment_gate"]["decision"], "COMPLETE")
        self.assertEqual(result["judgment_gate"]["claims_attested"], 2)
        self.assertEqual(result["judgment_gate"]["graph_sha256"], verdict["graph_sha256"])
        self.assertEqual(result["judgment_gate"]["edge_count"], 2)
        self.assertEqual(result["budget"]["selected_config_id"], "cfg-a")
        self.assertEqual(result["budget"]["selected_rank"], 1)
        self.assertEqual(result["budget"]["frontier_status"], "ADMISSIBLE")

    def test_convenience_pipeline_matches_explicit_verdict_path(self):
        explicit = self.compile([sample(10000)])
        implicit = m.compile_grounded_brief_with_gate(
            self.request, self.evidence, [sample(10000)],
            project=self.project, base_sha=self.base_sha,
        )
        self.assertEqual(m.canonical(explicit), m.canonical(implicit))

    def test_result_digest_matches_body_without_brief_sha(self):
        result = self.compile([sample(10000)])
        body = {key: value for key, value in result.items() if key != "brief_sha256"}
        expected = hashlib.sha256(m.canonical(body).encode("utf-8")).hexdigest()
        self.assertEqual(result["brief_sha256"], expected)
        again = self.compile([sample(10000)])
        self.assertEqual(result["brief_sha256"], again["brief_sha256"])

    def test_input_order_independence_for_budget_frontier(self):
        samples = [
            sample(2000, config_id="cfg-quality", quality=0.95, ram=1024.0, latency=100.0),
            sample(500, config_id="cfg-cheap", quality=0.80, ram=512.0, latency=50.0),
        ]
        first = self.compile(samples)
        second = self.compile(list(reversed(samples)))
        self.assertEqual(first["budget"]["selected_config_id"], "cfg-quality")
        self.assertEqual(first["budget"]["selected_rank"], 1)
        self.assertEqual(first["budget"]["frontier_sha256"], second["budget"]["frontier_sha256"])
        self.assertEqual(m.canonical(first), m.canonical(second))

    def test_empty_claims_gate_unknown_allows_gaps_only_brief(self):
        result = self.compile([sample(10000)], evidence=[])
        verdict = self.verdict(evidence=[])
        self.assertEqual(verdict["decision"], "UNKNOWN")
        self.assertEqual(verdict["unknowns"][0]["reason"], "CLAIMS_EMPTY")
        self.assertEqual(result["claims"], [])
        self.assertEqual(result["judgment_gate"]["decision"], "UNKNOWN")
        self.assertEqual(result["judgment_gate"]["claims_attested"], 0)
        self.assertFalse(result["sufficiency"]["met"])
        self.assertEqual({gap["topic"] for gap in result["gaps"]}, {"alpha", "beta"})

    def test_gate_envelope_matches_reference_interfaces(self):
        brief = gmb.compile_brief(self.request, self.evidence)
        envelope = m.gate_envelope_from_brief(brief, self.project, self.base_sha)
        self.assertEqual(envelope["schema"], "JARVIS-M02-V28-W7-CLAIM-PROVENANCE-REQUEST/1")
        self.assertEqual(envelope["project"], self.project)
        self.assertEqual(envelope["base_sha"], self.base_sha)
        self.assertEqual(len(envelope["pins"]), 1)
        self.assertEqual(envelope["pins"][0]["sha256"], SHA1)
        self.assertEqual([row["id"] for row in envelope["claims"]], ["c0000", "c0001"])
        self.assertEqual(envelope["claims"][0]["evidence"][0]["locator"], "docs/a.md:10")

    def test_compile_brief_does_not_mutate_inputs(self):
        request = copy.deepcopy(self.request)
        evidence = copy.deepcopy(self.evidence)
        samples = [sample(10000)]
        verdict = self.verdict()
        self.compile(samples, verdict=verdict, request=request, evidence=evidence)
        self.assertEqual(request, self.request)
        self.assertEqual(evidence, self.evidence)
        self.assertEqual(samples, [sample(10000)])


class BudgetTruncationTests(FixtureMixin, unittest.TestCase):
    def full_claims(self):
        result = self.compile([sample(100000)])
        self.assertFalse(result["budget"]["truncated"])
        self.assertEqual(len(result["claims"]), 2)
        return result["claims"]

    def test_tight_budget_truncates_deterministically_and_preserves_lineage(self):
        claims = self.full_claims()
        first_cost = independent_cost(claims[0])
        second_cost = independent_cost(claims[1])
        self.assertEqual(m.claim_token_cost(claims[0]), first_cost)
        self.assertEqual(m.claim_token_cost(claims[1]), second_cost)
        result = self.compile([sample(first_cost)])
        self.assertTrue(result["budget"]["truncated"])
        self.assertEqual(result["budget"]["token_budget"], first_cost)
        self.assertEqual(result["budget"]["tokens_used"], first_cost)
        self.assertEqual(result["budget"]["tokens_omitted"], second_cost)
        self.assertEqual(result["budget"]["retained_claim_count"], 1)
        self.assertEqual(result["budget"]["omitted_claim_count"], 1)
        self.assertEqual(result["claims"], [claims[0]])
        omitted = result["budget"]["omitted_claims"]
        self.assertEqual(len(omitted), 1)
        self.assertEqual(omitted[0]["citation"], claims[1]["citation"])
        self.assertEqual(set(omitted[0]["citation"]), LINEAGE_KEYS)
        self.assertEqual(omitted[0]["statement"], claims[1]["statement"])
        self.assertEqual(omitted[0]["value"], claims[1]["value"])
        self.assertEqual(omitted[0]["reason"], m.OMISSION_REASON)
        self.assertEqual(omitted[0]["token_cost"], second_cost)
        # No cited evidence silently disappeared: retained + omitted accounts for all claims.
        self.assertEqual(
            [row["citation"] for row in result["claims"]] + [row["citation"] for row in omitted],
            [row["citation"] for row in claims],
        )
        coverage = {row["topic"]: row for row in result["coverage"]}
        self.assertEqual(coverage["alpha"]["state"], gmb.COVERED)
        self.assertEqual(coverage["beta"]["state"], gmb.ABSENT)
        self.assertEqual(coverage["beta"]["accepted_claims"], 0)
        self.assertFalse(result["sufficiency"]["met"])
        self.assertEqual(result["sufficiency"]["decision"], "QUESTIONS_REQUIRED_BEFORE_DECISION")
        gaps = {gap["topic"]: gap for gap in result["gaps"]}
        self.assertIn("beta", gaps)
        self.assertIn(m.BUDGET_GAP_REASON, gaps["beta"]["reasons"])
        self.assertEqual(gaps["beta"]["action"], m.BUDGET_GAP_ACTION)

    def test_exact_total_budget_keeps_all_claims(self):
        claims = self.full_claims()
        total = independent_cost(claims[0]) + independent_cost(claims[1])
        result = self.compile([sample(total)])
        self.assertFalse(result["budget"]["truncated"])
        self.assertEqual(result["budget"]["tokens_used"], total)
        self.assertEqual(result["budget"]["omitted_claims"], [])
        self.assertTrue(result["sufficiency"]["met"])

    def test_one_token_below_total_truncates_last_claim(self):
        claims = self.full_claims()
        total = independent_cost(claims[0]) + independent_cost(claims[1])
        result = self.compile([sample(total - 1)])
        self.assertTrue(result["budget"]["truncated"])
        self.assertEqual(result["budget"]["retained_claim_count"], 1)
        self.assertEqual(result["budget"]["omitted_claims"][0]["citation"], claims[1]["citation"])

    def test_prefix_truncation_stops_at_first_overflow(self):
        claims = self.full_claims()
        # Even a tiny budget never reorders claims or skips the first one to fit a later one.
        result = self.compile([sample(1)])
        self.assertEqual(result["claims"], [])
        self.assertEqual(result["budget"]["tokens_used"], 0)
        self.assertEqual(len(result["budget"]["omitted_claims"]), 2)
        self.assertEqual(
            [row["citation"] for row in result["budget"]["omitted_claims"]],
            [row["citation"] for row in claims],
        )
        self.assertEqual({row["topic"] for row in result["coverage"]}, {"alpha", "beta"})
        self.assertTrue(all(row["state"] == gmb.ABSENT for row in result["coverage"]))
        gaps = {gap["topic"]: gap for gap in result["gaps"]}
        self.assertEqual(gaps["alpha"]["priority"], "HIGH")
        self.assertEqual(gaps["beta"]["priority"], "NORMAL")
        self.assertEqual(result["gaps"][0]["topic"], "alpha")
        self.assertIn(m.BUDGET_GAP_REASON, gaps["alpha"]["reasons"])
        self.assertEqual(gaps["alpha"]["action"], m.BUDGET_GAP_ACTION)

    def test_sources_claims_used_reflects_retained_claims_only(self):
        evidence = make_multi_evidence()
        full = self.compile([sample(100000)], evidence=evidence)
        self.assertEqual(len(full["claims"]), 3)
        first_cost = independent_cost(full["claims"][0])
        tight = self.compile([sample(first_cost)], evidence=evidence)
        self.assertEqual(len(tight["claims"]), 1)
        sources = {row["source"]: row for row in tight["sources"]}
        self.assertEqual(sources["s1"]["claims_used"], 1)
        self.assertEqual(sources["s2"]["claims_used"], 0)
        self.assertEqual(len(tight["budget"]["omitted_claims"]), 2)
        self.assertEqual(
            {row["citation"]["source"] for row in tight["budget"]["omitted_claims"]},
            {"s1", "s2"},
        )

    def test_existing_gap_reasons_are_preserved_when_truncating(self):
        request = make_request(min_explicit=2)
        evidence = [{
            "source": "s1",
            "tool": "F03",
            "receipt_sha256": SHA1,
            "status": "ADMITTED",
            "claims": [
                claim("alpha", "Alpha explicit.", "ok", "docs/a.md", 10, "alpha"),
                claim("alpha", "Alpha inferred.", "ok", "docs/a2.md", 11, "alpha inferred",
                      basis="INFERRED"),
            ],
        }]
        full = self.compile([sample(100000)], request=request, evidence=evidence)
        beta_gap = {gap["topic"]: gap for gap in full["gaps"]}
        self.assertIn("beta", beta_gap)
        tight = self.compile([sample(1)], request=request, evidence=evidence)
        gaps = {gap["topic"]: gap for gap in tight["gaps"]}
        self.assertIn("BELOW_EXPLICIT_THRESHOLD", gaps["alpha"]["reasons"])
        self.assertIn("ONLY_INFERRED", gaps["alpha"]["reasons"])
        self.assertIn(m.BUDGET_GAP_REASON, gaps["alpha"]["reasons"])
        self.assertIn("NO_EVIDENCE", gaps["beta"]["reasons"])
        self.assertNotIn(m.BUDGET_GAP_REASON, gaps["beta"]["reasons"])

    def test_non_required_topic_truncation_keeps_explicit_gap_and_sufficiency(self):
        request = make_request(all_topics_required=False)
        claims = self.compile([sample(100000)], request=request)["claims"]
        result = self.compile([sample(independent_cost(claims[0]))], request=request)
        self.assertTrue(result["budget"]["truncated"])
        self.assertEqual(len(result["claims"]), 1)
        self.assertTrue(result["sufficiency"]["critical_topics_covered"])
        self.assertTrue(result["sufficiency"]["met"])
        self.assertEqual(result["sufficiency"]["decision"], "BRIEF_USABLE")
        gaps = {gap["topic"]: gap for gap in result["gaps"]}
        self.assertIn("beta", gaps)
        self.assertIn(m.BUDGET_GAP_REASON, gaps["beta"]["reasons"])

    def test_apply_context_budget_rejects_bad_token_budgets(self):
        brief = gmb.compile_brief(self.request, self.evidence)
        for bad in (0, -1, True, False, "10", None, 3.5):
            with self.subTest(bad=bad):
                self.assert_refusal(
                    "BUDGET_TOKEN_INVALID", m.apply_context_budget, brief, bad, self.request
                )

    def test_apply_context_budget_rejects_malformed_brief_and_request(self):
        brief = gmb.compile_brief(self.request, self.evidence)
        for bad_brief in (None, [], {"claims": "not-a-list"}):
            with self.subTest(bad_brief=bad_brief):
                self.assert_refusal(
                    "BRIEF_MALFORMED", m.apply_context_budget, bad_brief, 100, self.request
                )
        bad_request = {"schema": "wrong"}
        self.assert_refusal(
            "BRIEF_INPUT_REFUSED", m.apply_context_budget, brief, 100, bad_request
        )

    def test_apply_context_budget_does_not_mutate_source_brief(self):
        brief = gmb.compile_brief(self.request, self.evidence)
        original = copy.deepcopy(brief)
        first_cost = m.claim_token_cost(brief["claims"][0])
        out = m.apply_context_budget(brief, first_cost, self.request)
        self.assertEqual(brief, original)
        self.assertEqual(len(out["claims"]), 1)
        self.assertEqual(len(out["budget"]["omitted_claims"]), 1)
        self.assertNotIn("reason", brief["claims"][1])
        self.assertEqual(out["budget"]["omitted_claims"][0]["reason"], m.OMISSION_REASON)


class JudgmentGateFailClosedTests(FixtureMixin, unittest.TestCase):
    def test_missing_verdict_fails_closed_even_with_large_budget(self):
        self.assert_refusal("GATE_VERDICT_MISSING", self.compile, [sample(100000)], verdict=None)

    def test_missing_verdict_fails_closed_even_with_tiny_budget(self):
        self.assert_refusal("GATE_VERDICT_MISSING", self.compile, [sample(1)], verdict=None)

    def test_malformed_verdict_shapes_fail_closed(self):
        cases = [None, "verdict", [], 42, {}, {"schema": "wrong"}]
        for bad in cases:
            with self.subTest(bad=bad):
                self.assert_refusal(
                    "GATE_VERDICT_MALFORMED" if bad is not None else "GATE_VERDICT_MISSING",
                    m.validate_verdict_structure, bad,
                )

    def test_structural_field_errors_fail_closed(self):
        base = self.verdict()
        mutations = [
            lambda v: v.update(schema="WRONG"),
            lambda v: v.update(graph_sha256="not-a-digest"),
            lambda v: v.update(graph_sha256=None),
            lambda v: v.update(claims="not-a-list"),
            lambda v: v.update(edges={}),
            lambda v: v.update(unknowns="none"),
            lambda v: v.update(sources=None),
            lambda v: v.update(project=7),
            lambda v: v.update(base_sha=[]),
            lambda v: v.update(bad=float("nan")),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                graph = copy.deepcopy(base)
                mutate(graph)
                # Keep a stale digest except where the mutation must be caught as shape error.
                if "bad" not in graph and index not in (1, 2):
                    graph = resign(graph)
                with self.assertRaises(m.Refusal) as caught:
                    m.validate_verdict_structure(graph)
                self.assertIn(
                    caught.exception.code,
                    {"GATE_VERDICT_MALFORMED", "GATE_VERDICT_DIGEST_MISMATCH"},
                )

    def test_tampered_verdict_digest_fails_closed(self):
        verdict = self.verdict()
        tampered = copy.deepcopy(verdict)
        tampered["claims"][0]["text"] = "Tampered claim text."
        self.assert_refusal(
            "GATE_VERDICT_DIGEST_MISMATCH", m.validate_verdict_structure, tampered
        )
        self.assert_refusal(
            "GATE_VERDICT_DIGEST_MISMATCH", self.compile, [sample(100000)], verdict=tampered
        )

    def test_non_authority_fields_cannot_be_relaxed_even_when_resigned(self):
        base = self.verdict()
        mutations = [
            lambda v: v.update(authority_granted=True),
            lambda v: v.update(truth_status="TRUE"),
            lambda v: v.update(external_effects="WRITE"),
            lambda v: v.update(decision="MAYBE"),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                graph = copy.deepcopy(base)
                mutate(graph)
                graph = resign(graph)
                self.assert_refusal("GATE_VERDICT_MALFORMED", m.validate_verdict_structure, graph)
                self.assert_refusal(
                    "GATE_VERDICT_MALFORMED", self.compile, [sample(100000)], verdict=graph
                )

    def test_gate_denial_blocks_brief_even_with_generous_or_tiny_budget(self):
        base = self.verdict()
        denied = copy.deepcopy(base)
        denied["decision"] = "PARTIAL"
        denied = resign(denied)
        for budget in (100000, 1):
            with self.subTest(budget=budget):
                self.assert_refusal("GATE_DENIED", self.compile, [sample(budget)], verdict=denied)

    def test_unknown_decision_with_claims_is_denied(self):
        denied = copy.deepcopy(self.verdict())
        denied["decision"] = "UNKNOWN"
        denied = resign(denied)
        self.assert_refusal("GATE_DENIED", self.compile, [sample(100000)], verdict=denied)

    def test_unknown_empty_claims_with_unexpected_reason_is_denied(self):
        graph = copy.deepcopy(self.verdict())
        graph["decision"] = "UNKNOWN"
        graph["claims"] = []
        graph["edges"] = []
        graph["sources"] = []
        graph["unknowns"] = [{"claim": "UNKNOWN", "reason": "EVIDENCE_ABSENT", "status": "UNKNOWN"}]
        graph = resign(graph)
        self.assert_refusal("GATE_DENIED", m.enforce_gate_allow, graph)
        self.assert_refusal("GATE_DENIED", self.compile, [sample(100000)], verdict=graph)

    def test_enforce_gate_allow_direct_edges(self):
        self.assert_refusal(
            "GATE_VERDICT_MALFORMED", m.enforce_gate_allow,
            {"decision": "COMPLETE", "claims": []},
        )
        self.assertTrue(m.enforce_gate_allow({
            "decision": "UNKNOWN", "claims": [],
            "unknowns": [{"claim": "UNKNOWN", "reason": "CLAIMS_EMPTY", "status": "UNKNOWN"}],
        }))
        self.assertTrue(m.enforce_gate_allow({
            "decision": "COMPLETE", "claims": [{"id": "c0000"}],
        }))
        self.assert_refusal(
            "GATE_DENIED", m.enforce_gate_allow,
            {"decision": "UNKNOWN", "claims": [{"id": "c0000"}], "unknowns": []},
        )

    def test_verdict_for_different_claims_is_rejected_as_mismatch(self):
        other_evidence = make_evidence()
        other_evidence[0]["claims"][0]["statement"] = "A different alpha statement."
        other_verdict = self.verdict(evidence=other_evidence)
        self.assert_refusal(
            "GATE_VERDICT_MISMATCH", self.compile, [sample(100000)], verdict=other_verdict
        )

    def test_verdict_for_different_project_or_base_is_rejected_as_mismatch(self):
        other_project = self.verdict(project="OTHERPROJECT")
        self.assert_refusal(
            "GATE_VERDICT_MISMATCH", self.compile, [sample(100000)], verdict=other_project
        )
        other_base = self.verdict(base_sha="0" * 40)
        self.assert_refusal(
            "GATE_VERDICT_MISMATCH", self.compile, [sample(100000)], verdict=other_base
        )

    def test_mismatch_and_tamper_not_hidden_by_tiny_budget(self):
        other_evidence = make_evidence()
        other_evidence[0]["claims"][1]["statement"] = "Different beta statement."
        other_verdict = self.verdict(evidence=other_evidence)
        self.assert_refusal(
            "GATE_VERDICT_MISMATCH", self.compile, [sample(1)], verdict=other_verdict
        )
        tampered = copy.deepcopy(self.verdict())
        tampered["decision"] = "PARTIAL"
        self.assert_refusal(
            "GATE_VERDICT_DIGEST_MISMATCH", self.compile, [sample(1)], verdict=tampered
        )

    def test_build_verdict_rejects_bad_brief_inputs(self):
        bad_request = copy.deepcopy(self.request)
        bad_request["schema"] = "WRONG"
        self.assert_refusal("BRIEF_INPUT_REFUSED", self.verdict, request=bad_request)
        bad_evidence = make_evidence()
        bad_evidence[0]["receipt_sha256"] = "not-hex"
        self.assert_refusal("BRIEF_INPUT_REFUSED", self.verdict, evidence=bad_evidence)

    def test_build_verdict_rejects_bad_gate_envelope_scope(self):
        self.assert_refusal("GATE_ENVELOPE_INVALID", self.verdict, project="bad project!")
        self.assert_refusal("GATE_ENVELOPE_INVALID", self.verdict, base_sha="not-a-sha")

    def test_gate_envelope_malformed_brief_and_claim_cost(self):
        self.assert_refusal(
            "BRIEF_MALFORMED", m.gate_envelope_from_brief,
            {"claims": "bad", "sources": []}, self.project, self.base_sha,
        )
        self.assert_refusal("CLAIM_MALFORMED", m.claim_token_cost, [])
        self.assert_refusal("CLAIM_MALFORMED", m.claim_token_cost, None)
        self.assertEqual(m.claim_token_cost({}), 1)


class ContextBudgetFrontierFailClosedTests(FixtureMixin, unittest.TestCase):
    def test_no_admissible_sample_is_refused(self):
        bad_samples = [
            [],
            [sample(1000, latency=10.0) | {"latency_ms": None}],
            [sample(1000) | {"peak_ram_mib": 999999.0}],
            [sample(1000) | {"peak_ram_mib": 11500.0}],
            [sample(1000) | {"quality_score": -0.1}],
            [sample(1000) | {"context_tokens": 0}],
            [sample(1000) | {"context_tokens": True}],
        ]
        for samples in bad_samples:
            with self.subTest(samples=samples):
                self.assert_refusal(
                    "BUDGET_UNAVAILABLE", self.compile, samples
                )

    def test_latency_ceiling_filters_samples(self):
        samples = [
            sample(1000, config_id="cfg-slow", quality=0.99, latency=120.0),
            sample(2000, config_id="cfg-fast", quality=0.90, latency=50.0),
        ]
        self.assert_refusal(
            "BUDGET_UNAVAILABLE", self.compile, [samples[0]],
            ceilings={"max_latency_ms": 60.0},
        )
        mixed = samples + [sample(300, config_id="cfg-ok", quality=0.85, latency=40.0)]
        result = self.compile(mixed, ceilings={"max_latency_ms": 60.0})
        self.assertEqual(result["budget"]["selected_config_id"], "cfg-fast")
        self.assertEqual(result["budget"]["ceilings"]["max_latency_ms"], 60.0)

    def test_invalid_budget_inputs_are_refused_without_result(self):
        bad_inputs = [
            None,
            42,
            "samples",
            {"config_id": "cfg-a"},
            [sample(1000), sample(2000, config_id="cfg-a")],
        ]
        for samples in bad_inputs:
            with self.subTest(samples=samples):
                self.assert_refusal("BUDGET_INPUT_INVALID", self.compile, samples)
        self.assert_refusal(
            "BUDGET_INPUT_INVALID", self.compile, [sample(1000)],
            ceilings={"unknown_key": 1},
        )
        self.assert_refusal(
            "BUDGET_INPUT_INVALID", self.compile, [sample(1000)],
            ceilings={"ram_ceiling_mib": -1},
        )

    def test_select_context_budget_reports_frontier_metadata(self):
        samples = [
            sample(2000, config_id="cfg-quality", quality=0.95, ram=1024.0, latency=100.0),
            sample(500, config_id="cfg-cheap", quality=0.80, ram=512.0, latency=50.0),
        ]
        choice = m.select_context_budget(samples)
        self.assertEqual(choice["frontier_status"], "ADMISSIBLE")
        self.assertEqual(choice["selected"]["config_id"], "cfg-quality")
        self.assertEqual(choice["selected"]["rank"], 1)
        self.assertEqual(choice["counts"]["admissible"], 2)
        self.assertEqual(choice["counts"]["frontier"], 2)
        self.assertEqual(len(choice["frontier_sha256"]), 64)

    def test_budget_gate_failure_order(self):
        # A denied verdict is refused before budget validation can produce a result.
        denied = copy.deepcopy(self.verdict())
        denied["decision"] = "PARTIAL"
        denied = resign(denied)
        self.assert_refusal("GATE_DENIED", self.compile, [], verdict=denied)
        # A valid verdict with an empty frontier is then refused on budget.
        self.assert_refusal("BUDGET_UNAVAILABLE", self.compile, [])


class CommandLineTests(FixtureMixin, unittest.TestCase):
    def envelope(self, *, include_verdict=True):
        payload = {
            "request": self.request,
            "evidence": self.evidence,
            "budget_samples": [sample(10000)],
            "project": self.project,
            "base_sha": self.base_sha,
        }
        if include_verdict:
            payload["verdict"] = self.verdict()
        return payload

    def run_main(self, raw, argv=None):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = m.main(argv or [], source=io.BytesIO(raw))
        return code, out.getvalue(), err.getvalue()

    def test_cli_emits_canonical_result(self):
        payload = self.envelope()
        raw = json.dumps(payload).encode("utf-8")
        code, out, err = self.run_main(raw)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        result = json.loads(out)
        expected = self.compile([sample(10000)])
        self.assertEqual(result, expected)
        self.assertEqual(out.strip(), m.canonical(expected))

    def test_cli_missing_verdict_exits_without_output(self):
        raw = json.dumps(self.envelope(include_verdict=False)).encode("utf-8")
        code, out, err = self.run_main(raw)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("GATE_VERDICT_MISSING", err)
        self.assertIn("no result emitted", err)

    def test_cli_malformed_verdict_exits_without_output(self):
        payload = self.envelope()
        payload["verdict"] = {"schema": "wrong"}
        raw = json.dumps(payload).encode("utf-8")
        code, out, err = self.run_main(raw)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("GATE_VERDICT_MALFORMED", err)

    def test_cli_envelope_errors_exit_without_output(self):
        cases = [
            b"not json",
            b"\xff\xfe",
            b"[]",
            b"{}",
            json.dumps({**self.envelope(), "extra": 1}).encode("utf-8"),
            b" " * (m.MAX_ENVELOPE + 1),
            b"",
        ]
        for index, raw in enumerate(cases):
            with self.subTest(index=index):
                code, out, err = self.run_main(raw)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("ENVELOPE_INVALID", err)

    def test_cli_accepts_optional_ceilings_and_budget_failure(self):
        payload = self.envelope()
        payload["ceilings"] = {"max_latency_ms": 60.0}
        payload["budget_samples"] = [sample(10000, latency=500.0)]
        code, out, err = self.run_main(json.dumps(payload).encode("utf-8"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("BUDGET_UNAVAILABLE", err)


if __name__ == "__main__":
    unittest.main()
