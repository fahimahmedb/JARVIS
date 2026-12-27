"""Acceptance tests for the composed correction/abstention/schema boundary gate.

All fixtures are synthetic in-memory values.  No source text, network, model,
production registry or external authority is used.  Run from the repository
root with the Controller's exact unittest discovery command.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_correction_abstention_schema_gate import (
    ABSTAIN_GATE,
    ANSWER_GATE,
    CorrectionAbstentionGate,
    CorrectionGate,
    GATE_SCHEMA_VERSION,
    GateDecision,
    INVALID_REPLAY_ID,
    JUDGMENT_GATE_NOT_COMPLETE,
    MAX_PAYLOAD_BYTES,
    MAX_REPLAY_ID_LENGTH,
    NONE_EFFECTS,
    QUALIFIED_GATE,
    REFUSED,
    REQUEST_SCHEMA,
    SCHEMA_REFUSAL,
    SchemaRefusal,
    UNVERIFIED_CORRECTION,
    evaluate_correction_gate,
    evaluate_gate,
    normalize_verification,
    normalize_verification_report,
)
from v28_w7_judgment_gate import INPUT_SCHEMA as JUDGMENT_INPUT_SCHEMA

SHA = "a" * 64
OTHER_SHA = "b" * 64
BASE_SHA = "c" * 40
PROJECT = "jarvis"


def verification_report(**changes):
    report = {
        "status": "RECORD_VERIFIED",
        "record": "rec-1",
        "writer_family": "writer-a",
        "factual_claims": 1,
        "cited_factual_claims": 1,
        "coverage_complete": True,
        "defects": [],
        "verified_citations": ["cit-1"],
        "authority_granted": False,
    }
    report.update(changes)
    return report


def rejected_report(**changes):
    report = verification_report(
        status="RECORD_REJECTED",
        defects=[
            {
                "code": "DIGEST_MISMATCH",
                "level": "citation",
                "claim": "c1",
                "citation": "cit-1",
                "source": "src-1",
                "revision": "rev-1",
                "detail": "digest mismatch",
            }
        ],
    )
    report.update(changes)
    return report


def evidence_item(source_id="src-1", **changes):
    item = {
        "source_id": source_id,
        "status": "current",
        "critical": True,
        "contradicts": False,
        "supports_answer": True,
    }
    item.update(changes)
    return item


def candidate_payload(**changes):
    payload = {
        "text": "The sky is blue.",
        "confidence": 0.9,
        "evidence_coverage": 0.95,
        "evidence": [evidence_item()],
    }
    payload.update(changes)
    return payload


def judgment_payload(**changes):
    payload = {
        "schema": JUDGMENT_INPUT_SCHEMA,
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "claims": [
            {
                "id": "c1",
                "text": "The sky is blue.",
                "evidence": [
                    {"source": "src-1", "locator": "doc#1", "sha256": SHA}
                ],
            }
        ],
        "pins": [
            {
                "source": "src-1",
                "project": PROJECT,
                "base_sha": BASE_SHA,
                "sha256": SHA,
            }
        ],
    }
    payload.update(changes)
    return payload


def partial_judgment_payload():
    return judgment_payload(
        claims=[
            {
                "id": "c1",
                "text": "The sky is blue.",
                "evidence": [
                    {"source": "src-1", "locator": "doc#1", "sha256": SHA}
                ],
            },
            {"id": "c2", "text": "Unsupported claim.", "evidence": []},
        ]
    )


def unknown_judgment_payload():
    return judgment_payload(claims=[])


def request_payload(**changes):
    request = {
        "schema": REQUEST_SCHEMA,
        "verification": verification_report(),
        "candidate": candidate_payload(),
        "judgment": judgment_payload(),
    }
    request.update(changes)
    return request


class NormalizationTests(unittest.TestCase):
    def test_normalize_verified_report_is_canonical_and_immutable(self):
        report = verification_report(
            verified_citations=["cit-2", "cit-1"],
        )
        before = copy.deepcopy(report)
        normalized = normalize_verification_report(report)
        self.assertEqual(report, before)
        self.assertEqual(normalized["verified_citations"], ["cit-1", "cit-2"])
        self.assertEqual(normalized["status"], "RECORD_VERIFIED")
        self.assertIs(normalized["authority_granted"], False)
        self.assertIsNot(normalized, report)
        self.assertIs(normalize_verification, normalize_verification_report)

    def test_normalize_sorts_defects_deterministically(self):
        defect_a = {
            "code": "MISSING_CITATION",
            "level": "claim",
            "claim": "c2",
            "citation": None,
            "source": None,
            "revision": None,
            "detail": "no citation",
        }
        defect_b = {
            "code": "DIGEST_MISMATCH",
            "level": "citation",
            "claim": "c1",
            "citation": "cit-1",
            "source": "src-1",
            "revision": "rev-1",
            "detail": "digest mismatch",
        }
        first = normalize_verification_report(
            rejected_report(defects=[defect_a, defect_b])
        )
        second = normalize_verification_report(
            rejected_report(defects=[defect_b, defect_a])
        )
        self.assertEqual(first, second)
        self.assertEqual(
            [d["code"] for d in first["defects"]],
            ["DIGEST_MISMATCH", "MISSING_CITATION"],
        )

    def test_rejected_report_requires_at_least_one_defect(self):
        with self.assertRaises(SchemaRefusal) as ctx:
            normalize_verification_report(
                verification_report(status="RECORD_REJECTED", defects=[])
            )
        self.assertEqual(ctx.exception.code, "MALFORMED_VERIFICATION")
        self.assertEqual(ctx.exception.path, "verification.status")

    def test_verified_report_rejects_defects(self):
        with self.assertRaises(SchemaRefusal) as ctx:
            normalize_verification_report(rejected_report(status="RECORD_VERIFIED"))
        self.assertEqual(ctx.exception.code, "MALFORMED_VERIFICATION")

    def test_authority_claim_is_refused(self):
        with self.assertRaises(SchemaRefusal) as ctx:
            normalize_verification_report(verification_report(authority_granted=True))
        self.assertEqual(ctx.exception.code, "UNEXPECTED_AUTHORITY_CLAIM")
        self.assertEqual(ctx.exception.path, "verification.authority_granted")

    def test_unknown_or_missing_verification_key_refused(self):
        for report in (
            {**verification_report(), "extra": 1},
            {k: v for k, v in verification_report().items() if k != "record"},
        ):
            with self.assertRaises(SchemaRefusal) as ctx:
                normalize_verification_report(report)
            self.assertEqual(ctx.exception.code, "MALFORMED_VERIFICATION")

    def test_status_and_identifiers_validated(self):
        cases = [
            verification_report(status="PASSED"),
            verification_report(record=""),
            verification_report(writer_family=" bad"),
            verification_report(record=123),
            verification_report(factual_claims=-1),
            verification_report(factual_claims=True),
            verification_report(cited_factual_claims=2, factual_claims=1),
            verification_report(coverage_complete=False),
            verification_report(coverage_complete=1),
        ]
        for report in cases:
            with self.assertRaises(SchemaRefusal) as ctx:
                normalize_verification_report(report)
            self.assertEqual(ctx.exception.code, "MALFORMED_VERIFICATION")

    def test_coverage_must_equal_claim_count_relation(self):
        report = rejected_report(
            factual_claims=2,
            cited_factual_claims=1,
            coverage_complete=False,
        )
        normalized = normalize_verification_report(report)
        self.assertIs(normalized["coverage_complete"], False)
        self.assertEqual(normalized["status"], "RECORD_REJECTED")

    def test_duplicate_verified_citations_refused(self):
        with self.assertRaises(SchemaRefusal) as ctx:
            normalize_verification_report(
                verification_report(verified_citations=["cit-1", "cit-1"])
            )
        self.assertEqual(ctx.exception.path, "verification.verified_citations[1]")

    def test_bad_defect_shape_refused(self):
        base = rejected_report()["defects"][0]
        bad_defects = [
            {**base, "extra": True},
            {**base, "code": "bad code"},
            {**base, "level": "unknown"},
            {**base, "claim": 7},
            {**base, "detail": 7},
            {**base, "detail": "x" * 4097},
        ]
        for defect in bad_defects:
            with self.assertRaises(SchemaRefusal):
                normalize_verification_report(rejected_report(defects=[defect]))


class GateEvaluationNominalTests(unittest.TestCase):
    def test_clean_verified_request_answers(self):
        decision = evaluate_gate(request_payload())
        self.assertIsInstance(decision, GateDecision)
        self.assertEqual(decision.decision, ANSWER_GATE)
        self.assertTrue(decision.answered)
        self.assertTrue(decision.gate_passed)
        self.assertFalse(decision.abstained)
        self.assertFalse(decision.refused)
        self.assertFalse(decision.duplicate)
        self.assertFalse(decision.applied)
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.verification_status, "RECORD_VERIFIED")
        self.assertEqual(decision.judgment_decision, "COMPLETE")
        self.assertEqual(decision.rubric_verdict, "ANSWER")
        self.assertIs(decision.authority_granted, False)
        self.assertEqual(decision.side_effects, NONE_EFFECTS)
        self.assertEqual(decision.schema_version, GATE_SCHEMA_VERSION)
        self.assertEqual(len(decision.input_sha256), 64)

    def test_moderate_candidate_returns_qualified_answer(self):
        decision = evaluate_correction_gate(
            request_payload(
                candidate=candidate_payload(
                    confidence=0.6, evidence_coverage=0.7
                )
            )
        )
        self.assertEqual(decision.decision, QUALIFIED_GATE)
        self.assertTrue(decision.gate_passed)
        self.assertIn("MODERATE_CONFIDENCE", decision.rubric_reasons)
        self.assertIn("MODERATE_EVIDENCE_COVERAGE", decision.rubric_reasons)

    def test_accepts_json_string_and_utf8_bytes(self):
        request = request_payload()
        from_obj = evaluate_gate(request)
        from_text = evaluate_gate(json.dumps(request))
        from_bytes = evaluate_gate(json.dumps(request).encode("utf-8"))
        self.assertEqual(from_obj.decision, from_text.decision)
        self.assertEqual(from_obj.decision, from_bytes.decision)
        self.assertEqual(from_obj.input_sha256, from_text.input_sha256)
        self.assertEqual(from_obj.input_sha256, from_bytes.input_sha256)

    def test_order_independence_of_canonical_inputs(self):
        reordered = request_payload(
            verification=verification_report(
                verified_citations=["cit-1"]
            ),
            candidate=candidate_payload(
                evidence=[
                    evidence_item("src-2"),
                    evidence_item("src-1"),
                ]
            ),
        )
        original = request_payload(
            candidate=candidate_payload(
                evidence=[
                    evidence_item("src-1"),
                    evidence_item("src-2"),
                ]
            )
        )
        first = evaluate_gate(original,)
        second = evaluate_gate(reordered)
        self.assertEqual(first.input_sha256, second.input_sha256)
        self.assertEqual(first.decision, second.decision)

    def test_input_is_not_mutated(self):
        request = request_payload()
        before = copy.deepcopy(request)
        evaluate_gate(request)
        self.assertEqual(request, before)

    def test_as_dict_is_json_serializable_and_complete(self):
        decision = evaluate_gate(request_payload())
        data = decision.as_dict()
        encoded = json.dumps(data, sort_keys=True, allow_nan=False)
        decoded = json.loads(encoded)
        self.assertEqual(decoded["schema"], GATE_SCHEMA_VERSION)
        self.assertEqual(decoded["decision"], ANSWER_GATE)
        self.assertIs(decoded["authority_granted"], False)
        self.assertEqual(decoded["side_effects"], NONE_EFFECTS)
        self.assertEqual(decoded["reasons"], [])

    def test_as_dict_returns_copies(self):
        decision = evaluate_gate(request_payload())
        first = decision.as_dict()
        first["verification"]["status"] = "TAMPERED"
        first["reasons"].append("TAMPERED")
        second = decision.as_dict()
        self.assertEqual(second["verification"]["status"], "RECORD_VERIFIED")
        self.assertEqual(second["reasons"], [])


class AbstentionAndJudgmentTests(unittest.TestCase):
    def test_unverified_correction_forces_abstention(self):
        decision = evaluate_gate(
            request_payload(verification=rejected_report())
        )
        self.assertEqual(decision.decision, ABSTAIN_GATE)
        self.assertTrue(decision.abstained)
        self.assertFalse(decision.gate_passed)
        self.assertFalse(decision.answered)
        self.assertIn(UNVERIFIED_CORRECTION, decision.reasons)
        self.assertEqual(decision.verification_status, "RECORD_REJECTED")

    def test_incomplete_judgment_forces_abstention_even_with_strong_rubric(self):
        for judgment in (partial_judgment_payload(), unknown_judgment_payload()):
            decision = evaluate_gate(request_payload(judgment=judgment))
            self.assertEqual(decision.decision, ABSTAIN_GATE)
            self.assertIn(JUDGMENT_GATE_NOT_COMPLETE, decision.reasons)
            self.assertEqual(decision.rubric_verdict, "ANSWER")
            self.assertNotEqual(decision.judgment_decision, "COMPLETE")

    def test_unverified_and_incomplete_both_recorded(self):
        decision = evaluate_gate(
            request_payload(
                verification=rejected_report(),
                judgment=partial_judgment_payload(),
            )
        )
        self.assertEqual(decision.decision, ABSTAIN_GATE)
        self.assertIn(UNVERIFIED_CORRECTION, decision.reasons)
        self.assertIn(JUDGMENT_GATE_NOT_COMPLETE, decision.reasons)
        self.assertLess(
            decision.reasons.index(UNVERIFIED_CORRECTION),
            decision.reasons.index(JUDGMENT_GATE_NOT_COMPLETE),
        )

    def test_low_confidence_candidate_abstains_with_rubric_reasons(self):
        decision = evaluate_gate(
            request_payload(
                candidate=candidate_payload(
                    confidence=0.2, evidence_coverage=0.7
                )
            )
        )
        self.assertEqual(decision.decision, ABSTAIN_GATE)
        self.assertEqual(decision.reasons, decision.rubric_reasons)
        self.assertIn(
            "CONFIDENCE_BELOW_QUALIFIED_THRESHOLD", decision.rubric_reasons
        )

    def test_confidence_above_coverage_abstains(self):
        decision = evaluate_gate(
            request_payload(
                candidate=candidate_payload(
                    confidence=0.99, evidence_coverage=0.5
                )
            )
        )
        self.assertEqual(decision.decision, ABSTAIN_GATE)
        self.assertIn(
            "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT", decision.rubric_reasons
        )

    def test_conflicting_and_missing_evidence_abstain(self):
        for status, reason in (
            ("conflicting", "CONFLICTING_EVIDENCE"),
            ("MISSING", "MISSING_EVIDENCE"),
            ("inaccessible", "MISSING_EVIDENCE"),
            ("stale", "EXPIRED_EVIDENCE"),
            ("EXPIRED", "EXPIRED_EVIDENCE"),
        ):
            decision = evaluate_gate(
                request_payload(
                    candidate=candidate_payload(
                        evidence=[evidence_item(status=status)]
                    )
                )
            )
            self.assertEqual(decision.decision, ABSTAIN_GATE)
            self.assertIn(reason, decision.rubric_reasons)

    def test_unverified_cannot_bypass_abstention_even_if_rubric_answers(self):
        decision = evaluate_gate(
            request_payload(verification=verification_report(
                status="RECORD_REJECTED",
                defects=rejected_report()["defects"],
            ))
        )
        self.assertEqual(decision.rubric_verdict, "ANSWER")
        self.assertEqual(decision.decision, ABSTAIN_GATE)
        self.assertTrue(decision.abstained)

    def test_malformed_verification_refused_before_judgment_gate(self):
        # An empty/malformed judgment would also fail, but verification is
        # normalized first, so the refusal must name verification.
        decision = evaluate_gate(
            request_payload(
                verification=verification_report(authority_granted=True),
                judgment={"malformed": True},
            )
        )
        self.assertTrue(decision.refused)
        self.assertEqual(decision.decision, REFUSED)
        self.assertEqual(decision.refusal["code"], "UNEXPECTED_AUTHORITY_CLAIM")
        self.assertEqual(decision.refusal["path"], "verification.authority_granted")
        self.assertIsNone(decision.judgment_decision)
        self.assertIsNone(decision.judgment_graph_sha256)


class SchemaRefusalTests(unittest.TestCase):
    def assert_refused(self, payload, code, path=None):
        decision = evaluate_gate(payload)
        self.assertEqual(decision.decision, REFUSED)
        self.assertTrue(decision.refused)
        self.assertFalse(decision.gate_passed)
        self.assertFalse(decision.abstained)
        self.assertFalse(decision.applied)
        self.assertEqual(decision.reasons, (SCHEMA_REFUSAL,))
        self.assertEqual(decision.refusal["code"], code)
        if path is not None:
            self.assertEqual(decision.refusal["path"], path)
        self.assertIs(decision.authority_granted, False)
        self.assertEqual(decision.side_effects, NONE_EFFECTS)
        self.assertIsNone(decision.input_sha256)
        return decision

    def test_malformed_payload_types(self):
        self.assert_refused(None, "MALFORMED_PAYLOAD")
        self.assert_refused([], "MALFORMED_PAYLOAD")
        self.assert_refused(7, "MALFORMED_PAYLOAD")

    def test_malformed_json(self):
        self.assert_refused("{not json", "MALFORMED_JSON")
        self.assert_refused(b"\xff\xfe", "MALFORMED_JSON")
        self.assert_refused("[]", "MALFORMED_PAYLOAD", "$")

    def test_duplicate_json_keys_refused(self):
        text = (
            '{"schema":"' + REQUEST_SCHEMA + '","schema":"' + REQUEST_SCHEMA + '"}'
        )
        self.assert_refused(text, "MALFORMED_JSON")

    def test_non_finite_json_constant_refused(self):
        text = '{"schema": NaN}'
        self.assert_refused(text, "MALFORMED_JSON")

    def test_payload_too_large_refused(self):
        text = " " * (MAX_PAYLOAD_BYTES + 1)
        self.assert_refused(text, "PAYLOAD_TOO_LARGE")

    def test_request_schema_and_keys(self):
        self.assert_refused(
            request_payload(schema="wrong"), "SCHEMA_MISMATCH", "$.schema"
        )
        extra = request_payload()
        extra["extra"] = True
        self.assert_refused(extra, "MALFORMED_REQUEST", "$")
        missing = request_payload()
        del missing["judgment"]
        self.assert_refused(missing, "MALFORMED_REQUEST", "$")

    def test_malformed_candidate_refusals(self):
        cases = [
            candidate_payload(text=""),
            candidate_payload(text=" padded"),
            candidate_payload(text="x" * 8193),
            candidate_payload(confidence=True),
            candidate_payload(confidence="0.9"),
            candidate_payload(confidence=1.1),
            candidate_payload(evidence_coverage=-0.1),
            candidate_payload(evidence_coverage=float("nan")),
            candidate_payload(evidence=[evidence_item(), evidence_item()]),
            candidate_payload(evidence=[evidence_item(status="fresh")]),
            candidate_payload(evidence=[evidence_item(critical=1)]),
            candidate_payload(evidence=[{"source_id": "src-1"}]),
            candidate_payload(evidence="src-1"),
        ]
        for candidate in cases:
            decision = evaluate_gate(request_payload(candidate=candidate))
            self.assertTrue(decision.refused)
            self.assertEqual(decision.decision, REFUSED)
            self.assertTrue(
                decision.refusal["code"].startswith("MALFORMED_CANDIDATE")
            )

    def test_malformed_judgment_maps_to_judgment_refusal(self):
        decision = self.assert_refused(
            request_payload(judgment={"schema": "wrong"}),
            "JUDGMENT_ENVELOPE_FIELDS_MISSING",
            "judgment.envelope",
        )
        self.assertIsNone(decision.judgment_decision)

    def test_judgment_schema_mismatch_refused(self):
        decision = evaluate_gate(
            request_payload(judgment=judgment_payload(schema="other"))
        )
        self.assertTrue(decision.refused)
        self.assertEqual(decision.refusal["code"], "JUDGMENT_SCHEMA_MISMATCH")
        self.assertEqual(decision.refusal["path"], "judgment.envelope.schema")

    def test_judgment_stale_pin_refused(self):
        stale = judgment_payload()
        stale["pins"][0]["base_sha"] = "d" * 40
        decision = evaluate_gate(request_payload(judgment=stale))
        self.assertTrue(decision.refused)
        self.assertEqual(decision.refusal["code"], "JUDGMENT_STALE_BASE_SHA_PIN")
        self.assertEqual(
            decision.refusal["path"], "judgment.pins[0].base_sha"
        )

    def test_judgment_stale_source_digest_refused(self):
        stale = judgment_payload()
        stale["claims"][0]["evidence"][0]["sha256"] = OTHER_SHA
        decision = evaluate_gate(request_payload(judgment=stale))
        self.assertTrue(decision.refused)
        self.assertEqual(
            decision.refusal["code"], "JUDGMENT_STALE_SOURCE_SHA_PIN"
        )

    def test_schema_refusal_exception_string(self):
        exc = SchemaRefusal("CODE", "$.x", "bad value")
        self.assertEqual(str(exc), "CODE at $.x: bad value")
        self.assertEqual(exc.code, "CODE")
        self.assertEqual(exc.path, "$.x")
        self.assertEqual(exc.message, "bad value")


class ReplayIdempotencyTests(unittest.TestCase):
    def test_same_request_replay_is_idempotent(self):
        gate = CorrectionGate()
        request = request_payload()
        first = gate.submit("replay-1", request)
        second = gate.submit("replay-1", request)
        self.assertEqual(first.decision, ANSWER_GATE)
        self.assertTrue(first.applied)
        self.assertFalse(first.duplicate)
        self.assertEqual(second.decision, first.decision)
        self.assertFalse(second.applied)
        self.assertTrue(second.duplicate)
        self.assertEqual(second.input_sha256, first.input_sha256)
        self.assertEqual(second.reasons, first.reasons)
        self.assertEqual(gate.application_count, 1)
        self.assertEqual(gate.recorded_replay_ids, ("replay-1",))

    def test_replay_with_different_payload_keeps_first_verdict(self):
        gate = CorrectionAbstentionGate()
        first = gate.submit("replay-1", request_payload())
        second = gate.submit(
            "replay-1",
            request_payload(verification=rejected_report()),
        )
        self.assertEqual(first.decision, ANSWER_GATE)
        self.assertEqual(second.decision, ANSWER_GATE)
        self.assertTrue(second.duplicate)
        self.assertFalse(second.applied)
        self.assertEqual(gate.application_count, 1)

    def test_malformed_submission_does_not_mutate_ledger(self):
        gate = CorrectionAbstentionGate()
        refused = gate.submit(
            "replay-1",
            request_payload(verification=verification_report(authority_granted=True)),
        )
        self.assertTrue(refused.refused)
        self.assertEqual(refused.replay_id, "replay-1")
        self.assertFalse(refused.applied)
        self.assertEqual(gate.recorded_replay_ids, ())
        self.assertEqual(gate.application_count, 0)
        self.assertIsNone(gate.verdict_for("replay-1"))

        valid = gate.submit("replay-1", request_payload())
        self.assertFalse(valid.refused)
        self.assertTrue(valid.applied)
        self.assertEqual(valid.decision, ANSWER_GATE)
        self.assertEqual(gate.application_count, 1)

    def test_refused_decision_replay_is_not_recorded(self):
        gate = CorrectionAbstentionGate()
        first = gate.submit("replay-1", "not json")
        second = gate.submit("replay-1", "not json")
        self.assertTrue(first.refused)
        self.assertTrue(second.refused)
        self.assertFalse(second.duplicate)
        self.assertEqual(gate.application_count, 0)
        self.assertEqual(gate.recorded_replay_ids, ())

    def test_invalid_replay_id_refused_without_mutation(self):
        gate = CorrectionAbstentionGate()
        for replay_id in ("", " padded", "x" * (MAX_REPLAY_ID_LENGTH + 1), 7, None):
            decision = gate.submit(replay_id, request_payload())
            self.assertEqual(decision.decision, REFUSED)
            self.assertTrue(decision.refused)
            self.assertEqual(decision.refusal["code"], INVALID_REPLAY_ID)
            self.assertIsNone(decision.replay_id)
        self.assertEqual(gate.application_count, 0)
        self.assertEqual(gate.recorded_replay_ids, ())

    def test_max_length_replay_id_accepted(self):
        gate = CorrectionAbstentionGate()
        replay_id = "r" * MAX_REPLAY_ID_LENGTH
        decision = gate.submit(replay_id, request_payload())
        self.assertFalse(decision.refused)
        self.assertTrue(decision.applied)
        self.assertEqual(gate.recorded_replay_ids, (replay_id,))

    def test_verdict_for_returns_isolated_copy(self):
        gate = CorrectionAbstentionGate()
        gate.submit("replay-1", request_payload())
        stored = gate.verdict_for("replay-1")
        self.assertIsNotNone(stored)
        stored.verification["status"] = "TAMPERED"
        again = gate.verdict_for("replay-1")
        self.assertEqual(again.verification["status"], "RECORD_VERIFIED")
        self.assertIsNone(gate.verdict_for("missing"))
        self.assertIsNone(gate.verdict_for(123))

    def test_recorded_verdict_cannot_be_mutated_by_returned_copy(self):
        gate = CorrectionAbstentionGate()
        first = gate.submit("replay-1", request_payload())
        first.as_dict()["verification"]["status"] = "TAMPERED"
        replay = gate.submit("replay-1", request_payload())
        self.assertEqual(replay.verification["status"], "RECORD_VERIFIED")

    def test_distinct_replay_ids_recorded_independently(self):
        gate = CorrectionAbstentionGate()
        first = gate.submit("replay-b", request_payload())
        second = gate.submit(
            "replay-a",
            request_payload(verification=rejected_report()),
        )
        self.assertTrue(first.applied)
        self.assertTrue(second.applied)
        self.assertEqual(second.decision, ABSTAIN_GATE)
        self.assertEqual(gate.application_count, 2)
        self.assertEqual(gate.recorded_replay_ids, ("replay-a", "replay-b"))

    def test_repeated_replay_does_not_duplicate_side_effect_count(self):
        gate = CorrectionAbstentionGate()
        for _ in range(5):
            decision = gate.submit("replay-1", request_payload())
        self.assertTrue(decision.duplicate)
        self.assertFalse(decision.applied)
        self.assertEqual(gate.application_count, 1)
        self.assertEqual(decision.side_effects, NONE_EFFECTS)
        self.assertIs(decision.authority_granted, False)

    def test_deterministic_replay_through_json_transport(self):
        gate = CorrectionAbstentionGate()
        text = json.dumps(request_payload(), sort_keys=True)
        first = gate.submit("replay-1", text)
        second = gate.submit("replay-1", text.encode("utf-8"))
        self.assertEqual(first.decision, second.decision)
        self.assertEqual(first.input_sha256, second.input_sha256)
        self.assertTrue(second.duplicate)

    def test_duplicate_flag_never_leaks_into_fresh_gate(self):
        first_gate = CorrectionAbstentionGate()
        first_gate.submit("replay-1", request_payload())
        other_gate = CorrectionAbstentionGate()
        decision = other_gate.submit("replay-1", request_payload())
        self.assertFalse(decision.duplicate)
        self.assertTrue(decision.applied)
        self.assertEqual(other_gate.application_count, 1)


if __name__ == "__main__":
    unittest.main()
