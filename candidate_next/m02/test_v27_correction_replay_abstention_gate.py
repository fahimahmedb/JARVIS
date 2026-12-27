"""Tests for the idempotent correction replay / abstention / judgment gate.

Nominal, boundary and adversarial cases with zero skips.  The sibling module is
imported from its own directory so ``unittest discover`` never depends on the
repository root being importable.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_correction_replay_abstention_gate as gate_mod
from v27_correction_replay_abstention_gate import (
    ABSTAIN,
    ACCEPT_CORRECTION,
    COMMITTED,
    CorrectionReplayAbstentionGate,
    DECISION_SCHEMA_VERSION,
    GateResult,
    IdempotencyViolation,
    JudgmentGate,
    NOT_RECORDED,
    REPLAYED,
    ReplayConflict,
    ReplayGuardError,
    REQUEST_SCHEMA_VERSION,
    SchemaError,
    UNVERIFIED,
    RUBRIC_BLOCKED,
    assert_replay_idempotent,
    canonicalize_request,
    evaluate_correction,
)

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def verified_record():
    return {
        "record": "correction-doc-1",
        "writer_family": "writer-family-1",
        "claims": [{"id": "c1", "factual": True}],
        "citations": [
            {
                "id": "q1",
                "claim": "c1",
                "source": "src-1",
                "revision": "rev-1",
                "kind": "QUOTE",
                "reviewer_family": "reviewer-family-1",
                "digest": DIGEST_A,
            }
        ],
    }


def registry(digest=DIGEST_A, current_revision="rev-1", source="src-1"):
    return {
        "sources": [
            {
                "source": source,
                "current_revision": current_revision,
                "revisions": {"rev-1": digest},
            }
        ]
    }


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


def envelope(
    correction_id="corr-1",
    record=None,
    reg=None,
    candidate=None,
):
    return {
        "schema_version": REQUEST_SCHEMA_VERSION,
        "correction_id": correction_id,
        "record": verified_record() if record is None else record,
        "registry": registry() if reg is None else reg,
        "candidate": answering_candidate() if candidate is None else candidate,
    }


class CountingJudgmentGate(JudgmentGate):
    """Recorder seam used to prove abstention blocks before judgment recording."""

    def __init__(self):
        super().__init__()
        self.record_calls = 0

    def record(self, correction_id, decision_sha256):
        self.record_calls += 1
        return super().record(correction_id, decision_sha256)


class NominalReplayTests(unittest.TestCase):
    def test_verified_correction_with_supported_candidate_records_judgment(self):
        gate = CorrectionReplayAbstentionGate()
        result = gate.submit(envelope())
        self.assertEqual(result.status, COMMITTED)
        self.assertTrue(result.committed)
        self.assertTrue(result.should_emit)
        self.assertEqual(result.verdict, "ANSWER")
        self.assertTrue(result.judgment_recorded)
        self.assertEqual(result.decision["judgment"]["outcome"], ACCEPT_CORRECTION)
        self.assertEqual(result.decision["judgment"]["reason_codes"], [])
        self.assertTrue(result.decision["verification"]["verified"])
        self.assertEqual(result.decision["verification"]["status"], "RECORD_VERIFIED")
        self.assertEqual(gate.judgment.final_count, 1)
        self.assertEqual(gate.mutation_count, 1)

    def test_identical_replay_returns_identical_decision_without_duplicate_mutation(self):
        gate = CorrectionReplayAbstentionGate()
        first = gate.submit(envelope())
        snapshot = gate.snapshot()
        second = gate.submit(envelope())
        self.assertEqual(second.status, REPLAYED)
        self.assertTrue(second.duplicate)
        self.assertFalse(second.should_emit)
        self.assertFalse(second.state_mutated)
        self.assertEqual(second.sequence, first.sequence)
        self.assertEqual(second.decision_bytes, first.decision_bytes)
        self.assertEqual(second.decision["decision_sha256"], first.decision["decision_sha256"])
        self.assertEqual(gate.snapshot(), snapshot)
        self.assertEqual(gate.record_count, 1)
        self.assertEqual(gate.mutation_count, 1)
        self.assertEqual(gate.judgment.final_count, 1)

    def test_abstention_blocks_unverified_correction_before_judgment(self):
        recorder = CountingJudgmentGate()
        gate = CorrectionReplayAbstentionGate(recorder=recorder)
        bad_registry = registry(digest=DIGEST_B)
        result = gate.submit(envelope(reg=bad_registry))
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertFalse(result.judgment_recorded)
        self.assertEqual(result.decision["abstention"]["reasons"][0], UNVERIFIED)
        self.assertEqual(result.decision["abstention"]["rubric_verdict"], "ANSWER")
        self.assertEqual(result.decision["judgment"]["outcome"], NOT_RECORDED)
        self.assertEqual(result.decision["judgment"]["reason_codes"], [UNVERIFIED])
        self.assertEqual(recorder.record_calls, 0)
        self.assertEqual(recorder.final_count, 0)

    def test_abstention_rubric_blocks_unsupported_candidate_of_verified_correction(self):
        gate = CorrectionReplayAbstentionGate()
        weak = answering_candidate(confidence=0.2, coverage=0.2)
        result = gate.submit(envelope(candidate=weak))
        self.assertTrue(result.decision["verification"]["verified"])
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertFalse(result.judgment_recorded)
        self.assertEqual(result.decision["judgment"]["reason_codes"], [RUBRIC_BLOCKED])
        self.assertEqual(gate.judgment.final_count, 0)

    def test_decision_is_deterministic_across_independent_gates(self):
        first = CorrectionReplayAbstentionGate().submit(envelope())
        second = CorrectionReplayAbstentionGate().submit(envelope())
        self.assertEqual(first.decision_bytes, second.decision_bytes)
        self.assertEqual(
            first.decision["decision_sha256"], second.decision["decision_sha256"]
        )

    def test_request_identity_ignores_key_insertion_order(self):
        shuffled = {
            "candidate": envelope()["candidate"],
            "registry": envelope()["registry"],
            "record": envelope()["record"],
            "correction_id": "corr-1",
            "schema_version": REQUEST_SCHEMA_VERSION,
        }
        self.assertEqual(canonicalize_request(shuffled), canonicalize_request(envelope()))

    def test_decision_digest_binds_the_decision_body(self):
        decision, _ = evaluate_correction(envelope())
        body = {k: v for k, v in decision.items() if k != "decision_sha256"}
        self.assertEqual(
            decision["decision_sha256"], gate_mod.provenance_digest(body)
        )
        self.assertEqual(decision["schema_version"], DECISION_SCHEMA_VERSION)

    def test_distinct_corrections_commit_in_order_without_cross_talk(self):
        gate = CorrectionReplayAbstentionGate()
        first = gate.submit(envelope(correction_id="corr-a"))
        second = gate.submit(envelope(correction_id="corr-b", reg=registry(digest=DIGEST_B), record=_record_with_digest(DIGEST_B)))
        self.assertEqual((first.sequence, second.sequence), (0, 1))
        self.assertEqual(gate.record_count, 2)
        self.assertEqual(gate.mutation_count, 2)
        self.assertEqual(gate.judgment.final_count, 2)
        replay = gate.submit(envelope(correction_id="corr-a"))
        self.assertEqual(replay.status, REPLAYED)
        self.assertEqual(gate.mutation_count, 2)
        self.assertEqual(gate.judgment.final_count, 2)

    def test_gate_result_reports_not_executed_and_no_authority(self):
        for env in (envelope(), envelope(reg=registry(digest=DIGEST_B))):
            decision, _ = evaluate_correction(env)
            self.assertEqual(decision["execution_status"], "NOT_EXECUTED")
            self.assertIs(decision["authority_granted"], False)
            self.assertEqual(decision["gate_order"], ["ADMIT", "VERIFY", "ABSTAIN", "JUDGMENT"])


class BoundaryTests(unittest.TestCase):
    def test_threshold_inclusive_answer_and_qualified_answer(self):
        gate = CorrectionReplayAbstentionGate()
        exact = answering_candidate(confidence=0.8, coverage=0.9)
        result = gate.submit(envelope(correction_id="corr-exact", candidate=exact))
        self.assertEqual(result.verdict, "ANSWER")
        self.assertTrue(result.judgment_recorded)

        qualified = answering_candidate(confidence=0.5, coverage=0.6)
        result = gate.submit(envelope(correction_id="corr-qualified", candidate=qualified))
        self.assertEqual(result.verdict, "QUALIFIED_ANSWER")
        self.assertTrue(result.judgment_recorded)
        self.assertEqual(result.decision["judgment"]["outcome"], ACCEPT_CORRECTION)

    def test_max_evidence_items_accepted_one_more_rejected(self):
        at_limit = answering_candidate()
        at_limit["evidence"] = [
            {
                "source_id": f"ev-{index}",
                "status": "current",
                "critical": False,
                "contradicts": False,
                "supports_answer": True,
            }
            for index in range(128)
        ]
        result = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-many", candidate=at_limit)
        )
        self.assertEqual(result.verdict, "ANSWER")

        over_limit = copy.deepcopy(at_limit)
        over_limit["evidence"].append(
            {
                "source_id": "ev-overflow",
                "status": "current",
                "critical": False,
                "contradicts": False,
                "supports_answer": True,
            }
        )
        with self.assertRaises(SchemaError) as caught:
            CorrectionReplayAbstentionGate().submit(
                envelope(correction_id="corr-overflow", candidate=over_limit)
            )
        self.assertEqual(caught.exception.code, "MALFORMED_CANDIDATE")

    def test_correction_id_length_boundary(self):
        longest = "c" * 128
        result = CorrectionReplayAbstentionGate().submit(envelope(correction_id=longest))
        self.assertEqual(result.correction_id, longest)
        with self.assertRaises(SchemaError) as caught:
            CorrectionReplayAbstentionGate().submit(
                envelope(correction_id="c" * 129)
            )
        self.assertEqual(caught.exception.code, "OVERSIZED_FIELD")

    def test_empty_citation_set_is_unverified_and_blocked(self):
        record = verified_record()
        record["citations"] = []
        result = CorrectionReplayAbstentionGate().submit(envelope(record=record))
        self.assertFalse(result.decision["verification"]["verified"])
        self.assertIn("EMPTY_CITATION_SET", result.decision["verification"]["defect_codes"])
        self.assertEqual(result.decision["judgment"]["outcome"], NOT_RECORDED)

    def test_zero_confidence_and_coverage_abstain_at_the_floor(self):
        floor = answering_candidate(confidence=0, coverage=0)
        result = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-floor", candidate=floor)
        )
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertEqual(result.decision["abstention"]["confidence"], 0.0)
        self.assertFalse(result.judgment_recorded)


class AdversarialReplayTests(unittest.TestCase):
    def test_duplicate_replay_with_changed_payload_fails_the_idempotency_check(self):
        gate = CorrectionReplayAbstentionGate()
        first = gate.submit(envelope())
        changed = envelope()
        changed["candidate"]["confidence"] = 0.99
        with self.assertRaises(ReplayConflict) as caught:
            gate.submit(changed)
        self.assertIsInstance(caught.exception, ReplayGuardError)
        self.assertEqual(caught.exception.delivery_id, "corr-1")
        self.assertEqual(gate.record_count, 1)
        self.assertEqual(gate.mutation_count, 1)
        untouched = gate.submit(envelope())
        self.assertEqual(untouched.decision_bytes, first.decision_bytes)

    def test_assert_replay_idempotent_rejects_a_state_mutating_replay(self):
        class MutatingGate(CorrectionReplayAbstentionGate):
            def submit(self, env):
                result = super().submit(env)
                if result.duplicate:
                    self._records["ghost"] = gate_mod.GateRecord(
                        sequence=len(self._records),
                        correction_id="ghost",
                        request_digest="0" * 64,
                        decision_sha256="0" * 64,
                        decision_bytes=b"{}",
                        verdict=ABSTAIN,
                        judgment_recorded=False,
                    )
                return result

        gate = MutatingGate()
        with self.assertRaises(IdempotencyViolation) as caught:
            assert_replay_idempotent(gate, envelope())
        self.assertEqual(caught.exception.code, "IDEMPOTENCY_VIOLATION")

    def test_assert_replay_idempotent_rejects_a_decision_changing_replay(self):
        class DriftingGate(CorrectionReplayAbstentionGate):
            def submit(self, env):
                result = super().submit(env)
                if result.duplicate:
                    drifted = dict(result.decision)
                    drifted["judgment"] = dict(drifted["judgment"])
                    drifted["judgment"]["outcome"] = "DIFFERENT"
                    return GateResult(
                        result.status,
                        result.correction_id,
                        result.request_digest,
                        drifted,
                        b"drifted",
                        result.sequence,
                        result.state_mutated,
                    )
                return result

        with self.assertRaises(IdempotencyViolation):
            assert_replay_idempotent(DriftingGate(), envelope())

    def test_assert_replay_idempotent_passes_on_a_faithful_gate(self):
        gate = CorrectionReplayAbstentionGate()
        duplicate = assert_replay_idempotent(gate, envelope())
        self.assertEqual(duplicate.status, REPLAYED)
        self.assertEqual(gate.record_count, 1)
        self.assertEqual(gate.mutation_count, 1)

    def test_unverified_correction_cannot_be_accepted_by_the_judgment_gate(self):
        recorder = CountingJudgmentGate()
        gate = CorrectionReplayAbstentionGate(recorder=recorder)
        forged_registry = registry(digest=DIGEST_A, source="other-source")
        result = gate.submit(envelope(reg=forged_registry))
        self.assertIn(
            "SOURCE_UNATTESTED", result.decision["verification"]["defect_codes"]
        )
        self.assertEqual(result.decision["abstention"]["verdict"], ABSTAIN)
        self.assertFalse(result.judgment_recorded)
        self.assertEqual(result.decision["judgment"]["outcome"], NOT_RECORDED)
        self.assertEqual(recorder.record_calls, 0)

    def test_smuggled_verified_flag_is_refused_as_unsupported_field(self):
        forged = envelope()
        forged["verified"] = True
        with self.assertRaises(SchemaError) as caught:
            CorrectionReplayAbstentionGate().submit(forged)
        self.assertEqual(caught.exception.code, "UNSUPPORTED_FIELD")

    def test_self_review_correction_is_blocked(self):
        record = verified_record()
        record["citations"][0]["reviewer_family"] = "writer-family-1"
        result = CorrectionReplayAbstentionGate().submit(envelope(record=record))
        self.assertIn(
            "CIRCULAR_SELF_REVIEW", result.decision["verification"]["defect_codes"]
        )
        self.assertEqual(result.decision["judgment"]["outcome"], NOT_RECORDED)

    def test_stale_revision_and_digest_mismatch_are_blocked(self):
        stale = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-stale", reg=registry(current_revision="rev-9"))
        )
        self.assertIn("STALE_REVISION", stale.decision["verification"]["defect_codes"])
        self.assertEqual(stale.decision["abstention"]["reasons"][0], UNVERIFIED)
        self.assertFalse(stale.judgment_recorded)

        mismatch = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-mismatch", reg=registry(digest=DIGEST_B))
        )
        self.assertIn("DIGEST_MISMATCH", mismatch.decision["verification"]["defect_codes"])
        self.assertFalse(mismatch.judgment_recorded)

    def test_confidence_above_coverage_is_never_answered(self):
        bold = answering_candidate(confidence=0.99, coverage=0.4)
        result = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-bold", candidate=bold)
        )
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertIn(
            "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT",
            result.decision["abstention"]["reasons"],
        )
        self.assertFalse(result.judgment_recorded)

    def test_missing_evidence_status_blocks_even_for_verified_correction(self):
        missing = answering_candidate(status="MISSING")
        result = CorrectionReplayAbstentionGate().submit(
            envelope(correction_id="corr-missing", candidate=missing)
        )
        self.assertTrue(result.decision["verification"]["verified"])
        self.assertEqual(result.verdict, ABSTAIN)
        self.assertIn("MISSING_EVIDENCE", result.decision["abstention"]["reasons"])
        self.assertEqual(result.decision["judgment"]["outcome"], NOT_RECORDED)

    def test_malformed_correction_refuses_admission_without_recording(self):
        record = verified_record()
        record["citations"][0]["digest"] = "not-a-sha256"
        result = CorrectionReplayAbstentionGate().submit(envelope(record=record))
        self.assertEqual(
            result.decision["verification"]["defect_codes"], ["MALFORMED_CORRECTION"]
        )
        self.assertEqual(result.decision["verification"]["status"], "RECORD_REJECTED")
        self.assertFalse(result.judgment_recorded)

    def test_schema_and_type_violations_are_refused(self):
        bad_version = envelope()
        bad_version["schema_version"] = "jarvis.unknown.v9"
        with self.assertRaises(SchemaError) as version_error:
            CorrectionReplayAbstentionGate().submit(bad_version)
        self.assertEqual(version_error.exception.code, "INVALID_FIELD_VALUE")

        bad_id = envelope()
        bad_id["correction_id"] = 7
        with self.assertRaises(SchemaError) as id_error:
            CorrectionReplayAbstentionGate().submit(bad_id)
        self.assertEqual(id_error.exception.code, "INVALID_TYPE")

        bad_evidence = envelope()
        bad_evidence["candidate"]["evidence"] = {"ev-1": "CURRENT"}
        with self.assertRaises(SchemaError) as evidence_error:
            CorrectionReplayAbstentionGate().submit(bad_evidence)
        self.assertEqual(evidence_error.exception.code, "INVALID_TYPE")

        bad_confidence = envelope()
        bad_confidence["candidate"]["confidence"] = True
        with self.assertRaises(SchemaError) as confidence_error:
            CorrectionReplayAbstentionGate().submit(bad_confidence)
        self.assertEqual(confidence_error.exception.code, "MALFORMED_CANDIDATE")

    def test_judgment_recorder_refuses_a_changed_decision_for_one_id(self):
        recorder = JudgmentGate()
        recorder.record("corr-1", "f" * 64)
        same = recorder.record("corr-1", "f" * 64)
        self.assertEqual(same["decision_sha256"], "f" * 64)
        self.assertEqual(recorder.final_count, 1)
        with self.assertRaises(ReplayConflict):
            recorder.record("corr-1", "e" * 64)
        self.assertEqual(recorder.final_count, 1)


def _record_with_digest(digest):
    record = verified_record()
    record["record"] = "correction-doc-2"
    record["citations"][0]["digest"] = digest
    return record


if __name__ == "__main__":
    unittest.main()
