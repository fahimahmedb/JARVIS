"""Substantive tests for the M06 review-receipt digest readback (DEV).

Exercises the versioned jarvis.m06_review.check_review against the locally
built representation and refuses every positive status when the retained
reference is different, absent or invalid. Local synthetic data only: no
network, no sources, no real review, no authority.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner_1227d_review_receipt_digest_readback as cand
from jarvis import m06_review
from jarvis.core import canonical
from jarvis.model import strict_json


def clone(value):
    return strict_json(canonical(value))


class DigestReadbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = cand.build_local_receipt()
        cls.receipt, cls.handoff = cls.fx["receipt"], cls.fx["handoff"]
        cls.expected = cls.fx["expected_sha256"]

    # --- positive: the representation is contract-compatible ---------------

    def test_versioned_check_review_accepts_local_representation(self):
        self.assertTrue(m06_review.check_review(
            clone(self.receipt), handoff=clone(self.handoff),
            expected_sha256=self.expected))

    def test_positive_readback_restores_exact_identity(self):
        out = cand.read_review_identity(self.receipt, self.handoff, self.expected)
        self.assertTrue(out["positive"])
        self.assertEqual(out["check_code"], "PASSED")
        self.assertEqual(out["review_sha256"], self.receipt["review_sha256"])
        self.assertEqual(out["expected_sha256"], self.expected)
        self.assertTrue(out["identity_match"])
        self.assertEqual(out["schema"], "D04-M06-SERVICE-REVIEW/1")
        for key in ("project", "task_id", "attempt_id", "generation",
                    "envelope_sha256", "compatibility_sha256",
                    "profiled_fence_sha256", "profiled_handoff_sha256",
                    "subject_commit"):
            self.assertEqual(out["identity"][key], self.receipt[key])
        self.assertEqual([p["review_status"] for p in out["paths"]],
                         ["NO_LITERAL_MATCH", "NOT_REQUESTED"])
        self.assertTrue(all(p["citation_sha256"] is None for p in out["paths"]))

    def test_identity_survives_canonical_roundtrip(self):
        out = cand.read_review_identity(clone(self.receipt), clone(self.handoff),
                                        self.expected)
        self.assertTrue(out["positive"])
        self.assertEqual(out["review_sha256"], self.expected)

    def test_fixture_is_deterministic(self):
        again = cand.build_local_receipt()
        self.assertEqual(again["receipt"], self.receipt)
        self.assertEqual(again["expected_sha256"], self.expected)

    # --- negative: a different, absent or invalid reference is never positive

    def test_different_reference_refused(self):
        other = cand._lit("some-other-retained-digest")
        out = cand.read_review_identity(self.receipt, self.handoff, other)
        self.assertFalse(out["positive"])
        self.assertEqual(out["reason"], "EXPECTED_REFERENCE_DIFFERENT")
        self.assertEqual(out["check_code"], "M06_REVIEW_ANCHOR")
        self.assertEqual(out["review_sha256"], self.expected)
        self.assertNotEqual(out["expected_sha256"], out["review_sha256"])
        with self.assertRaisesRegex(m06_review.ReviewError, "M06_REVIEW_ANCHOR"):
            m06_review.check_review(self.receipt, handoff=self.handoff,
                                    expected_sha256=other)

    def test_missing_reference_refused(self):
        for absent in (None, ""):
            out = cand.read_review_identity(self.receipt, self.handoff, absent)
            self.assertFalse(out["positive"], absent)
            self.assertEqual(out["reason"], "EXPECTED_REFERENCE_MISSING", absent)
        with self.assertRaisesRegex(m06_review.ReviewError, "M06_REVIEW_ANCHOR"):
            m06_review.check_review(self.receipt, handoff=self.handoff,
                                    expected_sha256=None)

    def test_invalid_reference_refused(self):
        invalid = (self.expected.upper(), self.expected[:-1], self.expected + "0",
                   0, 1.0, True, [], self.expected[:32] + "-" * 32)
        for bad in invalid:
            out = cand.read_review_identity(self.receipt, self.handoff, bad)
            self.assertFalse(out["positive"], repr(bad))
            self.assertEqual(out["reason"], "EXPECTED_REFERENCE_INVALID", repr(bad))

    # --- negative: integrity drift is never positive ------------------------

    def test_tampered_receipt_refused(self):
        tampered_citation = clone(self.receipt)
        tampered_citation["paths"][0]["review_status"] = "BOUND_TEXT_ONLY"
        out = cand.read_review_identity(tampered_citation, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["check_code"], "M06_CITATION_STATE")

        tampered_digest = clone(self.receipt)
        tampered_digest["paths"][0]["citation_sha256"] = "a" * 64
        out = cand.read_review_identity(tampered_digest, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["check_code"], "M06_CITATION_STATE")

        tampered_drift = clone(self.receipt)
        tampered_drift["paths"][0]["source_sha256"] = cand._lit("other-source")
        out = cand.read_review_identity(tampered_drift, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["check_code"], "M06_RECEIPT_DRIFT")

        tampered_lineage = clone(self.receipt)
        tampered_lineage["attempt_id"] = cand._lit("substituted-attempt")
        out = cand.read_review_identity(tampered_lineage, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["check_code"], "M06_RECEIPT_DRIFT")

        unreadable = clone(self.receipt)
        del unreadable["review_sha256"]
        out = cand.read_review_identity(unreadable, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["reason"], "CHECK_REFUSED")
        self.assertEqual(out["check_code"], "M06_INVALID_RECEIPT")
        self.assertIsNone(out["review_sha256"])

        out = cand.read_review_identity(None, self.handoff, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["reason"], "CHECK_REFUSED")

    def test_substituted_handoff_refused(self):
        swapped = clone(self.handoff)
        swapped["envelope_sha256"] = cand._lit("other-envelope")
        out = cand.read_review_identity(self.receipt, swapped, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["reason"], "CHECK_REFUSED")
        self.assertEqual(out["check_code"], "M06_LEASE")

        swapped = clone(self.handoff)
        swapped["observations"][0]["index"] = 1
        out = cand.read_review_identity(self.receipt, swapped, self.expected)
        self.assertFalse(out["positive"])
        self.assertEqual(out["check_code"], "M06_PAGES")

    # --- honesty: nothing here may claim a real review ----------------------

    def test_representations_never_claim_a_real_review(self):
        out = cand.read_review_identity(self.receipt, self.handoff, self.expected)
        self.assertTrue(out["positive"])
        self.assertFalse(out["real_review_claimed"])
        self.assertFalse(out["authority_granted"])
        self.assertEqual(out["scope"], "DEV_LOCAL_READBACK_NOT_A_REVIEW")
        self.assertEqual(out["claim"], "UNKNOWN")
        self.assertEqual(out["task_finish"], "NOT_EXECUTED")
        self.assertFalse(self.receipt["all_cited"])
        self.assertFalse(self.receipt["authority_granted"])
        self.assertFalse(self.handoff["clearance_granted"])
        self.assertEqual(self.handoff["task_finish"], "NOT_EXECUTED")
        self.assertEqual(self.handoff["citation"],
                         "NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED")
        self.assertTrue(all(p["review_status"] != "BOUND_TEXT_ONLY"
                            for p in out["paths"]))
        for refused in (cand.read_review_identity(self.receipt, self.handoff, None),
                        cand.read_review_identity(self.receipt, self.handoff,
                                                  cand._lit("other"))):
            self.assertFalse(refused["positive"])
            self.assertFalse(refused["real_review_claimed"])


if __name__ == "__main__":
    unittest.main()
