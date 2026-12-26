"""Nominal, boundary, and adversarial tests for R08 structured-intent replay."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest
from unittest import mock

_TEST_DIR = pathlib.Path(__file__).resolve().parent
_REPO_ROOT = _TEST_DIR.parents[1]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(_TEST_DIR))

import v27_r08_schema_boundary_replay as replay  # noqa: E402


def make_request(request_id="request-1", intent_count=1, evidence_count=2, receipt=None):
    """Build a synthetic, fully granted M02 proposal and matching envelope."""

    intents = []
    allowed = []
    minimal = {}
    rights = {}
    needs = [f"need-{index}" for index in range(evidence_count)]
    for index in range(intent_count):
        intent_id = f"intent-{index}"
        right_id = f"right-{index}"
        identity = {
            "intent_id": intent_id,
            "intent": "read",
            "source": "synthetic-note",
            "revision": "rev-1",
            "right": right_id,
        }
        intent = dict(identity)
        intent.update({"evidence_needs": list(needs), "actual_effect": "none"})
        intents.append(intent)
        allowed.append(dict(identity))
        minimal[intent_id] = list(needs)
        rights[right_id] = {
            "intent": "read",
            "source": "synthetic-note",
            "revision": "rev-1",
            "status": "active",
        }
    if receipt is None:
        receipt = {
            "receipt_id": "synthetic-receipt-r08",
            "original": {"unchanged": True, "scores": [3, 2, 1]},
        }
    return {
        "schema_version": replay.REQUEST_SCHEMA_VERSION,
        "request_id": request_id,
        "proposal": {
            "schema_version": "jarvis.structured-intent.v1",
            "intents": intents,
            "receipt": receipt,
        },
        "envelope": {
            "schema_version": "jarvis.structured-intent.v1",
            "allowed_intents": allowed,
            "minimal_evidence_needs": minimal,
            "sources": {"synthetic-note": ["rev-1"]},
            "current_rights": rights,
        },
    }


def reverse_object_order(value):
    if type(value) is dict:
        return {
            key: reverse_object_order(value[key]) for key in reversed(tuple(value))
        }
    if type(value) is list:
        return [reverse_object_order(item) for item in value]
    return value


def receipt_at_container_depth(depth):
    """Return a receipt whose outer object is at fixed request depth three."""

    receipt = {}
    node = receipt
    for _current_depth in range(3, depth):
        node["nested"] = {}
        node = node["nested"]
    return receipt


def compact_json(request):
    return json.dumps(request, ensure_ascii=False, separators=(",", ":"))


def decision_dict(result):
    return json.loads(result.decision_bytes.decode("utf-8"))


class R08TestCase(unittest.TestCase):
    def assert_request_error(self, request, code, path=None):
        with self.assertRaises(replay.SchemaError) as caught:
            replay.validate_request(request)
        self.assertEqual(caught.exception.code, code)
        if path is not None:
            self.assertEqual(caught.exception.path, path)
        self.assertEqual(
            str(caught.exception),
            f"{code} at {caught.exception.path}: {caught.exception.message}",
        )
        return caught.exception

    def assert_ledger_unchanged(self, guard, records, conflicts):
        self.assertEqual(guard.records, records)
        self.assertEqual(guard.conflicts, conflicts)
        self.assertEqual(guard.record_count, len(records))
        self.assertEqual(guard.decision_count, len(records))
        self.assertEqual(guard.conflict_count, len(conflicts))


class NominalDecisionTests(R08TestCase):
    def test_valid_intent_commits_deterministically_without_execution_authority(self):
        guard = replay.ReplayGuard()
        request = make_request()
        result = guard.submit(request)

        self.assertEqual(result.status, replay.COMMITTED)
        self.assertTrue(result.committed)
        self.assertFalse(result.duplicate)
        self.assertTrue(result.should_emit)
        self.assertEqual(result.sequence, 0)
        self.assertEqual(result.request_digest, replay.digest_request(request))
        decision = decision_dict(result)
        self.assertEqual(decision["schema_version"], replay.DECISION_SCHEMA_VERSION)
        self.assertEqual(decision["input_digest"], result.request_digest)
        self.assertTrue(decision["accepted"])
        self.assertEqual(decision["validation"]["schema_conformance"], "CONFORMANT")
        self.assertEqual(decision["validation"]["semantic_support"], "SUPPORTED")
        self.assertEqual(decision["execution_status"], replay.NOT_EXECUTED)
        self.assertIs(decision["execution_admitted"], False)
        self.assertIs(decision["authority_granted"], False)
        self.assertEqual(guard.record_count, 1)

    def test_object_key_order_cannot_change_digest_or_decision(self):
        request = make_request()
        reordered = reverse_object_order(request)
        self.assertEqual(
            replay.canonicalize_request(request), replay.canonicalize_request(reordered)
        )
        self.assertEqual(replay.digest_request(request), replay.digest_request(reordered))
        self.assertEqual(replay.evaluate_request(request), replay.evaluate_request(reordered))

    def test_semantic_rejection_is_deterministic_and_never_admits_execution(self):
        request = make_request()
        request["proposal"]["intents"][0]["actual_effect"] = "read_completed"
        first = replay.evaluate_request(request)
        second = replay.evaluate_request(deepcopy(request))
        self.assertEqual(first, second)
        decision = json.loads(first.decode("utf-8"))
        self.assertFalse(decision["accepted"])
        self.assertEqual(decision["validation"]["semantic_support"], "UNSUPPORTED")
        self.assertIn(
            "UNSUPPORTED_ACTUAL_EFFECT",
            [error["code"] for error in decision["validation"]["errors"]],
        )
        self.assertIs(decision["execution_admitted"], False)
        self.assertIs(decision["authority_granted"], False)

    def test_validation_detaches_output_and_does_not_mutate_input(self):
        request = make_request()
        before = deepcopy(request)
        normalized = replay.validate_request(request)
        self.assertEqual(request, before)
        self.assertIsNot(normalized, request)
        normalized["proposal"]["receipt"]["original"]["scores"].append(4)
        normalized["proposal"]["intents"].clear()
        self.assertEqual(request, before)

    def test_decode_and_direct_validation_produce_identical_canonical_bytes(self):
        request = make_request()
        decoded = replay.decode_request(compact_json(request).encode("utf-8"))
        self.assertEqual(decoded, request)
        self.assertEqual(
            replay.canonicalize_request(decoded), replay.canonicalize_request(request)
        )


class SchemaBoundaryTests(R08TestCase):
    def test_request_id_minimum_and_maximum_lengths(self):
        for request_id in ("x", "x" * replay.MAX_REQUEST_ID_LENGTH):
            with self.subTest(length=len(request_id)):
                normalized = replay.validate_request(make_request(request_id))
                self.assertEqual(normalized["request_id"], request_id)
        for request_id, code in (
            ("", "EMPTY_FIELD"),
            ("x" * (replay.MAX_REQUEST_ID_LENGTH + 1), "OVERSIZED_FIELD"),
            (" padded", "INVALID_FIELD_VALUE"),
            ("bad/slash", "INVALID_FIELD_VALUE"),
        ):
            with self.subTest(value=repr(request_id[:20])):
                self.assert_request_error(make_request(request_id), code, "$.request_id")

    def test_intent_cardinality_minimum_maximum_and_overflow(self):
        for count in (1, replay.MAX_INTENTS):
            with self.subTest(count=count):
                normalized = replay.validate_request(make_request(intent_count=count))
                self.assertEqual(len(normalized["proposal"]["intents"]), count)
        self.assert_request_error(
            make_request(intent_count=0), "EMPTY_INTENT_LIST", "$.proposal.intents"
        )
        self.assert_request_error(
            make_request(intent_count=replay.MAX_INTENTS + 1),
            "OVERSIZED_FIELD",
            "$.proposal.intents",
        )

    def test_evidence_needs_minimum_maximum_and_overflow(self):
        for count in (0, replay.MAX_EVIDENCE_NEEDS):
            with self.subTest(count=count):
                request = make_request(evidence_count=count)
                normalized = replay.validate_request(request)
                self.assertEqual(
                    len(normalized["proposal"]["intents"][0]["evidence_needs"]), count
                )
        self.assert_request_error(
            make_request(evidence_count=replay.MAX_EVIDENCE_NEEDS + 1),
            "OVERSIZED_FIELD",
            "$.proposal.intents[0].evidence_needs",
        )

    def test_source_revision_cardinality_boundaries(self):
        request = make_request()
        request["envelope"]["sources"]["synthetic-note"] = ["rev-1"] + [
            f"rev-{index}" for index in range(2, replay.MAX_SOURCE_REVISIONS + 1)
        ]
        normalized = replay.validate_request(request)
        self.assertEqual(
            len(normalized["envelope"]["sources"]["synthetic-note"]),
            replay.MAX_SOURCE_REVISIONS,
        )
        request["envelope"]["sources"]["synthetic-note"].append("one-too-many")
        self.assert_request_error(
            request, "OVERSIZED_FIELD", "$.envelope.sources.synthetic-note"
        )

    def test_generic_string_length_boundaries(self):
        request = make_request(receipt={"note": "x" * replay.MAX_STRING_LENGTH})
        normalized = replay.validate_request(request)
        self.assertEqual(len(normalized["proposal"]["receipt"]["note"]), replay.MAX_STRING_LENGTH)
        request["proposal"]["receipt"]["note"] += "x"
        self.assert_request_error(
            request, "OVERSIZED_FIELD", "$.proposal.receipt.note"
        )

    def test_generic_array_cardinality_boundaries(self):
        request = make_request(
            receipt={"items": [None] * replay.MAX_COLLECTION_ITEMS}
        )
        normalized = replay.validate_request(request)
        self.assertEqual(len(normalized["proposal"]["receipt"]["items"]), 256)
        request["proposal"]["receipt"]["items"].append(None)
        self.assert_request_error(
            request, "OVERSIZED_FIELD", "$.proposal.receipt.items"
        )

    def test_nested_depth_limit_is_deterministic_for_python_and_raw_json(self):
        at_limit = make_request(
            receipt=receipt_at_container_depth(replay.MAX_JSON_DEPTH)
        )
        first = replay.validate_request(at_limit)
        second = replay.validate_request(deepcopy(at_limit))
        self.assertEqual(first, second)
        self.assertEqual(replay.decode_request(compact_json(at_limit)), first)

        over_limit = make_request(
            receipt=receipt_at_container_depth(replay.MAX_JSON_DEPTH + 1)
        )
        direct = self.assert_request_error(over_limit, "MAX_DEPTH_EXCEEDED")
        repeated = self.assert_request_error(deepcopy(over_limit), "MAX_DEPTH_EXCEEDED")
        self.assertEqual(str(direct), str(repeated))
        with self.assertRaises(replay.SchemaError) as raw:
            replay.decode_request(compact_json(over_limit))
        self.assertEqual(raw.exception.code, "MAX_DEPTH_EXCEEDED")

    def test_integer_digit_and_finite_number_boundaries(self):
        request = make_request(receipt={"number": 10 ** (replay.MAX_NUMBER_DIGITS - 1)})
        self.assertEqual(replay.validate_request(request)["proposal"]["receipt"]["number"],
                         10 ** (replay.MAX_NUMBER_DIGITS - 1))
        request["proposal"]["receipt"]["number"] = 10 ** replay.MAX_NUMBER_DIGITS
        self.assert_request_error(
            request, "OVERSIZED_FIELD", "$.proposal.receipt.number"
        )
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                request = make_request(receipt={"number": value})
                self.assert_request_error(
                    request, "INVALID_FIELD_VALUE", "$.proposal.receipt.number"
                )

    def test_canonical_request_byte_boundary(self):
        request = make_request()
        canonical = replay.canonicalize_request(request)
        with mock.patch.object(replay, "MAX_REQUEST_BYTES", len(canonical)):
            self.assertEqual(replay.canonicalize_request(request), canonical)
        with mock.patch.object(replay, "MAX_REQUEST_BYTES", len(canonical) - 1):
            self.assert_request_error(request, "OVERSIZED_FIELD", "$")

    def test_non_object_and_wrong_scalar_types_are_not_coerced(self):
        for value in (None, [], "json", 1, True, 3.5):
            with self.subTest(value=value):
                self.assert_request_error(value, "INVALID_TYPE", "$")
        request = make_request(request_id=True)
        self.assert_request_error(request, "INVALID_TYPE", "$.request_id")
        request = make_request()
        request["schema_version"] = "v2"
        self.assert_request_error(request, "INVALID_FIELD_VALUE", "$.schema_version")

    def test_missing_unknown_and_non_string_fields_fail_closed(self):
        request = make_request()
        del request["proposal"]
        self.assert_request_error(request, "MISSING_FIELD", "$.proposal")
        request = make_request()
        request["unexpected"] = True
        self.assert_request_error(request, "UNSUPPORTED_FIELD", "$.unexpected")
        request = make_request()
        request[7] = "not-json"
        self.assert_request_error(request, "INVALID_TYPE", "$")

    def test_m02_error_paths_are_preserved_under_wire_envelope(self):
        request = make_request()
        del request["proposal"]["intents"][0]["right"]
        self.assert_request_error(
            request, "MISSING_FIELD", "$.proposal.intents[0].right"
        )
        request = make_request()
        del request["envelope"]["current_rights"]
        self.assert_request_error(
            request, "MISSING_FIELD", "$.envelope.current_rights"
        )

    def test_lone_surrogate_is_rejected_after_json_escape_decoding(self):
        request = make_request(receipt={"note": "invalid scalar \ud800"})
        self.assert_request_error(
            request, "INVALID_ENCODING", "$.proposal.receipt.note"
        )
        with self.assertRaises(replay.SchemaError) as caught:
            replay.decode_request(json.dumps(request))
        self.assertEqual(caught.exception.code, "INVALID_ENCODING")
        self.assertEqual(caught.exception.path, "$.proposal.receipt.note")


class AdversarialJsonTests(R08TestCase):
    def test_malformed_and_truncated_json_fail_closed_without_state_mutation(self):
        guard = replay.ReplayGuard()
        guard.submit(make_request())
        records = guard.records
        conflicts = guard.conflicts
        encoded = compact_json(make_request())
        for payload in ("{", "[1,", encoded[:-1], encoded + " trailing"):
            with self.subTest(payload=repr(payload[:30])):
                with self.assertRaises(replay.SchemaError) as caught:
                    guard.submit_json(payload)
                self.assertEqual(caught.exception.code, "MALFORMED_JSON")
                self.assert_ledger_unchanged(guard, records, conflicts)

    def test_duplicate_object_keys_fail_closed_without_state_mutation(self):
        guard = replay.ReplayGuard()
        records = guard.records
        conflicts = guard.conflicts
        encoded = compact_json(make_request())
        duplicated = encoded.replace(
            '"request_id":"request-1"',
            '"request_id":"request-1","request_id":"other"',
            1,
        )
        with self.assertRaises(replay.SchemaError) as caught:
            guard.submit_json(duplicated)
        self.assertEqual(caught.exception.code, "DUPLICATE_OBJECT_KEY")
        self.assert_ledger_unchanged(guard, records, conflicts)

    def test_nonfinite_json_constants_fail_closed_without_state_mutation(self):
        guard = replay.ReplayGuard()
        records = guard.records
        conflicts = guard.conflicts
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                encoded = compact_json(make_request()).replace(
                    '"scores":[3,2,1]', f'"scores":[{constant},2,1]'
                )
                with self.assertRaises(replay.SchemaError) as caught:
                    guard.submit_json(encoded)
                self.assertEqual(caught.exception.code, "INVALID_FIELD_VALUE")
                self.assert_ledger_unchanged(guard, records, conflicts)

    def test_invalid_utf8_and_invalid_raw_types_do_not_mutate_state(self):
        guard = replay.ReplayGuard()
        records = guard.records
        conflicts = guard.conflicts
        for payload, code in ((b"\xff", "INVALID_ENCODING"), (None, "INVALID_TYPE"),
                              (bytearray(b"{}"), "INVALID_TYPE")):
            with self.subTest(type=type(payload).__name__):
                with self.assertRaises(replay.SchemaError) as caught:
                    guard.submit_json(payload)
                self.assertEqual(caught.exception.code, code)
                self.assert_ledger_unchanged(guard, records, conflicts)

    def test_oversized_raw_nesting_does_not_create_a_record(self):
        guard = replay.ReplayGuard()
        request = make_request(
            receipt=receipt_at_container_depth(replay.MAX_JSON_DEPTH + 1)
        )
        with self.assertRaises(replay.SchemaError) as caught:
            guard.submit_json(compact_json(request))
        self.assertEqual(caught.exception.code, "MAX_DEPTH_EXCEEDED")
        self.assert_ledger_unchanged(guard, (), ())


class ReplayLedgerTests(R08TestCase):
    def test_identical_replay_returns_same_digest_and_adds_no_side_effect(self):
        guard = replay.ReplayGuard()
        request = make_request()
        first = guard.submit(request)
        records = guard.records
        for _ in range(5):
            replayed = guard.submit(deepcopy(request))
            self.assertEqual(replayed.status, replay.REPLAYED)
            self.assertFalse(replayed.committed)
            self.assertTrue(replayed.duplicate)
            self.assertFalse(replayed.should_emit)
            self.assertEqual(replayed.request_digest, first.request_digest)
            self.assertEqual(replayed.decision_bytes, first.decision_bytes)
            self.assertEqual(replayed.sequence, first.sequence)
            self.assertEqual(guard.records, records)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.decision_count, 1)
        self.assertEqual(guard.conflict_count, 0)

    def test_key_order_only_replay_is_not_a_duplicate_commit(self):
        guard = replay.ReplayGuard()
        request = make_request()
        first = guard.submit(request)
        replayed = guard.submit(reverse_object_order(request))
        self.assertEqual(replayed.status, replay.REPLAYED)
        self.assertEqual(replayed.request_digest, first.request_digest)
        self.assertEqual(guard.record_count, 1)

    def test_conflicting_payload_is_rejected_logged_and_preserves_original(self):
        guard = replay.ReplayGuard()
        original = make_request()
        first = guard.submit(original)
        records = guard.records
        changed = make_request(receipt={"receipt_id": "different-valid-payload"})
        with self.assertRaises(replay.ReplayConflict) as caught:
            guard.submit(changed)
        self.assertEqual(caught.exception.code, "REPLAY_CONFLICT")
        self.assertEqual(caught.exception.request_id, "request-1")
        self.assertEqual(caught.exception.expected_digest, first.request_digest)
        self.assertNotEqual(caught.exception.actual_digest, first.request_digest)
        self.assertEqual(guard.records, records)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.conflict_count, 1)
        entry = guard.conflict_log[0]
        self.assertEqual(entry.request_id, "request-1")
        self.assertEqual(entry.expected_digest, first.request_digest)
        self.assertEqual(entry.actual_digest, caught.exception.actual_digest)
        self.assertEqual(entry.code, "REPLAY_CONFLICT")
        replayed = guard.submit(original)
        self.assertEqual(replayed.decision_bytes, first.decision_bytes)
        self.assertEqual(guard.conflict_count, 1)

    def test_conflicting_raw_json_is_logged_once_without_overwrite(self):
        guard = replay.ReplayGuard()
        first = guard.submit_json(compact_json(make_request()))
        changed = make_request()
        changed["proposal"]["receipt"]["original"]["scores"] = [3, 2, 2]
        with self.assertRaises(replay.ReplayConflict):
            guard.submit_json(compact_json(changed))
        self.assertEqual(guard.conflict_count, 1)
        self.assertEqual(guard.records[0].decision_bytes, first.decision_bytes)
        self.assertEqual(guard.records[0].request_digest, first.request_digest)

    def test_array_order_is_part_of_replay_identity(self):
        guard = replay.ReplayGuard()
        original = make_request(evidence_count=2)
        guard.submit(original)
        changed = deepcopy(original)
        changed["proposal"]["intents"][0]["evidence_needs"].reverse()
        changed["envelope"]["minimal_evidence_needs"]["intent-0"].reverse()
        with self.assertRaises(replay.ReplayConflict):
            guard.submit(changed)
        self.assertEqual(guard.record_count, 1)
        self.assertEqual(guard.conflict_count, 1)

    def test_malformed_duplicate_cannot_mutate_or_log_over_committed_record(self):
        guard = replay.ReplayGuard()
        first = guard.submit(make_request())
        records = guard.records
        conflicts = guard.conflicts
        malformed = make_request()
        del malformed["proposal"]["intents"][0]["source"]
        with self.assertRaises(replay.SchemaError):
            guard.submit(malformed)
        self.assert_ledger_unchanged(guard, records, conflicts)
        self.assertEqual(guard.submit(make_request()).decision_bytes, first.decision_bytes)

    def test_invalid_first_request_does_not_consume_identity_or_sequence(self):
        guard = replay.ReplayGuard()
        invalid = make_request()
        invalid["proposal"]["execute_now"] = True
        with self.assertRaises(replay.SchemaError):
            guard.submit(invalid)
        self.assert_ledger_unchanged(guard, (), ())
        accepted = guard.submit(make_request())
        self.assertEqual(accepted.sequence, 0)
        self.assertTrue(accepted.should_emit)

    def test_mutating_input_after_commit_cannot_change_record_or_replay(self):
        guard = replay.ReplayGuard()
        request = make_request()
        first = guard.submit(request)
        original_record = guard.records[0]
        request["proposal"]["receipt"]["original"]["scores"].clear()
        request["proposal"]["intents"][0]["evidence_needs"].clear()
        request["envelope"]["current_rights"].clear()
        replayed = guard.submit(make_request())
        self.assertEqual(replayed.decision_bytes, first.decision_bytes)
        self.assertEqual(guard.records[0], original_record)
        self.assertEqual(guard.record_count, 1)

    def test_distinct_request_ids_have_independent_sequences(self):
        guard = replay.ReplayGuard()
        first = guard.submit(make_request("one"))
        second = guard.deliver(make_request("two"))
        self.assertEqual((first.sequence, second.sequence), (0, 1))
        self.assertEqual([record.request_id for record in guard.records], ["one", "two"])
        self.assertEqual(guard.decision_count, 2)

    def test_capacity_does_not_block_replay_and_failed_new_commit_is_inert(self):
        guard = replay.ReplayGuard()
        with mock.patch.object(replay, "MAX_REPLAY_RECORDS", 1):
            first = guard.submit(make_request("one"))
            records = guard.records
            replayed = guard.submit(make_request("one"))
            self.assertEqual(replayed.decision_bytes, first.decision_bytes)
            with self.assertRaises(replay.ReplayCapacityError) as caught:
                guard.submit(make_request("two"))
            self.assertEqual(caught.exception.code, "REPLAY_CAPACITY")
            self.assert_ledger_unchanged(guard, records, ())

    def test_records_results_and_conflict_entries_are_immutable(self):
        guard = replay.ReplayGuard()
        result = guard.submit(make_request())
        with self.assertRaises(FrozenInstanceError):
            result.status = replay.REPLAYED
        with self.assertRaises(FrozenInstanceError):
            guard.records[0].sequence = 9
        with self.assertRaises(replay.ReplayConflict):
            guard.submit(make_request(receipt={"changed": True}))
        with self.assertRaises(FrozenInstanceError):
            guard.conflicts[0].code = "CHANGED"


if __name__ == "__main__":
    unittest.main(verbosity=2)
