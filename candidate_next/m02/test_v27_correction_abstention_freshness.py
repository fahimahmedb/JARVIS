"""Acceptance tests for the freshness-gated correction adjudicator (V27-M02).

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_correction_abstention_freshness.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no authority.  Asserts the V27 acceptance contract:

  * the external correction verifier must return RECORD_VERIFIED before an
    answer can be overridden, and requires fresh source evidence on top;
  * the adaptive abstention rubric triggers (ABSTAIN) when source freshness
    is stale or unknown, whatever the correction's own evidence claimed;
  * an unverified correction can never override a qualified incumbent answer;
  * stale, inaccessible, conflicting or missing freshness evidence can never
    produce an accepted correction.
"""
from __future__ import annotations

import pathlib
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_correction_abstention_freshness import (
    ABSTAIN,
    ABSTAINED,
    ANSWER,
    CONFLICTING,
    CORRECTION_ACCEPTED,
    CORRECTION_EVIDENCE_REJECTED,
    CORRECTION_FRESHNESS_CONFLICTING,
    CORRECTION_FRESHNESS_INACCESSIBLE,
    CORRECTION_FRESHNESS_STALE,
    CORRECTION_FRESHNESS_UNKNOWN,
    CORRECTION_MALFORMED,
    CORRECTION_NOT_VERIFIED,
    CORRECTION_RUBRIC_ABSTAINED,
    CURRENT,
    CandidateAnswer,
    CorrectionAdjudication,
    CorrectionProposal,
    DEFAULT_THRESHOLDS,
    EvidenceItem,
    EXPIRED,
    FRESH_UNKNOWN,
    INCUMBENT_ABSTAINED,
    INACCESSIBLE,
    MAX_SOURCE_REFS,
    MISSING,
    ORIGINAL_ANSWER_KEPT,
    QUALIFIED_ANSWER,
    RECORD_MALFORMED,
    REJECTED,
    RubricThresholds,
    STALE,
    SourceRef,
    VERIFIED,
    adjudicate_correction,
)

UTC = timezone.utc
REFERENCE_TIME = "2026-12-01T00:00:00Z"
VALID_AT = "2026-12-31T00:00:00Z"
OBSERVED_AT = "2026-11-30T00:00:00Z"
DIGEST = "ab" * 32


def quote_citation(citation_id="q1", claim_id="c1", source="src-a", revision="v2",
                   digest=DIGEST, reviewer="rev-a"):
    return {"id": citation_id, "claim": claim_id, "source": source,
            "revision": revision, "kind": "QUOTE", "reviewer_family": reviewer,
            "digest": digest}


def paraphrase_citation(citation_id="p1", claim_id="c1", source="src-a", revision="v2",
                        reviewer="rev-a", backed_by="q1"):
    return {"id": citation_id, "claim": claim_id, "source": source,
            "revision": revision, "kind": "PARAPHRASE", "reviewer_family": reviewer,
            "backed_by": backed_by}


def make_record(claims=None, citations=None, writer="writer-a", record_id="rec-1"):
    if claims is None:
        claims = [{"id": "c1", "factual": True}]
    if citations is None:
        citations = [quote_citation()]
    return {"record": record_id, "writer_family": writer, "claims": claims,
            "citations": citations}


def make_registry(entries=None):
    if entries is None:
        entries = [("src-a", "v2", DIGEST)]
    return {"sources": [{"source": sid, "current_revision": rev, "revisions": {rev: digest}}
                        for sid, rev, digest in entries]}


def make_ref(identity="src-a", version="v2", valid_at=VALID_AT, observed_at=OBSERVED_AT,
             superseded=False):
    return SourceRef(identity=identity, version=version, valid_at=valid_at,
                     observed_at=observed_at, superseded=superseded)


def unjudged_record():
    """Verified record with no citations: freshness is judged on the refs alone."""
    return make_record(claims=[{"id": "c1", "factual": False}], citations=[])


def qualified_incumbent():
    return CandidateAnswer(text="qualified incumbent answer", confidence=0.6,
                           evidence_coverage=0.7,
                           evidence=(EvidenceItem(source_id="inc-1", status=CURRENT),))


