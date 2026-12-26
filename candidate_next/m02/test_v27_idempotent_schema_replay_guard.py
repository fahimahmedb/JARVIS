"""Synthetic V27 tests for strict schema and crash-safe idempotent replay."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
import math
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from candidate_next.m02 import v27_adaptive_abstention_rubric as rubric  # noqa: E402
import v27_idempotent_schema_replay_guard as replay  # noqa: E402

DIGEST = "a" * 64


def premise(node_id="p1", **changes):
    node = {
        "id": node_id,
        "kind": "PREMISE",
        "fact": "OBSERVED",
        "claim": "claim-1",
        "status": "SUPPORTED",
        "masked": False,
        "source": "doc",
        "revision": "v1",
        "digest": DIGEST,
        "value": "synthetic observation",
    }
    node.update(changes)
    return node


def derived(node_id="i1", kind="INFERENCE", supports=None, **changes):
    node = {
        "id": node_id,
        "kind": kind,
        "fact": "INFERRED",
        "status": "SUPPORTED",
        "established": True,
        "asserts_complete": kind == "CONCLUSION",
        "supports": ["p1"] if supports is None else supports,
    }
    node.update(changes)
    return node


def make_lineage(order=("p2", "p1", "i1", "c1")):
    by_id = {
        "p2": premise("p2", claim="claim-2", value=2),
        "p1": premise(),
        "i1": derived(),
        "c1": derived("c1", "CONCLUSION", ["i1"]),
    }
    return {
        "status": "LINEAGE_ADMITTED",
        "authorization": "authorization-1",
        "nodes": [deepcopy(by_id[node_id]) for node_id in order],
        "supported_conclusions": ["c1"],
        "non_supported_conclusions": [],
        "authority_granted": False,
    }


def evidence(source_id="doc", **changes):
    item = {
        "source_id": source_id,
        "status": rubric.CURRENT,
        "critical": False,
        "contradicts": False,
        "supports_answer": True,
    }
    item.update(changes)
    return item


def make_candidate(**changes):
    candidate = {
        "text": "Supported synthetic answer",
        "confidence": 0.95,
        "evidence_coverage": 1.0,
        "evidence": [evidence()],
    }
    candidate.update(changes)
    return candidate


def make_envelope(delivery_id="delivery-1", lineage=None, candidate=None):
    return {
        "schema_version": replay.REQUEST_SCHEMA_VERSION,
        "delivery_id": delivery_id,
        "lineage": make_lineage() if lineage is None else lineage,
        "candidate": make_candidate() if candidate is None else candidate,
    }


def decision_dict(result):
    return json.loads(result.decision_bytes.decode("utf-8"))


class SchemaAssertions(unittest.TestCase):
    def assert_schema_error(self, envelope, code, path):
        with self.assertRaises(replay.SchemaError) as caught:
            replay.validate_envelope(envelope)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(caught.exception.path, path)
        self.assertEqual(
            str(caught.exception),
            f"{code} at {path}: {caught.exception.message}",
        )
        return caught.exception


class PureDecisionTests(SchemaAssertions):
    def test_nominal_commit_binds_ordered_lineage_to_real_rubric_decision(self):
        guard = replay.ReplayGuard()
        result = guard.submit(make_envelope())
        self.assertEqual(result.status, replay.COMMITTED)
        self.assertTrue(result.committed)
        self.assertFalse(result.duplicate)
        self.assertTrue(result.should_emit)
        self.assertEqual(result.sequence, 0)
        decision = decision_dict(result)
        self.assertEqual(decision["schema_version"], replay.DECISION_SCHEMA_VERSION)
        self.assertEqual(decision["input_digest"], result.request_digest)
        self.assertEqual(decision["abstention"]["verdict"], rubric.ANSWER)
        self.assertFalse(decision["abstention"]["abstained"])
        self.assertEqual(decision["execution_status"], replay.NOT_EXECUTED)
        self.assertIs(decision["authority_granted"], False)
        self.assertEqual(
            [node["id"] for node in decision["lineage"]["nodes"]],
            ["p2", "p1", "i1", "c1"],
        )
        self.assertEqual(guard.records[0].node_order, ("p2", "p1", "i1", "c1"))

    def test_object_key_order_cannot_change_request_or_decision_bytes(self):
        first = make_envelope()
        second = {
            "candidate": first["candidate"],
            "lineage": {
                key: first["lineage"][key]
                for key in reversed(tuple(first["lineage"]))
            },
            "delivery_id": first["delivery_id"],
            "schema_version": first["schema_version"],
        }
        self.assertEqual(
            replay.canonicalize_envelope(first), replay.canonicalize_envelope(second)
        )
        self.assertEqual(replay.evaluate_envelope(first), replay.evaluate_envelope(second))

    def test_candidate_dataclass_adapter_uses_identical_rubric_output(self):
        typed = rubric.CandidateAnswer(
            "Supported synthetic answer",
            0.95,
            1.0,
            (rubric.EvidenceItem("doc"),),
        )
        envelope = replay.envelope_from_candidate("delivery-1", make_lineage(), typed)
        expected = rubric.evaluate_candidate_answer(typed).as_dict()
        actual = json.loads(replay.evaluate_envelope(envelope))["abstention"]
        self.assertEqual(actual, expected)
        with self.assertRaises(TypeError):
            replay.envelope_from_candidate("delivery-1", make_lineage(), {})

    def test_empty_evidence_is_valid_and_deterministically_abstains(self):
        envelope = make_envelope(candidate=make_candidate(evidence=[]))
        first = json.loads(replay.evaluate_envelope(envelope))
        second = json.loads(replay.evaluate_envelope(deepcopy(envelope)))
        self.assertEqual(first, second)
        self.assertEqual(first["abstention"]["verdict"], rubric.ABSTAIN)
        self.assertEqual(
            first["abstention"]["reasons"],
            ["MISSING_EVIDENCE", "UNGROUNDED_ANSWER"],
        )

    def test_input_objects_are_not_mutated_or_retained_as_mutable_state(self):
        envelope = make_envelope()
        before = deepcopy(envelope)
        guard = replay.ReplayGuard()
        first = guard.submit(envelope)
        self.assertEqual(envelope, before)
        original_decision = first.decision_bytes
        envelope["lineage"]["nodes"].reverse()
        envelope["candidate"]["evidence"].clear()
        envelope["candidate"]["text"] = "changed after commit"
        replayed = guard.submit(make_envelope())
        self.assertEqual(replayed.decision_bytes, original_decision)
        self.assertEqual(guard.records[0].node_order, ("p2", "p1", "i1", "c1"))

    def test_revoked_premise_remains_masked_in_decision_projection(self):
        lineage = make_lineage()
        lineage["nodes"][1] = premise(
            status="REVOKED",
            masked=True,
            source=None,
            revision=None,
            digest=None,
            value=None,
        )
        lineage["nodes"][2]["status"] = "REVOKED_SUPPORT"
        lineage["nodes"][2]["established"] = False
        lineage["nodes"][3]["status"] = "REVOKED_SUPPORT"
        lineage["nodes"][3]["established"] = False
        lineage["nodes"][3]["asserts_complete"] = False
        lineage["supported_conclusions"] = []
        lineage["non_supported_conclusions"] = ["c1"]
        decision = json.loads(replay.evaluate_envelope(make_envelope(lineage=lineage)))
        self.assertEqual(decision["lineage"]["nodes"][1]["status"], "REVOKED")
        self.assertNotIn("value", decision["lineage"]["nodes"][1])
        self.assertEqual(decision["lineage"]["non_supported_conclusions"], ["c1"])


class SchemaBoundaryTests(SchemaAssertions):
    def test_non_object_envelopes_are_rejected(self):
        for value in (None, [], "json", 1, True, 3.5):
            with self.subTest(value=value):
                self.assert_schema_error(value, "INVALID_TYPE", "$")

    def test_missing_and_unknown_fields_have_stable_paths(self):
        envelope = make_envelope()
        del envelope["candidate"]
        self.assert_schema_error(envelope, "MISSING_FIELD", "$.candidate")
        envelope = make_envelope()
        envelope["unexpected"] = True
        self.assert_schema_error(envelope, "UNSUPPORTED_FIELD", "$.unexpected")
        envelope = make_envelope()
        envelope["candidate"]["unexpected"] = True
        self.assert_schema_error(
            envelope, "UNSUPPORTED_FIELD", "candidate.unexpected"
        )

    def test_non_string_object_keys_are_rejected_without_sorting_type_errors(self):
        envelope = make_envelope()
        envelope[7] = "bad"
        self.assert_schema_error(envelope, "INVALID_TYPE", "$")

    def test_schema_version_is_required_exactly(self):
        for value, code in (("", "EMPTY_FIELD"), ("v2", "INVALID_FIELD_VALUE")):
            with self.subTest(value=value):
                envelope = make_envelope()
                envelope["schema_version"] = value
                self.assert_schema_error(envelope, code, "schema_version")

    def test_empty_oversized_and_malformed_delivery_ids_are_rejected(self):
        cases = (
            ("", "EMPTY_FIELD"),
            (" padded", "INVALID_FIELD_VALUE"),
            ("bad/slash", "INVALID_FIELD_VALUE"),
            ("x" * (replay.MAX_DELIVERY_ID_LENGTH + 1), "OVERSIZED_FIELD"),
        )
        for value, code in cases:
            with self.subTest(value=repr(value[:20])):
                self.assert_schema_error(make_envelope(value), code, "delivery_id")
        accepted = make_envelope("x" * replay.MAX_DELIVERY_ID_LENGTH)
        self.assertEqual(
            replay.validate_envelope(accepted)["delivery_id"], accepted["delivery_id"]
        )

    def test_candidate_text_empty_limit_and_oversize_boundaries(self):
        self.assert_schema_error(
            make_envelope(candidate=make_candidate(text="")),
            "EMPTY_FIELD",
            "candidate.text",
        )
        at_limit = make_candidate(text="x" * replay.MAX_CANDIDATE_TEXT_LENGTH)
        self.assertEqual(replay.validate_envelope(make_envelope(candidate=at_limit))[
            "candidate"
        ]["text"], at_limit["text"])
        oversized = make_candidate(text="x" * (replay.MAX_CANDIDATE_TEXT_LENGTH + 1))
        self.assert_schema_error(
            make_envelope(candidate=oversized), "OVERSIZED_FIELD", "candidate.text"
        )

    def test_empty_and_oversized_lineage_node_arrays(self):
        lineage = make_lineage()
        lineage["nodes"] = []
        lineage["supported_conclusions"] = []
        self.assert_schema_error(
            make_envelope(lineage=lineage), "EMPTY_FIELD", "lineage.nodes"
        )
        lineage["nodes"] = [premise(f"p{index}") for index in range(64)]
        normalized = replay.validate_envelope(make_envelope(lineage=lineage))
        self.assertEqual(len(normalized["lineage"]["nodes"]), 64)
        lineage["nodes"].append(premise("p64"))
        self.assert_schema_error(
            make_envelope(lineage=lineage), "OVERSIZED_FIELD", "lineage.nodes"
        )

    def test_evidence_cardinality_boundaries(self):
        at_limit = [evidence(f"doc-{index}") for index in range(128)]
        candidate = make_candidate(evidence=at_limit)
        normalized = replay.validate_envelope(make_envelope(candidate=candidate))
        self.assertEqual(len(normalized["candidate"]["evidence"]), 128)
        candidate["evidence"].append(evidence("doc-128"))
        self.assert_schema_error(
            make_envelope(candidate=candidate),
            "OVERSIZED_FIELD",
            "candidate.evidence",
        )

    def test_type_mismatches_are_not_coerced(self):
        cases = (
            ("delivery_id", 7, "delivery_id"),
            ("confidence", True, "candidate.confidence"),
            ("confidence", "0.95", "candidate.confidence"),
            ("evidence_coverage", None, "candidate.evidence_coverage"),
            ("evidence", {}, "candidate.evidence"),
        )
        for field, value, path in cases:
            with self.subTest(field=field, value=value):
                envelope = make_envelope()
                target = envelope if field == "delivery_id" else envelope["candidate"]
                target[field] = value
                self.assert_schema_error(envelope, "INVALID_TYPE", path)

    def test_boolean_fields_require_real_booleans(self):
        for field in ("critical", "contradicts", "supports_answer"):
            with self.subTest(field=field):
                candidate = make_candidate(evidence=[evidence(**{field: 1})])
                self.assert_schema_error(
                    make_envelope(candidate=candidate),
                    "INVALID_TYPE",
                    f"candidate.evidence[0].{field}",
                )

    def test_nonfinite_probabilities_and_out_of_range_values_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf, -0.01, 1.01):
            with self.subTest(value=value):
                candidate = make_candidate(confidence=value)
                self.assert_schema_error(
                    make_envelope(candidate=candidate),
                    "INVALID_FIELD_VALUE",
                    "candidate.confidence",
                )

    def test_nonfinite_and_oversized_lineage_values_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                lineage = make_lineage()
                lineage["nodes"][0]["value"] = value
                self.assert_schema_error(
                    make_envelope(lineage=lineage),
                    "INVALID_FIELD_VALUE",
                    "lineage.nodes[0].value",
                )
        lineage = make_lineage()
        lineage["nodes"][0]["value"] = 10 ** replay.MAX_NUMBER_DIGITS
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "OVERSIZED_FIELD",
            "lineage.nodes[0].value",
        )

    def test_duplicate_node_evidence_and_support_identities_are_rejected(self):
        lineage = make_lineage()
        lineage["nodes"][1]["id"] = "p2"
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "DUPLICATE_FIELD_VALUE",
            "lineage.nodes[1].id",
        )
        candidate = make_candidate(evidence=[evidence(), evidence()])
        self.assert_schema_error(
            make_envelope(candidate=candidate),
            "DUPLICATE_FIELD_VALUE",
            "candidate.evidence[1].source_id",
        )
        lineage = make_lineage()
        lineage["nodes"][2]["supports"] = ["p1", "p1"]
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "DUPLICATE_FIELD_VALUE",
            "lineage.nodes[2].supports",
        )

    def test_empty_and_oversized_support_arrays_are_rejected(self):
        for supports, code in (([], "EMPTY_FIELD"), (["p1"] * 9, "OVERSIZED_FIELD")):
            with self.subTest(size=len(supports)):
                lineage = make_lineage()
                lineage["nodes"][2]["supports"] = supports
                self.assert_schema_error(
                    make_envelope(lineage=lineage),
                    code,
                    "lineage.nodes[2].supports",
                )

    def test_unknown_support_and_inconsistent_conclusion_partitions_fail_closed(self):
        lineage = make_lineage()
        lineage["nodes"][2]["supports"] = ["missing"]
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "INVALID_FIELD_VALUE",
            "lineage.nodes[2].supports[0]",
        )
        lineage = make_lineage()
        lineage["supported_conclusions"] = []
        self.assert_schema_error(
            make_envelope(lineage=lineage), "INVALID_FIELD_VALUE", "lineage"
        )
        lineage = make_lineage()
        lineage["non_supported_conclusions"] = ["c1"]
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "DUPLICATE_FIELD_VALUE",
            "lineage.non_supported_conclusions",
        )

    def test_revoked_mask_and_digest_rules_cannot_be_bypassed(self):
        lineage = make_lineage()
        lineage["nodes"][0]["status"] = "REVOKED"
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "INVALID_FIELD_VALUE",
            "lineage.nodes[0].masked",
        )
        lineage = make_lineage()
        lineage["nodes"][0]["digest"] = "A" * 64
        self.assert_schema_error(
            make_envelope(lineage=lineage),
            "INVALID_FIELD_VALUE",
            "lineage.nodes[0].digest",
        )

    def test_lone_surrogate_is_a_deterministic_encoding_error(self):
        candidate = make_candidate(text="valid-looking but invalid scalar \ud800")
        self.assert_schema_error(
            make_envelope(candidate=candidate), "INVALID_ENCODING", "candidate.text"
        )

    def test_repeated_validation_returns_identical_error_records(self):
        envelope = make_envelope(candidate=make_candidate(confidence="high"))
        first = self.assert_schema_error(
            deepcopy(envelope), "INVALID_TYPE", "candidate.confidence"
        )
        second = self.assert_schema_error(
            deepcopy(envelope), "INVALID_TYPE", "candidate.confidence"
        )
        self.assertEqual(str(first), str(second))
        self.assertEqual((first.code, first.path), (second.code, second.path))


class ReplayLedgerTests(SchemaAssertions):
    def test_identical_replay_is_byte_identical_and_adds_no_record(self):
        guard = replay.ReplayGuard()
        envelope = make_envelope()
        first = guard.submit(envelope)
        snapshot = guard.records
        second = guard.submit(deepcopy(envelope))
        self.assertEqual(second.status, replay.REPLAYED)
        self.assertTrue(second.duplicate)
        self.assertFalse(second.should_emit)
        self.assertEqual(second.decision_bytes, first.decision_bytes)
        self.assertEqual(second.request_digest, first.request_digest)
        self.assertEqual(second.sequence, first.sequence)
        self.assertEqual(guard.records, snapshot)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.decision_count, 1)

    def test_changed_payload_is_conflict_not_merge_or_overwrite(self):
        guard = replay.ReplayGuard()
        original = make_envelope()
        first = guard.submit(original)
        changed = make_envelope(candidate=make_candidate(text="Different answer"))
        with self.assertRaises(replay.ReplayConflict) as caught:
            guard.submit(changed)
        self.assertEqual(caught.exception.code, "REPLAY_CONFLICT")
        self.assertEqual(caught.exception.delivery_id, "delivery-1")
        self.assertEqual(caught.exception.expected_digest, first.request_digest)
        self.assertNotEqual(caught.exception.actual_digest, first.request_digest)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.records[0].decision_bytes, first.decision_bytes)
        self.assertEqual(guard.submit(original).decision_bytes, first.decision_bytes)

    def test_changed_lineage_order_is_conflict_and_original_order_survives(self):
        guard = replay.ReplayGuard()
        guard.submit(make_envelope())
        reordered = make_lineage(("p1", "p2", "i1", "c1"))
        with self.assertRaises(replay.ReplayConflict):
            guard.submit(make_envelope(lineage=reordered))
        self.assertEqual(guard.records[0].node_order, ("p2", "p1", "i1", "c1"))

    def test_changed_confidence_conflicts_even_when_verdict_would_be_same(self):
        guard = replay.ReplayGuard()
        first = guard.submit(make_envelope())
        changed = make_candidate(confidence=0.94)
        with self.assertRaises(replay.ReplayConflict):
            guard.submit(make_envelope(candidate=changed))
        self.assertEqual(decision_dict(guard.submit(make_envelope()))[
            "abstention"
        ]["confidence"], decision_dict(first)["abstention"]["confidence"])

    def test_distinct_delivery_ids_have_independent_sequences(self):
        guard = replay.ReplayGuard()
        first = guard.deliver(make_envelope("delivery-1"))
        second = guard.deliver(make_envelope("delivery-2"))
        self.assertEqual((first.sequence, second.sequence), (0, 1))
        self.assertEqual(guard.record_count, 2)
        self.assertEqual(
            [record.delivery_id for record in guard.records],
            ["delivery-1", "delivery-2"],
        )

    def test_invalid_first_delivery_does_not_consume_identity_or_sequence(self):
        guard = replay.ReplayGuard()
        invalid = make_envelope(candidate=make_candidate(confidence=True))
        self.assert_schema_error(invalid, "INVALID_TYPE", "candidate.confidence")
        with self.assertRaises(replay.SchemaError):
            guard.submit(invalid)
        self.assertEqual(guard.record_count, 0)
        accepted = guard.submit(make_envelope())
        self.assertEqual(accepted.sequence, 0)
        self.assertTrue(accepted.should_emit)

    def test_malformed_duplicate_cannot_mutate_a_committed_record(self):
        guard = replay.ReplayGuard()
        first = guard.submit(make_envelope())
        malformed = make_envelope()
        malformed["lineage"]["nodes"] = []
        with self.assertRaises(replay.SchemaError):
            guard.submit(malformed)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.records[0].decision_bytes, first.decision_bytes)

    def test_abstention_is_counted_once_across_any_number_of_replays(self):
        guard = replay.ReplayGuard()
        envelope = make_envelope(candidate=make_candidate(confidence=0.1))
        first = guard.submit(envelope)
        self.assertEqual(decision_dict(first)["abstention"]["verdict"], rubric.ABSTAIN)
        for _ in range(5):
            self.assertFalse(guard.submit(deepcopy(envelope)).should_emit)
        self.assertEqual(guard.abstention_count, 1)
        self.assertEqual(guard.decision_count, 1)

    def test_records_and_results_are_immutable_and_request_repr_is_redacted(self):
        guard = replay.ReplayGuard()
        result = guard.submit(make_envelope())
        with self.assertRaises(FrozenInstanceError):
            result.status = replay.REPLAYED
        with self.assertRaises(FrozenInstanceError):
            guard.records[0].sequence = 9
        self.assertNotIn("Supported synthetic answer", repr(guard.records[0]))

    def test_capacity_does_not_block_replay_of_an_existing_record(self):
        guard = replay.ReplayGuard()
        with mock.patch.object(replay, "MAX_REPLAY_RECORDS", 1):
            first = guard.submit(make_envelope("one"))
            self.assertEqual(guard.submit(make_envelope("one")).decision_bytes,
                             first.decision_bytes)
            with self.assertRaises(replay.ReplayCapacityError) as caught:
                guard.submit(make_envelope("two"))
            self.assertEqual(caught.exception.code, "REPLAY_CAPACITY")
            self.assertEqual(guard.record_count, 1)


class CrashRecoveryTests(unittest.TestCase):
    def test_replay_after_crash_does_not_reemit_abstention_or_reorder_lineage(self):
        original = replay.ReplayGuard()
        envelope = make_envelope(candidate=make_candidate(confidence=0.1))
        committed = original.submit(envelope)
        committed_records = original.records

        # Simulated restart: only committed records survive; acknowledgement did not.
        recovered = replay.ReplayGuard.recover(committed_records)
        replayed = recovered.submit(deepcopy(envelope))
        self.assertEqual(replayed.status, replay.REPLAYED)
        self.assertFalse(replayed.should_emit)
        self.assertEqual(replayed.decision_bytes, committed.decision_bytes)
        self.assertEqual(recovered.abstention_count, 1)
        self.assertEqual(recovered.decision_count, 1)
        self.assertEqual(recovered.records[0].node_order, ("p2", "p1", "i1", "c1"))
        self.assertEqual(recovered.records, committed_records)

    def test_recovery_preserves_multiple_commit_sequences_and_new_sequence(self):
        original = replay.ReplayGuard()
        original.submit(make_envelope("one"))
        original.submit(
            make_envelope(
                "two",
                lineage=make_lineage(("p1", "p2", "i1", "c1")),
                candidate=make_candidate(confidence=0.1),
            )
        )
        recovered = replay.ReplayGuard.recover(original.records)
        self.assertEqual(recovered.records, original.records)
        third = recovered.submit(make_envelope("three"))
        self.assertEqual(third.sequence, 2)
        self.assertEqual(recovered.record_count, 3)

    def test_recovered_ledger_still_rejects_changed_duplicate_payload(self):
        original = replay.ReplayGuard()
        committed = original.submit(make_envelope())
        recovered = replay.ReplayGuard.recover(original.records)
        with self.assertRaises(replay.ReplayConflict) as caught:
            recovered.submit(make_envelope(candidate=make_candidate(confidence=0.1)))
        self.assertEqual(caught.exception.expected_digest, committed.request_digest)
        self.assertEqual(recovered.record_count, 1)

    def test_tampered_decision_is_rejected_during_recovery(self):
        guard = replay.ReplayGuard()
        guard.submit(make_envelope())
        tampered = replace(guard.records[0], decision_bytes=b"{}")
        with self.assertRaises(replay.ReplayRecoveryError) as caught:
            replay.ReplayGuard.recover((tampered,))
        self.assertEqual(caught.exception.path, "records[0]")

    def test_tampered_request_is_rejected_during_recovery(self):
        guard = replay.ReplayGuard()
        guard.submit(make_envelope())
        changed_request = replay.canonicalize_envelope(
            make_envelope(candidate=make_candidate(confidence=0.1))
        )
        tampered = replace(guard.records[0], request_bytes=changed_request)
        with self.assertRaises(replay.ReplayRecoveryError):
            replay.ReplayGuard.recover((tampered,))

    def test_noncontiguous_or_duplicate_records_are_rejected(self):
        guard = replay.ReplayGuard()
        guard.submit(make_envelope("one"))
        guard.submit(make_envelope("two"))
        wrong_sequence = replace(guard.records[1], sequence=4)
        with self.assertRaises(replay.ReplayRecoveryError):
            replay.ReplayGuard.recover((guard.records[0], wrong_sequence))
        with self.assertRaises(replay.ReplayRecoveryError):
            replay.ReplayGuard.recover((guard.records[0], guard.records[0]))

    def test_recovery_input_types_are_strict(self):
        with self.assertRaises(TypeError):
            replay.ReplayGuard.recover(record for record in ())
        with self.assertRaises(TypeError):
            replay.ReplayGuard.recover(({},))


if __name__ == "__main__":
    unittest.main(verbosity=2)
