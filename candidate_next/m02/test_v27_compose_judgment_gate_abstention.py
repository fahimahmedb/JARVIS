"""Acceptance tests for the composed V27 judgment gate with forced abstention.

All fixtures are synthetic in-memory values.  No source text, network, model,
production registry or external authority is used.  Run from the repository
root with the Controller's exact unittest discovery command.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

try:  # repository-root import (package layout)
    from candidate_next.m02 import v27_compose_judgment_gate_abstention as compose
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        CandidateAnswer,
        EvidenceItem,
        RubricThresholds,
    )
    from candidate_next.m02.v28_w7_judgment_gate import (
        INPUT_SCHEMA as GATE_INPUT_SCHEMA,
        build_claim_provenance_graph,
        graph_digest,
    )
except ImportError:  # sibling layout (test discovery inserts this directory)
    import v27_compose_judgment_gate_abstention as compose
    from v27_adaptive_abstention_rubric import (
        CandidateAnswer,
        EvidenceItem,
        RubricThresholds,
    )
    from v28_w7_judgment_gate import (
        INPUT_SCHEMA as GATE_INPUT_SCHEMA,
        build_claim_provenance_graph,
        graph_digest,
    )

ABSTAIN = compose.ABSTAIN
ANSWER = compose.ANSWER
QUALIFIED_ANSWER = compose.QUALIFIED_ANSWER
ENVELOPE_SCHEMA = compose.ENVELOPE_SCHEMA
JudgmentCompositionRefusal = compose.JudgmentCompositionRefusal
STATUS_ABSENT = compose.STATUS_ABSENT
STATUS_REFUSED = compose.STATUS_REFUSED

BASE_SHA = "a" * 40
SOURCE_SHA = hashlib.sha256(b"attested source revision content").hexdigest()
QUOTED_DIGEST = hashlib.sha256(b"quoted passage at rev-2").hexdigest()


def _digest(tag: str) -> str:
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()


def strong_candidate() -> CandidateAnswer:
    return CandidateAnswer(
        "The recorded capital is Paris.",
        0.95,
        0.95,
        (EvidenceItem("src-1"),),
    )


def qualified_candidate() -> CandidateAnswer:
    return CandidateAnswer(
        "The recorded capital is likely Paris.",
        0.60,
        0.65,
        (EvidenceItem("src-1"),),
    )


def weak_candidate() -> CandidateAnswer:
    return CandidateAnswer("The recorded capital is Paris.", 0.95, 0.95)


def verified_correction() -> dict:
    record = {
        "record": "rec-001",
        "writer_family": "family-writer",
        "claims": [{"id": "claim-1", "factual": True}],
        "citations": [
            {
                "id": "cite-1",
                "claim": "claim-1",
                "source": "src-1",
                "revision": "rev-2",
                "kind": "QUOTE",
                "reviewer_family": "family-reviewer",
                "digest": QUOTED_DIGEST,
            }
        ],
    }
    registry = {
        "sources": [
            {
                "source": "src-1",
                "current_revision": "rev-2",
                "revisions": {"rev-2": QUOTED_DIGEST},
            }
        ]
    }
    return {"record": record, "registry": registry}


def missing_citation_correction() -> dict:
    correction = verified_correction()
    correction["record"]["citations"] = []
    return correction


def digest_mismatch_correction() -> dict:
    correction = verified_correction()
    correction["record"]["citations"][0]["digest"] = "b" * 64
    return correction


def stale_revision_correction() -> dict:
    correction = verified_correction()
    correction["record"]["citations"][0]["revision"] = "rev-1"
    correction["registry"]["sources"][0]["revisions"]["rev-1"] = _digest("rev-1")
    return correction


def self_review_correction() -> dict:
    correction = verified_correction()
    correction["record"]["citations"][0]["reviewer_family"] = "family-writer"
    return correction


def vacuous_correction() -> dict:
    record = {
        "record": "rec-002",
        "writer_family": "family-writer",
        "claims": [{"id": "claim-1", "factual": False}],
        "citations": [],
    }
    return {"record": record, "registry": {"sources": []}}


def refused_correction() -> dict:
    record = {"record": "rec-003", "writer_family": "family-writer", "claims": []}
    return {"record": record, "registry": {"sources": []}}


def _provenance_envelope(claims: list) -> dict:
    return {
        "schema": GATE_INPUT_SCHEMA,
        "project": "JARVIS",
        "base_sha": BASE_SHA,
        "claims": claims,
        "pins": [
            {
                "source": "src-1",
                "project": "JARVIS",
                "base_sha": BASE_SHA,
                "sha256": SOURCE_SHA,
            }
        ],
    }


def _attested_claim(index: int) -> dict:
    return {
        "id": f"claim-{index}",
        "text": f"Attested statement number {index}.",
        "evidence": [
            {"source": "src-1", "locator": f"line-{index}", "sha256": SOURCE_SHA}
        ],
    }


def _unattested_claim(index: int) -> dict:
    return {
        "id": f"claim-{index}",
        "text": f"Unattested statement number {index}.",
        "evidence": [],
    }


def complete_graph() -> dict:
    return build_claim_provenance_graph(_provenance_envelope([_attested_claim(1)]))


def partial_graph() -> dict:
    return build_claim_provenance_graph(
        _provenance_envelope([_attested_claim(1), _unattested_claim(2)])
    )


def unknown_graph() -> dict:
    return build_claim_provenance_graph(_provenance_envelope([_unattested_claim(2)]))


def envelope(
    *,
    schema: object = ENVELOPE_SCHEMA,
    candidate=Ellipsis,
    thresholds=None,
    correction=Ellipsis,
    provenance=None,
) -> dict:
    return {
        "schema": schema,
        "candidate": strong_candidate() if candidate is Ellipsis else candidate,
        "thresholds": thresholds,
        "correction": verified_correction() if correction is Ellipsis else correction,
        "provenance": provenance,
    }


class TestNominalEndToEnd(unittest.TestCase):
    def test_full_path_answer_with_all_three_inputs(self):
        verdict = compose.compose_judgment(
            envelope(provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ANSWER)
        self.assertTrue(verdict["affirmative"])
        self.assertEqual(verdict["reasons"], [])
        self.assertEqual(verdict["verifier_report"]["status"], "RECORD_VERIFIED")
        self.assertFalse(verdict["authority_granted"])
        self.assertEqual(verdict["external_effects"], "NONE")

    def test_single_verdict_has_source_reference_for_each_gate_input(self):
        verdict = compose.compose_judgment(envelope(provenance=partial_graph()))
        self.assertIsInstance(verdict, dict)
        self.assertEqual(verdict["schema"], compose.VERDICT_SCHEMA)
        references = verdict["source_references"]
        self.assertEqual(
            set(references),
            {
                "adaptive_abstention_rubric",
                "external_correction_verifier",
                "claim_provenance_gate",
            },
        )
        rubric_ref = references["adaptive_abstention_rubric"]
        self.assertEqual(rubric_ref["module"], compose.RUBRIC_MODULE)
        self.assertTrue(rubric_ref["present"])
        self.assertRegex(rubric_ref["input_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(rubric_ref["decision_sha256"], r"^[0-9a-f]{64}$")
        verifier_ref = references["external_correction_verifier"]
        self.assertEqual(verifier_ref["module"], compose.VERIFIER_MODULE)
        self.assertEqual(verifier_ref["record"], "rec-001")
        self.assertRegex(verifier_ref["input_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(verifier_ref["report_sha256"], r"^[0-9a-f]{64}$")
        provenance_ref = references["claim_provenance_gate"]
        self.assertEqual(provenance_ref["module"], compose.PROVENANCE_MODULE)
        self.assertTrue(provenance_ref["present"])
        self.assertEqual(
            provenance_ref["stated_sha256"], provenance_ref["recomputed_sha256"]
        )
        self.assertEqual(provenance_ref["decision"], "PARTIAL")

    def test_verdict_digest_and_canonical_encoding_round_trip(self):
        verdict = compose.compose_judgment(envelope())
        encoded = compose.encode_verdict(verdict)
        self.assertEqual(json.loads(encoded), verdict)
        self.assertEqual(compose.verdict_digest(verdict), verdict["verdict_sha256"])

    def test_answer_without_provenance_input_is_permitted(self):
        verdict = compose.compose_judgment(envelope())
        self.assertEqual(verdict["verdict"], ANSWER)
        reference = verdict["source_references"]["claim_provenance_gate"]
        self.assertFalse(reference["present"])
        self.assertIsNone(reference["recomputed_sha256"])

    def test_qualified_answer_flows_end_to_end(self):
        verdict = compose.compose_judgment(
            envelope(candidate=qualified_candidate(), provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], QUALIFIED_ANSWER)
        self.assertTrue(verdict["affirmative"])
        self.assertIn("RUBRIC:MODERATE_CONFIDENCE", verdict["reasons"])

    def test_partial_provenance_downgrades_answer_to_qualified(self):
        verdict = compose.compose_judgment(
            envelope(provenance=partial_graph())
        )
        self.assertEqual(verdict["verdict"], QUALIFIED_ANSWER)
        self.assertIn("PROVENANCE_PARTIAL_EVIDENCE", verdict["reasons"])

    def test_thresholds_flow_end_to_end(self):
        thresholds = RubricThresholds(answer_confidence=0.99)
        verdict = compose.compose_judgment(
            envelope(thresholds=thresholds, provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], QUALIFIED_ANSWER)
        self.assertIn("RUBRIC:MODERATE_CONFIDENCE", verdict["reasons"])

    def test_composition_is_deterministic(self):
        first = compose.compose_judgment(envelope(provenance=complete_graph()))
        second = compose.compose_judgment(envelope(provenance=complete_graph()))
        self.assertEqual(first, second)

    def test_composition_does_not_mutate_inputs(self):
        request = envelope(provenance=complete_graph())
        frozen = copy.deepcopy(request)
        compose.compose_judgment(request)
        self.assertEqual(request, frozen)

    def test_distinct_scenarios_yield_distinct_verdict_digests(self):
        answer = compose.compose_judgment(envelope())
        qualified = compose.compose_judgment(envelope(candidate=qualified_candidate()))
        self.assertNotEqual(answer["verdict_sha256"], qualified["verdict_sha256"])
        self.assertNotEqual(
            answer["source_references"]["adaptive_abstention_rubric"]["input_sha256"],
            qualified["source_references"]["adaptive_abstention_rubric"][
                "input_sha256"
            ],
        )


class TestVerifierDisagreementForcesAbstention(unittest.TestCase):
    def _assert_forced_abstention(self, correction, defect_code):
        verdict = compose.compose_judgment(
            envelope(correction=correction, provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertFalse(verdict["affirmative"])
        self.assertIn("VERIFIER_DISAGREEMENT", verdict["reasons"])
        self.assertIn(f"VERIFIER_DEFECT:{defect_code}", verdict["reasons"])
        reference = verdict["source_references"]["external_correction_verifier"]
        self.assertEqual(reference["status"], "RECORD_REJECTED")
        self.assertIn(defect_code, reference["defect_codes"])
        self.assertRegex(reference["report_sha256"], r"^[0-9a-f]{64}$")

    def test_missing_citations_reject_answer(self):
        self._assert_forced_abstention(
            missing_citation_correction(), "EMPTY_CITATION_SET"
        )

    def test_digest_mismatch_rejects_answer(self):
        self._assert_forced_abstention(digest_mismatch_correction(), "DIGEST_MISMATCH")

    def test_stale_revision_rejects_answer(self):
        self._assert_forced_abstention(stale_revision_correction(), "STALE_REVISION")

    def test_circular_self_review_rejects_answer(self):
        self._assert_forced_abstention(
            self_review_correction(), "CIRCULAR_SELF_REVIEW"
        )

    def test_rejection_also_blocks_qualified_answer(self):
        verdict = compose.compose_judgment(
            envelope(
                candidate=qualified_candidate(),
                correction=missing_citation_correction(),
            )
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("VERIFIER_DISAGREEMENT", verdict["reasons"])

    def test_refused_record_blocks_answer(self):
        verdict = compose.compose_judgment(
            envelope(correction=refused_correction(), provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("VERIFIER_REFUSED:MALFORMED_ENVELOPE", verdict["reasons"])
        self.assertIn("VERIFIER_DISAGREEMENT", verdict["reasons"])
        reference = verdict["source_references"]["external_correction_verifier"]
        self.assertEqual(reference["status"], STATUS_REFUSED)

    def test_vacuous_verified_record_blocks_answer(self):
        verdict = compose.compose_judgment(
            envelope(correction=vacuous_correction(), provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("CORRECTION_EVIDENCE_EMPTY", verdict["reasons"])
        self.assertFalse(verdict["affirmative"])

    def test_verified_correction_cannot_override_rubric_abstention(self):
        verdict = compose.compose_judgment(
            envelope(candidate=weak_candidate(), provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("RUBRIC:MISSING_EVIDENCE", verdict["reasons"])
        reference = verdict["source_references"]["external_correction_verifier"]
        self.assertEqual(reference["status"], "RECORD_VERIFIED")
        self.assertEqual(reference["verified_citations"], ["cite-1"])

    def test_agreement_on_negative_records_no_disagreement(self):
        verdict = compose.compose_judgment(
            envelope(candidate=weak_candidate(), correction=missing_citation_correction())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("RUBRIC:MISSING_EVIDENCE", verdict["reasons"])
        self.assertIn("VERIFIER_DEFECT:EMPTY_CITATION_SET", verdict["reasons"])
        self.assertNotIn("VERIFIER_DISAGREEMENT", verdict["reasons"])


class TestMissingCorrectionEvidence(unittest.TestCase):
    def test_missing_correction_forces_abstention(self):
        verdict = compose.compose_judgment(
            envelope(correction=None, provenance=complete_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertFalse(verdict["affirmative"])
        self.assertIn("CORRECTION_EVIDENCE_MISSING", verdict["reasons"])

    def test_missing_correction_reference_is_recorded(self):
        verdict = compose.compose_judgment(envelope(correction=None))
        reference = verdict["source_references"]["external_correction_verifier"]
        self.assertFalse(reference["present"])
        self.assertEqual(reference["status"], STATUS_ABSENT)
        self.assertIsNone(reference["input_sha256"])
        self.assertIsNone(reference["report_sha256"])
        self.assertEqual(verdict["verifier_report"], {"status": STATUS_ABSENT})

    def test_non_canonical_correction_refuses_composition(self):
        correction = verified_correction()
        correction["record"]["claims"][0]["extra"] = object()
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(correction=correction))
        self.assertEqual(caught.exception.code, "CORRECTION_NOT_CANONICAL")
        self.assertEqual(caught.exception.path, "envelope.correction")


class TestProvenanceGuards(unittest.TestCase):
    def test_tampered_graph_digest_forces_abstention(self):
        graph = complete_graph()
        graph["graph_sha256"] = "0" * 64
        verdict = compose.compose_judgment(envelope(provenance=graph))
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("PROVENANCE_DIGEST_MISMATCH", verdict["reasons"])
        reference = verdict["source_references"]["claim_provenance_gate"]
        self.assertNotEqual(reference["stated_sha256"], reference["recomputed_sha256"])

    def test_unknown_provenance_decision_forces_abstention(self):
        verdict = compose.compose_judgment(
            envelope(provenance=unknown_graph())
        )
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("PROVENANCE_DECISION_UNKNOWN", verdict["reasons"])

    def test_truth_overclaim_forces_abstention(self):
        graph = complete_graph()
        graph["truth_status"] = "ATTESTED"
        graph["graph_sha256"] = graph_digest(graph)
        verdict = compose.compose_judgment(envelope(provenance=graph))
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("PROVENANCE_TRUTH_OVERCLAIM", verdict["reasons"])

    def test_undigestible_provenance_forces_abstention(self):
        graph = complete_graph()
        graph["noise"] = object()
        verdict = compose.compose_judgment(envelope(provenance=graph))
        self.assertEqual(verdict["verdict"], ABSTAIN)
        self.assertIn("PROVENANCE_UNDIGESTIBLE", verdict["reasons"])
        reference = verdict["source_references"]["claim_provenance_gate"]
        self.assertIsNone(reference["recomputed_sha256"])

    def test_partial_provenance_never_upgrades_qualified(self):
        verdict = compose.compose_judgment(
            envelope(candidate=qualified_candidate(), provenance=partial_graph())
        )
        self.assertEqual(verdict["verdict"], QUALIFIED_ANSWER)
        self.assertIn("PROVENANCE_PARTIAL_EVIDENCE", verdict["reasons"])


class TestEnvelopeContract(unittest.TestCase):
    def test_envelope_must_be_a_dict(self):
        for bad in (None, [], "envelope", 7):
            with self.subTest(bad=bad):
                with self.assertRaises(JudgmentCompositionRefusal) as caught:
                    compose.compose_judgment(bad)
                self.assertEqual(caught.exception.code, "ENVELOPE_SHAPE_INVALID")

    def test_required_fields(self):
        for missing in ("schema", "candidate", "thresholds", "correction", "provenance"):
            with self.subTest(missing=missing):
                request = envelope()
                del request[missing]
                with self.assertRaises(JudgmentCompositionRefusal) as caught:
                    compose.compose_judgment(request)
                self.assertEqual(caught.exception.code, "ENVELOPE_FIELDS_MISSING")
                self.assertEqual(caught.exception.path, "envelope")

    def test_unexpected_field_refused(self):
        request = envelope()
        request["authority"] = True
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(request)
        self.assertEqual(caught.exception.code, "ENVELOPE_FIELDS_UNEXPECTED")

    def test_schema_mismatch_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(schema="OTHER/1"))
        self.assertEqual(caught.exception.code, "SCHEMA_MISMATCH")

    def test_candidate_type_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(candidate="just text"))
        self.assertEqual(caught.exception.code, "CANDIDATE_TYPE_INVALID")
        self.assertEqual(caught.exception.path, "envelope.candidate")

    def test_thresholds_type_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(thresholds="high"))
        self.assertEqual(caught.exception.code, "THRESHOLDS_TYPE_INVALID")

    def test_correction_shape_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(correction=[verified_correction()]))
        self.assertEqual(caught.exception.code, "CORRECTION_SHAPE_INVALID")

    def test_correction_missing_field_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(
                envelope(correction={"record": verified_correction()["record"]})
            )
        self.assertEqual(caught.exception.code, "CORRECTION_FIELDS_MISSING")

    def test_provenance_shape_refused(self):
        with self.assertRaises(JudgmentCompositionRefusal) as caught:
            compose.compose_judgment(envelope(provenance="graph"))
        self.assertEqual(caught.exception.code, "PROVENANCE_SHAPE_INVALID")


if __name__ == "__main__":
    unittest.main()
