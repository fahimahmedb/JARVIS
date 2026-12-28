"""Tests for the integrated abstention / correction-verifier / judgment gate.

Nominal, boundary and adversarial cases with zero skips.  The sibling module
is imported from its own directory so ``unittest discover`` never depends on
the repository root being importable.
"""

import copy
import dataclasses
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_abstention_correction_judgment_gate as gate_mod
from v27_m02_abstention_correction_judgment_gate import (
    ABSTAIN,
    ABSTAIN_CORRECTION,
    ACCEPT_CORRECTION,
    AbstentionCorrectionJudgmentGate,
    COMMITTED,
    DECISION_SCHEMA_VERSION,
    GATE_ORDER,
    IdempotencyViolation,
    JudgmentGate,
    MISSING_FRESHNESS,
    NOT_EXECUTED,
    REPLAYED,
    REQUEST_SCHEMA_VERSION,
    RUBRIC_BLOCKED,
    ReplayConflict,
    STALE_FRESHNESS,
    SchemaError,
    UNVERIFIED,
    VERIFIER_LOW,
    assert_replay_idempotent,
    canonicalize_request,
    evaluate_correction,
)

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def verified_record(claims=None, citations=None):
    if claims is None:
        claims = [{"id": "c1", "factual": True}]
    if citations is None:
        citations = [
            {
                "id": "q1",
                "claim": "c1",
                "source": "src-1",
                "revision": "rev-1",
                "kind": "QUOTE",
                "reviewer_family": "reviewer-family-1",
                "digest": DIGEST_A,
            }
        ]
    return {
        "record": "correction-doc-1",
        "writer_family": "writer-family-1",
        "claims": claims,
        "citations": citations,
    }


def registry(digest=DIGEST_A, current_revision="rev-1"):
    return {
        "sources": [
            {
                "source": "src-1",
                "current_revision": current_revision,
                "revisions": {"rev-1": digest},
            }
        ]
    }


def vacuous_record():
    return verified_record(claims=[], citations=[])


def vacuous_registry():
    return {"sources": []}


def answering_candidate(confidence=0.9, coverage=0.95, status="current"):
    return {
        "text": "The writer correction aligns claim c1 with source src-1.",
        "confidence": confidence,
        "evidence_coverage": coverage,
        "evidence": [
            {
                "source_id": "ev-1",
                "status": status,
                "critical": False,
                "contradicts": False,
                "supports_answer": True,
            }
        ],
    }


def freshness(status="current", extra=()):
    entries = [{"source_id": "src-1", "status": status}]
    entries.extend(extra)
    return entries


def envelope(
    correction_id="corr-1",
    record=None,
    reg=None,
    candidate=None,
    fresh=None,
):
    return {
        "schema_version": REQUEST_SCHEMA_VERSION,
        "correction_id": correction_id,
        "record": verified_record() if record is None else record,
        "registry": registry() if reg is None else reg,
        "candidate": answering_candidate() if candidate is None else candidate,
        "freshness": freshness() if fresh is None else fresh,
    }


def evaluate(env=None):
    decision, digest = evaluate_correction(env if env is not None else envelope())
    return decision, digest


