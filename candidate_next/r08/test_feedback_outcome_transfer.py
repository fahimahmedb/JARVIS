"""Nominal and negative tests for B86-R08 feedback-outcome transfer (DEV only)."""
from __future__ import annotations

import hashlib
import unittest
from pathlib import Path

from jarvis.core import Refusal, canonical
import feedback_outcome_transfer as fot

REQ = "11" * 32
OTHER_REQ = "22" * 32
SRC = "ab" * 32
ORACLE = "independent-fixture-oracle"
OBJECTIVE = "PRODUCT:F16"


def correction(**over):
    record = {"source_correction_sha256": SRC, "error_category": "FACTUAL",
              "evaluation_objective": OBJECTIVE,
              "provenance": {"kind": "USER_DIRECT", "reference": REQ},
              "scope": "DEV_CANDIDATE_ONLY", "revision": 2}
    return {**record, **over}


def run(task="t1", value=3.0, *, objective=OBJECTIVE, mid="m1", scope="DEV_CANDIDATE_ONLY"):
    return {"task_id": task, "oracle": ORACLE, "scope": scope,
            "measure": {"measure_id": mid, "objective": objective, "value": value}}


def observation(pre=None, post=None, *, request=REQ, run_revision=2, rights_revision=2,
                revoked=False):
    pre = run(value=3.0) if pre is None else pre
    post = run(value=5.0) if post is None else post
    view = fot.lab_evidence_view(request, rights_revision, revoked=revoked,
                                 proofs=[{"kind": "REVIEW", "status": "FIXTURE_CANDIDATE_REVIEW_PENDING"}])
    return {"request_id": request, "run_revision": run_revision,
            "evidence_view": view, "pre": pre, "post": post}


class ClassificationTests(unittest.TestCase):
    def test_declared_axes_echoed_and_real_evidence_unknown(self):
        result = fot.classify_correction(correction())
        self.assertTrue(result["valid"])
        self.assertEqual(result["source_correction"], SRC)
        self.assertEqual(result["error_category"], "FACTUAL")
        self.assertEqual(result["evaluation_objective"], OBJECTIVE)
        self.assertEqual(result["provenance"], {"kind": "USER_DIRECT", "reference": REQ})
        self.assertEqual(result["scope"], "DEV_CANDIDATE_ONLY")
        self.assertEqual(result["revision"], 2)

    def test_absent_axes_stay_unknown_never_inferred(self):
        result = fot.classify_correction({})
        self.assertFalse(result["valid"])
        for axis in ("source_correction", "error_category", "evaluation_objective",
                     "provenance", "scope", "revision"):
            self.assertEqual(result[axis], fot.UNKNOWN, axis)
        self.assertIn("AXIS_UNKNOWN", result["notes"])

    def test_declared_but_unmapped_values_are_not_guessed(self):
        result = fot.classify_correction(correction(error_category="MAGIC", revision=True))
        self.assertEqual(result["error_category"], fot.UNKNOWN)
        self.assertEqual(result["revision"], fot.UNKNOWN)
        self.assertIn("CATEGORY_NOT_IN_TAXONOMY", result["notes"])

    def test_non_admitted_scope_is_never_echoed(self):
        result = fot.classify_correction(correction(scope="PRODUCTION"))
        self.assertEqual(result["scope"], fot.UNKNOWN)
        self.assertIn("SCOPE_NOT_ADMITTED", result["notes"])

    def test_malformed_record_is_inert(self):
        for bad in (None, "x", 4, [correction()], {"source_correction_sha256": 7}):
            self.assertFalse(fot.classify_correction(bad)["valid"])