def strong_incumbent():
    return CandidateAnswer(text="strong incumbent answer", confidence=0.9,
                           evidence_coverage=0.95,
                           evidence=(EvidenceItem(source_id="inc-1", status=CURRENT),))


def silent_incumbent():
    return CandidateAnswer(text="ungrounded incumbent answer", confidence=0.3,
                           evidence_coverage=0.9, evidence=())


def strong_corrected():
    return CandidateAnswer(text="corrected answer", confidence=0.9,
                           evidence_coverage=0.95)


def qualified_corrected():
    return CandidateAnswer(text="qualified corrected answer", confidence=0.6,
                           evidence_coverage=0.7)


def make_proposal(record=None, registry=None, corrected=None, refs=()):
    return CorrectionProposal(
        record=make_record() if record is None else record,
        registry=make_registry() if registry is None else registry,
        corrected=strong_corrected() if corrected is None else corrected,
        source_refs=refs,
    )


def adjudicate(incumbent, correction, versions=None, acl=None,
               reference_time=REFERENCE_TIME, thresholds=DEFAULT_THRESHOLDS):
    return adjudicate_correction(
        incumbent,
        correction,
        current_versions={"src-a": "v2"} if versions is None else versions,
        current_acl={"src-a": True} if acl is None else acl,
        reference_time=reference_time,
        thresholds=thresholds,
    )


class HappyPathTests(unittest.TestCase):
    """Nominal acceptance: verified correction + current freshness + rubric answers."""

    def test_verified_current_fresh_correction_is_accepted(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)))
        self.assertIsInstance(result, CorrectionAdjudication)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)
        self.assertTrue(result.correction_accepted)
        self.assertFalse(result.original_kept)
        self.assertFalse(result.abstained)
        self.assertEqual(result.reasons, ())
        self.assertEqual(result.verification_status, VERIFIED)
        self.assertIsNone(result.structural_reason)
        self.assertEqual(result.defect_codes, ())
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.source_freshness, (("src-a", CURRENT),))
        self.assertEqual(result.corrected_verdict, ANSWER)
        self.assertEqual(result.incumbent_verdict, QUALIFIED_ANSWER)
        self.assertFalse(result.authority_granted)

    def test_datetimes_and_inclusive_validity_boundary_are_current(self):
        cutoff = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
        ref = make_ref(valid_at=cutoff, observed_at=cutoff)
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(ref,)),
                            reference_time=cutoff)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)
        self.assertEqual(result.correction_freshness, CURRENT)

    def test_paraphrase_chain_and_two_sources_are_accepted(self):
        claims = [{"id": "c1", "factual": True}, {"id": "c2", "factual": True}]
        citations = [
            quote_citation(),
            paraphrase_citation(),
            quote_citation(citation_id="q2", claim_id="c2", source="src-b"),
        ]
        record = make_record(claims=claims, citations=citations)
        registry = make_registry(entries=[("src-a", "v2", DIGEST),
                                          ("src-b", "v2", DIGEST)])
        refs = (make_ref(), make_ref(identity="src-b"))
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=record, registry=registry, refs=refs),
                            versions={"src-a": "v2", "src-b": "v2"},
                            acl={"src-a": True, "src-b": True})
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)
        self.assertEqual(result.source_freshness, (("src-a", CURRENT), ("src-b", CURRENT)))
        self.assertEqual(result.correction_freshness, CURRENT)

    def test_correction_accepted_even_when_incumbent_abstained(self):
        result = adjudicate(silent_incumbent(), make_proposal(refs=(make_ref(),)))
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)
        self.assertEqual(result.incumbent_verdict, ABSTAIN)
        self.assertIn("MISSING_EVIDENCE", result.incumbent_reasons)

    def test_qualified_corrected_verdict_still_counts_as_answered(self):
        result = adjudicate(strong_incumbent(),
                            make_proposal(corrected=qualified_corrected(), refs=(make_ref(),)))
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)
        self.assertEqual(result.corrected_verdict, QUALIFIED_ANSWER)
        self.assertEqual(result.reasons, ())


