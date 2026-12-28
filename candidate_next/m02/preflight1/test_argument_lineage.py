"""Deterministic acceptance tests for the B113 evidence-preserving argument lineage.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02/preflight1 -p test_argument_lineage.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no authority.  This file asserts the B113 acceptance contract:
positive multi-premise decision with an independent unaffected branch, every
admission refusal, deterministic propagation of missing/conflicting/stale/
revoked/unknown premise status, masking of revoked source details and
preservation of unrelated supported claims.
"""
from __future__ import annotations

import json
import unittest

from argument_lineage import (
    CONCLUSION,
    INFERENCE,
    PREMISE,
    SUBCLAIM,
    InvalidLineage,
    evaluate,
)

DA = "a" * 64
DB = "b" * 64
DC = "c" * 64
DD = "d" * 64
DE = "e" * 64


def premise(nid, claim, source, revision, digest, value=None):
    node = {"id": nid, "kind": PREMISE, "fact": "OBSERVED", "claim": claim,
            "source": source, "revision": revision, "digest": digest}
    if value is not None:
        node["value"] = value
    return node


def derived(nid, kind, supports, asserts_complete=None):
    node = {"id": nid, "kind": kind, "fact": "INFERRED", "supports": list(supports)}
    if asserts_complete is not None:
        node["asserts_complete"] = asserts_complete
    return node


def source(sid, rights="ACTIVE", current_revision=None, revisions=None):
    record = {"source": sid, "rights": rights}
    if current_revision is not None:
        record["current_revision"] = current_revision
    if revisions is not None:
        record["revisions"] = revisions
    return record


def result(nodes, authorization="auth:receipt-1"):
    return {"authorization": authorization, "nodes": nodes}


def evidence(records):
    return {"sources": records}


def node(evaluation, nid):
    return next(n for n in evaluation["nodes"] if n["id"] == nid)


def _positive_fixture():
    """Multi-premise decision plus one independent branch, all evidence current."""
    nodes = [
        premise("p1", "config_flag_enabled", "src:config", "r1", DA, True),
        premise("p2", "metric_within_budget", "src:metric", "r1", DB, 7),
        premise("p3", "log_no_errors", "src:log", "r1", DC, True),
        premise("p4", "policy_document_present", "src:policy", "r1", DD),
        derived("s1", SUBCLAIM, ["p1", "p2"]),
        derived("i1", INFERENCE, ["s1", "p3"]),
        derived("c1", CONCLUSION, ["i1"], asserts_complete=True),
        derived("c2", CONCLUSION, ["p4"], asserts_complete=True),
    ]
    records = [
        source("src:config", current_revision="r1", revisions={"r1": DA}),
        source("src:metric", current_revision="r1", revisions={"r1": DB}),
        source("src:log", current_revision="r1", revisions={"r1": DC}),
        source("src:policy", current_revision="r1", revisions={"r1": DD}),
    ]
    return nodes, evidence(records)


