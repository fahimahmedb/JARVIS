"""Deterministic acceptance tests for the V27-M02 abstention integration.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_m02_abstention_verifier_freshness_integration.py

Local DEV candidate tests only: all fixtures are synthetic, with no I/O, no
network, no model and no authority.  Asserts the V27 acceptance contract: the
abstention rubric uses verifier corrections and source freshness to decide
answer or abstain; the correction verifier report is preserved together with
freshness evidence inside the decision; a stale source or an unresolved or
invalid verifier correction forces ABSTAIN; and missing correction evidence is
recorded as CORRECTION_MISSING, never as verified acceptance.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from candidate_next.m02.source_freshness import (
    CONFLICTING,
    INACCESSIBLE,
    STALE,
    SourceRef,
)
from candidate_next.m02.v27_external_correction_verifier import (
    REJECTED,
    VERIFIED,
    verify,
)
from candidate_next.m02.v27_adaptive_abstention_rubric import (
    ABSTAIN,
    ANSWER,
    CURRENT,
    QUALIFIED_ANSWER,
    STALE as RUBRIC_STALE,
    CandidateAnswer,
    EvidenceItem,
    RubricThresholds,
)
from v27_m02_abstention_verifier_freshness_integration import (
    CORRECTION_INVALID,
    CORRECTION_MISSING,
    CORRECTION_REJECTED,
    CORRECTION_VERIFIED,
    CorrectionEvidence,
    INVALID_CORRECTION_RECORD,
    IntegratedAbstentionDecision,
    MISSING_CORRECTION_EVIDENCE,
    SOURCE_NOT_CONFIRMED_CURRENT,
    UNRESOLVED_CORRECTION,
    decide_with_correction,
)

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
DIGEST_F = "f" * 64
REFERENCE_TIME = "2026-01-01T12:00:00Z"


def writer_record(digest=DIGEST_A, revision="r2", reviewer="reviewer-v"):
    return {
        "record": "rec-001",
        "writer_family": "writer-a",
        "claims": [{"id": "claim-1", "factual": True}],
        "citations": [
            {
                "id": "cit-1",
                "claim": "claim-1",
                "source": "src-a",
                "revision": revision,
                "kind": "QUOTE",
                "reviewer_family": reviewer,
                "digest": digest,
            }
        ],
    }


def registry(digest=DIGEST_A, current="r2"):
    return {
        "sources": [
            {"source": "src-a", "current_revision": current, "revisions": {"r2": digest, "r3": DIGEST_B}}
        ]
    }


def fresh_refs(valid_at="2026-01-02T00:00:00Z", observed_at="2026-01-01T00:00:00Z"):
    return [
        SourceRef(
            identity="src-a",
            version="r2",
            valid_at=valid_at,
            observed_at=observed_at,
        )
    ]


def candidate(
    confidence=0.9,
    coverage=1.0,
    evidence=(EvidenceItem(source_id="src-a", status=CURRENT),),
):
    return CandidateAnswer(
        text="Grounded synthetic answer.",
        confidence=confidence,
        evidence_coverage=coverage,
        evidence=evidence,
    )


def decide(**overrides):
    """Nominal ANSWER-eligible call with per-test keyword overrides."""
    kwargs = {
        "candidate": candidate(),
        "correction_record": writer_record(),
        "attestation_registry": registry(),
        "sources": fresh_refs(),
        "current_versions": {"src-a": "r2"},
        "current_acl": {"src-a": True},
        "reference_time": REFERENCE_TIME,
    }
    kwargs.update(overrides)
    candidate_value = kwargs.pop("candidate")
    return decide_with_correction(candidate_value, **kwargs)


class NominalAnswerTests(unittest.TestCase):
    def test_all_gates_pass_yields_answer(self):
        decision = decide()
        self.assertEqual(decision.verdict, ANSWER)
        self.assertTrue(decision.answered)
        self.assertFalse(decision.abstained)
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.rubric.verdict, ANSWER)
        self.assertEqual(decision.correction.state, CORRECTION_VERIFIED)
        self.assertEqual(decision.unconfirmed_sources, ())

    def test_verifier_report_preserved_verbatim(self):
        report = verify(writer_record(), registry())
        decision = decide()
        self.assertEqual(decision.correction.report, report)
        self.assertEqual(decision.correction.report["status"], VERIFIED)
        self.assertEqual(decision.correction.report["verified_citations"], ["cit-1"])
        as_report = decision.as_dict()["correction"]["report"]
        self.assertEqual(as_report, report)
        self.assertEqual(as_report["authority_granted"], False)

    def test_freshness_evidence_preserved_in_decision(self):
        decision = decide()
        payload = decision.as_dict()
        freshness = payload["freshness"]
        self.assertEqual(freshness["reference_time"], REFERENCE_TIME)
        self.assertEqual(freshness["accepted_source_ids"], ["src-a"])
        self.assertEqual(freshness["rejections"], [])
        self.assertIs(decision.freshness.references[0].identity, "src-a")
        self.assertEqual(payload["rubric"]["verdict"], ANSWER)

    def test_qualified_answer_passes_gates(self):
        decision = decide(candidate=candidate(confidence=0.6, coverage=1.0))
        self.assertEqual(decision.verdict, QUALIFIED_ANSWER)
        self.assertIn("MODERATE_CONFIDENCE", decision.reasons)
        self.assertEqual(decision.correction.state, CORRECTION_VERIFIED)

    def test_thresholds_are_inclusive_at_boundary(self):
        decision = decide(candidate=candidate(confidence=0.8, coverage=0.9))
        self.assertEqual(decision.verdict, ANSWER)

    def test_valid_at_equal_to_reference_time_is_current(self):
        decision = decide(sources=fresh_refs(valid_at=REFERENCE_TIME))
        self.assertEqual(decision.verdict, ANSWER)
        self.assertEqual(decision.unconfirmed_sources, ())

    def test_thresholds_forwarded_to_rubric(self):
        strict = RubricThresholds(answer_confidence=0.95)
        decision = decide(thresholds=strict)
        self.assertEqual(decision.verdict, QUALIFIED_ANSWER)
        self.assertIn("MODERATE_CONFIDENCE", decision.reasons)

    def test_as_dict_is_json_serializable(self):
        payload = decide().as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)


class StaleSourceTests(unittest.TestCase):
    def test_stale_validity_cutoff_forces_abstention(self):
        decision = decide(sources=fresh_refs(valid_at="2026-01-01T11:59:59Z"))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)
        self.assertEqual(decision.unconfirmed_sources, ("src-a",))
        # The rubric alone would have answered; the gate still abstains.
        self.assertEqual(decision.rubric.verdict, ANSWER)
        self.assertEqual(decision.correction.state, CORRECTION_VERIFIED)
        rejections = decision.as_dict()["freshness"]["rejections"]
        self.assertEqual(
            rejections,
            [{"status": STALE, "reason": "VALIDITY_CUTOFF_PASSED", "count": 1}],
        )

    def test_missing_validity_cutoff_forces_abstention(self):
        decision = decide(sources=fresh_refs(valid_at=None))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)

    def test_revoked_acl_forces_abstention(self):
        decision = decide(current_acl={"src-a": False})
        self.assertEqual(decision.verdict, ABSTAIN)
        rejections = decision.as_dict()["freshness"]["rejections"]
        self.assertEqual(
            rejections,
            [{"status": INACCESSIBLE, "reason": "CURRENT_ACL_NOT_GRANTED", "count": 1}],
        )

    def test_unknown_current_version_forces_abstention(self):
        decision = decide(current_versions={})
        self.assertEqual(decision.verdict, ABSTAIN)
        rejections = decision.as_dict()["freshness"]["rejections"]
        self.assertEqual(
            rejections,
            [{"status": CONFLICTING, "reason": "CURRENT_VERSION_UNKNOWN", "count": 1}],
        )

    def test_missing_reference_time_forces_abstention(self):
        decision = decide(reference_time=None)
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)
        self.assertIsNone(decision.as_dict()["freshness"]["reference_time"])

    def test_future_observation_forces_abstention(self):
        decision = decide(sources=fresh_refs(observed_at="2026-01-02T00:00:00Z"))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)

    def test_no_freshness_evidence_is_not_acceptance(self):
        # Candidate cites src-a but no references/registries are supplied:
        # the source cannot be confirmed current, so answering is refused.
        decision = decide_with_correction(
            candidate(),
            correction_record=writer_record(),
            attestation_registry=registry(),
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)
        self.assertEqual(decision.unconfirmed_sources, ("src-a",))

    def test_partial_freshness_only_lists_stale_source(self):
        items = (
            EvidenceItem(source_id="src-a", status=CURRENT),
            EvidenceItem(source_id="src-b", status=CURRENT),
        )
        refs = fresh_refs() + [
            SourceRef(
                identity="src-b",
                version="r1",
                valid_at="2026-01-01T11:00:00Z",
                observed_at="2026-01-01T00:00:00Z",
            )
        ]
        decision = decide(
            candidate=candidate(evidence=items),
            sources=refs,
            current_versions={"src-a": "r2", "src-b": "r1"},
            current_acl={"src-a": True, "src-b": True},
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.unconfirmed_sources, ("src-b",))


class CorrectionGateTests(unittest.TestCase):
    def test_missing_correction_record_never_verifies(self):
        decision = decide(correction_record=None)
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.state, CORRECTION_MISSING)
        self.assertIsNone(decision.correction.report)
        self.assertIn(MISSING_CORRECTION_EVIDENCE, decision.reasons)
        self.assertFalse(decision.answered)

    def test_rejected_correction_forces_abstention(self):
        decision = decide(correction_record=writer_record(digest=DIGEST_F))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.state, CORRECTION_REJECTED)
        self.assertIn(UNRESOLVED_CORRECTION, decision.reasons)
        self.assertEqual(decision.correction.defect_codes, ("DIGEST_MISMATCH",))
        self.assertEqual(decision.correction.report["status"], REJECTED)

    def test_stale_revision_defect_forces_abstention(self):
        decision = decide(attestation_registry=registry(current="r3"))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.defect_codes, ("STALE_REVISION",))
        self.assertIn(UNRESOLVED_CORRECTION, decision.reasons)

    def test_circular_self_review_forces_abstention(self):
        decision = decide(correction_record=writer_record(reviewer="writer-a"))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.defect_codes, ("CIRCULAR_SELF_REVIEW",))

    def test_partial_coverage_never_passes(self):
        record = writer_record()
        record["claims"].append({"id": "claim-2", "factual": True})
        decision = decide(correction_record=record)
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(
            decision.correction.defect_codes,
            ("COVERAGE_PARTIAL", "MISSING_CITATION"),
        )
        self.assertFalse(decision.correction.report["coverage_complete"])

    def test_unsupported_paraphrase_forces_abstention(self):
        record = writer_record(digest=DIGEST_F)
        record["citations"].append(
            {
                "id": "cit-2",
                "claim": "claim-1",
                "source": "src-a",
                "revision": "r2",
                "kind": "PARAPHRASE",
                "reviewer_family": "reviewer-v",
                "backed_by": "cit-1",
            }
        )
        decision = decide(correction_record=record)
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(
            decision.correction.defect_codes,
            ("DIGEST_MISMATCH", "UNSUPPORTED_PARAPHRASE"),
        )

    def test_malformed_record_abstains_without_raising(self):
        decision = decide(correction_record={"record": "rec-001"})
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.state, CORRECTION_INVALID)
        self.assertEqual(decision.correction.invalid_reason, "MALFORMED_ENVELOPE")
        self.assertIsNone(decision.correction.report)
        self.assertIn(INVALID_CORRECTION_RECORD, decision.reasons)

    def test_missing_registry_is_invalid_not_verified(self):
        decision = decide(attestation_registry=None)
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.state, CORRECTION_INVALID)
        self.assertEqual(decision.correction.invalid_reason, "MALFORMED_REGISTRY")

    def test_correction_preserved_even_when_rubric_abstains(self):
        decision = decide(
            candidate=candidate(confidence=0.95, coverage=0.8),
            correction_record=writer_record(digest=DIGEST_F),
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.reasons[0], UNRESOLVED_CORRECTION)
        self.assertEqual(decision.reasons[-1], "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT")
        self.assertEqual(decision.correction.state, CORRECTION_REJECTED)
        self.assertEqual(decision.correction.report["status"], REJECTED)

    def test_report_copy_survives_caller_mutation(self):
        record = writer_record()
        decision = decide(correction_record=record)
        record["citations"].clear()
        report = decision.as_dict()["correction"]["report"]
        self.assertEqual(report["cited_factual_claims"], 1)
        self.assertEqual(report["verified_citations"], ["cit-1"])

    def test_rejected_report_copy_survives_mutation(self):
        decision = decide(correction_record=writer_record(digest=DIGEST_F))
        payload = decision.as_dict()
        payload["correction"]["report"]["defects"].append({"code": "FAKE"})
        self.assertEqual(
            decision.as_dict()["correction"]["report"]["defects"],
            decision.correction.report["defects"],
        )
        self.assertNotIn("FAKE", decision.correction.report["defects"])


class RubricInteractionTests(unittest.TestCase):
    def test_rubric_abstention_preserved_with_reason(self):
        decision = decide(candidate=candidate(confidence=0.95, coverage=0.8))
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.reasons, ("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT",))
        self.assertEqual(decision.correction.state, CORRECTION_VERIFIED)

    def test_missing_evidence_abstains_despite_verified_correction(self):
        decision = decide(
            candidate=candidate(evidence=()),
            sources=(),
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn("MISSING_EVIDENCE", decision.reasons)
        self.assertEqual(decision.correction.state, CORRECTION_VERIFIED)

    def test_stale_rubric_status_and_forced_gate_stack_reasons(self):
        decision = decide(
            candidate=candidate(
                evidence=(EvidenceItem(source_id="src-a", status=RUBRIC_STALE),)
            ),
            sources=fresh_refs(valid_at="2026-01-01T11:00:00Z"),
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.reasons[0], SOURCE_NOT_CONFIRMED_CURRENT)
        self.assertIn("EXPIRED_EVIDENCE", decision.reasons)
        self.assertIn("UNGROUNDED_ANSWER", decision.reasons)

    def test_empty_freshness_rejections_not_answered_without_evidence(self):
        # sources list empty and candidate cites nothing fresh: reasons are
        # unique and the verdict stays ABSTAIN even with a verified record.
        decision = decide_with_correction(
            candidate(evidence=(EvidenceItem(source_id="src-a"),)),
            correction_record=writer_record(),
            attestation_registry=registry(),
            sources=[],
            current_versions={"src-a": "r2"},
            current_acl={"src-a": True},
            reference_time=REFERENCE_TIME,
        )
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertIn(SOURCE_NOT_CONFIRMED_CURRENT, decision.reasons)
        self.assertEqual(decision.as_dict()["freshness"]["rejections"], [])


class DecisionShapeTests(unittest.TestCase):
    def test_decision_is_frozen(self):
        decision = decide()
        with self.assertRaises(FrozenInstanceError):
            decision.verdict = ABSTAIN

    def test_as_dict_round_trip(self):
        payload = decide(correction_record=writer_record(digest=DIGEST_F)).as_dict()
        self.assertEqual(json.loads(json.dumps(payload)), payload)
        self.assertEqual(payload["verdict"], ABSTAIN)
        self.assertEqual(payload["correction"]["state"], CORRECTION_REJECTED)
        self.assertEqual(payload["correction"]["defect_codes"], ["DIGEST_MISMATCH"])
        self.assertTrue(payload["abstained"])

    def test_correction_evidence_rejects_report_for_missing_state(self):
        with self.assertRaises(ValueError):
            CorrectionEvidence(CORRECTION_MISSING, report={"status": VERIFIED})

    def test_correction_evidence_requires_report_when_admitted(self):
        with self.assertRaises(ValueError):
            CorrectionEvidence(CORRECTION_VERIFIED)

    def test_decision_rejects_unknown_verdict(self):
        decision = decide()
        with self.assertRaises(ValueError):
            IntegratedAbstentionDecision(
                verdict="MAYBE",
                reasons=(),
                rubric=decision.rubric,
                correction=decision.correction,
                freshness=decision.freshness,
            )

    def test_decision_rejects_abstention_without_reasons(self):
        decision = decide()
        with self.assertRaises(ValueError):
            IntegratedAbstentionDecision(
                verdict=ABSTAIN,
                reasons=(),
                rubric=decision.rubric,
                correction=decision.correction,
                freshness=decision.freshness,
            )


class MisuseTests(unittest.TestCase):
    def test_non_candidate_input_raises(self):
        with self.assertRaises(TypeError):
            decide_with_correction("not a candidate")

    def test_bad_thresholds_type_raises(self):
        with self.assertRaises(TypeError):
            decide(candidate=candidate(), thresholds="0.8")

    def test_non_mapping_registry_raises_from_verifier_as_abstention(self):
        # A present-but-malformed registry is an evidence-level problem: it
        # abstains with CORRECTION_INVALID instead of propagating the error.
        decision = decide(attestation_registry=["not", "a", "mapping"])
        self.assertEqual(decision.verdict, ABSTAIN)
        self.assertEqual(decision.correction.state, CORRECTION_INVALID)
        self.assertEqual(decision.correction.invalid_reason, "MALFORMED_REGISTRY")


if __name__ == "__main__":
    unittest.main()