class VerificationGateTests(unittest.TestCase):
    """Negative acceptance: an unverified correction can never override an answer."""

    def test_digest_mismatch_cannot_override_qualified_incumbent(self):
        record = make_record(citations=[quote_citation(digest="cd" * 32)])
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=record, refs=(make_ref(),)))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)
        self.assertEqual(result.verification_status, REJECTED)
        self.assertEqual(result.defect_codes, ("DIGEST_MISMATCH",))
        self.assertEqual(result.reasons, (CORRECTION_NOT_VERIFIED,))
        self.assertEqual(result.incumbent_verdict, QUALIFIED_ANSWER)

    def test_circular_self_review_never_verifies(self):
        record = make_record(citations=[quote_citation(reviewer="writer-a")])
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=record, refs=(make_ref(),)))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertEqual(result.defect_codes, ("CIRCULAR_SELF_REVIEW",))
        self.assertIn(CORRECTION_NOT_VERIFIED, result.reasons)
        self.assertFalse(result.correction_accepted)

    def test_empty_citation_set_is_unverified_even_with_fresh_evidence(self):
        record = make_record(citations=[])
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=record, refs=(make_ref(),)))
        self.assertEqual(result.verification_status, REJECTED)
        self.assertEqual(result.defect_codes, ("EMPTY_CITATION_SET",))
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)

    def test_stale_attested_revision_is_a_verifier_defect(self):
        record = make_record(citations=[quote_citation(revision="v1")])
        registry = {"sources": [{"source": "src-a", "current_revision": "v2",
                                 "revisions": {"v1": DIGEST, "v2": DIGEST}}]}
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=record, registry=registry, refs=(make_ref(),)))
        self.assertEqual(result.defect_codes, ("STALE_REVISION",))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_unattested_source_is_rejected(self):
        record = make_record(citations=[quote_citation(source="src-ghost")])
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=record, refs=(make_ref(identity="src-ghost"),)),
                            versions={"src-ghost": "v2"}, acl={"src-ghost": True})
        self.assertEqual(result.defect_codes, ("SOURCE_UNATTESTED",))
        self.assertFalse(result.correction_accepted)

    def test_partial_coverage_never_silently_passes(self):
        claims = [{"id": "c1", "factual": True}, {"id": "c2", "factual": True}]
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=make_record(claims=claims), refs=(make_ref(),)))
        self.assertEqual(result.defect_codes, ("COVERAGE_PARTIAL", "MISSING_CITATION"))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_malformed_envelope_is_structurally_unverified(self):
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record="not-a-record", refs=(make_ref(),)))
        self.assertEqual(result.verification_status, RECORD_MALFORMED)
        self.assertEqual(result.structural_reason, "MALFORMED_ENVELOPE")
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertIn(CORRECTION_MALFORMED, result.reasons)
        self.assertFalse(result.correction_accepted)

    def test_duplicate_claim_identity_is_structurally_refused(self):
        claims = [{"id": "c1", "factual": True}, {"id": "c1", "factual": True}]
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=make_record(claims=claims), refs=(make_ref(),)))
        self.assertEqual(result.verification_status, RECORD_MALFORMED)
        self.assertEqual(result.structural_reason, "DUPLICATE_IDENTITY")
        self.assertEqual(result.reasons, (CORRECTION_MALFORMED,))

    def test_disconnected_citation_is_structurally_refused(self):
        citations = [quote_citation(claim_id="unknown-claim")]
        result = adjudicate(silent_incumbent(),
                            make_proposal(record=make_record(citations=citations)))
        self.assertEqual(result.structural_reason, "DISCONNECTED_CITATION")
        self.assertEqual(result.outcome, ABSTAINED)
        self.assertIn(INCUMBENT_ABSTAINED, result.reasons)