class NominalAcceptanceTests(unittest.TestCase):
    def test_verified_fresh_answered_correction_is_accepted(self):
        decision, digest = evaluate()
        self.assertTrue(decision["verification"]["verified"])
        self.assertEqual(decision["verification"]["confidence"], 1.0)
        self.assertEqual(decision["abstention"]["verdict"], "ANSWER")
        self.assertEqual(decision["judgment"]["outcome"], ACCEPT_CORRECTION)
        self.assertTrue(decision["judgment"]["recorded"])
        self.assertEqual(decision["judgment"]["reason_codes"], [])
        self.assertEqual(decision["gate_order"], list(GATE_ORDER))
        self.assertEqual(decision["schema_version"], DECISION_SCHEMA_VERSION)
        self.assertEqual(decision["input_digest"], digest)
        self.assertEqual(decision["execution_status"], NOT_EXECUTED)
        self.assertFalse(decision["authority_granted"])

    def test_qualified_answer_on_verified_fresh_correction_is_accepted(self):
        env = envelope(candidate=answering_candidate(confidence=0.6, coverage=0.7))
        decision, _ = evaluate(env)
        self.assertEqual(decision["abstention"]["rubric_verdict"], "QUALIFIED_ANSWER")
        self.assertEqual(decision["abstention"]["verdict"], "QUALIFIED_ANSWER")
        self.assertEqual(decision["judgment"]["outcome"], ACCEPT_CORRECTION)

    def test_rubric_blocks_even_verified_fresh_correction_below_threshold(self):
        env = envelope(candidate=answering_candidate(confidence=0.3))
        decision, _ = evaluate(env)
        self.assertTrue(decision["verification"]["verified"])
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)
        self.assertEqual(decision["judgment"]["reason_codes"], [RUBRIC_BLOCKED])

    def test_judgment_gate_records_deterministic_decision_for_verified(self):
        first, _ = evaluate()
        second, _ = evaluate(copy.deepcopy(envelope()))
        self.assertEqual(first, second)

    def test_judgment_gate_records_deterministic_decision_for_unverified(self):
        env = envelope(reg=registry(digest=DIGEST_B))
        first, _ = evaluate(env)
        second, _ = evaluate(copy.deepcopy(env))
        self.assertFalse(first["verification"]["verified"])
        self.assertEqual(first, second)
        self.assertEqual(first["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_ledger_records_final_decisions_for_verified_and_unverified(self):
        gate = AbstentionCorrectionJudgmentGate()
        accepted = gate.submit(envelope(correction_id="corr-ok"))
        rejected = gate.submit(
            envelope(correction_id="corr-bad", reg=registry(digest=DIGEST_B))
        )
        self.assertEqual(accepted.outcome, ACCEPT_CORRECTION)
        self.assertEqual(rejected.outcome, ABSTAIN_CORRECTION)
        self.assertTrue(accepted.judgment_recorded)
        self.assertTrue(rejected.judgment_recorded)
        outcomes = {final["outcome"] for final in gate.judgment.finals}
        self.assertEqual(outcomes, {ACCEPT_CORRECTION, ABSTAIN_CORRECTION})
        self.assertEqual(gate.judgment.final_count, 2)

    def test_decision_sha256_is_provenance_digest_of_body(self):
        decision, _ = evaluate()
        body = {k: v for k, v in decision.items() if k != "decision_sha256"}
        self.assertEqual(
            decision["decision_sha256"], gate_mod.provenance_digest(body)
        )

    def test_canonicalize_request_ignores_object_key_order(self):
        env_a = envelope()
        env_b = {key: env_a[key] for key in reversed(list(env_a))}
        self.assertEqual(canonicalize_request(env_a), canonicalize_request(env_b))


class VerifierConfidenceThresholdTests(unittest.TestCase):
    def test_vacuously_verified_record_abstains_via_rubric_threshold(self):
        env = envelope(
            record=vacuous_record(), reg=vacuous_registry(), fresh=[]
        )
        decision, _ = evaluate(env)
        self.assertTrue(decision["verification"]["verified"])
        self.assertEqual(decision["verification"]["confidence"], 0.0)
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertIn(VERIFIER_LOW, decision["abstention"]["reasons"])
        self.assertIn("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD",
                      decision["abstention"]["reasons"])
        self.assertEqual(decision["judgment"]["reason_codes"], [VERIFIER_LOW])
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_rejected_record_confidence_scales_with_coverage(self):
        record = verified_record(
            claims=[{"id": "c1", "factual": True}, {"id": "c2", "factual": True}]
        )
        env = envelope(record=record)
        decision, _ = evaluate(env)
        self.assertFalse(decision["verification"]["verified"])
        self.assertAlmostEqual(decision["verification"]["confidence"], 0.2)
        self.assertIn("COVERAGE_PARTIAL", decision["verification"]["defect_codes"])
        self.assertIn("MISSING_CITATION", decision["verification"]["defect_codes"])
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(
            decision["judgment"]["reason_codes"], [UNVERIFIED, VERIFIER_LOW]
        )

    def test_verifier_confidence_below_threshold_forces_abstention_first(self):
        env = envelope(
            record=vacuous_record(),
            reg=vacuous_registry(),
            fresh=[],
            candidate=answering_candidate(confidence=1.0, coverage=1.0),
        )
        decision, _ = evaluate(env)
        self.assertEqual(decision["abstention"]["rubric_verdict"], "ANSWER")
        self.assertEqual(decision["abstention"]["effective_confidence"], 0.0)
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertIn(VERIFIER_LOW, decision["abstention"]["reasons"])

    def test_effective_confidence_is_bounded_by_verifier_confidence(self):
        env = envelope(
            record=vacuous_record(), reg=vacuous_registry(), fresh=[]
        )
        decision, _ = evaluate(env)
        self.assertEqual(decision["abstention"]["effective_confidence"], 0.0)
        self.assertLess(
            decision["abstention"]["effective_confidence"],
            decision["abstention"]["confidence"],
        )


class UnverifiedBypassTests(unittest.TestCase):
    def test_strongest_candidate_cannot_accept_unverified_correction(self):
        env = envelope(
            reg=registry(digest=DIGEST_B),
            candidate=answering_candidate(confidence=1.0, coverage=1.0),
        )
        decision, _ = evaluate(env)
        self.assertEqual(decision["verification"]["status"], "RECORD_REJECTED")
        self.assertIn("DIGEST_MISMATCH", decision["verification"]["defect_codes"])
        self.assertEqual(decision["abstention"]["rubric_verdict"], "ANSWER")
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)
        self.assertEqual(decision["judgment"]["reason_codes"][0], UNVERIFIED)

    def test_self_graded_review_is_never_accepted(self):
        record = verified_record()
        record["citations"][0]["reviewer_family"] = "writer-family-1"
        decision, _ = evaluate(envelope(record=record))
        self.assertIn("CIRCULAR_SELF_REVIEW", decision["verification"]["defect_codes"])
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_empty_citation_set_is_never_accepted(self):
        decision, _ = evaluate(envelope(record=verified_record(citations=[])))
        self.assertIn("EMPTY_CITATION_SET", decision["verification"]["defect_codes"])
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_stale_attested_revision_cannot_be_accepted(self):
        decision, _ = evaluate(envelope(reg=registry(current_revision="rev-2")))
        self.assertIn("STALE_REVISION", decision["verification"]["defect_codes"])
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_structurally_refused_record_becomes_unverified_not_crash(self):
        broken = verified_record()
        del broken["writer_family"]
        decision, _ = evaluate(envelope(record=broken))
        self.assertFalse(decision["verification"]["verified"])
        self.assertEqual(decision["verification"]["detail"], "MALFORMED_ENVELOPE")
        self.assertEqual(decision["verification"]["confidence"], 0.0)
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_ledger_abstention_still_records_judgment_exactly_once(self):
        class CountingJudgmentGate(JudgmentGate):
            def __init__(self):
                super().__init__()
                self.record_calls = 0

            def record(self, correction_id, outcome, decision_sha256):
                self.record_calls += 1
                return super().record(correction_id, outcome, decision_sha256)

        recorder = CountingJudgmentGate()
        gate = AbstentionCorrectionJudgmentGate(recorder=recorder)
        gate.submit(envelope(reg=registry(digest=DIGEST_B)))
        self.assertEqual(gate.mutation_count, 1)
        self.assertEqual(recorder.record_calls, 1)
        self.assertEqual(gate.judgment.final_count, 1)
        self.assertEqual(gate.judgment.finals[0]["outcome"], ABSTAIN_CORRECTION)


class StaleFreshnessTests(unittest.TestCase):
    def test_stale_cited_source_blocks_even_verified_answered_correction(self):
        env = envelope(
            fresh=freshness("stale"),
            candidate=answering_candidate(confidence=1.0, coverage=1.0),
        )
        decision, _ = evaluate(env)
        self.assertTrue(decision["verification"]["verified"])
        self.assertEqual(decision["freshness"]["stale_sources"], ["src-1"])
        self.assertFalse(decision["freshness"]["fresh"])
        self.assertEqual(decision["abstention"]["rubric_verdict"], "ANSWER")
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)
        self.assertEqual(decision["judgment"]["reason_codes"], [STALE_FRESHNESS])

    def test_non_current_statuses_all_block_acceptance(self):
        for status in ("expired", "conflicting", "inaccessible", "missing"):
            with self.subTest(status=status):
                decision, _ = evaluate(envelope(fresh=freshness(status)))
                self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
                self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)
                self.assertIn(STALE_FRESHNESS, decision["judgment"]["reason_codes"])

    def test_cited_source_without_freshness_entry_fails_closed(self):
        decision, _ = evaluate(envelope(fresh=[]))
        self.assertEqual(decision["freshness"]["missing_sources"], ["src-1"])
        self.assertEqual(decision["abstention"]["verdict"], ABSTAIN)
        self.assertEqual(decision["judgment"]["reason_codes"], [MISSING_FRESHNESS])
        self.assertEqual(decision["judgment"]["outcome"], ABSTAIN_CORRECTION)

    def test_stale_and_missing_together_report_both_codes_in_order(self):
        record = verified_record(
            citations=[
                {
                    "id": "q1",
                    "claim": "c1",
                    "source": "src-1",
                    "revision": "rev-1",
                    "kind": "QUOTE",
                    "reviewer_family": "reviewer-family-1",
                    "digest": DIGEST_A,
                },
                {
                    "id": "q2",
                    "claim": "c1",
                    "source": "src-2",
                    "revision": "rev-1",
                    "kind": "QUOTE",
                    "reviewer_family": "reviewer-family-1",
                    "digest": DIGEST_A,
                },
            ]
        )
        reg = registry()
        reg["sources"].append({"source": "src-2", "revisions": {"rev-1": DIGEST_A}})
        env = envelope(record=record, reg=reg, fresh=freshness("stale"))
        decision, _ = evaluate(env)
        self.assertEqual(decision["freshness"]["stale_sources"], ["src-1"])
        self.assertEqual(decision["freshness"]["missing_sources"], ["src-2"])
        self.assertEqual(
            decision["judgment"]["reason_codes"], [STALE_FRESHNESS, MISSING_FRESHNESS]
        )

    def test_uncited_stale_source_does_not_block(self):
        env = envelope(fresh=freshness(extra=[{"source_id": "src-9", "status": "stale"}]))
        decision, _ = evaluate(env)
        self.assertEqual(decision["freshness"]["stale_sources"], [])
        self.assertEqual(decision["judgment"]["outcome"], ACCEPT_CORRECTION)

    def test_replay_of_stale_correction_returns_identical_abstention(self):
        gate = AbstentionCorrectionJudgmentGate()
        env = envelope(fresh=freshness("stale"))
        first = gate.submit(env)
        duplicate = gate.submit(env)
        self.assertEqual(first.outcome, ABSTAIN_CORRECTION)
        self.assertEqual(duplicate.status, REPLAYED)
        self.assertEqual(duplicate.decision_bytes, first.decision_bytes)


