"""Deterministic tests for the composed V27-M02 judgment/abstention pipeline.

Synthetic in-memory fixtures only: no I/O, network, model call, wall clock,
randomness, authority or production mutation.  Run from the repository root:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_m02_judgment_abstention_pipeline.py
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_judgment_abstention_pipeline as pipeline  # noqa: E402

PROJECT = "JARVIS"
BASE = "523400ffe4099802460a4118a1c3bcd0b4008d3a"
DA = "a" * 64
DB = "b" * 64
WRITER = "fam:writer"
REVIEWER = "fam:reviewer"
SOURCE = "docs/source.md"


def pin(source=SOURCE, *, sha256=DA):
    return {
        "source": source,
        "project": PROJECT,
        "base_sha": BASE,
        "sha256": sha256,
    }


def prov_evidence(source=SOURCE, *, locator="L1", sha256=DA):
    return {"source": source, "locator": locator, "sha256": sha256}


def prov_claim(claim_id="claim:1", text="A synthetic claim.", items=None):
    if items is None:
        items = [prov_evidence()]
    return {"id": claim_id, "text": text, "evidence": items}


def provenance(claims=None, pins=None):
    if claims is None:
        claims = [prov_claim()]
    if pins is None:
        pins = [pin()]
    return {
        "schema": "JARVIS-M02-V28-W7-CLAIM-PROVENANCE-REQUEST/1",
        "project": PROJECT,
        "base_sha": BASE,
        "claims": claims,
        "pins": pins,
    }


def candidate(
    *,
    text="Measured answer.",
    confidence=0.9,
    evidence_coverage=0.95,
    evidence=None,
):
    body = {
        "text": text,
        "confidence": confidence,
        "evidence_coverage": evidence_coverage,
    }
    if evidence is None:
        evidence = [{"source_id": "src:primary"}]
    if evidence != []:
        body["evidence"] = evidence
    else:
        body["evidence"] = []
    return body


def quote(cid="q1", claim_id="cl1", source="src:cfg", revision="r1", digest=DA):
    return {
        "id": cid,
        "claim": claim_id,
        "source": source,
        "revision": revision,
        "kind": "QUOTE",
        "digest": digest,
        "reviewer_family": REVIEWER,
    }


def correction_fixture(*, digest=DA):
    record = {
        "record": "rec:v27-1",
        "writer_family": WRITER,
        "claims": [{"id": "cl1", "factual": True}],
        "citations": [quote(digest=digest)],
    }
    registry = {
        "sources": [
            {
                "source": "src:cfg",
                "current_revision": "r1",
                "revisions": {"r1": DA},
            }
        ]
    }
    return {"record": record, "registry": registry}


def request(
    *,
    prov=None,
    cand=None,
    correction=None,
    thresholds=None,
    require_verified_correction=None,
):
    body = {
        "schema": pipeline.REQUEST_SCHEMA,
        "provenance": provenance() if prov is None else prov,
        "candidate": candidate() if cand is None else cand,
    }
    if correction is not None:
        body["correction"] = correction
    if thresholds is not None:
        body["thresholds"] = thresholds
    if require_verified_correction is not None:
        body["require_verified_correction"] = require_verified_correction
    return body


def encode(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def violation_codes(result):
    return [item["code"] for item in result["violations"]]


def assert_common_boundaries(test, result):
    test.assertEqual(result["schema"], pipeline.RESULT_SCHEMA)
    test.assertEqual(result["execution_status"], pipeline.NOT_EXECUTED)
    test.assertIs(result["execution_admitted"], False)
    test.assertIs(result["authority_granted"], False)
    test.assertEqual(result["external_effects"], "NONE")


class NominalDecisionPathTests(unittest.TestCase):
    def test_answer_combines_rubric_and_complete_provenance(self):
        result = pipeline.evaluate_pipeline_input(encode(request()))
        assert_common_boundaries(self, result)
        self.assertEqual(result["decision"], "ANSWER")
        self.assertFalse(result["fail_closed"])
        self.assertTrue(result["schema_boundary_valid"])
        self.assertEqual(result["abstain_verdict"], "ANSWER")
        self.assertEqual(result["provenance_decision"], "COMPLETE")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["correction_effect"], "NOT_SUPPLIED")
        self.assertEqual(result["correction_requirement"], "NOT_REQUIRED")
        self.assertRegex(result["decision_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(result["provenance_graph_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(result["inputs_sha256"], r"^[0-9a-f]{64}$")

    def test_rubric_qualified_answer_never_becomes_direct_answer(self):
        cand = candidate(confidence=0.6, evidence_coverage=0.7)
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assertEqual(result["abstain_verdict"], "QUALIFIED_ANSWER")
        self.assertEqual(result["provenance_decision"], "COMPLETE")
        self.assertEqual(result["decision"], "QUALIFIED_ANSWER")
        self.assertIn("RUBRIC_QUALIFIED_ANSWER", result["reasons"])

    def test_partial_provenance_caps_direct_answer_at_qualified(self):
        prov = provenance(
            claims=[
                prov_claim("claim:1"),
                prov_claim("claim:2", "Ungrounded claim.", []),
            ]
        )
        result = pipeline.evaluate_pipeline_input(encode(request(prov=prov)))
        self.assertEqual(result["provenance_decision"], "PARTIAL")
        self.assertEqual(result["abstain_verdict"], "ANSWER")
        self.assertEqual(result["decision"], "QUALIFIED_ANSWER")
        self.assertEqual(result["reasons"], ["PROVENANCE_PARTIAL"])

    def test_unknown_provenance_forces_abstention(self):
        prov = provenance(claims=[])
        result = pipeline.evaluate_pipeline_input(encode(request(prov=prov)))
        self.assertEqual(result["provenance_decision"], "UNKNOWN")
        self.assertEqual(result["abstain_verdict"], "ANSWER")
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertIn("PROVENANCE_UNKNOWN", result["reasons"])

    def test_rubric_abstention_forces_abstention_even_with_complete_provenance(self):
        cand = candidate(confidence=0.1, evidence_coverage=0.1, evidence=[])
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assertEqual(result["abstain_verdict"], "ABSTAIN")
        self.assertEqual(result["provenance_decision"], "COMPLETE")
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertIn("MISSING_EVIDENCE", result["abstain_reasons"])

    def test_rubric_abstention_with_unknown_provenance_stays_abstain(self):
        prov = provenance(claims=[])
        cand = candidate(confidence=0.1, evidence_coverage=0.1, evidence=[])
        result = pipeline.evaluate_pipeline_input(encode(request(prov=prov, cand=cand)))
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertFalse(result["fail_closed"])

    def test_custom_thresholds_change_rubric_verdict_in_decision_path(self):
        cand = candidate(confidence=0.75, evidence_coverage=0.95)
        high = {"answer_confidence": 0.9, "answer_coverage": 0.9}
        result = pipeline.evaluate_pipeline_input(
            encode(request(cand=cand, thresholds=high))
        )
        self.assertEqual(result["abstain_verdict"], "QUALIFIED_ANSWER")
        self.assertEqual(result["decision"], "QUALIFIED_ANSWER")

    def test_verified_correction_is_consumed_and_required_is_satisfied(self):
        correction = correction_fixture()
        result = pipeline.evaluate_pipeline_input(
            encode(
                request(
                    correction=correction,
                    require_verified_correction=True,
                )
            )
        )
        self.assertEqual(result["decision"], "ANSWER")
        self.assertEqual(result["correction"]["status"], "RECORD_VERIFIED")
        self.assertIs(result["correction"]["verified"], True)
        self.assertEqual(result["correction"]["record"], "rec:v27-1")
        self.assertEqual(result["correction"]["defect_codes"], [])
        self.assertEqual(result["correction_effect"], "VERIFIED_CONSUMED")
        self.assertEqual(result["correction_requirement"], "SATISFIED")
        self.assertFalse(result["correction"]["report"]["authority_granted"])

    def test_verified_correction_does_not_override_base_decision_by_itself(self):
        prov = provenance(claims=[])
        result = pipeline.evaluate_pipeline_input(
            encode(request(prov=prov, correction=correction_fixture()))
        )
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertEqual(result["correction_effect"], "VERIFIED_CONSUMED")
        self.assertEqual(result["correction"]["status"], "RECORD_VERIFIED")

    def test_same_inputs_produce_same_decision_and_digest(self):
        raw = encode(request(correction=correction_fixture()))
        first = pipeline.evaluate_pipeline_input(raw)
        second = pipeline.evaluate_pipeline_input(raw)
        self.assertEqual(first, second)
        self.assertEqual(first["decision_sha256"], second["decision_sha256"])

    def test_bytes_and_str_payload_are_equivalent(self):
        body = request()
        first = pipeline.evaluate_pipeline_input(encode(body))
        second = pipeline.evaluate_pipeline_input(encode(body).encode("utf-8"))
        self.assertEqual(first, second)

    def test_encode_request_is_canonical_strict_json(self):
        body = request()
        encoded = pipeline.encode_request(body)
        self.assertEqual(encoded, json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        self.assertEqual(json.loads(encoded), body)

    def test_inputs_are_not_mutated(self):
        body = request(correction=correction_fixture())
        snapshot = copy.deepcopy(body)
        pipeline.evaluate_pipeline_input(encode(body))
        self.assertEqual(body, snapshot)


class UnverifiedCorrectionTests(unittest.TestCase):
    def test_unverified_correction_cannot_override_abstention_to_answer(self):
        prov = provenance(claims=[])
        correction = correction_fixture(digest=DB)
        result = pipeline.evaluate_pipeline_input(
            encode(request(prov=prov, correction=correction))
        )
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertEqual(result["correction"]["status"], "RECORD_REJECTED")
        self.assertIs(result["correction"]["verified"], False)
        self.assertIn("DIGEST_MISMATCH", result["correction"]["defect_codes"])
        self.assertEqual(result["correction_effect"], "REJECTED_IGNORED")

    def test_unverified_correction_does_not_change_answer_when_not_required(self):
        correction = correction_fixture(digest=DB)
        baseline = pipeline.evaluate_pipeline_input(encode(request()))
        result = pipeline.evaluate_pipeline_input(encode(request(correction=correction)))
        self.assertEqual(result["decision"], baseline["decision"])
        self.assertEqual(result["reasons"], baseline["reasons"])
        self.assertEqual(result["correction_requirement"], "NOT_REQUIRED")
        self.assertEqual(result["correction_effect"], "REJECTED_IGNORED")

    def test_unverified_correction_required_downgrades_answer_to_abstain(self):
        correction = correction_fixture(digest=DB)
        result = pipeline.evaluate_pipeline_input(
            encode(
                request(
                    correction=correction,
                    require_verified_correction=True,
                )
            )
        )
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertEqual(result["correction_requirement"], "NOT_VERIFIED")
        self.assertIn("CORRECTION_NOT_VERIFIED", result["reasons"])

    def test_absent_correction_required_downgrades_answer_to_abstain(self):
        result = pipeline.evaluate_pipeline_input(
            encode(request(require_verified_correction=True))
        )
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertEqual(result["correction"]["status"], "NOT_SUPPLIED")
        self.assertEqual(result["correction_effect"], "NOT_SUPPLIED")
        self.assertEqual(result["correction_requirement"], "NOT_VERIFIED")
        self.assertIn("CORRECTION_NOT_VERIFIED", result["reasons"])

    def test_structurally_invalid_correction_is_ignored(self):
        correction = correction_fixture()
        correction["record"]["record"] = " bad id "
        result = pipeline.evaluate_pipeline_input(
            encode(request(correction=correction, require_verified_correction=False))
        )
        self.assertEqual(result["decision"], "ANSWER")
        self.assertEqual(result["correction"]["status"], "RECORD_INVALID")
        self.assertEqual(result["correction"]["reason"], "MALFORMED_ENVELOPE")
        self.assertEqual(result["correction_effect"], "REJECTED_IGNORED")

    def test_structurally_invalid_correction_required_fails_closed_to_abstain(self):
        correction = correction_fixture()
        correction["record"]["writer_family"] = " bad writer "
        result = pipeline.evaluate_pipeline_input(
            encode(request(correction=correction, require_verified_correction=True))
        )
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertEqual(result["correction"]["status"], "RECORD_INVALID")
        self.assertEqual(result["correction"]["reason"], "MALFORMED_ENVELOPE")
        self.assertEqual(result["correction_requirement"], "NOT_VERIFIED")

    def test_circular_self_review_correction_is_rejected(self):
        correction = correction_fixture()
        correction["record"]["citations"][0]["reviewer_family"] = WRITER
        result = pipeline.evaluate_pipeline_input(
            encode(request(correction=correction, require_verified_correction=True))
        )
        self.assertEqual(result["correction"]["status"], "RECORD_REJECTED")
        self.assertIn("CIRCULAR_SELF_REVIEW", result["correction"]["defect_codes"])
        self.assertEqual(result["decision"], "ABSTAIN")


class SchemaBoundaryFailClosedTests(unittest.TestCase):
    def assert_fail_closed(self, result, expected_code):
        assert_common_boundaries(self, result)
        self.assertEqual(result["decision"], pipeline.FAIL_CLOSED)
        self.assertIs(result["fail_closed"], True)
        self.assertIs(result["schema_boundary_valid"], False)
        self.assertIs(result["replay_blocked"], True)
        self.assertIs(result["replay_recorded"], False)
        self.assertIsNone(result["abstain_verdict"])
        self.assertIsNone(result["provenance_decision"])
        self.assertEqual(result["correction_effect"], "NOT_EVALUATED")
        self.assertEqual(result["correction_requirement"], "NOT_EVALUATED")
        self.assertIn(expected_code, violation_codes(result))
        self.assertIn(expected_code, result["reasons"])

    def test_malformed_json_fails_closed(self):
        result = pipeline.evaluate_pipeline_input("{not json")
        self.assert_fail_closed(result, "MALFORMED_JSON")

    def test_duplicate_json_key_fails_closed(self):
        raw = '{"schema":"x","schema":"y"}'
        result = pipeline.evaluate_pipeline_input(raw)
        self.assert_fail_closed(result, "MALFORMED_JSON")

    def test_nan_constant_fails_closed(self):
        raw = encode(request()).replace("0.9", "NaN")
        result = pipeline.evaluate_pipeline_input(raw)
        self.assert_fail_closed(result, "MALFORMED_JSON")

    def test_non_string_payload_fails_closed(self):
        result = pipeline.evaluate_pipeline_input({"schema": pipeline.REQUEST_SCHEMA})
        self.assert_fail_closed(result, "MALFORMED_PAYLOAD")

    def test_invalid_utf8_bytes_fails_closed(self):
        result = pipeline.evaluate_pipeline_input(b"\xff\xfe")
        self.assert_fail_closed(result, "MALFORMED_JSON")

    def test_non_object_json_root_fails_closed(self):
        result = pipeline.evaluate_pipeline_input("[]")
        self.assert_fail_closed(result, "MALFORMED_PAYLOAD")

    def test_oversized_value_fails_closed(self):
        body = request(cand=candidate(text="x" * 3000))
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "OVERSIZED_VALUE")

    def test_excessive_depth_fails_closed(self):
        nested = "value"
        for _ in range(12):
            nested = {"n": nested}
        body = request()
        body["extra"] = nested
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "MALFORMED_BOUNDARY")

    def test_payload_over_byte_limit_fails_closed(self):
        raw = " " * (65536 + 1)
        result = pipeline.evaluate_pipeline_input(raw)
        self.assert_fail_closed(result, "PAYLOAD_TOO_LARGE")

    def test_schema_mismatch_fails_closed(self):
        body = request()
        body["schema"] = "WRONG/1"
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "SCHEMA_MISMATCH")

    def test_missing_request_fields_fails_closed(self):
        body = request()
        del body["candidate"]
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "REQUEST_FIELDS_MISSING")

    def test_unexpected_request_fields_fails_closed(self):
        body = request()
        body["surprise"] = True
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "REQUEST_FIELDS_UNEXPECTED")

    def test_invalid_require_verified_correction_type_fails_closed(self):
        body = request()
        body["require_verified_correction"] = "yes"
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "REQUIRE_VERIFIED_CORRECTION_INVALID")

    def test_thresholds_unexpected_field_fails_closed(self):
        result = pipeline.evaluate_pipeline_input(
            encode(request(thresholds={"unknown": 0.5}))
        )
        self.assert_fail_closed(result, "THRESHOLDS_FIELDS_UNEXPECTED")

    def test_thresholds_inconsistent_order_fails_closed(self):
        result = pipeline.evaluate_pipeline_input(
            encode(
                request(
                    thresholds={
                        "qualified_confidence": 0.9,
                        "answer_confidence": 0.5,
                    }
                )
            )
        )
        self.assert_fail_closed(result, "THRESHOLDS_INVALID")

    def test_thresholds_non_numeric_fails_closed(self):
        result = pipeline.evaluate_pipeline_input(
            encode(request(thresholds={"answer_confidence": True}))
        )
        self.assert_fail_closed(result, "THRESHOLDS_INVALID")

    def test_candidate_missing_required_field_fails_closed(self):
        cand = candidate()
        del cand["confidence"]
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assert_fail_closed(result, "CANDIDATE_FIELDS_MISSING")

    def test_candidate_unexpected_field_fails_closed(self):
        cand = candidate()
        cand["extra"] = 1
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assert_fail_closed(result, "CANDIDATE_FIELDS_UNEXPECTED")

    def test_candidate_evidence_missing_source_id_fails_closed(self):
        cand = candidate(evidence=[{"status": "current"}])
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assert_fail_closed(result, "CANDIDATE_EVIDENCE_INVALID")

    def test_candidate_evidence_bad_status_fails_closed(self):
        cand = candidate(evidence=[{"source_id": "s", "status": "BOGUS"}])
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assert_fail_closed(result, "CANDIDATE_INVALID")

    def test_candidate_probability_out_of_range_fails_closed(self):
        cand = candidate(confidence=1.5)
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assert_fail_closed(result, "CANDIDATE_INVALID")

    def test_confidence_above_coverage_is_rubric_abstention_not_fail_closed(self):
        cand = candidate(confidence=0.9, evidence_coverage=0.5)
        result = pipeline.evaluate_pipeline_input(encode(request(cand=cand)))
        self.assertFalse(result["fail_closed"])
        self.assertEqual(result["decision"], "ABSTAIN")
        self.assertIn("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT", result["abstain_reasons"])

    def test_correction_envelope_wrong_keys_fails_closed(self):
        correction = correction_fixture()
        correction["extra"] = 1
        result = pipeline.evaluate_pipeline_input(encode(request(correction=correction)))
        self.assert_fail_closed(result, "CORRECTION_ENVELOPE_INVALID")

    def test_provenance_non_object_fails_closed(self):
        body = request()
        body["provenance"] = "not-an-object"
        result = pipeline.evaluate_pipeline_input(encode(body))
        self.assert_fail_closed(result, "ENVELOPE_SHAPE_INVALID")

    def test_provenance_stale_pin_fails_closed(self):
        stale_pin = pin()
        stale_pin["base_sha"] = "0" * 40
        result = pipeline.evaluate_pipeline_input(
            encode(request(prov=provenance(pins=[stale_pin])))
        )
        self.assert_fail_closed(result, "STALE_BASE_SHA_PIN")

    def test_provenance_unknown_source_pin_fails_closed(self):
        prov = provenance(
            claims=[prov_claim(items=[prov_evidence(source="docs/unknown.md")])]
        )
        result = pipeline.evaluate_pipeline_input(encode(request(prov=prov)))
        self.assert_fail_closed(result, "SOURCE_PIN_MISSING")

    def test_provenance_stale_source_sha_fails_closed(self):
        prov = provenance(
            claims=[prov_claim(items=[prov_evidence(sha256=DB)])],
            pins=[pin(sha256=DA)],
        )
        result = pipeline.evaluate_pipeline_input(encode(request(prov=prov)))
        self.assert_fail_closed(result, "STALE_SOURCE_SHA_PIN")


class ReplayGateTests(unittest.TestCase):
    def test_first_submission_is_recorded_and_replays_without_reevaluation(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        raw = encode(request())
        first = gate.submit("replay:1", raw)
        second = gate.submit("replay:1", raw)
        self.assertEqual(first["decision"], "ANSWER")
        self.assertIs(first["duplicate"], False)
        self.assertIs(first["replay_recorded"], True)
        self.assertIs(first["replay_blocked"], False)
        self.assertIs(second["duplicate"], True)
        self.assertIs(second["replay_recorded"], True)
        self.assertEqual(second["decision"], first["decision"])
        self.assertEqual(second["decision_sha256"], first["decision_sha256"])
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.recorded_count, 1)
        self.assertEqual(gate.recorded_replay_ids, ("replay:1",))

    def test_replay_returns_recorded_decision_even_with_different_payload(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        first = gate.submit("replay:1", encode(request()))
        other = encode(
            request(prov=provenance(claims=[]), cand=candidate(confidence=0.1, evidence_coverage=0.1))
        )
        second = gate.submit("replay:1", other)
        self.assertEqual(second["decision"], first["decision"])
        self.assertEqual(second["decision_sha256"], first["decision_sha256"])
        self.assertIs(second["duplicate"], True)
        self.assertEqual(gate.evaluation_count, 1)

    def test_schema_boundary_violation_blocks_replay_and_is_not_recorded(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        result = gate.submit("replay:bad", "{broken")
        self.assertEqual(result["decision"], pipeline.FAIL_CLOSED)
        self.assertIs(result["fail_closed"], True)
        self.assertIs(result["replay_blocked"], True)
        self.assertIs(result["replay_recorded"], False)
        self.assertEqual(result["replay_id"], "replay:bad")
        self.assertEqual(gate.recorded_count, 0)
        self.assertEqual(gate.recorded_replay_ids, ())
        self.assertEqual(gate.evaluation_count, 1)
        self.assertIn("MALFORMED_JSON", violation_codes(result))

    def test_boundary_violation_repeated_under_same_id_stays_fail_closed(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        first = gate.submit("replay:bad", "{broken")
        second = gate.submit("replay:bad", "{broken")
        self.assertEqual(first["decision"], pipeline.FAIL_CLOSED)
        self.assertEqual(second["decision"], pipeline.FAIL_CLOSED)
        self.assertIs(second["duplicate"], False)
        self.assertIs(second["replay_blocked"], True)
        self.assertEqual(gate.evaluation_count, 2)
        self.assertEqual(gate.recorded_count, 0)

    def test_schema_mismatch_failure_blocks_replay_and_is_not_recorded(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        body = request()
        body["schema"] = "WRONG/1"
        result = gate.submit("replay:schema", encode(body))
        self.assertIs(result["fail_closed"], True)
        self.assertEqual(result["decision"], pipeline.FAIL_CLOSED)
        self.assertIs(result["replay_blocked"], True)
        self.assertEqual(gate.recorded_count, 0)

    def test_corrected_resubmission_after_blocked_violation_can_be_recorded(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        broken = gate.submit("replay:1", "{broken")
        self.assertIs(broken["replay_blocked"], True)
        fixed = gate.submit("replay:1", encode(request()))
        self.assertEqual(fixed["decision"], "ANSWER")
        self.assertIs(fixed["replay_recorded"], True)
        self.assertEqual(gate.recorded_count, 1)
        replay = gate.submit("replay:1", encode(request()))
        self.assertIs(replay["duplicate"], True)
        self.assertEqual(replay["decision_sha256"], fixed["decision_sha256"])
        self.assertEqual(gate.evaluation_count, 2)

    def test_invalid_replay_ids_fail_closed_without_evaluation(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        for bad_id in (None, "", " leading", "trailing ", "x" * 129, "bad\nid", 7):
            result = gate.submit(bad_id, encode(request()))
            self.assertEqual(result["decision"], pipeline.FAIL_CLOSED)
            self.assertIs(result["replay_blocked"], True)
            self.assertEqual(result["reasons"], ["INVALID_REPLAY_ID"])
        self.assertEqual(gate.evaluation_count, 0)
        self.assertEqual(gate.recorded_count, 0)

    def test_returned_result_mutation_does_not_corrupt_recorded_replay(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        first = gate.submit("replay:1", encode(request()))
        first["decision"] = "TAMPERED"
        first["reasons"].append("TAMPERED")
        replay = gate.submit("replay:1", encode(request()))
        self.assertEqual(replay["decision"], "ANSWER")
        self.assertNotIn("TAMPERED", replay["reasons"])

    def test_distinct_replay_ids_are_independent(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        abstain_request = encode(
            request(prov=provenance(claims=[]), cand=candidate(confidence=0.1, evidence_coverage=0.1))
        )
        first = gate.submit("replay:a", encode(request()))
        second = gate.submit("replay:b", abstain_request)
        self.assertEqual(first["decision"], "ANSWER")
        self.assertEqual(second["decision"], "ABSTAIN")
        self.assertEqual(gate.recorded_count, 2)
        self.assertEqual(gate.evaluation_count, 2)
        self.assertEqual(gate.recorded_replay_ids, ("replay:a", "replay:b"))

    def test_replay_digest_ignores_duplicate_flag(self):
        gate = pipeline.JudgmentAbstentionPipelineGate()
        first = gate.submit("replay:1", encode(request()))
        replay = gate.submit("replay:1", encode(request()))
        self.assertIs(replay["duplicate"], True)
        self.assertEqual(replay["decision_sha256"], first["decision_sha256"])

    def test_fail_closed_result_digest_is_stable(self):
        first = pipeline.evaluate_pipeline_input("{broken")
        second = pipeline.evaluate_pipeline_input("{broken")
        self.assertEqual(first["decision_sha256"], second["decision_sha256"])


if __name__ == "__main__":
    unittest.main()
