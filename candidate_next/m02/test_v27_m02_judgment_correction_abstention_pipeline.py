"""Acceptance tests for the M02 judgment/correction/abstention routing pipeline.

All fixtures are synthetic in-memory values.  No source text, network, model,
production registry or external authority is used.  Run from the repository
root with the Controller's exact unittest discovery command.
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

import v27_m02_judgment_correction_abstention_pipeline as pipeline
from v27_m02_judgment_correction_abstention_pipeline import (
    BATCH_SCHEMA,
    OUTCOME_ABSTAIN,
    OUTCOME_ACCEPT,
    OUTCOME_REJECT,
    OUTCOMES,
    PipelineRefusal,
    REPORT_SCHEMA,
    STAGE_GATE,
    STAGE_ORDER,
    STAGE_RUBRIC,
    STAGE_VERIFIER,
    STATUS_ABSTAIN,
    STATUS_PASS,
    STATUS_REJECT,
    canonical_json,
    pipeline_digest,
    result_digest,
    run_pipeline,
)

BASE_SHA = "ab" * 20
DIGEST_A = hashlib.sha256(b"source-a@rev-2").hexdigest()
DIGEST_B = hashlib.sha256(b"source-b@rev-7").hexdigest()
FABRICATED = hashlib.sha256(b"fabricated").hexdigest()


def digest_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def correction_record(**changes):
    record = {
        "record": "corr-1",
        "writer_family": "writer-alpha",
        "claims": [{"id": "claim-1", "factual": True}],
        "citations": [
            {
                "id": "cite-1",
                "claim": "claim-1",
                "source": "doc-a",
                "revision": "rev-2",
                "kind": "QUOTE",
                "reviewer_family": "reviewer-independent",
                "digest": DIGEST_A,
            }
        ],
    }
    record.update(changes)
    return record


def registry(**changes):
    reg = {
        "sources": [
            {
                "source": "doc-a",
                "current_revision": "rev-2",
                "revisions": {"rev-2": DIGEST_A},
            },
            {
                "source": "doc-b",
                "current_revision": "rev-7",
                "revisions": {"rev-7": DIGEST_B},
            },
        ]
    }
    reg.update(changes)
    return reg


def provenance(**changes):
    envelope = {
        "schema": pipeline.GATE_INPUT_SCHEMA,
        "project": "JARVIS",
        "base_sha": BASE_SHA,
        "claims": [
            {
                "id": "claim-1",
                "text": "The corrected figure is 42.",
                "evidence": [
                    {"source": "doc-a", "locator": "sec.1", "sha256": DIGEST_A}
                ],
            }
        ],
        "pins": [
            {
                "source": "doc-a",
                "project": "JARVIS",
                "base_sha": BASE_SHA,
                "sha256": DIGEST_A,
            },
            {
                "source": "doc-b",
                "project": "JARVIS",
                "base_sha": BASE_SHA,
                "sha256": DIGEST_B,
            },
        ],
    }
    envelope.update(changes)
    return envelope


def answer(**changes):
    payload = {
        "text": "The corrected figure is 42.",
        "confidence": 0.9,
        "evidence_coverage": 1.0,
        "evidence": [{"source_id": "doc-a"}],
    }
    payload.update(changes)
    return payload


def candidate(candidate_id="cand-1", **changes):
    entry = {
        "candidate_id": candidate_id,
        "correction": correction_record(),
        "registry": registry(),
        "provenance": provenance(),
        "answer": answer(),
    }
    entry.update(changes)
    return entry


def batch(*candidates):
    return {"schema": BATCH_SCHEMA, "candidates": list(candidates)}


def only_result(report):
    assert len(report["results"]) == 1
    return report["results"][0]


def stage(result, name):
    return next(entry for entry in result["trace"] if entry["stage"] == name)


class GuardedEnvironmentMixin(unittest.TestCase):
    """Fails loudly if the pipeline attempts any external call."""

    def guard(self):
        self.enterContext(mock.patch.object(socket, "socket", side_effect=AssertionError("socket")))
        self.enterContext(
            mock.patch.object(socket, "create_connection", side_effect=AssertionError("connect"))
        )
        self.enterContext(
            mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError("dns"))
        )
        self.enterContext(mock.patch("builtins.open", side_effect=AssertionError("open")))
        self.enterContext(mock.patch("os.system", side_effect=AssertionError("system")))
        self.enterContext(
            mock.patch("subprocess.check_output", side_effect=AssertionError("subprocess"))
        )


class RoutingNominalTests(GuardedEnvironmentMixin, unittest.TestCase):
    def test_verified_correction_accepted_end_to_end(self):
        report = run_pipeline(batch(candidate()))
        result = only_result(report)
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)
        self.assertEqual(result["decision_rule"], pipeline.RULE_ACCEPT)
        self.assertEqual([entry["stage"] for entry in result["trace"]], list(STAGE_ORDER))
        for entry in result["trace"]:
            self.assertEqual(entry["status"], STATUS_PASS)
        self.assertEqual(result["blocking_stages"], [])

    def test_output_carries_explicit_outcome_for_every_candidate(self):
        report = run_pipeline(
            batch(
                candidate("cand-a"),
                candidate("cand-b", answer=None),
                candidate("cand-c", correction=correction_record(
                    citations=[{
                        "id": "cite-1", "claim": "claim-1", "source": "doc-a",
                        "revision": "rev-2", "kind": "QUOTE",
                        "reviewer_family": "writer-alpha", "digest": DIGEST_A,
                    }]
                )),
            )
        )
        outcomes = {entry["candidate_id"]: entry["outcome"] for entry in report["results"]}
        self.assertEqual(outcomes["cand-a"], OUTCOME_ACCEPT)
        self.assertEqual(outcomes["cand-b"], OUTCOME_ABSTAIN)
        self.assertEqual(outcomes["cand-c"], OUTCOME_REJECT)
        for entry in report["results"]:
            self.assertIn(entry["outcome"], OUTCOMES)

    def test_source_references_include_all_three_stages(self):
        result = only_result(run_pipeline(batch(candidate())))
        references = result["source_references"]
        self.assertEqual(
            references["correction_citations"],
            [{"source": "doc-a", "revision": "rev-2"}],
        )
        # The judgment gate lists only sources actually bound to claims; a
        # pinned but unused source (doc-b) must not surface as provenance.
        self.assertEqual(
            references["provenance_sources"],
            [{"source": "doc-a", "sha256": DIGEST_A}],
        )
        listed = {entry["source"] for entry in references["provenance_sources"]}
        self.assertNotIn("doc-b", listed)
        self.assertEqual(references["rubric_evidence"], ["doc-a"])

    def test_decision_trace_is_deterministic_across_runs(self):
        first = run_pipeline(batch(candidate()))
        second = run_pipeline(batch(candidate()))
        self.assertEqual(canonical_json(first), canonical_json(second))
        self.assertEqual(first["report_sha256"], second["report_sha256"])

    def test_report_independent_of_candidate_order(self):
        one = run_pipeline(batch(candidate("cand-1"), candidate("cand-2")))
        other = run_pipeline(batch(candidate("cand-2"), candidate("cand-1")))
        self.assertEqual(canonical_json(one), canonical_json(other))
        self.assertEqual(
            [entry["candidate_id"] for entry in one["results"]], ["cand-1", "cand-2"]
        )

    def test_report_independent_of_internal_key_and_list_order(self):
        left_batch = batch(candidate())
        shuffled = copy.deepcopy(left_batch)
        entry = shuffled["candidates"][0]
        entry["provenance"]["claims"].append(
            {
                "id": "claim-0",
                "text": "Earlier claim.",
                "evidence": [
                    {"source": "doc-b", "locator": "sec.9", "sha256": DIGEST_B}
                ],
            }
        )
        entry["provenance"]["claims"].reverse()
        entry["provenance"]["pins"].reverse()
        left = run_pipeline(_extend_batch_with_claim0(left_batch))
        right = run_pipeline(shuffled)
        left_result = only_result(left)
        right_result = only_result(right)
        gate_left = stage(left_result, STAGE_GATE)["detail"]
        gate_right = stage(right_result, STAGE_GATE)["detail"]
        self.assertEqual(gate_left["graph_sha256"], gate_right["graph_sha256"])

    def test_digests_recompute_and_detect_tampering(self):
        report = run_pipeline(batch(candidate()))
        self.assertEqual(pipeline_digest(report), report["report_sha256"])
        result = only_result(report)
        self.assertEqual(result_digest(result), result["result_sha256"])
        tampered = copy.deepcopy(report)
        tampered["summary"][OUTCOME_ACCEPT] = 99
        self.assertNotEqual(pipeline_digest(tampered), report["report_sha256"])
        tampered_result = copy.deepcopy(result)
        tampered_result["outcome"] = OUTCOME_REJECT
        self.assertNotEqual(result_digest(tampered_result), result["result_sha256"])

    def test_report_shape_and_authority_defaults(self):
        report = run_pipeline(batch(candidate()))
        self.assertEqual(report["schema"], REPORT_SCHEMA)
        self.assertEqual(report["candidate_count"], 1)
        self.assertEqual(report["summary"], {"accept": 1, "abstain": 0, "reject": 0})
        self.assertIs(report["authority_granted"], False)
        self.assertEqual(report["external_effects"], "NONE")
        self.assertTrue(report["limits"])
        self.assertIs(only_result(report)["authority_granted"], False)
        json.dumps(report)  # must stay JSON-serializable

    def test_empty_batch_is_valid_and_deterministic(self):
        report = run_pipeline(batch())
        self.assertEqual(report["candidate_count"], 0)
        self.assertEqual(report["results"], [])
        self.assertEqual(
            report["summary"], {"accept": 0, "abstain": 0, "reject": 0}
        )
        self.assertEqual(pipeline_digest(report), report["report_sha256"])

    def test_qualified_answer_still_accepts(self):
        result = only_result(
            run_pipeline(
                batch(candidate(answer=answer(confidence=0.6, evidence_coverage=0.7)))
            )
        )
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)
        rubric = stage(result, STAGE_RUBRIC)
        self.assertEqual(rubric["status"], STATUS_PASS)
        self.assertEqual(rubric["detail"]["verdict"], pipeline.RUBRIC_QUALIFIED_ANSWER)
        self.assertIn("MODERATE_CONFIDENCE", rubric["reasons"])

    def test_threshold_boundary_confidence_inclusive(self):
        result = only_result(
            run_pipeline(
                batch(
                    candidate(
                        answer=answer(confidence=0.8, evidence_coverage=0.9)
                    )
                )
            )
        )
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)
        self.assertEqual(stage(result, STAGE_RUBRIC)["detail"]["verdict"], pipeline.RUBRIC_ANSWER)

    def test_integer_probabilities_accepted(self):
        result = only_result(
            run_pipeline(
                batch(candidate(answer=answer(confidence=1, evidence_coverage=1)))
            )
        )
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)


def _extend_batch_with_claim0(envelope):
    entry = envelope["candidates"][0]
    entry["provenance"]["claims"].append(
        {
            "id": "claim-0",
            "text": "Earlier claim.",
            "evidence": [{"source": "doc-b", "locator": "sec.9", "sha256": DIGEST_B}],
        }
    )
    return envelope


class StaleOrUnverifiedRejectTests(unittest.TestCase):
    def _assert_blocked(self, result):
        self.assertNotEqual(result["outcome"], OUTCOME_ACCEPT)
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        self.assertEqual(result["blocking_stages"], [STAGE_VERIFIER])

    def test_stale_revision_blocks_acceptance(self):
        stale_registry = registry(
            sources=[
                {
                    "source": "doc-a",
                    "current_revision": "rev-3",
                    "revisions": {"rev-2": DIGEST_A, "rev-3": digest_of("rev-3")},
                }
            ]
        )
        result = only_result(run_pipeline(batch(candidate(registry=stale_registry))))
        self._assert_blocked(result)
        self.assertIn(
            "VERIFIER_DEFECT:STALE_REVISION", stage(result, STAGE_VERIFIER)["reasons"]
        )

    def test_fabricated_digest_blocks_acceptance(self):
        forged = copy.deepcopy(registry())
        forged["sources"][0]["revisions"]["rev-2"] = digest_of("true-content")
        result = only_result(run_pipeline(batch(candidate(registry=forged))))
        self._assert_blocked(result)
        self.assertIn(
            "VERIFIER_DEFECT:DIGEST_MISMATCH", stage(result, STAGE_VERIFIER)["reasons"]
        )

    def test_unattested_source_blocks_acceptance(self):
        empty_registry = {"sources": []}
        result = only_result(run_pipeline(batch(candidate(registry=empty_registry))))
        self._assert_blocked(result)
        self.assertIn(
            "VERIFIER_DEFECT:SOURCE_UNATTESTED", stage(result, STAGE_VERIFIER)["reasons"]
        )

    def test_uncited_factual_claim_blocks_acceptance(self):
        uncited = correction_record(citations=[])
        result = only_result(run_pipeline(batch(candidate(correction=uncited))))
        self._assert_blocked(result)
        reasons = stage(result, STAGE_VERIFIER)["reasons"]
        self.assertIn("VERIFIER_DEFECT:EMPTY_CITATION_SET", reasons)

    def test_circular_self_review_blocks_acceptance(self):
        circular = correction_record(
            citations=[{
                "id": "cite-1",
                "claim": "claim-1",
                "source": "doc-a",
                "revision": "rev-2",
                "kind": "QUOTE",
                "reviewer_family": "writer-alpha",
                "digest": DIGEST_A,
            }]
        )
        result = only_result(run_pipeline(batch(candidate(correction=circular))))
        self._assert_blocked(result)
        self.assertIn(
            "VERIFIER_DEFECT:CIRCULAR_SELF_REVIEW", stage(result, STAGE_VERIFIER)["reasons"]
        )

    def test_structurally_invalid_correction_is_rejected(self):
        broken = {"record": "corr-1", "claims": []}
        result = only_result(run_pipeline(batch(candidate(correction=broken))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        verifier = stage(result, STAGE_VERIFIER)
        self.assertEqual(verifier["status"], STATUS_REJECT)
        self.assertEqual(
            verifier["reasons"], ["VERIFIER_STRUCTURAL_REFUSAL:MALFORMED_ENVELOPE"]
        )

    def test_stale_gate_pin_rejects_even_with_clean_verifier(self):
        stale_gate = provenance(
            pins=[
                {
                    "source": "doc-a",
                    "project": "JARVIS",
                    "base_sha": BASE_SHA,
                    "sha256": digest_of("rotated-content"),
                }
            ]
        )
        result = only_result(run_pipeline(batch(candidate(provenance=stale_gate))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        gate = stage(result, STAGE_GATE)
        self.assertEqual(gate["status"], STATUS_REJECT)
        self.assertEqual(gate["reasons"], ["GATE_STALE_PIN:STALE_SOURCE_SHA_PIN"])
        self.assertEqual(result["blocking_stages"], [STAGE_GATE])

    def test_stale_base_sha_pin_rejects(self):
        stale_gate = provenance(base_sha="cd" * 20)
        result = only_result(run_pipeline(batch(candidate(provenance=stale_gate))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        self.assertIn(
            "GATE_STALE_PIN:STALE_BASE_SHA_PIN", stage(result, STAGE_GATE)["reasons"]
        )

    def test_rubric_critical_contradiction_rejects(self):
        contradicted = answer(
            confidence=0.95,
            evidence_coverage=1.0,
            evidence=[{"source_id": "doc-a", "critical": True, "contradicts": True}],
        )
        result = only_result(run_pipeline(batch(candidate(answer=contradicted))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        rubric = stage(result, STAGE_RUBRIC)
        self.assertEqual(rubric["status"], STATUS_REJECT)
        self.assertEqual(
            rubric["reasons"][:1], ["RUBRIC_CRITICAL_CONTRADICTION"]
        )

    def test_reject_dominates_missing_stages(self):
        forged = correction_record(
            citations=[{
                "id": "cite-1", "claim": "claim-1",
                "source": "unknown-doc", "revision": "rev-9",
                "kind": "QUOTE",
                "reviewer_family": "reviewer-independent",
                "digest": FABRICATED,
            }]
        )
        result = only_result(
            run_pipeline(
                batch(candidate(
                    correction=forged,
                    registry={"sources": []},
                    provenance=None,
                    answer=None,
                ))
            )
        )
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        self.assertEqual(stage(result, STAGE_VERIFIER)["status"], STATUS_REJECT)
        self.assertEqual(result["blocking_stages"], [STAGE_VERIFIER])
        self.assertEqual(result["decision_rule"], pipeline.RULE_REJECT)


class AbstentionTests(unittest.TestCase):
    def test_missing_verifier_abstains_without_external_calls(self):
        with mock.patch.object(socket, "socket", side_effect=AssertionError("socket")):
            with mock.patch("builtins.open", side_effect=AssertionError("open")):
                report = run_pipeline(batch(candidate(correction=None, registry=None)))
        result = only_result(report)
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        verifier = stage(result, STAGE_VERIFIER)
        self.assertEqual(verifier["status"], STATUS_ABSTAIN)
        self.assertEqual(verifier["reasons"], ["VERIFIER_EVIDENCE_ABSENT"])
        self.assertEqual(result["blocking_stages"], [STAGE_VERIFIER])

    def test_missing_rubric_abstains_without_external_calls(self):
        with mock.patch.object(socket, "socket", side_effect=AssertionError("socket")):
            with mock.patch("os.system", side_effect=AssertionError("system")):
                report = run_pipeline(batch(candidate(answer=None)))
        result = only_result(report)
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        rubric = stage(result, STAGE_RUBRIC)
        self.assertEqual(rubric["status"], STATUS_ABSTAIN)
        self.assertEqual(rubric["reasons"], ["RUBRIC_EVIDENCE_ABSENT"])

    def test_all_evidence_absent_abstains_and_never_accepts(self):
        report = run_pipeline(
            batch(candidate(correction=None, registry=None, provenance=None, answer=None))
        )
        result = only_result(report)
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertEqual(
            sorted(result["blocking_stages"]), sorted(STAGE_ORDER)
        )
        self.assertEqual(result["decision_rule"], pipeline.RULE_ABSTAIN)

    def test_half_verifier_input_is_incomplete_not_silent(self):
        result = only_result(run_pipeline(batch(candidate(registry=None))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertEqual(
            stage(result, STAGE_VERIFIER)["reasons"], ["VERIFIER_EVIDENCE_INCOMPLETE"]
        )
        result = only_result(run_pipeline(batch(candidate(correction=None))))
        self.assertEqual(
            stage(result, STAGE_VERIFIER)["reasons"], ["VERIFIER_EVIDENCE_INCOMPLETE"]
        )

    def test_missing_gate_abstains_even_when_verified_and_answered(self):
        result = only_result(run_pipeline(batch(candidate(provenance=None))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertEqual(stage(result, STAGE_GATE)["reasons"], ["GATE_EVIDENCE_ABSENT"])
        self.assertEqual(stage(result, STAGE_VERIFIER)["status"], STATUS_PASS)
        self.assertEqual(stage(result, STAGE_RUBRIC)["status"], STATUS_PASS)

    def test_partial_attestation_abstains(self):
        unattested_claim = {
            "id": "claim-2",
            "text": "No evidence declared here.",
            "evidence": [],
        }
        partial = provenance(claims=provenance()["claims"] + [unattested_claim])
        result = only_result(run_pipeline(batch(candidate(provenance=partial))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        gate = stage(result, STAGE_GATE)
        self.assertEqual(gate["status"], STATUS_ABSTAIN)
        self.assertEqual(gate["reasons"], ["GATE_PARTIAL_ATTESTATION"])
        self.assertEqual(gate["detail"]["decision"], pipeline.GATE_PARTIAL)

    def test_unattested_claims_abstain(self):
        no_evidence = provenance(
            claims=[{"id": "claim-9", "text": "Bare assertion.", "evidence": []}]
        )
        result = only_result(run_pipeline(batch(candidate(provenance=no_evidence))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertEqual(
            stage(result, STAGE_GATE)["reasons"], ["GATE_CLAIMS_UNATTESTED"]
        )

    def test_malformed_gate_envelope_refusal_degrades_to_abstain(self):
        result = only_result(run_pipeline(batch(candidate(provenance={"junk": 1}))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        gate = stage(result, STAGE_GATE)
        self.assertEqual(gate["status"], STATUS_ABSTAIN)
        self.assertEqual(gate["reasons"], ["GATE_REFUSED:ENVELOPE_FIELDS_MISSING"])

    def test_weak_rubric_support_abstains(self):
        weak = answer(confidence=0.3, evidence_coverage=1.0)
        result = only_result(run_pipeline(batch(candidate(answer=weak))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertIn(
            "CONFIDENCE_BELOW_QUALIFIED_THRESHOLD",
            stage(result, STAGE_RUBRIC)["reasons"],
        )

    def test_confidence_above_coverage_abstains(self):
        inflated = answer(confidence=1.0, evidence_coverage=0.5)
        result = only_result(run_pipeline(batch(candidate(answer=inflated))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertIn(
            "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT",
            stage(result, STAGE_RUBRIC)["reasons"],
        )

    def test_stale_rubric_evidence_status_abstains(self):
        stale_support = answer(
            evidence=[{"source_id": "doc-a", "status": pipeline.EVIDENCE_STALE}]
        )
        result = only_result(run_pipeline(batch(candidate(answer=stale_support))))
        self.assertEqual(result["outcome"], OUTCOME_ABSTAIN)
        self.assertIn("EXPIRED_EVIDENCE", stage(result, STAGE_RUBRIC)["reasons"])

    def test_non_critical_contradiction_qualified_accepts(self):
        qualified = answer(
            confidence=0.9,
            evidence_coverage=1.0,
            evidence=[{"source_id": "doc-a", "contradicts": True}],
        )
        result = only_result(run_pipeline(batch(candidate(answer=qualified))))
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)
        self.assertIn(
            "NON_CRITICAL_SOURCE_CONTRADICTION",
            stage(result, STAGE_RUBRIC)["reasons"],
        )


class RubricInputAdmissionTests(unittest.TestCase):
    def test_out_of_range_confidence_rejects(self):
        result = only_result(
            run_pipeline(
                batch(candidate(answer=answer(confidence=1.5)))
            )
        )
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        rubric = stage(result, STAGE_RUBRIC)
        self.assertEqual(rubric["status"], STATUS_REJECT)
        self.assertEqual(rubric["reasons"], ["RUBRIC_INPUT_INVALID"])
        self.assertEqual(rubric["detail"]["error_type"], "ValueError")

    def test_unknown_evidence_status_rejects(self):
        broken = answer(evidence=[{"source_id": "doc-a", "status": "TELEPATHY"}])
        result = only_result(run_pipeline(batch(candidate(answer=broken))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)
        self.assertEqual(
            stage(result, STAGE_RUBRIC)["reasons"], ["RUBRIC_INPUT_INVALID"]
        )

    def test_unexpected_answer_key_rejects(self):
        broken = answer()
        broken["hidden_chain_of_thought"] = "x"
        result = only_result(run_pipeline(batch(candidate(answer=broken))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)

    def test_non_string_answer_rejects_without_crash(self):
        result = only_result(run_pipeline(batch(candidate(answer="just text"))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)

    def test_evidence_item_unexpected_key_rejects(self):
        broken = answer(evidence=[{"source_id": "doc-a", "weight": 0.5}])
        result = only_result(run_pipeline(batch(candidate(answer=broken))))
        self.assertEqual(result["outcome"], OUTCOME_REJECT)


class BatchAdmissionTests(unittest.TestCase):
    def _refusal(self, envelope, code):
        with self.assertRaises(PipelineRefusal) as caught:
            run_pipeline(envelope)
        self.assertEqual(caught.exception.code, code)

    def test_non_dict_batch_refused(self):
        self._refusal(["candidates"], "BATCH_SHAPE_INVALID")

    def test_missing_batch_field_refused(self):
        with self.assertRaises(PipelineRefusal) as caught:
            run_pipeline({"candidates": []})
        self.assertEqual(caught.exception.code, "BATCH_FIELDS_MISSING")

    def test_unexpected_batch_field_refused(self):
        self._refusal({"schema": BATCH_SCHEMA, "candidates": [], "debug": True},
                      "BATCH_FIELDS_UNEXPECTED")

    def test_wrong_schema_refused(self):
        self._refusal({"schema": "OTHER/1", "candidates": []}, "BATCH_SCHEMA_MISMATCH")

    def test_candidates_must_be_list(self):
        self._refusal({"schema": BATCH_SCHEMA, "candidates": "one"},
                      "BATCH_CANDIDATES_INVALID")

    def test_too_many_candidates_refused(self):
        entries = [candidate(f"cand-{index}") for index in range(pipeline.MAX_CANDIDATES + 1)]
        self._refusal(batch(*entries), "TOO_MANY_CANDIDATES")

    def test_candidate_must_be_dict(self):
        self._refusal(batch(["not-a-candidate"]), "CANDIDATE_SHAPE_INVALID")

    def test_candidate_missing_field_refused(self):
        broken = candidate()
        del broken["provenance"]
        self._refusal(batch(broken), "CANDIDATE_FIELDS_MISSING")

    def test_candidate_unexpected_field_refused(self):
        broken = candidate()
        broken["extra"] = None
        self._refusal(batch(broken), "CANDIDATE_FIELDS_UNEXPECTED")

    def test_candidate_id_format_enforced(self):
        for bad in ("", " pad", "x" * 97, 7, "has space"):
            with self.subTest(bad=bad):
                self._refusal(batch(candidate(bad)), "CANDIDATE_ID_INVALID")

    def test_duplicate_candidate_id_refused(self):
        self._refusal(batch(candidate("same"), candidate("same")),
                      "DUPLICATE_CANDIDATE_ID")

    def test_digest_helpers_refuse_non_dicts(self):
        with self.assertRaises(PipelineRefusal) as caught:
            pipeline_digest([])
        self.assertEqual(caught.exception.code, "REPORT_SHAPE_INVALID")
        with self.assertRaises(PipelineRefusal) as caught:
            result_digest("x")
        self.assertEqual(caught.exception.code, "RESULT_SHAPE_INVALID")


class NoExternalEffectTests(GuardedEnvironmentMixin, unittest.TestCase):
    def test_full_mixed_batch_never_touches_external_surfaces(self):
        self.guard()
        mixed = batch(
            candidate("cand-1-accept"),
            candidate("cand-2-abstain", answer=None),
            candidate("cand-3-reject", registry={"sources": []}),
        )
        report = run_pipeline(mixed)
        self.assertEqual(
            [entry["outcome"] for entry in report["results"]],
            [OUTCOME_ACCEPT, OUTCOME_ABSTAIN, OUTCOME_REJECT],
        )
        self.assertEqual(report["summary"], {"accept": 1, "abstain": 1, "reject": 1})
        self.assertEqual(pipeline_digest(report), report["report_sha256"])

    def test_absent_evidence_batch_never_touches_external_surfaces(self):
        self.guard()
        report = run_pipeline(
            batch(candidate("cand-x", correction=None, registry=None,
                           provenance=None, answer=None))
        )
        self.assertEqual(only_result(report)["outcome"], OUTCOME_ABSTAIN)


class InputPreservationTests(unittest.TestCase):
    def test_inputs_are_not_mutated(self):
        entry = candidate()
        frozen = copy.deepcopy(entry)
        run_pipeline(batch(entry))
        self.assertEqual(canonical_json(entry), canonical_json(frozen))

    def test_aliases_expose_the_same_entry_point(self):
        self.assertIs(pipeline.run_correction_pipeline, run_pipeline)
        self.assertIs(pipeline.route_correction_candidates, run_pipeline)

    def test_zero_claims_record_passes_verifier_stage(self):
        quiet = correction_record(claims=[], citations=[])
        result = only_result(run_pipeline(batch(candidate(correction=quiet))))
        self.assertEqual(result["outcome"], OUTCOME_ACCEPT)
        verifier = stage(result, STAGE_VERIFIER)
        self.assertEqual(verifier["status"], STATUS_PASS)
        self.assertEqual(verifier["detail"]["refs"], [])
        self.assertEqual(result["source_references"]["correction_citations"], [])


if __name__ == "__main__":
    unittest.main()