class ReplayIdempotencyTests(unittest.TestCase):
    def test_identical_replay_returns_original_bytes_without_mutation(self):
        gate = AbstentionCorrectionJudgmentGate()
        first = gate.submit(envelope())
        duplicate = gate.submit(copy.deepcopy(envelope()))
        self.assertEqual(first.status, COMMITTED)
        self.assertTrue(first.should_emit)
        self.assertEqual(duplicate.status, REPLAYED)
        self.assertFalse(duplicate.should_emit)
        self.assertFalse(duplicate.state_mutated)
        self.assertEqual(duplicate.decision_bytes, first.decision_bytes)
        self.assertEqual(duplicate.sequence, first.sequence)
        self.assertEqual(gate.mutation_count, 1)
        self.assertEqual(gate.record_count, 1)
        self.assertEqual(gate.judgment.final_count, 1)

    def test_conflicting_payload_for_committed_id_is_refused(self):
        gate = AbstentionCorrectionJudgmentGate()
        first = gate.submit(envelope())
        conflicting = envelope(candidate=answering_candidate(confidence=0.7))
        with self.assertRaises(ReplayConflict) as caught:
            gate.submit(conflicting)
        self.assertEqual(caught.exception.expected_digest, first.request_digest)
        self.assertEqual(gate.mutation_count, 1)
        self.assertEqual(gate.record_count, 1)
        stored = gate.records[0]
        self.assertEqual(stored.decision_sha256, first.decision["decision_sha256"])
        self.assertEqual(stored.outcome, ACCEPT_CORRECTION)

    def test_assert_replay_idempotent_passes_on_clean_replay(self):
        gate = AbstentionCorrectionJudgmentGate()
        duplicate = assert_replay_idempotent(gate, envelope())
        self.assertEqual(duplicate.status, REPLAYED)
        self.assertEqual(gate.snapshot()[1], 1)

    def test_assert_replay_idempotent_rejects_non_gate(self):
        with self.assertRaises(TypeError):
            assert_replay_idempotent(object(), envelope())

    def test_tampered_committed_bytes_trigger_idempotency_violation(self):
        gate = AbstentionCorrectionJudgmentGate()
        gate.submit(envelope())
        committed = gate._records["corr-1"]
        gate._records["corr-1"] = dataclasses.replace(committed, decision_bytes=b"x")
        with self.assertRaises(IdempotencyViolation):
            gate.submit(envelope())

    def test_state_digest_stable_across_replay_and_moves_on_new_commit(self):
        gate = AbstentionCorrectionJudgmentGate()
        gate.submit(envelope())
        before = gate.state_digest
        gate.submit(envelope())
        self.assertEqual(gate.state_digest, before)
        gate.submit(envelope(correction_id="corr-2"))
        self.assertNotEqual(gate.state_digest, before)


