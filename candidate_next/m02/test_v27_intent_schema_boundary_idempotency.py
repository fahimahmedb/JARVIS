"""Deterministic synthetic tests for the V27 intent ingestion guard.

Fixtures are new synthetic data in the B125 shape; they are not an M06
holdout, an answer key, or product evidence.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from structured_intent_schema import SCHEMA_VERSION
from v27_intent_schema_boundary_idempotency import (
    CODE_IDEMPOTENCY_CONFLICT,
    CODE_INVALID_KEY,
    CODE_INVALID_OBJECT_KEY,
    CODE_INVALID_VALUE_TYPE,
    CODE_NOT_FINITE,
    CODE_STRING_TOO_LONG,
    CODE_TOO_DEEP,
    CODE_TOO_MANY_DIGITS,
    CODE_TOO_MANY_ITEMS,
    CODE_TOO_MANY_NODES,
    MAX_DEPTH,
    MAX_DICT_ITEMS,
    MAX_IDEMPOTENCY_KEY_LENGTH,
    MAX_INTEGER_DIGITS,
    MAX_LIST_ITEMS,
    MAX_STRING_LENGTH,
    STATUS_ACCEPTED,
    STATUS_REJECTED,
    STATUS_REPLAYED,
    IntentIngestionGuard,
)


def nested_chain(levels, leaf="leaf"):
    """Build ``levels`` nested single-key dicts wrapping ``leaf``."""

    value = leaf
    for _ in range(levels):
        value = {"chain": value}
    return value


_USE_DEFAULT = object()


class IntentSchemaBoundaryIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.intent = {
            "intent_id": "read-synthetic-note",
            "intent": "read",
            "source": "synthetic-note",
            "revision": "rev-1",
            "right": "right-read-synthetic-note",
            "evidence_needs": ["source_content", "source_revision"],
            "actual_effect": "none",
        }
        self.proposal = {
            "schema_version": SCHEMA_VERSION,
            "intents": [copy.deepcopy(self.intent)],
            "receipt": {"receipt_id": "synthetic-receipt-v27", "scores": [3, 2, 1]},
        }
        self.envelope = {
            "schema_version": SCHEMA_VERSION,
            "allowed_intents": [
                {
                    "intent_id": "read-synthetic-note",
                    "intent": "read",
                    "source": "synthetic-note",
                    "revision": "rev-1",
                    "right": "right-read-synthetic-note",
                }
            ],
            "minimal_evidence_needs": {
                "read-synthetic-note": ["source_content", "source_revision"]
            },
            "sources": {"synthetic-note": ["rev-1"]},
            "current_rights": {
                "right-read-synthetic-note": {
                    "intent": "read",
                    "source": "synthetic-note",
                    "revision": "rev-1",
                    "status": "active",
                }
            },
        }
        self.guard = IntentIngestionGuard()
        self.key = "ingest-0001"

    def ingest(self, key=_USE_DEFAULT, proposal=_USE_DEFAULT, envelope=_USE_DEFAULT):
        return self.guard.ingest(
            self.key if key is _USE_DEFAULT else key,
            copy.deepcopy(self.proposal) if proposal is _USE_DEFAULT else proposal,
            copy.deepcopy(self.envelope) if envelope is _USE_DEFAULT else envelope,
        )

    def assert_clean_rejection(self, result, code):
        self.assertEqual(result.status, STATUS_REJECTED)
        self.assertFalse(result.accepted)
        self.assertIn(code, result.error_codes, result.as_dict())
        self.assertEqual(self.guard.committed_count, 0)
        self.assertEqual(self.guard.effects, ())
        self.assertEqual(result.effect_count, 0)

    # ------------------------------------------------------------------ nominal

    def test_valid_ingestion_is_accepted_once_with_exactly_one_effect(self):
        first = self.ingest()

        self.assertEqual(first.status, STATUS_ACCEPTED)
        self.assertTrue(first.accepted)
        self.assertEqual(first.errors, ())
        self.assertIsNotNone(first.payload_digest)
        self.assertEqual(first.effect_count, 1)
        self.assertEqual(self.guard.committed_count, 1)
        self.assertEqual(self.guard.effects, (first.payload_digest,))
        self.assertEqual(first.validation["schema_conformance"], "CONFORMANT")
        self.assertEqual(first.validation["semantic_support"], "SUPPORTED")
        self.assertEqual(first.execution_status, "NOT_EXECUTED")
        self.assertFalse(first.execution_admitted)

    def test_identical_replay_returns_stored_result_without_duplicate_effect(self):
        first = self.ingest()

        replay = self.ingest()

        self.assertEqual(replay.status, STATUS_REPLAYED)
        self.assertTrue(replay.accepted)
        self.assertEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(replay.validation, first.validation)
        self.assertEqual(replay.errors, ())
        self.assertEqual(replay.effect_count, 1)
        self.assertEqual(self.guard.committed_count, 1)
        self.assertEqual(self.guard.effects, (first.payload_digest,))

    def test_many_identical_replays_never_duplicate_the_side_effect(self):
        first = self.ingest()

        for _ in range(5):
            replay = self.ingest()
            self.assertEqual(replay.status, STATUS_REPLAYED)

        self.assertEqual(self.guard.committed_count, 1)
        self.assertEqual(self.guard.effects, (first.payload_digest,))

    def test_equal_payload_with_different_key_insertion_order_replays_identically(self):
        first = self.ingest()

        reordered = {}
        for name in ("receipt", "intents", "schema_version"):
            reordered[name] = copy.deepcopy(self.proposal[name])
        replay = self.ingest(proposal=reordered)

        self.assertEqual(replay.status, STATUS_REPLAYED)
        self.assertEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(self.guard.effects, (first.payload_digest,))

    def test_inputs_are_never_mutated_by_acceptance_or_rejection(self):
        proposal_before = copy.deepcopy(self.proposal)
        envelope_before = copy.deepcopy(self.envelope)

        self.guard.ingest("ingest-0001", proposal_before, envelope_before)
        self.assertEqual(proposal_before, self.proposal)
        self.assertEqual(envelope_before, self.envelope)

        bad = copy.deepcopy(self.proposal)
        bad["intents"][0]["evidence_needs"] = "not-a-list"
        bad_before = copy.deepcopy(bad)
        self.guard.ingest("ingest-0002", bad, copy.deepcopy(self.envelope))

        self.assertEqual(bad, bad_before)
        self.assertEqual(self.guard.committed_count, 1)

    def test_returned_and_stored_records_are_detached_copies(self):
        first = self.ingest()
        untouched_validation = copy.deepcopy(first.validation)

        first.validation["errors"].append({"tamper": True})
        record = self.guard.record_for(self.key)
        record["digest"] = "tampered"

        replay = self.ingest()
        self.assertEqual(replay.validation, untouched_validation)
        self.assertEqual(
            self.guard.record_for(self.key)["digest"], first.payload_digest
        )
        self.assertEqual(self.guard.effects, (first.payload_digest,))

    # -------------------------------------------------------------- boundaries

    def test_idempotency_key_at_max_length_is_accepted(self):
        key = "k" + "x" * (MAX_IDEMPOTENCY_KEY_LENGTH - 1)

        result = self.ingest(key=key)

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_idempotency_key_one_past_max_length_is_rejected(self):
        key = "k" + "x" * MAX_IDEMPOTENCY_KEY_LENGTH

        result = self.ingest(key=key)

        self.assert_clean_rejection(result, CODE_INVALID_KEY)

    def test_malformed_idempotency_keys_are_rejected_without_state_change(self):
        for key in ("", " lead", "trail ", "-lead", "a b", "a/b", None, 7, True):
            with self.subTest(key=key):
                result = self.ingest(key=key)
                self.assertEqual(result.status, STATUS_REJECTED)
                self.assertIn(CODE_INVALID_KEY, result.error_codes)
        self.assertEqual(self.guard.committed_count, 0)
        self.assertEqual(self.guard.effects, ())

    def test_string_at_max_length_is_accepted(self):
        self.proposal["receipt"]["tag"] = "a" * MAX_STRING_LENGTH

        result = self.ingest()

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_string_one_past_max_length_is_rejected_deterministically(self):
        self.proposal["receipt"]["tag"] = "a" * (MAX_STRING_LENGTH + 1)

        first = self.ingest()
        second = self.ingest()

        self.assert_clean_rejection(first, CODE_STRING_TOO_LONG)
        self.assertEqual(second.error_codes, first.error_codes)
        self.assertEqual(
            [error.path for error in second.errors],
            [error.path for error in first.errors],
        )

    def test_nesting_at_max_depth_is_accepted(self):
        # Root proposal sits at depth 1, its receipt at 2; the deepest leaf of
        # a five-dict chain lands exactly at MAX_DEPTH.
        self.proposal["receipt"]["chain"] = nested_chain(MAX_DEPTH - 3)

        result = self.ingest()

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_nesting_one_past_max_depth_is_rejected(self):
        self.proposal["receipt"]["chain"] = nested_chain(MAX_DEPTH - 2)

        result = self.ingest()

        self.assert_clean_rejection(result, CODE_TOO_DEEP)

    def test_list_at_max_items_is_accepted(self):
        self.proposal["receipt"]["scores"] = list(range(MAX_LIST_ITEMS))

        result = self.ingest()

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_list_one_past_max_items_is_rejected(self):
        self.proposal["receipt"]["scores"] = list(range(MAX_LIST_ITEMS + 1))

        result = self.ingest()

        self.assert_clean_rejection(result, CODE_TOO_MANY_ITEMS)

    def test_object_at_max_items_is_accepted(self):
        self.proposal["receipt"] = {f"k{index}": index for index in range(MAX_DICT_ITEMS)}

        result = self.ingest()

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_integer_at_max_digits_is_accepted(self):
        self.proposal["receipt"]["big"] = -(10 ** (MAX_INTEGER_DIGITS - 1))

        result = self.ingest()

        self.assertEqual(result.status, STATUS_ACCEPTED)

    def test_integer_one_past_max_digits_is_rejected(self):
        self.proposal["receipt"]["big"] = 10**MAX_INTEGER_DIGITS

        result = self.ingest()

        self.assert_clean_rejection(result, CODE_TOO_MANY_DIGITS)

    def test_total_node_budget_is_enforced(self):
        # 1 + 64 + 64*64 nodes crosses the cap while every local limit passes.
        self.proposal["receipt"]["grid"] = [
            list(range(MAX_LIST_ITEMS)) for _ in range(MAX_LIST_ITEMS)
        ]

        result = self.ingest()

        self.assert_clean_rejection(result, CODE_TOO_MANY_NODES)

    # ------------------------------------------------------ enum edge behaviour

    def test_enum_actual_effect_edge_values_are_decided_deterministically(self):
        # Whitespace-padded or empty values fail the strict text rule before
        # the enum comparison; only the exact "none" token is supportable.
        for value, code in (
            ("none", None),
            ("unknown", "UNSUPPORTED_ACTUAL_EFFECT"),
            ("None", "UNSUPPORTED_ACTUAL_EFFECT"),
            ("none ", "INVALID_FIELD_VALUE"),
            ("\tnone", "INVALID_FIELD_VALUE"),
            ("", "INVALID_FIELD_VALUE"),
            (None, "INVALID_FIELD_VALUE"),
        ):
            with self.subTest(value=value):
                self.proposal["intents"][0]["actual_effect"] = value
                guard = IntentIngestionGuard()
                result = guard.ingest("enum-key", copy.deepcopy(self.proposal),
                                      copy.deepcopy(self.envelope))
                if code is None:
                    self.assertEqual(result.status, STATUS_ACCEPTED)
                else:
                    self.assertEqual(result.status, STATUS_REJECTED)
                    self.assertIn(code, result.error_codes, result.as_dict())
                    self.assertEqual(guard.committed_count, 0)
                    self.assertEqual(guard.effects, ())

    def test_enum_right_status_edges_are_distinguished(self):
        for status, code in (
            ("active", None),
            ("revoked", "RIGHT_REVOKED"),
            ("pending", "RIGHT_NOT_ACTIVE"),
            ("ACTIVE", "RIGHT_NOT_ACTIVE"),
            ("", "INVALID_FIELD_VALUE"),
        ):
            with self.subTest(status=status):
                envelope = copy.deepcopy(self.envelope)
                envelope["current_rights"]["right-read-synthetic-note"]["status"] = (
                    status
                )
                guard = IntentIngestionGuard()
                result = guard.ingest("status-key", copy.deepcopy(self.proposal),
                                      envelope)
                if code is None:
                    self.assertEqual(result.status, STATUS_ACCEPTED)
                else:
                    self.assertEqual(result.status, STATUS_REJECTED)
                    self.assertIn(code, result.error_codes, result.as_dict())

    def test_schema_version_enum_edge_is_rejected(self):
        self.proposal["schema_version"] = SCHEMA_VERSION + ".0"

        result = self.ingest()

        self.assert_clean_rejection(result, "UNSUPPORTED_SCHEMA_VERSION")

    # ------------------------------------------------------- negative/fail-closed

    def test_malformed_nested_field_fails_closed_with_no_partial_write(self):
        self.proposal["intents"][0]["evidence_needs"] = "source_content"

        result = self.ingest()

        self.assertEqual(result.status, STATUS_REJECTED)
        self.assertIn("INVALID_FIELD_VALUE", result.error_codes)
        self.assertEqual(self.guard.committed_count, 0)
        self.assertEqual(self.guard.effects, ())
        self.assertIsNone(self.guard.record_for(self.key))

    def test_rejected_key_is_not_consumed_a_later_valid_ingestion_commits(self):
        self.proposal["intents"][0]["evidence_needs"] = "source_content"
        self.ingest()

        self.proposal["intents"][0]["evidence_needs"] = [
            "source_content",
            "source_revision",
        ]
        accepted = self.ingest()

        self.assertEqual(accepted.status, STATUS_ACCEPTED)
        self.assertEqual(self.guard.committed_count, 1)

    def test_replay_with_mutated_payload_under_same_key_is_rejected(self):
        first = self.ingest()
        mutated = copy.deepcopy(self.proposal)
        mutated["intents"][0]["revision"] = "rev-2"
        envelope = copy.deepcopy(self.envelope)
        envelope["allowed_intents"][0]["revision"] = "rev-2"
        envelope["sources"]["synthetic-note"] = ["rev-2"]
        envelope["current_rights"]["right-read-synthetic-note"]["revision"] = "rev-2"

        conflict = self.ingest(proposal=mutated, envelope=envelope)

        self.assertEqual(conflict.status, STATUS_REJECTED)
        self.assertEqual(conflict.error_codes, (CODE_IDEMPOTENCY_CONFLICT,))
        self.assertIsNone(conflict.payload_digest)
        self.assertEqual(self.guard.committed_count, 1)
        self.assertEqual(self.guard.effects, (first.payload_digest,))
        self.assertEqual(self.guard.record_for(self.key)["digest"],
                         first.payload_digest)

    def test_deep_nested_mutation_also_conflicts_under_same_key(self):
        first = self.ingest()
        mutated = copy.deepcopy(self.proposal)
        mutated["receipt"]["scores"] = [3, 2, 0]

        conflict = self.ingest(proposal=mutated)

        self.assertEqual(conflict.error_codes, (CODE_IDEMPOTENCY_CONFLICT,))
        replay = self.ingest()
        self.assertEqual(replay.status, STATUS_REPLAYED)
        self.assertEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(self.guard.effects, (first.payload_digest,))

    def test_conflicting_replay_with_malformed_payload_reports_schema_not_digest(self):
        self.ingest()
        mutated = copy.deepcopy(self.proposal)
        mutated["intents"] = "not-a-list"

        conflict = self.ingest(proposal=mutated)

        self.assertEqual(conflict.status, STATUS_REJECTED)
        self.assertNotIn(CODE_IDEMPOTENCY_CONFLICT, conflict.error_codes)
        self.assertIn("INVALID_FIELD_VALUE", conflict.error_codes)
        self.assertEqual(self.guard.effects, (self.guard.effects[0],))

    def test_non_string_object_key_fails_closed(self):
        self.proposal[1] = "not-a-json-key"

        result = self.ingest()

        self.assert_clean_rejection(result, CODE_INVALID_OBJECT_KEY)

    def test_non_finite_numbers_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                self.proposal["receipt"]["score"] = value
                result = self.ingest()
                self.assert_clean_rejection(result, CODE_NOT_FINITE)

    def test_unsupported_python_types_are_rejected_not_coerced(self):
        for value in ({1, 2}, b"bytes", (1, 2), object(), complex(1, 2)):
            with self.subTest(value=type(value).__name__):
                self.proposal["receipt"]["value"] = value
                result = self.ingest()
                self.assert_clean_rejection(result, CODE_INVALID_VALUE_TYPE)

    def test_malformed_top_level_inputs_are_rejected_without_exception(self):
        for proposal in (None, [], "text", 7):
            with self.subTest(proposal=type(proposal).__name__):
                result = self.ingest(proposal=proposal)
                self.assertEqual(result.status, STATUS_REJECTED)
        self.assertEqual(self.guard.committed_count, 0)

    def test_repeated_adversarial_input_produces_identical_reports(self):
        self.proposal["intents"][0]["evidence_needs"] = ["source_content", "source_content"]

        first = self.ingest()
        second = self.ingest()

        self.assertEqual(first.as_dict(), second.as_dict())
        self.assert_clean_rejection(first, "DUPLICATE_EVIDENCE_NEED")

    def test_serialized_result_keeps_the_execution_boundary(self):
        result = self.ingest().as_dict()

        self.assertEqual(result["execution_status"], "NOT_EXECUTED")
        self.assertFalse(result["execution_admitted"])
        self.assertEqual(result["status"], STATUS_ACCEPTED)
        self.assertEqual(result["effect_count"], 1)

    def test_two_independent_keys_commit_independently(self):
        first = self.ingest(key="ingest-a")
        second = self.ingest(key="ingest-b")

        self.assertEqual(first.status, STATUS_ACCEPTED)
        self.assertEqual(second.status, STATUS_ACCEPTED)
        self.assertEqual(self.guard.committed_count, 2)
        self.assertEqual(len(self.guard.effects), 2)


if __name__ == "__main__":
    unittest.main()