class FreshnessGateTests(unittest.TestCase):
    """Negative acceptance: stale/unknown/inaccessible/conflicting freshness never accepts."""

    def test_registry_version_bump_makes_correction_stale(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)),
                            versions={"src-a": "v3"})
        self.assertEqual(result.correction_freshness, STALE)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)
        self.assertIn(CORRECTION_FRESHNESS_STALE, result.reasons)
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertIn("EXPIRED_EVIDENCE", result.corrected_reasons)

    def test_validity_cutoff_passed_is_stale(self):
        ref = make_ref(valid_at="2025-06-01T00:00:00Z")
        result = adjudicate(strong_incumbent(), make_proposal(refs=(ref,)))
        self.assertEqual(result.correction_freshness, STALE)
        self.assertIn(CORRECTION_FRESHNESS_STALE, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_explicitly_superseded_reference_is_stale(self):
        ref = make_ref(superseded=True)
        result = adjudicate(strong_incumbent(), make_proposal(refs=(ref,)))
        self.assertEqual(result.correction_freshness, STALE)
        self.assertFalse(result.correction_accepted)

    def test_missing_reference_time_conflicts_fail_closed(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)),
                            reference_time=None)
        self.assertEqual(result.correction_freshness, CONFLICTING)
        self.assertIn(CORRECTION_FRESHNESS_CONFLICTING, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)

    def test_invalid_reference_time_conflicts_fail_closed(self):
        result = adjudicate(strong_incumbent(), make_proposal(refs=(make_ref(),)),
                            reference_time="not-a-time")
        self.assertEqual(result.correction_freshness, CONFLICTING)
        self.assertNotEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_cited_source_without_reference_is_unknown(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=()))
        self.assertEqual(result.correction_freshness, FRESH_UNKNOWN)
        self.assertIn(CORRECTION_FRESHNESS_UNKNOWN, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertIn("MISSING_EVIDENCE", result.corrected_reasons)

    def test_extra_uncited_refs_cannot_rescue_an_unjudged_cited_source(self):
        result = adjudicate(strong_incumbent(),
                            make_proposal(refs=(make_ref(identity="src-b"),)),
                            versions={"src-a": "v2", "src-b": "v2"},
                            acl={"src-a": True, "src-b": True})
        self.assertEqual(result.source_freshness, (("src-a", FRESH_UNKNOWN),))
        self.assertEqual(result.correction_freshness, FRESH_UNKNOWN)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_absent_acl_entry_is_inaccessible(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)),
                            acl={})
        self.assertEqual(result.correction_freshness, INACCESSIBLE)
        self.assertIn(CORRECTION_FRESHNESS_INACCESSIBLE, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_explicit_acl_denial_is_inaccessible(self):
        result = adjudicate(strong_incumbent(), make_proposal(refs=(make_ref(),)),
                            acl={"src-a": False})
        self.assertEqual(result.correction_freshness, INACCESSIBLE)
        self.assertNotEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_contradictory_records_for_current_version_conflict(self):
        refs = (make_ref(), make_ref(valid_at="2026-12-20T00:00:00Z"))
        result = adjudicate(strong_incumbent(), make_proposal(refs=refs))
        self.assertEqual(result.correction_freshness, CONFLICTING)
        self.assertIn(CORRECTION_FRESHNESS_CONFLICTING, result.reasons)

    def test_identical_duplicate_references_remain_current(self):
        result = adjudicate(qualified_incumbent(),
                            make_proposal(refs=(make_ref(), make_ref())))
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_history_with_current_version_mixes_to_current(self):
        refs = (make_ref(version="v1"), make_ref(version="v2"))
        result = adjudicate(qualified_incumbent(), make_proposal(refs=refs))
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_future_observation_conflicts(self):
        ref = make_ref(observed_at="2026-12-02T00:00:00Z")
        result = adjudicate(strong_incumbent(), make_proposal(refs=(ref,)))
        self.assertEqual(result.correction_freshness, CONFLICTING)

    def test_invalid_validity_timestamp_conflicts(self):
        ref = make_ref(valid_at="not-a-time")
        result = adjudicate(strong_incumbent(), make_proposal(refs=(ref,)))
        self.assertEqual(result.correction_freshness, CONFLICTING)
        self.assertNotEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_missing_current_version_conflicts(self):
        result = adjudicate(strong_incumbent(), make_proposal(refs=(make_ref(),)),
                            versions={})
        self.assertEqual(result.correction_freshness, CONFLICTING)

    def test_zero_provenance_verified_record_is_still_unknown(self):
        claims = [{"id": "c1", "factual": False}]
        result = adjudicate(qualified_incumbent(),
                            make_proposal(record=make_record(claims=claims, citations=[])))
        self.assertEqual(result.verification_status, VERIFIED)
        self.assertEqual(result.correction_freshness, FRESH_UNKNOWN)
        self.assertIn(CORRECTION_FRESHNESS_UNKNOWN, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)


class FreshnessAggregationTests(unittest.TestCase):
    """Aggregate label precedence: unknown > conflicting > inaccessible > stale."""

    def _adjudicate_flawed_citations(self, incumbent):
        claims = [{"id": f"c{i}", "factual": True} for i in range(1, 5)]
        citations = [
            quote_citation(citation_id=f"q{i}", claim_id=f"c{i}", source=sid)
            for i, sid in enumerate(("src-w", "src-x", "src-y", "src-z"), start=1)
        ]
        record = make_record(claims=claims, citations=citations)
        registry = make_registry(entries=[(sid, "v2", DIGEST)
                                          for sid in ("src-w", "src-x", "src-y", "src-z")])
        refs = (
            make_ref(identity="src-x"),
            make_ref(identity="src-x", valid_at="2026-12-20T00:00:00Z"),
            make_ref(identity="src-y"),
            make_ref(identity="src-z"),
        )
        return adjudicate(
            incumbent,
            make_proposal(record=record, registry=registry, refs=refs),
            versions={"src-w": "v2", "src-x": "v2", "src-y": "v2", "src-z": "v3"},
            acl={"src-w": True, "src-x": True, "src-y": False, "src-z": True},
        )

    def test_unknown_wins_and_reasons_keep_the_fixed_order(self):
        result = self._adjudicate_flawed_citations(strong_incumbent())
        self.assertEqual(result.source_freshness,
                         (("src-w", FRESH_UNKNOWN), ("src-x", CONFLICTING),
                          ("src-y", INACCESSIBLE), ("src-z", STALE)))
        self.assertEqual(result.correction_freshness, FRESH_UNKNOWN)
        self.assertEqual(result.reasons,
                         (CORRECTION_FRESHNESS_CONFLICTING,
                          CORRECTION_FRESHNESS_INACCESSIBLE,
                          CORRECTION_FRESHNESS_STALE,
                          CORRECTION_FRESHNESS_UNKNOWN,
                          CORRECTION_RUBRIC_ABSTAINED))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_conflicting_wins_over_inaccessible_and_stale(self):
        refs = (
            make_ref(identity="src-x"),
            make_ref(identity="src-x", valid_at="2026-12-20T00:00:00Z"),
            make_ref(identity="src-y"),
            make_ref(identity="src-z"),
        )
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=unjudged_record(), refs=refs),
                            versions={"src-x": "v2", "src-y": "v2", "src-z": "v3"},
                            acl={"src-x": True, "src-y": False, "src-z": True})
        self.assertEqual(result.correction_freshness, CONFLICTING)

    def test_inaccessible_wins_over_stale(self):
        refs = (make_ref(identity="src-y"), make_ref(identity="src-z"))
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=unjudged_record(), refs=refs),
                            versions={"src-y": "v2", "src-z": "v3"},
                            acl={"src-y": False, "src-z": True})
        self.assertEqual(result.correction_freshness, INACCESSIBLE)

    def test_one_stale_source_spoils_an_otherwise_current_set(self):
        refs = (make_ref(identity="src-a"), make_ref(identity="src-b", version="v1"))
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=unjudged_record(), refs=refs),
                            versions={"src-a": "v2", "src-b": "v2"},
                            acl={"src-a": True, "src-b": True})
        self.assertEqual(result.correction_freshness, STALE)
        self.assertIn(CORRECTION_FRESHNESS_STALE, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertFalse(result.correction_accepted)


class RubricGateTests(unittest.TestCase):
    """Nominal acceptance: the rubric triggers on stale/unknown freshness or weak support."""

    def test_stale_freshness_overrides_caller_claimed_current_evidence(self):
        claimed = CandidateAnswer(
            text="correction claims fresh evidence", confidence=0.9, evidence_coverage=0.95,
            evidence=(EvidenceItem(source_id="src-a", status=CURRENT, critical=True),),
        )
        result = adjudicate(strong_incumbent(),
                            make_proposal(corrected=claimed, refs=(make_ref(),)),
                            versions={"src-a": "v3"})
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertIn("EXPIRED_EVIDENCE", result.corrected_reasons)
        self.assertIn(CORRECTION_RUBRIC_ABSTAINED, result.reasons)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_unknown_freshness_forces_missing_evidence_despite_claims(self):
        claimed = CandidateAnswer(
            text="correction claims fresh evidence", confidence=0.9, evidence_coverage=0.95,
            evidence=(EvidenceItem(source_id="src-a", status=CURRENT, critical=True),),
        )
        result = adjudicate(strong_incumbent(), make_proposal(corrected=claimed, refs=()))
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertIn("MISSING_EVIDENCE", result.corrected_reasons)
        self.assertIn(CORRECTION_RUBRIC_ABSTAINED, result.reasons)

    def test_strict_thresholds_abstain_despite_verified_current_correction(self):
        strict = RubricThresholds(answer_confidence=0.95, qualified_confidence=0.85,
                                  answer_coverage=0.95, qualified_coverage=0.85)
        result = adjudicate(strong_incumbent(),
                            make_proposal(corrected=qualified_corrected(), refs=(make_ref(),)),
                            thresholds=strict)
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertEqual(result.reasons, (CORRECTION_RUBRIC_ABSTAINED,))
        self.assertEqual(result.incumbent_verdict, QUALIFIED_ANSWER)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_relaxed_thresholds_accept_a_moderate_corrected_candidate(self):
        relaxed = RubricThresholds(answer_confidence=0.6, qualified_confidence=0.5,
                                   answer_coverage=0.7, qualified_coverage=0.6)
        result = adjudicate(strong_incumbent(),
                            make_proposal(corrected=qualified_corrected(), refs=(make_ref(),)),
                            thresholds=relaxed)
        self.assertEqual(result.corrected_verdict, ANSWER)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)

    def test_confidence_above_coverage_abstains_even_with_current_freshness(self):
        inflated = CandidateAnswer(text="overconfident correction", confidence=0.95,
                                   evidence_coverage=0.5)
        result = adjudicate(strong_incumbent(), make_proposal(corrected=inflated,
                                                              refs=(make_ref(),)))
        self.assertEqual(result.correction_freshness, CURRENT)
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertIn("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT", result.corrected_reasons)
        self.assertEqual(result.reasons, (CORRECTION_RUBRIC_ABSTAINED,))
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)