class JudgmentGateTests(unittest.TestCase):
    def test_identical_re_record_is_a_no_op(self):
        recorder = JudgmentGate()
        first = recorder.record("corr-1", ACCEPT_CORRECTION, "d" * 64)
        again = recorder.record("corr-1", ACCEPT_CORRECTION, "d" * 64)
        self.assertIs(first, again)
        self.assertEqual(recorder.final_count, 1)

    def test_different_digest_for_same_id_conflicts(self):
        recorder = JudgmentGate()
        recorder.record("corr-1", ACCEPT_CORRECTION, "d" * 64)
        with self.assertRaises(ReplayConflict):
            recorder.record("corr-1", ACCEPT_CORRECTION, "e" * 64)

    def test_different_outcome_for_same_digest_conflicts(self):
        recorder = JudgmentGate()
        recorder.record("corr-1", ACCEPT_CORRECTION, "d" * 64)
        with self.assertRaises(ReplayConflict):
            recorder.record("corr-1", ABSTAIN_CORRECTION, "d" * 64)

    def test_abstention_outcome_is_recordable(self):
        recorder = JudgmentGate()
        record = recorder.record("corr-1", ABSTAIN_CORRECTION, "d" * 64)
        self.assertEqual(record["outcome"], ABSTAIN_CORRECTION)

    def test_invalid_identifiers_and_outcomes_are_refused(self):
        recorder = JudgmentGate()
        for bad_id in ("", " ", "bad id", "x" * 129, 5, None):
            with self.subTest(bad_id=bad_id):
                with self.assertRaises((SchemaError,)):
                    recorder.record(bad_id, ACCEPT_CORRECTION, "d" * 64)
        with self.assertRaises(SchemaError):
            recorder.record("corr-1", "ACCEPT_ANYWAY", "d" * 64)


