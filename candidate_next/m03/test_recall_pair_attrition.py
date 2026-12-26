"""Deterministic tests for the paired recall attrition audit.

Fixtures are synthetic evaluation data shaped after the F17 criterion
(measured gain versus the lexical baseline, project isolation, revocation).
Component tests only: no index, model, embedding, storage, network, clock or
permission change is performed, and no test is skipped.
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import recall_pair_attrition as module
from recall_pair_attrition import (
    MISSING_BOTH,
    AuditError,
    DEFAULT_ENVELOPE_RATIO,
    GAIN_ESTABLISHED,
    NO_GAIN,
    NOT_ESTABLISHED,
    audit_paired_recall,
)

PROJECT = "jarvis-m03"
OTHER_PROJECT = "quant-trade"


def doc(doc_id, *, project=PROJECT, permission="granted"):
    return {"doc_id": doc_id, "project": project, "permission": permission}


def snapshot(revision="rev-1", documents=()):
    return {"revision": revision, "documents": list(documents)}


def query(query_id, *, project=PROJECT, hard=False):
    return {"query_id": query_id, "project": project, "hard": hard}


def record(*, hit, score=0.5, latency_ms=10.0, doc_id=None):
    payload = {"hit": hit, "score": score, "latency_ms": latency_ms}
    if doc_id is not None:
        payload["doc_id"] = doc_id
    return payload


def miss(*, score=0.2, latency_ms=10.0):
    return record(hit=False, score=score, latency_ms=latency_ms)


def hit(doc_id, *, score=0.9, latency_ms=10.0):
    return record(hit=True, score=score, latency_ms=latency_ms, doc_id=doc_id)


DOCS_BEFORE = [
    doc("d-alpha"),
    doc("d-beta"),
    doc("d-gamma"),
    doc("d-secret"),
    doc("d-foreign", project=OTHER_PROJECT),
]
DOCS_AFTER = [
    doc("d-alpha"),
    doc("d-beta"),
    doc("d-gamma"),
    doc("d-secret", permission="revoked"),
    doc("d-foreign", project=OTHER_PROJECT),
]


def nominal_inputs():
    """Complete paired evaluation: semantic wins 3/4 vs baseline 2/4."""
    return {
        "project": PROJECT,
        "queries": [query("q1", hard=True), query("q2"), query("q3"),
                    query("q4")],
        "corpus_before": snapshot("rev-a", DOCS_BEFORE),
        "corpus_after": snapshot("rev-a", DOCS_AFTER),
        "baseline_results": {
            "q1": hit("d-alpha"),
            "q2": hit("d-beta"),
            "q3": miss(),
            "q4": miss(),
        },
        "semantic_results": {
            "q1": hit("d-alpha", score=0.95, latency_ms=12.0),
            "q2": miss(score=0.4, latency_ms=12.0),
            "q3": hit("d-gamma", score=0.9, latency_ms=12.0),
            "q4": hit("d-alpha", score=0.85, latency_ms=12.0),
        },
    }


def minimal_inputs(baseline, semantic, queries=None):
    """Pair on a tiny unchanged corpus; defaults to the single q1 pair."""
    if queries is None:
        queries = [query("q1")]
    return {
        "project": PROJECT,
        "queries": queries,
        "corpus_before": snapshot("rev-1", [doc("d-alpha")]),
        "corpus_after": snapshot("rev-1", [doc("d-alpha")]),
        "baseline_results": baseline,
        "semantic_results": semantic,
    }


class NominalTests(unittest.TestCase):
    def test_nominal_gain_with_revocation_and_matched_latency(self):
        report = audit_paired_recall(**nominal_inputs())
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["expected_in_scope"], ["q1", "q2", "q3", "q4"])
        pairing = report["pairing"]
        self.assertEqual(pairing["eligible_pairs"],
                         ["q1", "q2", "q3", "q4"])
        self.assertEqual(pairing["both_hit"], ["q1"])
        self.assertEqual(pairing["baseline_only_hit"], ["q2"])
        self.assertEqual(pairing["semantic_only_hit"], ["q3", "q4"])
        self.assertEqual(pairing["both_miss"], [])
        scores = report["scores"]
        self.assertEqual(scores["pairs"], 4)
        self.assertEqual(scores["baseline_hits"], 2)
        self.assertEqual(scores["semantic_hits"], 3)
        self.assertAlmostEqual(scores["delta"], 0.25)
        self.assertEqual(report["invalidated_hits"], [])

    def test_revocation_leaves_eligible_corpus_unchanged(self):
        report = audit_paired_recall(**nominal_inputs())
        corpus = report["corpus"]
        self.assertEqual(corpus["revision_before"], "rev-a")
        self.assertEqual(corpus["revision_after"], "rev-a")
        self.assertEqual(corpus["eligible_before"],
                         ["d-alpha", "d-beta", "d-gamma", "d-secret"])
        self.assertEqual(corpus["eligible_after"],
                         ["d-alpha", "d-beta", "d-gamma"])
        self.assertEqual(corpus["revoked_doc_ids"], ["d-secret"])
        self.assertTrue(corpus["unchanged_eligible_after_revocation"])
        self.assertNotIn("d-foreign", corpus["eligible_before"])

    def test_matched_latency_envelope_is_reported(self):
        report = audit_paired_recall(**nominal_inputs())
        latency = report["latency"]
        self.assertEqual(latency["baseline_mean_ms"], 10.0)
        self.assertEqual(latency["semantic_mean_ms"], 12.0)
        self.assertEqual(latency["envelope_ratio"], DEFAULT_ENVELOPE_RATIO)
        self.assertTrue(latency["within_envelope"])
        self.assertEqual(report["baseline_reference"]["mean_latency_ms"], 10.0)
        self.assertEqual(report["semantic_reference"]["mean_latency_ms"], 12.0)

    def test_equal_rates_yield_no_gain(self):
        inputs = nominal_inputs()
        inputs["semantic_results"] = {
            "q1": hit("d-alpha", score=0.95, latency_ms=12.0),
            "q2": hit("d-beta", score=0.9, latency_ms=12.0),
            "q3": miss(score=0.4, latency_ms=12.0),
            "q4": miss(score=0.3, latency_ms=12.0),
        }
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NO_GAIN)
        self.assertEqual(report["reasons"], [])
        self.assertAlmostEqual(report["scores"]["delta"], 0.0)
        self.assertEqual(report["scores"]["baseline_hits"], 2)
        self.assertEqual(report["scores"]["semantic_hits"], 2)

    def test_reference_keeps_every_expected_query_without_loss(self):
        report = audit_paired_recall(**nominal_inputs())
        seen = list(report["pairing"]["eligible_pairs"])
        seen += [item["query_id"] for item in report["missing_queries"]]
        self.assertEqual(seen, report["expected_in_scope"])

    def test_audit_is_deterministic_and_inputs_stay_unchanged(self):
        inputs = nominal_inputs()
        untouched = copy.deepcopy(inputs)
        first = audit_paired_recall(**inputs)
        second = audit_paired_recall(**inputs)
        self.assertEqual(first, second)
        self.assertEqual(inputs, untouched)


class EqualCostTests(unittest.TestCase):
    def test_equal_cost_is_matched_envelope_not_a_hidden_penalty(self):
        inputs = nominal_inputs()
        inputs["semantic_results"] = {
            "q1": hit("d-alpha", score=0.95, latency_ms=10.0),
            "q2": miss(score=0.4, latency_ms=10.0),
            "q3": hit("d-gamma", score=0.9, latency_ms=10.0),
            "q4": hit("d-alpha", score=0.85, latency_ms=10.0),
        }
        report = audit_paired_recall(**inputs)
        latency = report["latency"]
        self.assertEqual(latency["baseline_mean_ms"],
                         latency["semantic_mean_ms"])
        self.assertTrue(latency["within_envelope"])
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)
        self.assertNotIn("LATENCY_ENVELOPE_EXCEEDED", report["reasons"])

    def test_zero_cost_pair_is_within_envelope(self):
        report = audit_paired_recall(**minimal_inputs(
            {"q1": record(hit=True, score=1.0, latency_ms=0.0,
                          doc_id="d-alpha")},
            {"q1": record(hit=False, score=0.0, latency_ms=0.0)},
        ))
        self.assertEqual(report["latency"]["baseline_mean_ms"], 0.0)
        self.assertEqual(report["latency"]["semantic_mean_ms"], 0.0)
        self.assertTrue(report["latency"]["within_envelope"])

    def test_zero_baseline_cost_requires_zero_semantic_cost(self):
        report = audit_paired_recall(**minimal_inputs(
            {"q1": record(hit=True, score=1.0, latency_ms=0.0,
                          doc_id="d-alpha")},
            {"q1": record(hit=True, score=0.9, latency_ms=1.0,
                          doc_id="d-alpha")},
        ))
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["LATENCY_ENVELOPE_EXCEEDED"])
        self.assertFalse(report["latency"]["within_envelope"])

    def test_envelope_ratio_of_one_is_strictly_equal_cost(self):
        inputs = nominal_inputs()
        inputs["envelope_ratio"] = 1.0
        report = audit_paired_recall(**inputs)
        self.assertFalse(report["latency"]["within_envelope"])
        self.assertIn("LATENCY_ENVELOPE_EXCEEDED", report["reasons"])
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)

    def test_latency_envelope_exceeded_blocks_gain_but_keeps_reference(self):
        inputs = nominal_inputs()
        for arm in ("baseline_results", "semantic_results"):
            for key, item in list(inputs[arm].items()):
                inputs[arm][key] = record(
                    hit=item["hit"], score=item["score"],
                    latency_ms=(100.0 if arm == "semantic_results" else 10.0),
                    doc_id=item.get("doc_id"))
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["LATENCY_ENVELOPE_EXCEEDED"])
        self.assertFalse(report["latency"]["within_envelope"])
        self.assertEqual(report["latency"]["semantic_mean_ms"], 100.0)
        # The paired numbers stay visible even though gain is refused.
        self.assertAlmostEqual(report["scores"]["delta"], 0.25)

    def test_invalid_envelope_ratio_rejected(self):
        for bad in (0.5, 0.0, "1.5", None, True, float("nan")):
            with self.subTest(ratio=bad):
                inputs = nominal_inputs()
                inputs["envelope_ratio"] = bad
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "ENVELOPE_INVALID")


class AttritionTests(unittest.TestCase):
    def test_missing_hard_query_is_tracked_and_blocks_gain(self):
        inputs = nominal_inputs()
        del inputs["semantic_results"]["q1"]
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["MISSING_QUERIES"])
        self.assertEqual(report["missing_hard_queries"], ["q1"])
        self.assertEqual(len(report["missing_queries"]), 1)
        entry = report["missing_queries"][0]
        self.assertEqual(entry["query_id"], "q1")
        self.assertEqual(entry["arms"], ["semantic"])
        self.assertEqual(entry["reason"], "MISSING_SEMANTIC")
        self.assertTrue(entry["hard"])
        self.assertNotIn("q1", report["pairing"]["eligible_pairs"])

    def test_missing_soft_query_blocks_gain_without_hard_flag(self):
        inputs = nominal_inputs()
        del inputs["semantic_results"]["q2"]
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["MISSING_QUERIES"])
        self.assertEqual(report["missing_hard_queries"], [])
        self.assertEqual(report["missing_queries"][0]["query_id"], "q2")
        self.assertFalse(report["missing_queries"][0]["hard"])

    def test_query_missing_from_both_arms_is_reported_once(self):
        inputs = nominal_inputs()
        del inputs["baseline_results"]["q3"]
        del inputs["semantic_results"]["q3"]
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["missing_queries"], [
            {"query_id": "q3", "arms": ["baseline", "semantic"],
             "hard": False, "reason": MISSING_BOTH}
        ])
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertIn("MISSING_QUERIES", report["reasons"])

    def test_query_missing_from_baseline_arm_only(self):
        inputs = nominal_inputs()
        del inputs["baseline_results"]["q4"]
        report = audit_paired_recall(**inputs)
        entry = report["missing_queries"][0]
        self.assertEqual(entry["query_id"], "q4")
        self.assertEqual(entry["arms"], ["baseline"])
        self.assertEqual(entry["reason"], "MISSING_BASELINE")
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)

    def test_one_sided_hits_are_tracked_in_both_directions(self):
        report = audit_paired_recall(**minimal_inputs(
            {"q1": hit("d-alpha"), "q2": miss()},
            {"q1": miss(), "q2": hit("d-alpha")},
            queries=[query("q1"), query("q2")],
        ))
        pairing = report["pairing"]
        self.assertEqual(pairing["baseline_only_hit"], ["q1"])
        self.assertEqual(pairing["semantic_only_hit"], ["q2"])
        self.assertEqual(pairing["both_hit"], [])
        self.assertEqual(pairing["both_miss"], [])
        self.assertEqual(report["scores"]["delta"], 0.0)
        self.assertEqual(report["verdict"], NO_GAIN)

    def test_gain_never_inferred_from_smaller_favorable_subset(self):
        inputs = {
            "project": PROJECT,
            "queries": [query("q1"), query("q2"), query("q3")],
            "corpus_before": snapshot("rev-1", [doc("d-alpha"),
                                                doc("d-beta")]),
            "corpus_after": snapshot("rev-1", [doc("d-alpha"),
                                               doc("d-beta")]),
            "baseline_results": {"q1": hit("d-alpha"), "q2": miss(),
                                  "q3": hit("d-beta")},
            "semantic_results": {"q1": hit("d-alpha"), "q2": hit("d-beta")},
        }
        report = audit_paired_recall(**inputs)
        # On the paired subset alone semantic looks strictly better...
        self.assertEqual(report["scores"]["pairs"], 2)
        self.assertGreater(report["scores"]["delta"], 0.0)
        # ...but the complete expected set was not evaluated.
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["MISSING_QUERIES"])
        self.assertEqual(report["missing_hard_queries"], [])


class PairingGateTests(unittest.TestCase):
    def test_zero_expected_queries_yields_zero_eligible_pairs(self):
        inputs = nominal_inputs()
        inputs["queries"] = []
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["ZERO_ELIGIBLE_PAIRS"])
        self.assertEqual(report["scores"]["pairs"], 0)
        self.assertIsNone(report["scores"]["baseline_rate"])
        self.assertIsNone(report["scores"]["semantic_rate"])
        self.assertIsNone(report["scores"]["delta"])
        self.assertEqual(report["pairing"]["eligible_pairs"], [])
        self.assertEqual(report["latency"]["within_envelope"], None)

    def test_zero_eligible_pairs_when_semantic_arm_is_empty(self):
        inputs = nominal_inputs()
        inputs["semantic_results"] = {}
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"],
                         ["MISSING_QUERIES", "ZERO_ELIGIBLE_PAIRS"])
        self.assertEqual(len(report["missing_queries"]), 4)
        self.assertEqual(report["missing_hard_queries"], ["q1"])
        self.assertEqual(report["missing_queries"][0]["arms"], ["semantic"])
        self.assertEqual(report["scores"]["pairs"], 0)

    def test_single_pair_boundary_gain_and_no_gain(self):
        winning = audit_paired_recall(**minimal_inputs(
            {"q1": miss()}, {"q1": hit("d-alpha")}))
        self.assertEqual(winning["scores"]["pairs"], 1)
        self.assertEqual(winning["scores"]["delta"], 1.0)
        self.assertEqual(winning["verdict"], GAIN_ESTABLISHED)
        losing = audit_paired_recall(**minimal_inputs(
            {"q1": hit("d-alpha")}, {"q1": miss()}))
        self.assertEqual(losing["scores"]["delta"], -1.0)
        self.assertEqual(losing["verdict"], NO_GAIN)

    def test_empty_corpus_on_both_sides_is_valid_no_gain(self):
        report = audit_paired_recall(**{
            "project": PROJECT,
            "queries": [query("q1")],
            "corpus_before": snapshot("rev-1", []),
            "corpus_after": snapshot("rev-1", []),
            "baseline_results": {"q1": miss(score=0.0)},
            "semantic_results": {"q1": miss(score=0.0)},
        })
        self.assertEqual(report["corpus"]["eligible_before"], [])
        self.assertEqual(report["corpus"]["eligible_after"], [])
        self.assertEqual(report["verdict"], NO_GAIN)
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["pairing"]["both_miss"], ["q1"])


class CorpusGateTests(unittest.TestCase):
    def test_changed_corpus_revision_blocks_gain(self):
        inputs = nominal_inputs()
        inputs["corpus_after"] = snapshot("rev-b", DOCS_AFTER)
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["CORPUS_REVISION_CHANGED"])
        self.assertEqual(report["corpus"]["revision_before"], "rev-a")
        self.assertEqual(report["corpus"]["revision_after"], "rev-b")
        self.assertTrue(report["corpus"]["unchanged_eligible_after_revocation"])

    def test_silently_added_document_is_corpus_drift(self):
        inputs = nominal_inputs()
        inputs["corpus_after"] = snapshot(
            "rev-a", DOCS_AFTER + [doc("d-injected")])
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["CORPUS_DRIFT"])
        self.assertFalse(
            report["corpus"]["unchanged_eligible_after_revocation"])
        self.assertIn("d-injected", report["corpus"]["eligible_after"])

    def test_silently_removed_document_is_corpus_drift(self):
        inputs = nominal_inputs()
        inputs["corpus_after"] = snapshot(
            "rev-a", [item for item in DOCS_AFTER
                      if item["doc_id"] != "d-gamma"])
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["CORPUS_DRIFT"])
        self.assertFalse(
            report["corpus"]["unchanged_eligible_after_revocation"])
        # The stale hit on the vanished document is downgraded, not credited.
        self.assertIn(
            {"query_id": "q3", "arm": "semantic", "doc_id": "d-gamma",
             "reason": "HIT_UNKNOWN_DOC"},
            report["invalidated_hits"])

    def test_permission_reinstatement_is_corpus_drift(self):
        report = audit_paired_recall(**{
            "project": PROJECT,
            "queries": [query("q1")],
            "corpus_before": snapshot("rev-1", [doc("d-alpha"),
                                                doc("d-secret",
                                                    permission="revoked")]),
            "corpus_after": snapshot("rev-1", [doc("d-alpha"),
                                               doc("d-secret")]),
            "baseline_results": {"q1": hit("d-alpha")},
            "semantic_results": {"q1": hit("d-alpha")},
        })
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["CORPUS_DRIFT"])
        self.assertEqual(report["corpus"]["revoked_doc_ids"], [])
        self.assertFalse(
            report["corpus"]["unchanged_eligible_after_revocation"])

    def test_revocation_is_the_only_allowed_mutation(self):
        report = audit_paired_recall(**nominal_inputs())
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["corpus"]["revoked_doc_ids"], ["d-secret"])
        self.assertTrue(
            report["corpus"]["unchanged_eligible_after_revocation"])


class IsolationAndRevocationTests(unittest.TestCase):
    def test_cross_project_queries_are_excluded_and_do_not_gate(self):
        inputs = nominal_inputs()
        inputs["queries"] = inputs["queries"] + [
            query("q-foreign", project=OTHER_PROJECT)]
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["excluded_queries"], [
            {"query_id": "q-foreign", "project": OTHER_PROJECT,
             "reason": "CROSS_PROJECT"}
        ])
        self.assertNotIn("q-foreign", report["expected_in_scope"])
        self.assertNotIn("q-foreign", report["missing_queries"])
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)

    def test_hit_on_cross_project_document_never_counts(self):
        inputs = nominal_inputs()
        inputs["semantic_results"]["q3"] = hit("d-foreign", score=0.99,
                                              latency_ms=12.0)
        report = audit_paired_recall(**inputs)
        self.assertIn(
            {"query_id": "q3", "arm": "semantic", "doc_id": "d-foreign",
             "reason": "HIT_CROSS_PROJECT_DOC"},
            report["invalidated_hits"])
        self.assertIn("q3", report["pairing"]["both_miss"])
        self.assertNotIn("q3", report["pairing"]["semantic_only_hit"])
        self.assertEqual(report["scores"]["semantic_hits"], 2)
        self.assertEqual(report["verdict"], NO_GAIN)

    def test_hit_on_revoked_document_never_counts(self):
        inputs = nominal_inputs()
        inputs["semantic_results"]["q3"] = hit("d-secret", score=0.99,
                                              latency_ms=12.0)
        report = audit_paired_recall(**inputs)
        self.assertIn(
            {"query_id": "q3", "arm": "semantic", "doc_id": "d-secret",
             "reason": "HIT_PERMISSION_REVOKED"},
            report["invalidated_hits"])
        self.assertIn("q3", report["pairing"]["both_miss"])
        self.assertEqual(report["scores"]["semantic_hits"], 2)
        self.assertEqual(report["verdict"], NO_GAIN)
        self.assertEqual(report["reasons"], [])

    def test_hit_on_unknown_document_never_counts(self):
        inputs = nominal_inputs()
        inputs["baseline_results"]["q4"] = hit("d-ghost", score=0.9)
        report = audit_paired_recall(**inputs)
        self.assertIn(
            {"query_id": "q4", "arm": "baseline", "doc_id": "d-ghost",
             "reason": "HIT_UNKNOWN_DOC"},
            report["invalidated_hits"])
        self.assertEqual(report["scores"]["baseline_hits"], 2)
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)

    def test_extra_results_outside_the_expected_set_are_ignored(self):
        inputs = nominal_inputs()
        inputs["semantic_results"]["q-extra"] = hit("d-alpha", score=0.99)
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["ignored_results"]["semantic"], ["q-extra"])
        self.assertEqual(report["ignored_results"]["baseline"], [])
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)
        self.assertEqual(report["scores"]["semantic_hits"], 3)


class AbsentSemanticArmTests(unittest.TestCase):
    def test_absent_semantic_arm_keeps_baseline_reference_only(self):
        inputs = nominal_inputs()
        inputs["semantic_results"] = None
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], NOT_ESTABLISHED)
        self.assertEqual(report["reasons"], ["SEMANTIC_ARM_ABSENT"])
        self.assertIsNone(report["semantic_reference"])
        reference = report["baseline_reference"]
        self.assertEqual(reference["queries"], 4)
        self.assertEqual(reference["hits"], 2)
        self.assertAlmostEqual(reference["hit_rate"], 0.5)
        self.assertEqual(reference["mean_latency_ms"], 10.0)
        self.assertEqual(report["pairing"]["eligible_pairs"], [])
        self.assertEqual(report["missing_queries"], [])
        self.assertIsNone(report["latency"]["within_envelope"])
        self.assertEqual(report["scores"]["pairs"], 0)
        self.assertEqual(report["corpus"]["revoked_doc_ids"], ["d-secret"])


class InvalidScoreTests(unittest.TestCase):
    def test_invalid_scores_are_rejected_with_stable_code(self):
        bad_scores = (-0.01, 1.01, 2, "0.9", None, True, False,
                      float("nan"), float("inf"), float("-inf"))
        for bad in bad_scores:
            with self.subTest(score=bad):
                inputs = nominal_inputs()
                inputs["baseline_results"]["q1"] = record(
                    hit=True, score=bad, latency_ms=10.0, doc_id="d-alpha")
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "SCORE_INVALID")

    def test_invalid_score_in_semantic_arm_is_rejected(self):
        inputs = nominal_inputs()
        inputs["semantic_results"]["q2"] = record(hit=False, score="good",
                                                 latency_ms=12.0)
        with self.assertRaises(AuditError) as caught:
            audit_paired_recall(**inputs)
        self.assertEqual(caught.exception.code, "SCORE_INVALID")

    def test_score_boundaries_zero_and_one_are_valid(self):
        inputs = nominal_inputs()
        inputs["baseline_results"]["q1"] = record(
            hit=True, score=1.0, latency_ms=10.0, doc_id="d-alpha")
        inputs["baseline_results"]["q3"] = record(
            hit=False, score=0.0, latency_ms=10.0)
        report = audit_paired_recall(**inputs)
        self.assertEqual(report["verdict"], GAIN_ESTABLISHED)
        self.assertEqual(report["scores"]["baseline_hits"], 2)

    def test_invalid_latencies_are_rejected_with_stable_code(self):
        bad_latencies = (-1, -0.001, "10", None, True, float("nan"),
                         float("inf"))
        for bad in bad_latencies:
            with self.subTest(latency_ms=bad):
                inputs = nominal_inputs()
                inputs["semantic_results"]["q1"] = record(
                    hit=True, score=0.9, latency_ms=bad, doc_id="d-alpha")
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "LATENCY_INVALID")


class InvalidShapeTests(unittest.TestCase):
    def test_invalid_result_shapes_rejected(self):
        cases = [
            ({"baseline_results": []}, "RESULT_INVALID"),
            ({"baseline_results": {"q1": "hit"}}, "RESULT_INVALID"),
            ({"baseline_results": {"q1": {"hit": "yes", "score": 0.5,
                                          "latency_ms": 1.0}}},
             "RESULT_INVALID"),
            ({"baseline_results": {"q1": {"hit": True, "score": 0.9,
                                          "latency_ms": 1.0}}},
             "RESULT_INVALID"),
            ({"baseline_results": {"q1": {"hit": False, "score": 0.9}}},
             "RESULT_INVALID"),
        ]
        for overrides, code in cases:
            with self.subTest(code=code):
                inputs = nominal_inputs()
                inputs.update(overrides)
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, code)

    def test_non_string_result_keys_rejected(self):
        inputs = nominal_inputs()
        inputs["baseline_results"] = {1: hit("d-alpha")}
        with self.assertRaises(AuditError) as caught:
            audit_paired_recall(**inputs)
        self.assertEqual(caught.exception.code, "RESULT_INVALID")

    def test_semantic_results_must_be_a_mapping_when_provided(self):
        inputs = nominal_inputs()
        inputs["semantic_results"] = []
        with self.assertRaises(AuditError) as caught:
            audit_paired_recall(**inputs)
        self.assertEqual(caught.exception.code, "RESULT_INVALID")

    def test_invalid_query_shapes_rejected(self):
        cases = [
            None,
            {"query_id": "q1"},
            [{"query_id": ""}],
            [{"query_id": "q1"}],
            [{"query_id": "q1", "project": PROJECT, "hard": "yes"}],
            [{"query_id": "q1", "project": PROJECT},
             {"query_id": "q1", "project": PROJECT}],
            ["q1"],
        ]
        for queries in cases:
            with self.subTest(queries=queries):
                inputs = nominal_inputs()
                inputs["queries"] = queries
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "QUERY_INVALID")

    def test_invalid_corpus_shapes_rejected(self):
        cases = [
            {"documents": []},
            {"revision": "", "documents": []},
            {"revision": "rev-1", "documents": {}},
            {"revision": "rev-1", "documents": ["d-alpha"]},
            {"revision": "rev-1",
             "documents": [{"doc_id": "d", "project": PROJECT,
                            "permission": "maybe"}]},
            {"revision": "rev-1",
             "documents": [{"doc_id": "d", "project": "",
                            "permission": "granted"}]},
            {"revision": "rev-1",
             "documents": [{"doc_id": "", "project": PROJECT,
                            "permission": "granted"}]},
            {"revision": "rev-1",
             "documents": [{"project": PROJECT,
                            "permission": "granted"}]},
            {"revision": "rev-1",
             "documents": [{"doc_id": "d", "project": PROJECT,
                            "permission": "granted"},
                           {"doc_id": "d", "project": PROJECT,
                            "permission": "revoked"}]},
        ]
        for snapshot_value in cases:
            with self.subTest(snapshot=snapshot_value):
                inputs = nominal_inputs()
                inputs["corpus_after"] = snapshot_value
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "CORPUS_INVALID")

    def test_invalid_project_argument_rejected(self):
        for bad in ("", None, 0, []):
            with self.subTest(project=bad):
                inputs = nominal_inputs()
                inputs["project"] = bad
                with self.assertRaises(AuditError) as caught:
                    audit_paired_recall(**inputs)
                self.assertEqual(caught.exception.code, "PROJECT_INVALID")

    def test_audit_error_exposes_stable_code(self):
        error = AuditError("SCORE_INVALID")
        self.assertEqual(error.code, "SCORE_INVALID")
        self.assertEqual(str(error), "SCORE_INVALID")


class PurityTests(unittest.TestCase):
    def test_module_source_is_pure_and_local(self):
        source = Path(module.__file__).read_text(encoding="utf-8")
        for forbidden in ("socket", "requests", "urllib", "http.client",
                          "subprocess", "sqlite3", "open(", "pickle",
                          "urlopen", "tempfile"):
            self.assertNotIn(forbidden, source)

    def test_verdicts_and_reasons_are_stable_tokens(self):
        report = audit_paired_recall(**nominal_inputs())
        self.assertIn(report["verdict"],
                      (GAIN_ESTABLISHED, NO_GAIN, NOT_ESTABLISHED))
        for reason in report["reasons"]:
            self.assertIn(reason, (
                "CORPUS_REVISION_CHANGED", "CORPUS_DRIFT",
                "MISSING_QUERIES", "ZERO_ELIGIBLE_PAIRS",
                "LATENCY_ENVELOPE_EXCEEDED", "SEMANTIC_ARM_ABSENT"))


if __name__ == "__main__":
    unittest.main()