class ComparabilityTests(unittest.TestCase):
    def setUp(self):
        self.cls = fot.classify_correction(correction())

    def test_nominal_same_task_same_measure_is_comparable_in_scope_only(self):
        proposal = fot.propose_transfer_evidence(self.cls, observation())
        self.assertEqual(proposal["verdict"], fot.VERDICT_COMPARABLE)
        self.assertEqual(proposal["reason"], "SAME_TASK_SAME_MEASURE")
        self.assertTrue(proposal["comparable"])
        self.assertAlmostEqual(proposal["observed_difference"], 2.0)
        self.assertEqual(proposal["transfer_to_unseen_task"], fot.UNKNOWN)
        self.assertEqual(proposal["model_quality"], fot.UNKNOWN)
        self.assertIn("holdout", proposal["note"])

    def test_unrelated_feedback_cannot_claim_improvement(self):
        proposal = fot.propose_transfer_evidence(self.cls, observation(request=OTHER_REQ))
        self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
        self.assertEqual(proposal["reason"], "UNRELATED_FEEDBACK")

    def test_view_bound_to_other_request_is_unrelated(self):
        obs = observation()
        obs["evidence_view"] = fot.lab_evidence_view(OTHER_REQ, 2)
        self.assertEqual(fot.propose_transfer_evidence(self.cls, obs)["reason"],
                         "UNRELATED_FEEDBACK")

    def test_stale_run_version_is_not_attributable(self):
        proposal = fot.propose_transfer_evidence(
            self.cls, observation(run_revision=1, rights_revision=1))
        self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
        self.assertEqual(proposal["reason"], "STALE_REVISION")

    def test_run_behind_current_rights_revision_is_stale(self):
        proposal = fot.propose_transfer_evidence(
            self.cls, observation(run_revision=2, rights_revision=3))
        self.assertEqual(proposal["reason"], "STALE_REVISION")

    def test_revoked_rights_preempt_any_observation(self):
        proposal = fot.propose_transfer_evidence(
            self.cls, observation(revoked=True))
        self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
        self.assertEqual(proposal["reason"], "RIGHTS_REVOKED")

    def test_unseen_task_needs_independent_holdout(self):
        proposal = fot.propose_transfer_evidence(
            self.cls, observation(pre=run("t1", 3.0), post=run("t2", 5.0)))
        self.assertEqual(proposal["verdict"], fot.VERDICT_HOLDOUT)
        self.assertEqual(proposal["reason"], "UNSEEN_TASK")
        self.assertFalse(proposal["comparable"])
        self.assertEqual(proposal["transfer_to_unseen_task"], fot.UNKNOWN)

    def test_absent_measure_blocks_any_claim(self):
        for post in (run(value=None), run(objective="INT:INT05"),
                     {"task_id": "t1", "oracle": ORACLE}):
            proposal = fot.propose_transfer_evidence(self.cls, observation(post=post))
            self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE, post)
            self.assertEqual(proposal["reason"], "ABSENT_MEASURE")
        no_post = observation()
        del no_post["post"]
        proposal = fot.propose_transfer_evidence(self.cls, no_post)
        self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
        self.assertEqual(proposal["reason"], "ABSENT_MEASURE")

    def test_measure_oracle_or_scope_mismatch_is_not_comparable(self):
        cases = [(run(mid="m1"), run(mid="m2"), "MEASURE_ID_MISMATCH"),
                 (run(), {**run(), "oracle": "other-oracle"}, "ORACLE_MISMATCH"),
                 (run(), run(scope="FIXTURE_ONLY"), "SCOPE_MISMATCH")]
        for pre, post, reason in cases:
            proposal = fot.propose_transfer_evidence(
                self.cls, observation(pre=pre, post=post))
            self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
            self.assertEqual(proposal["reason"], reason)

    def test_invalid_inputs_are_inert(self):
        for bad in (None, "x", {}, {"pre": None}):
            proposal = fot.propose_transfer_evidence(self.cls, bad)
            self.assertEqual(proposal["verdict"], fot.VERDICT_NOT_DECIDABLE)
            self.assertIn(proposal["reason"], ("INVALID_RECORD", "NO_EVIDENCE_VIEW"))
        proposal = fot.propose_transfer_evidence({"source_correction": SRC}, observation())
        self.assertEqual(proposal["reason"], "UNRELATED_FEEDBACK")

    def test_every_proposal_carries_conservative_guards(self):
        samples = [observation(), observation(revoked=True),
                   observation(request=OTHER_REQ)]
        for obs in samples:
            proposal = fot.propose_transfer_evidence(self.cls, obs)
            self.assertEqual(proposal["scope"], "DEV_CANDIDATE_ONLY")
            self.assertEqual(proposal["real_evidence"], fot.UNKNOWN)
            self.assertEqual(proposal["experiment"], "NOT_STARTED")
            self.assertFalse(proposal["promotion_allowed"])
            self.assertEqual(proposal["intake_state"], "UNCHANGED")
            self.assertEqual(proposal["native_qualification"], "NOT_TESTED")
            self.assertFalse(proposal["product_qualified"])
            self.assertFalse(proposal["external_effect"])
            self.assertEqual(proposal["cost_usd"], 0)