class IncumbentOutcomeTests(unittest.TestCase):

    def test_abstaining_incumbent_and_bad_correction_abstain(self):
        result = adjudicate(silent_incumbent(), make_proposal(refs=()))
        self.assertEqual(result.outcome, ABSTAINED)
        self.assertTrue(result.abstained)
        self.assertEqual(result.reasons[-1], INCUMBENT_ABSTAINED)
        self.assertEqual(result.incumbent_verdict, ABSTAIN)

    def test_strong_incumbent_kept_under_stale_and_unverified_correction(self):
        record = make_record(citations=[quote_citation(digest="cd" * 32)])
        result = adjudicate(strong_incumbent(),
                            make_proposal(record=record, refs=(make_ref(),)),
                            versions={"src-a": "v3"})
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)
        self.assertEqual(result.reasons,
                         (CORRECTION_NOT_VERIFIED, CORRECTION_FRESHNESS_STALE,
                          CORRECTION_RUBRIC_ABSTAINED))
        self.assertEqual(result.incumbent_verdict, ANSWER)


class AdjudicatorInputTests(unittest.TestCase):
    """Malformed adjudicator inputs raise; a bad correction is adjudicated, not a crash."""

    def test_wrong_input_types_raise_type_error(self):
        proposal = make_proposal()
        with self.assertRaises(TypeError):
            adjudicate_correction("not-an-answer", proposal)
        with self.assertRaises(TypeError):
            adjudicate_correction(strong_incumbent(), "not-a-proposal")
        with self.assertRaises(TypeError):
            adjudicate(strong_incumbent(), proposal, thresholds={"answer_confidence": 0.5})
        with self.assertRaises(TypeError):
            adjudicate_correction(strong_incumbent(), proposal,
                                  current_versions=None, current_acl={},
                                  reference_time=REFERENCE_TIME)

    def test_proposal_requires_candidate_answer(self):
        with self.assertRaises(TypeError):
            CorrectionProposal(record={}, registry={}, corrected={"text": "dict"},
                               source_refs=())

    def test_proposal_rejects_non_sequence_ref_containers(self):
        with self.assertRaises(TypeError):
            CorrectionProposal(record={}, registry={}, corrected=strong_corrected(),
                               source_refs={"src-a": 1})
        with self.assertRaises(TypeError):
            CorrectionProposal(record={}, registry={}, corrected=strong_corrected(),
                               source_refs="src-a")
        with self.assertRaises(TypeError):
            CorrectionProposal(record={}, registry={}, corrected=strong_corrected(),
                               source_refs=None)
        with self.assertRaises(TypeError):
            CorrectionProposal(record={}, registry={}, corrected=strong_corrected(),
                               source_refs=("src-a",))

    def test_proposal_bounds_source_refs(self):
        with self.assertRaises(ValueError):
            CorrectionProposal(record={}, registry={}, corrected=strong_corrected(),
                               source_refs=tuple(make_ref(identity=f"s{i}")
                                                 for i in range(MAX_SOURCE_REFS + 1)))

    def test_generator_source_refs_are_allowed(self):
        proposal = CorrectionProposal(record=make_record(), registry=make_registry(),
                                      corrected=strong_corrected(),
                                      source_refs=iter((make_ref(),)))
        result = adjudicate(qualified_incumbent(), proposal)
        self.assertEqual(result.outcome, CORRECTION_ACCEPTED)