class SchemaAdmissionTests(unittest.TestCase):
    def _expect(self, code, env):
        with self.assertRaises(SchemaError) as caught:
            evaluate_correction(env)
        self.assertEqual(caught.exception.code, code)

    def test_missing_and_unknown_envelope_fields_are_refused(self):
        missing = envelope()
        del missing["freshness"]
        self._expect("MISSING_FIELD", missing)
        extra = envelope()
        extra["authority"] = True
        self._expect("UNSUPPORTED_FIELD", extra)

    def test_wrong_schema_version_is_refused(self):
        env = envelope()
        env["schema_version"] = "jarvis.other.v1"
        self._expect("INVALID_FIELD_VALUE", env)

    def test_correction_id_boundaries_are_refused(self):
        for bad in ("", " ", "bad id", "-lead", "x" * 129, 7):
            with self.subTest(bad=bad):
                self._expect(
                    "OVERSIZED_FIELD" if bad == "x" * 129
                    else "INVALID_TYPE" if bad == 7
                    else "INVALID_FIELD_VALUE",
                    envelope(correction_id=bad),
                )

    def test_non_object_record_and_registry_are_refused(self):
        self._expect("INVALID_TYPE", envelope(record="record"))
        self._expect("INVALID_TYPE", envelope(reg=()))

    def test_malformed_candidate_values_are_refused(self):
        for bad in (
            answering_candidate(confidence=-0.1),
            answering_candidate(confidence=1.5),
            answering_candidate(confidence=True),
            answering_candidate(confidence=float("nan")),
            answering_candidate(coverage=2.0),
        ):
            with self.subTest(bad=bad["confidence"]):
                self._expect("MALFORMED_CANDIDATE", envelope(candidate=bad))

    def test_malformed_candidate_container_is_refused(self):
        bad = answering_candidate()
        bad["evidence"] = "ev-1"
        self._expect("INVALID_TYPE", envelope(candidate=bad))
        bad = answering_candidate()
        bad["evidence"] = [{"source_id": "ev-1"}]
        self._expect("MISSING_FIELD", envelope(candidate=bad))
        bad = answering_candidate()
        bad["extra"] = 1
        self._expect("UNSUPPORTED_FIELD", envelope(candidate=bad))

    def test_malformed_freshness_container_is_refused(self):
        self._expect("INVALID_TYPE", envelope(fresh="current"))
        self._expect("MISSING_FIELD", envelope(fresh=[{"source_id": "src-1"}]))
        self._expect("UNSUPPORTED_FIELD", envelope(fresh=[{"source_id": "s", "status": "current", "extra": 1}]))

    def test_unknown_freshness_status_is_refused(self):
        for bad in ("fresh", "CURRENT", "", 3):
            with self.subTest(bad=bad):
                self._expect(
                    "INVALID_TYPE" if bad == 3 else "INVALID_FIELD_VALUE",
                    envelope(fresh=[{"source_id": "src-1", "status": bad}]),
                )

    def test_duplicate_freshness_source_is_refused(self):
        env = envelope(
            fresh=[
                {"source_id": "src-1", "status": "current"},
                {"source_id": "src-1", "status": "stale"},
            ]
        )
        self._expect("DUPLICATE_IDENTITY", env)

    def test_freshness_entry_count_is_bounded(self):
        entries = [
            {"source_id": f"src-{index}", "status": "current"}
            for index in range(gate_mod.MAX_FRESHNESS_ENTRIES + 1)
        ]
        self._expect("OVERSIZED_FIELD", envelope(fresh=entries))

    def test_bad_freshness_source_identifier_is_refused(self):
        self._expect(
            "INVALID_FIELD_VALUE",
            envelope(fresh=[{"source_id": "bad id", "status": "current"}]),
        )


class ModuleBoundaryTests(unittest.TestCase):
    def test_public_aliases_and_reexports_are_shared_objects(self):
        self.assertIs(gate_mod.judge_correction, evaluate_correction)
        self.assertIs(gate_mod.ReplayConflict.__module__ and gate_mod.ReplayConflict, gate_mod.ReplayConflict)

    def test_limits_and_gate_order_are_declared_in_decision(self):
        decision, _ = evaluate()
        self.assertEqual(len(decision["limits"]), len(gate_mod.LIMITS))
        self.assertEqual(decision["gate_order"], ["ADMIT", "VERIFY", "FRESHNESS", "ABSTAIN", "JUDGMENT"])

    def test_rejected_confidence_weight_is_below_rubric_threshold(self):
        self.assertLess(
            gate_mod.REJECTED_CONFIDENCE_WEIGHT,
            gate_mod.DEFAULT_THRESHOLDS.qualified_confidence,
        )


if __name__ == "__main__":
    unittest.main()