class ScoringTests(unittest.TestCase):
    def test_scoring_identity_is_distinct_from_b52(self):
        self.assertTrue(fot.SCORING_SCHEMA.startswith("JARVIS-R08-B86-"))
        self.assertNotIn("B52", fot.SCORING_SCHEMA)
        record = fot.score_candidate(fot.propose_transfer_evidence(
            fot.classify_correction(correction()), observation()))
        self.assertEqual(record["schema"], fot.SCORING_SCHEMA)
        self.assertEqual(record["distinct_from"], "B52")
        self.assertEqual(record["evidence_class"], "COMPARABLE")
        self.assertEqual(record["transfer_evidence"], fot.UNKNOWN)
        self.assertEqual(record["promotion"], "NOT_APPLICABLE")
        self.assertEqual(record["scoring"], "ADVISORY_ONLY")

    def test_scoring_is_deterministic_and_binds_proposal(self):
        proposal = fot.propose_transfer_evidence(
            fot.classify_correction(correction()), observation())
        first, second = fot.score_candidate(proposal), fot.score_candidate(proposal)
        self.assertEqual(first, second)
        self.assertEqual(first["proposal_sha256"],
                         hashlib.sha256(canonical(proposal).encode("utf-8")).hexdigest())
        other = fot.score_candidate(fot.propose_transfer_evidence(
            fot.classify_correction(correction()), observation(revoked=True)))
        self.assertEqual(other["evidence_class"], "NOT_DECIDABLE")
        self.assertNotEqual(other["scoring_sha256"], first["scoring_sha256"])

    def test_scoring_refuses_foreign_or_forged_objects(self):
        with self.assertRaises(Refusal):
            fot.score_candidate({"verdict": fot.VERDICT_COMPARABLE})
        with self.assertRaises(Refusal):
            fot.score_candidate({"schema": fot.SCHEMA, "verdict": "PROMOTED"})


class DependencyAndPurityTests(unittest.TestCase):
    source = (Path(__file__).resolve().parent / "feedback_outcome_transfer.py").read_text()

    def test_dependency_receipts_are_pinned_not_replayed(self):
        deps = fot.dependency_receipts()
        self.assertEqual(deps["receipts"]["B70-M03-LAB-REQUEST-LINK"],
                         "66ea5d6ec6a5fc5e63c852e3789be2ea8aca8a553f6be9559e33ab852b8dad7d")
        self.assertEqual(deps["receipts"]["B75-R08-LAB-EVIDENCE-READBACK"],
                         "edebb9572e7844329645cbebb339fa55206cb09fc1d75974b87d72357ed2c6dc")
        self.assertFalse(deps["replayed"])
        self.assertEqual(deps["integration"], fot.INTEGRATION)
        self.assertTrue(fot.INTEGRATION.startswith("UNKNOWN"))

    def test_no_dependency_source_imported_or_replayed(self):
        for token in ("candidate_next.m03", "lab_request_proposal_link", "import sqlite3",
                      "socket", "subprocess", "urllib", "http", "threading", "asyncio"):
            self.assertNotIn(token, self.source, token)

    def test_module_exposes_no_execution_surface(self):
        for name in ("run", "launch", "deploy", "execute", "main", "serve"):
            self.assertFalse(callable(getattr(fot, name, None)), name)

    def test_lab_view_fixture_rejects_malformed_authority_fields(self):
        with self.assertRaises(Refusal):
            fot.lab_evidence_view("short", 1)
        with self.assertRaises(Refusal):
            fot.lab_evidence_view(REQ, 0)
        with self.assertRaises(Refusal):
            fot.lab_evidence_view(REQ, 1, revoked="yes")


class EndToEndTests(unittest.TestCase):
    def test_decide_is_deterministic_and_never_promotes(self):
        first = fot.decide(correction(), observation())
        second = fot.decide(correction(), observation())
        self.assertEqual(canonical(first), canonical(second))
        self.assertEqual(first["proposal"]["verdict"], fot.VERDICT_COMPARABLE)
        self.assertEqual(first["scoring"]["promotion"], "NOT_APPLICABLE")
        self.assertFalse(first["proposal"]["promotion_allowed"])

    def test_negative_json_prohibitions_hold_on_every_path(self):
        no_post = observation()
        del no_post["post"]
        paths = [observation(), observation(revoked=True), observation(request=OTHER_REQ),
                 observation(run_revision=1, rights_revision=1),
                 observation(pre=run("t1", 1), post=run("t2", 2)),
                 no_post, "broken"]
        cls = fot.classify_correction(correction())
        for obs in paths:
            proposal = fot.propose_transfer_evidence(cls, obs)
            scoring = fot.score_candidate(proposal)
            self.assertEqual(scoring["scope"], "DEV_CANDIDATE_ONLY")
            self.assertNotEqual(scoring["evidence_class"], "PROMOTED")
            self.assertEqual(proposal["experiment"], "NOT_STARTED")
            self.assertEqual(proposal["real_evidence"], fot.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