class AdjudicationShapeTests(unittest.TestCase):

    def test_evidence_identity_rejection_is_reported_not_raised(self):
        citations = [quote_citation(source=" pad ")]
        record = make_record(citations=citations)
        result = adjudicate(strong_incumbent(), make_proposal(record=record))
        self.assertEqual(result.verification_status, RECORD_MALFORMED)
        self.assertEqual(result.structural_reason, "MALFORMED_CITATION")
        self.assertEqual(result.corrected_reasons, (CORRECTION_EVIDENCE_REJECTED,))
        self.assertEqual(result.corrected_verdict, ABSTAIN)
        self.assertEqual(result.outcome, ORIGINAL_ANSWER_KEPT)

    def test_as_dict_shape_is_json_friendly(self):
        result = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)))
        payload = result.as_dict()
        self.assertEqual(
            set(payload),
            {"outcome", "reasons", "incumbent_verdict", "incumbent_reasons",
             "corrected_verdict", "corrected_reasons", "verification_status",
             "structural_reason", "defect_codes", "source_freshness",
             "correction_freshness", "authority_granted"},
        )
        self.assertIsInstance(payload["reasons"], list)
        self.assertIsInstance(payload["defect_codes"], list)
        self.assertIsInstance(payload["source_freshness"], dict)
        self.assertEqual(payload["source_freshness"], {"src-a": CURRENT})
        self.assertFalse(payload["authority_granted"])
        self.assertEqual(payload["outcome"], CORRECTION_ACCEPTED)

    def test_adjudication_is_deterministic(self):
        first = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)))
        second = adjudicate(qualified_incumbent(), make_proposal(refs=(make_ref(),)))
        self.assertEqual(first.as_dict(), second.as_dict())

    def test_status_constants_match_upstream_vocabulary(self):
        self.assertEqual(CURRENT, "current")
        self.assertEqual(STALE, "stale")
        self.assertEqual(CONFLICTING, "conflicting")
        self.assertEqual(INACCESSIBLE, "inaccessible")
        self.assertEqual(EXPIRED, "EXPIRED")
        self.assertEqual(MISSING, "MISSING")
        self.assertEqual(FRESH_UNKNOWN, "unknown")


if __name__ == "__main__":
    unittest.main()