class ArgumentLineageTests(unittest.TestCase):
    def test_positive_multi_premise_decision_and_independent_branch(self):
        nodes, ev = _positive_fixture()
        evaluation = evaluate(result(nodes), ev)
        self.assertEqual(evaluation["status"], "LINEAGE_ADMITTED")
        self.assertEqual(evaluation["authorization"], "auth:receipt-1")
        self.assertFalse(evaluation["authority_granted"])
        self.assertEqual([n["id"] for n in evaluation["nodes"]],
                         ["c1", "c2", "i1", "p1", "p2", "p3", "p4", "s1"])
        for nid in ("p1", "p2", "p3", "p4", "s1", "i1", "c1", "c2"):
            self.assertEqual(node(evaluation, nid)["status"], "SUPPORTED", nid)
        for nid in ("s1", "i1", "c1", "c2"):
            self.assertTrue(node(evaluation, nid)["established"], nid)
        self.assertEqual(node(evaluation, "c1")["supports"], ["i1"])
        # Input order of supports is normalized deterministically.
        self.assertEqual(node(evaluation, "i1")["supports"], ["p3", "s1"])
        p1 = node(evaluation, "p1")
        self.assertEqual((p1["source"], p1["revision"], p1["digest"], p1["value"]),
                         ("src:config", "r1", DA, True))
        self.assertFalse(p1["masked"])
        self.assertEqual(evaluation["supported_conclusions"], ["c1", "c2"])
        self.assertEqual(evaluation["non_supported_conclusions"], [])

    def test_deterministic_output_and_node_order_independence(self):
        nodes, ev = _positive_fixture()
        first = evaluate(result(nodes), ev)
        second = evaluate(result(nodes), ev)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        reordered = evaluate(result(list(reversed(nodes))), ev)
        self.assertEqual(json.dumps(reordered, sort_keys=True), json.dumps(first, sort_keys=True))

    def test_cycle_refused(self):
        nodes, ev = _positive_fixture()
        mutual = [premise("p1", "config_flag_enabled", "src:config", "r1", DA),
                  derived("s1", SUBCLAIM, ["i1"]),
                  derived("i1", INFERENCE, ["s1"]),
                  derived("c1", CONCLUSION, ["s1"], asserts_complete=True)]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(mutual), ev)
        self.assertEqual(caught.exception.reason, "CYCLE")
        self_loop = [derived("c1", CONCLUSION, ["c1"])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(self_loop), ev)
        self.assertEqual(caught.exception.reason, "CYCLE")

    def test_disconnected_support_refused(self):
        nodes, ev = _positive_fixture()
        dangling = [premise("p1", "config_flag_enabled", "src:config", "r1", DA),
                    derived("c1", CONCLUSION, ["p1", "p_absent"])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(dangling), ev)
        self.assertEqual(caught.exception.reason, "DISCONNECTED_SUPPORT")
        empty = [premise("p1", "config_flag_enabled", "src:config", "r1", DA),
                 derived("c1", CONCLUSION, [])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(empty), ev)
        self.assertEqual(caught.exception.reason, "DISCONNECTED_SUPPORT")

    def test_duplicate_identity_refused(self):
        nodes, ev = _positive_fixture()
        duplicate_node = [premise("p1", "claim_a", "src:config", "r1", DA),
                          premise("p1", "claim_b", "src:metric", "r1", DB),
                          derived("c1", CONCLUSION, ["p1"])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(duplicate_node), ev)
        self.assertEqual(caught.exception.reason, "DUPLICATE_IDENTITY")
        duplicate_source = [premise("p1", "claim_a", "src:config", "r1", DA),
                             derived("c1", CONCLUSION, ["p1"])]
        duplicate_ev = evidence([source("src:config", current_revision="r1", revisions={"r1": DA}),
                                 source("src:config", current_revision="r1", revisions={"r1": DA})])
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(duplicate_source), duplicate_ev)
        self.assertEqual(caught.exception.reason, "DUPLICATE_IDENTITY")

    def test_digest_mismatch_refused(self):
        misquoted = [premise("p1", "config_flag_enabled", "src:config", "r1", DB),
                     derived("c1", CONCLUSION, ["p1"], asserts_complete=True)]
        ev = evidence([source("src:config", current_revision="r1", revisions={"r1": DA})])
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(misquoted), ev)
        self.assertEqual(caught.exception.reason, "DIGEST_MISMATCH")
        self.assertIn("src:config", str(caught.exception))

    def test_false_complete_conclusion_refused(self):
        stale_ev = evidence([source("src:config", current_revision="r2",
                                    revisions={"r1": DA, "r2": DE})])
        false_conclusion = [premise("p1", "config_flag_enabled", "src:config", "r1", DA),
                            derived("c1", CONCLUSION, ["p1"], asserts_complete=True)]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(false_conclusion), stale_ev)
        self.assertEqual(caught.exception.reason, "FALSE_COMPLETE_CONCLUSION")
        # Completeness claims are checked on every derived node, not only conclusions.
        false_subclaim = [premise("p1", "config_flag_enabled", "src:gone", "r1", DA),
                          derived("s1", SUBCLAIM, ["p1"], asserts_complete=True),
                          derived("c1", CONCLUSION, ["s1"])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(false_subclaim), evidence([]))
        self.assertEqual(caught.exception.reason, "FALSE_COMPLETE_CONCLUSION")

    def test_unsupported_conclusion_reported_not_established(self):
        missing_source = [premise("p1", "config_flag_enabled", "src:gone", "r1", DA),
                          derived("c1", CONCLUSION, ["p1"])]
        evaluation = evaluate(result(missing_source), evidence([]))
        self.assertEqual(evaluation["status"], "LINEAGE_ADMITTED")
        self.assertEqual(node(evaluation, "p1")["status"], "MISSING")
        conclusion = node(evaluation, "c1")
        self.assertEqual(conclusion["status"], "MISSING_SUPPORT")
        self.assertFalse(conclusion["established"])
        self.assertFalse(conclusion["asserts_complete"])
        self.assertEqual(evaluation["supported_conclusions"], [])
        self.assertEqual(evaluation["non_supported_conclusions"], ["c1"])

    def test_source_rights_change_masks_revoked_and_preserves_unrelated_claims(self):
        nodes = [premise("p1", "config_flag_enabled", "src:config", "r1", DA, True),
                 derived("s1", SUBCLAIM, ["p1"]),
                 derived("c1", CONCLUSION, ["s1"]),
                 premise("p4", "policy_document_present", "src:policy", "r1", DD),
                 derived("c2", CONCLUSION, ["p4"], asserts_complete=True)]
        ev = evidence([source("src:config", rights="REVOKED",
                              current_revision="r1", revisions={"r1": DA}),
                       source("src:policy", current_revision="r1", revisions={"r1": DD})])
        evaluation = evaluate(result(nodes), ev)
        masked = node(evaluation, "p1")
        self.assertEqual(masked["status"], "REVOKED")
        self.assertTrue(masked["masked"])
        self.assertEqual((masked["source"], masked["revision"], masked["digest"], masked["value"]),
                         (None, None, None, None))
        self.assertEqual(node(evaluation, "s1")["status"], "REVOKED_SUPPORT")
        self.assertEqual(node(evaluation, "c1")["status"], "REVOKED_SUPPORT")
        self.assertFalse(node(evaluation, "c1")["established"])
        # The unrelated supported branch is preserved untouched.
        self.assertEqual(node(evaluation, "c2")["status"], "SUPPORTED")
        self.assertTrue(node(evaluation, "c2")["established"])
        self.assertEqual(evaluation["supported_conclusions"], ["c2"])
        self.assertEqual(evaluation["non_supported_conclusions"], ["c1"])
        # No revoked source detail leaks anywhere in the evaluation.
        serialized = json.dumps(evaluation, sort_keys=True)
        self.assertNotIn("src:config", serialized)
        self.assertNotIn(DA, serialized)

    def test_premise_status_propagation_matrix(self):
        cases = {
            "missing": ([premise("p1", "claim_a", "src:gone", "r1", DA),
                        derived("c1", CONCLUSION, ["p1"])],
                       evidence([]), "MISSING"),
            "conflicting_bindings": ([premise("p1", "claim_a", "src:a", "r1", DA, 2),
                                      premise("p2", "claim_a", "src:b", "r1", DB, 3),
                                      derived("c1", CONCLUSION, ["p1", "p2"])],
                                     evidence([source("src:a", current_revision="r1", revisions={"r1": DA}),
                                               source("src:b", current_revision="r1", revisions={"r1": DB})]),
                                     "CONFLICTING"),
            "conflicting_values_same_binding": ([premise("p1", "claim_a", "src:a", "r1", DA, 2),
                                                 premise("p2", "claim_a", "src:a", "r1", DA, 3),
                                                 derived("c1", CONCLUSION, ["p1", "p2"])],
                                                evidence([source("src:a", current_revision="r1", revisions={"r1": DA})]),
                                                "CONFLICTING"),
            "stale_attested_revision": ([premise("p1", "claim_a", "src:a", "r1", DA),
                                         derived("c1", CONCLUSION, ["p1"])],
                                        evidence([source("src:a", current_revision="r2",
                                                         revisions={"r1": DA, "r2": DE})]), "STALE"),
            "stale_superseded_revision": ([premise("p1", "claim_a", "src:a", "r1", DA),
                                           derived("c1", CONCLUSION, ["p1"])],
                                          evidence([source("src:a", current_revision="r2",
                                                           revisions={"r2": DE})]), "STALE"),
            "revoked": ([premise("p1", "claim_a", "src:a", "r1", DA),
                         derived("c1", CONCLUSION, ["p1"])],
                        evidence([source("src:a", rights="REVOKED", current_revision="r1",
                                         revisions={"r1": DA})]), "REVOKED"),
            "unknown_unverifiable_digest": ([premise("p1", "claim_a", "src:a", "r1", DA),
                                             derived("c1", CONCLUSION, ["p1"])],
                                            evidence([source("src:a", current_revision="r1",
                                                             revisions={"r1": None})]), "UNKNOWN"),
            "unknown_unattested_revision": ([premise("p1", "claim_a", "src:a", "r1", DA),
                                             derived("c1", CONCLUSION, ["p1"])],
                                            evidence([source("src:a", revisions={"r9": DE})]), "UNKNOWN"),
        }
        for label, (nodes, ev, expected) in cases.items():
            with self.subTest(case=label):
                evaluation = evaluate(result(nodes), ev)
                self.assertEqual(node(evaluation, "p1")["status"], expected)
                if label == "conflicting_bindings":
                    self.assertEqual(node(evaluation, "p2")["status"], expected)
                conclusion = node(evaluation, "c1")
                self.assertEqual(conclusion["status"], f"{expected}_SUPPORT")
                self.assertFalse(conclusion["established"])
                self.assertEqual(evaluation["non_supported_conclusions"], ["c1"])

    def test_propagation_precedence_is_deterministic(self):
        nodes = [
            premise("p_rev", "claim_rev", "src:revoked", "r1", DA),
            premise("p_stale", "claim_stale", "src:stale", "r1", DA),
            premise("p_missing", "claim_missing", "src:gone", "r1", DA),
            premise("p_conflict_a", "claim_conflict", "src:a", "r1", DA),
            premise("p_conflict_b", "claim_conflict", "src:b", "r1", DB),
            premise("p_unknown", "claim_unknown", "src:unknown", "r1", DA),
            premise("p_ok", "claim_ok", "src:ok", "r1", DA),
            derived("c1", CONCLUSION, ["p_rev", "p_stale"]),
            derived("c2", CONCLUSION, ["p_conflict_a", "p_missing"]),
            derived("c3", CONCLUSION, ["p_missing", "p_stale"]),
            derived("c4", CONCLUSION, ["p_stale", "p_unknown"]),
            derived("c5", CONCLUSION, ["p_ok", "p_stale"]),
            derived("c6", CONCLUSION, ["p_ok"]),
        ]
        ev = evidence([
            source("src:revoked", rights="REVOKED", current_revision="r1", revisions={"r1": DA}),
            source("src:stale", current_revision="r2", revisions={"r1": DA, "r2": DE}),
            source("src:a", current_revision="r1", revisions={"r1": DA}),
            source("src:b", current_revision="r1", revisions={"r1": DB}),
            source("src:unknown", current_revision="r1", revisions={"r1": None}),
            source("src:ok", current_revision="r1", revisions={"r1": DA}),
        ])
        evaluation = evaluate(result(nodes), ev)
        expected = {"p_rev": "REVOKED", "p_stale": "STALE", "p_missing": "MISSING",
                    "p_conflict_a": "CONFLICTING", "p_conflict_b": "CONFLICTING",
                    "p_unknown": "UNKNOWN", "p_ok": "SUPPORTED",
                    "c1": "REVOKED_SUPPORT", "c2": "CONFLICTING_SUPPORT",
                    "c3": "MISSING_SUPPORT", "c4": "STALE_SUPPORT",
                    "c5": "STALE_SUPPORT", "c6": "SUPPORTED"}
        for nid, status in expected.items():
            self.assertEqual(node(evaluation, nid)["status"], status, nid)
        self.assertEqual(evaluation["supported_conclusions"], ["c6"])
        self.assertEqual(evaluation["non_supported_conclusions"], ["c1", "c2", "c3", "c4", "c5"])

    def test_transitive_propagation_through_subclaim_and_inference(self):
        stale_ev = evidence([source("src:a", current_revision="r2", revisions={"r1": DA, "r2": DE})])
        nodes = [premise("p1", "claim_a", "src:a", "r1", DA),
                 derived("s1", SUBCLAIM, ["p1"]),
                 derived("i1", INFERENCE, ["s1"]),
                 derived("c1", CONCLUSION, ["i1"])]
        evaluation = evaluate(result(nodes), stale_ev)
        self.assertEqual(node(evaluation, "p1")["status"], "STALE")
        for nid in ("s1", "i1", "c1"):
            self.assertEqual(node(evaluation, nid)["status"], "STALE_SUPPORT", nid)
            self.assertFalse(node(evaluation, nid)["established"], nid)
        self.assertEqual(evaluation["non_supported_conclusions"], ["c1"])

    def test_inference_vs_observed_typing_refused(self):
        nodes, ev = _positive_fixture()
        premise_inferring = [premise("p1", "claim_a", "src:config", "r1", DA) | {"supports": ["p2"]},
                             premise("p2", "claim_b", "src:config", "r1", DA),
                             derived("c1", CONCLUSION, ["p1"])]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(premise_inferring), ev)
        self.assertEqual(caught.exception.reason, "PREMISE_CANNOT_INFER")
        observing_conclusion = [premise("p1", "claim_a", "src:config", "r1", DA),
                                derived("c1", CONCLUSION, ["p1"]) | {"source": "src:config"}]
        with self.assertRaises(InvalidLineage) as caught:
            evaluate(result(observing_conclusion), ev)
        self.assertEqual(caught.exception.reason, "DERIVED_CANNOT_OBSERVE")

    def test_node_shape_and_fact_marker_refused(self):
        nodes, ev = _positive_fixture()
        cases = {
            "premise marked inferred": [premise("p1", "claim_a", "src:config", "r1", DA) | {"fact": "INFERRED"},
                                        derived("c1", CONCLUSION, ["p1"])],
            "derived marked observed": [premise("p1", "claim_a", "src:config", "r1", DA),
                                        derived("c1", CONCLUSION, ["p1"]) | {"fact": "OBSERVED"}],
            "unknown kind": [{"id": "x1", "kind": "THEORY", "fact": "INFERRED", "supports": ["p1"]}],
            "missing digest": [{"id": "p1", "kind": PREMISE, "fact": "OBSERVED", "claim": "claim_a",
                                "source": "src:config", "revision": "r1"}],
            "bad digest format": [premise("p1", "claim_a", "src:config", "r1", "NOT_HEX"),
                                  derived("c1", CONCLUSION, ["p1"])],
            "non finite value": [premise("p1", "claim_a", "src:config", "r1", DA, value=float("nan")),
                                 derived("c1", CONCLUSION, ["p1"])],
            "repeated support": [premise("p1", "claim_a", "src:config", "r1", DA),
                                  derived("c1", CONCLUSION, ["p1", "p1"])],
            "non identifier support": [premise("p1", "claim_a", "src:config", "r1", DA),
                                       derived("c1", CONCLUSION, ["not an id!"])],
        }
        for label, bad_nodes in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(InvalidLineage) as caught:
                    evaluate(result(bad_nodes), ev)
                self.assertEqual(caught.exception.reason, "MALFORMED_NODE")

    def test_envelope_and_evidence_validation(self):
        nodes, ev = _positive_fixture()
        envelope_cases = {
            "missing authorization": {"nodes": nodes},
            "extra envelope key": {"authorization": "auth:x", "nodes": nodes, "extra": 1},
            "empty nodes": {"authorization": "auth:x", "nodes": []},
            "nodes not a list": {"authorization": "auth:x", "nodes": {"p1": {}}},
            "bad authorization": {"authorization": "", "nodes": nodes},
        }
        for label, bad_result in envelope_cases.items():
            with self.subTest(case=label):
                with self.assertRaises(InvalidLineage) as caught:
                    evaluate(bad_result, ev)
                self.assertEqual(caught.exception.reason, "MALFORMED_ENVELOPE")
        with self.subTest(case="node bound"):
            with self.assertRaises(InvalidLineage) as caught:
                evaluate(result([premise(f"p{i}", f"claim{i}", "src:config", "r1", DA)
                                for i in range(65)]), ev)
            self.assertEqual(caught.exception.reason, "MALFORMED_ENVELOPE")
        single = [premise("p1", "claim_a", "src:config", "r1", DA),
                  derived("c1", CONCLUSION, ["p1"])]
        evidence_cases = {
            "missing sources": {},
            "extra evidence key": {"sources": [], "extra": []},
            "bad rights": evidence([{"source": "src:config", "rights": "MAYBE"}]),
            "bad registry digest": evidence([source("src:config", current_revision="r1",
                                                    revisions={"r1": "zz"})]),
            "revisions not an object": evidence([{"source": "src:config", "rights": "ACTIVE",
                                                   "revisions": ["r1"]}]),
            "bad current revision": evidence([source("src:config", current_revision="not valid!",
                                                     revisions={"r1": DA})]),
        }
        for label, bad_evidence in evidence_cases.items():
            with self.subTest(case=label):
                with self.assertRaises(InvalidLineage) as caught:
                    evaluate(result(single), bad_evidence)
                self.assertEqual(caught.exception.reason, "MALFORMED_EVIDENCE")

    def test_redundant_restatement_is_not_a_conflict(self):
        restated = [premise("p1", "claim_a", "src:config", "r1", DA, 2),
                    premise("p2", "claim_a", "src:config", "r1", DA, 2),
                    derived("c1", CONCLUSION, ["p1", "p2"], asserts_complete=True)]
        ev = evidence([source("src:config", current_revision="r1", revisions={"r1": DA})])
        evaluation = evaluate(result(restated), ev)
        self.assertEqual(node(evaluation, "p1")["status"], "SUPPORTED")
        self.assertEqual(node(evaluation, "p2")["status"], "SUPPORTED")
        self.assertEqual(node(evaluation, "c1")["status"], "SUPPORTED")
        self.assertTrue(node(evaluation, "c1")["established"])
        self.assertEqual(evaluation["supported_conclusions"], ["c1"])


if __name__ == "__main__":
    unittest.main()
