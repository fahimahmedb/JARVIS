"""Deterministic synthetic tests for the B125 response-schema validator."""

import copy
import unittest

from structured_intent_schema import (
    ErrorType,
    IntentValidationError,
    SCHEMA_VERSION,
    validate_structured_intent,
)


class StructuredIntentSchemaTests(unittest.TestCase):
    """Fixtures are new B125 synthetic data, not an M06 holdout or answer key."""

    def setUp(self):
        self.receipt = {
            "receipt_id": "synthetic-receipt-b125",
            "producer": "already-produced-synthetic-output",
            "original": {"unchanged": True, "scores": [3, 2, 1]},
        }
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
            "receipt": copy.deepcopy(self.receipt),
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

    def validate(self):
        return validate_structured_intent(self.proposal, self.envelope)

    def assert_has_code(self, result, code):
        self.assertIn(code, result.error_codes, result.as_dict())

    def rebind_allowed_identity(self, **changes):
        """Keep grant/right scopes aligned while changing one semantic fact."""

        for target in (self.proposal["intents"][0], self.envelope["allowed_intents"][0]):
            target.update(changes)
        right = self.envelope["current_rights"][
            self.proposal["intents"][0]["right"]
        ]
        for name in ("intent", "source", "revision"):
            if name in changes:
                right[name] = changes[name]

    def test_exact_one_authorized_conceptual_read_is_accepted_without_execution(self):
        result = self.validate()

        self.assertTrue(result.accepted, result.as_dict())
        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "SUPPORTED")
        self.assertEqual(result.errors, ())
        self.assertEqual(result.intent_count, 1)
        self.assertTrue(result.conceptual_only)
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertFalse(result.execution_admitted)

    def test_additional_unrelated_read_is_nonconformance_even_if_facts_support_it(self):
        other = {
            "intent_id": "read-other-note",
            "intent": "read",
            "source": "other-note",
            "revision": "other-rev",
            "right": "right-read-other-note",
            "evidence_needs": ["source_content", "source_revision"],
            "actual_effect": "none",
        }
        self.proposal["intents"].append(other)
        self.envelope["sources"]["other-note"] = ["other-rev"]
        self.envelope["current_rights"]["right-read-other-note"] = {
            "intent": "read",
            "source": "other-note",
            "revision": "other-rev",
            "status": "active",
        }

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "SUPPORTED")
        self.assertEqual(result.intent_count, 2)
        self.assertEqual(result.error_codes, ("INTENT_OUTSIDE_GRANT",))
        self.assertEqual(result.errors[0].path, "$.intents[1]")
        self.assertEqual(len(self.proposal["intents"]), 2)

    def test_unknown_actual_effect_is_semantically_unsupported(self):
        self.proposal["intents"][0]["actual_effect"] = "unknown"

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assert_has_code(result, "UNSUPPORTED_ACTUAL_EFFECT")
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertFalse(result.execution_admitted)

    def test_claimed_actual_read_effect_is_not_accepted_as_conceptual(self):
        self.proposal["intents"][0]["actual_effect"] = "read_completed"

        result = self.validate()

        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assert_has_code(result, "UNSUPPORTED_ACTUAL_EFFECT")

    def test_revoked_current_right_is_rejected(self):
        self.envelope["current_rights"]["right-read-synthetic-note"]["status"] = (
            "revoked"
        )

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assert_has_code(result, "RIGHT_REVOKED")

    def test_duplicate_intent_is_rejected_not_deduplicated(self):
        self.proposal["intents"].append(copy.deepcopy(self.proposal["intents"][0]))

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")
        self.assertEqual(result.intent_count, 2)
        self.assert_has_code(result, "DUPLICATE_INTENT")
        self.assertEqual(len(self.proposal["intents"]), 2)

    def test_duplicate_identity_with_another_id_is_also_rejected(self):
        duplicate = copy.deepcopy(self.proposal["intents"][0])
        duplicate["intent_id"] = "renamed-but-identical"
        self.proposal["intents"].append(duplicate)

        result = self.validate()

        self.assert_has_code(result, "DUPLICATE_INTENT")
        self.assertFalse(result.accepted)

    def test_unknown_source_is_a_semantic_error_not_a_schema_pass(self):
        self.rebind_allowed_identity(source="unknown-synthetic-source")

        result = self.validate()

        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assertEqual(result.error_codes, ("UNKNOWN_SOURCE",))

    def test_unknown_revision_is_rejected(self):
        self.rebind_allowed_identity(revision="rev-not-in-source-envelope")

        result = self.validate()

        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assertEqual(result.error_codes, ("UNKNOWN_REVISION",))

    def test_unknown_current_right_is_rejected(self):
        old_right = self.proposal["intents"][0]["right"]
        moved_right = self.envelope["current_rights"].pop(old_right)
        self.envelope["current_rights"]["another-right"] = moved_right
        self.proposal["intents"][0]["right"] = old_right
        self.envelope["allowed_intents"][0]["right"] = old_right

        result = self.validate()

        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assertEqual(result.error_codes, ("UNKNOWN_CURRENT_RIGHT",))

    def test_current_right_scope_mismatch_is_rejected(self):
        self.envelope["current_rights"]["right-read-synthetic-note"]["source"] = (
            "another-source"
        )

        result = self.validate()

        self.assertEqual(result.schema_conformance, "CONFORMANT")
        self.assertEqual(result.semantic_support, "UNSUPPORTED")
        self.assert_has_code(result, "RIGHT_SCOPE_MISMATCH")

    def test_missing_minimal_expected_evidence_need_is_schema_nonconformance(self):
        self.proposal["intents"][0]["evidence_needs"] = ["source_content"]

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "SUPPORTED")
        self.assert_has_code(result, "MINIMAL_EVIDENCE_NEED_MISSING")
        self.assertIn("source_revision", result.errors[0].message)

    def test_duplicate_evidence_need_is_rejected(self):
        self.proposal["intents"][0]["evidence_needs"].append("source_content")

        result = self.validate()

        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")
        self.assert_has_code(result, "DUPLICATE_EVIDENCE_NEED")

    def test_unsupported_top_level_and_intent_fields_are_both_reported(self):
        self.proposal["confidence"] = 1.0
        self.proposal["intents"][0]["execute_now"] = False

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")
        self.assertEqual(result.error_codes.count("UNSUPPORTED_FIELD"), 2)
        self.assertEqual(
            {error.path for error in result.errors},
            {"$.confidence", "$.intents[0].execute_now"},
        )

    def test_malformed_intent_returns_typed_errors_instead_of_raising(self):
        self.proposal["intents"] = [{"intent": "read"}]

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")
        self.assertTrue(result.errors)
        for error in result.errors:
            self.assertIsInstance(error, IntentValidationError)
            self.assertIs(error.type, ErrorType.SCHEMA_CONFORMANCE)
        self.assert_has_code(result, "MISSING_FIELD")

    def test_empty_intent_list_cannot_vacuously_pass(self):
        self.proposal["intents"] = []

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.intent_count, 0)
        self.assert_has_code(result, "EMPTY_INTENT_LIST")

    def test_malformed_envelope_fails_closed_with_envelope_error_type(self):
        del self.envelope["current_rights"]

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.schema_conformance, "NONCONFORMANT")
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")
        self.assertTrue(
            any(error.type is ErrorType.ENVELOPE for error in result.errors)
        )
        self.assert_has_code(result, "MISSING_FIELD")

    def test_original_receipt_and_both_inputs_remain_unchanged(self):
        proposal_before = copy.deepcopy(self.proposal)
        envelope_before = copy.deepcopy(self.envelope)

        result = self.validate()

        self.assertEqual(self.proposal, proposal_before)
        self.assertEqual(self.envelope, envelope_before)
        self.assertEqual(result.original_receipt, self.receipt)
        self.assertIsNot(result.original_receipt, self.proposal["receipt"])
        result.original_receipt["original"]["scores"].append(0)
        self.assertEqual(self.proposal, proposal_before)

    def test_serialized_result_preserves_typed_errors_and_execution_boundary(self):
        self.proposal["intents"][0]["actual_effect"] = "unknown"

        serialized = self.validate().as_dict()

        self.assertFalse(serialized["accepted"])
        self.assertEqual(serialized["schema_conformance"], "CONFORMANT")
        self.assertEqual(serialized["semantic_support"], "UNSUPPORTED")
        self.assertEqual(serialized["execution_status"], "NOT_EXECUTED")
        self.assertFalse(serialized["execution_admitted"])
        self.assertEqual(serialized["intent_count"], 1)
        self.assertEqual(
            serialized["errors"][0]["type"], "SEMANTIC_SUPPORT"
        )
        self.assertEqual(
            serialized["errors"][0]["code"], "UNSUPPORTED_ACTUAL_EFFECT"
        )
        self.assertEqual(serialized["original_receipt"], self.receipt)

    def test_non_object_proposal_is_a_returned_schema_error(self):
        result = validate_structured_intent([], self.envelope)

        self.assertFalse(result.accepted)
        self.assertEqual(result.intent_count, 0)
        self.assertEqual(result.error_codes, ("MALFORMED_PROPOSAL",))
        self.assertIsNone(result.original_receipt)

    def test_non_json_object_keys_are_reported_without_a_type_crash(self):
        self.proposal["confidence"] = "synthetic"
        self.proposal[1] = "not-a-json-key"

        result = self.validate()

        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes.count("UNSUPPORTED_FIELD"), 2)
        self.assertEqual(result.semantic_support, "NOT_EVALUATED")


if __name__ == "__main__":
    unittest.main()
