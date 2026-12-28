"""Nominal, boundary and adversarial tests for M02 -> M04 chat grounding.

All fixtures are local, deterministic and synthetic.  No test is skipped and no
production module is imported or mutated.
"""

from __future__ import annotations

from copy import deepcopy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m04_chat_grounding_provenance_binding as binding  # noqa: E402

CHAT_TURN_ID = "1" * 32
OTHER_CHAT_TURN_ID = "2" * 32
CONVERSATION = "a" * 32
OTHER_CONVERSATION = "b" * 32
CONTEXT = "c" * 64
OTHER_CONTEXT = "d" * 64
QUESTION = "Que dit la pièce jointe ?"
ANSWER = "La pièce décrit le reçu [1]."
DOCUMENT = {"name": "source.txt", "sha256": binding.sha256_text("source body")}
ISSUED_AT = 1_000
VALID_UNTIL = 1_060
NOW = 1_030


def chat_turn(**changes):
    value = {
        "request": CHAT_TURN_ID,
        "conversation": CONVERSATION,
        "question_sha256": binding.sha256_text(QUESTION),
        "answer_sha256": binding.sha256_text(ANSWER),
        "context_sha256": CONTEXT,
        "documents": [dict(DOCUMENT)],
        "citations": [{"number": 1, **DOCUMENT}],
        "model": "synthetic-model",
    }
    value.update(changes)
    return value


def m02_decision(**changes):
    options = {
        "chat_turn_id": CHAT_TURN_ID,
        "conversation": CONVERSATION,
        "context_sha256": CONTEXT,
        "grounded": True,
        "issued_at": ISSUED_AT,
        "valid_until": VALID_UNTIL,
    }
    options.update(changes)
    return binding.make_m02_grounding_decision(**options)


def bound_receipt(**changes):
    value = binding.make_m04_provenance_receipt(chat_turn(), m02_decision())
    value.update(changes)
    return value


def reidentified(decision, **changes):
    """Change M02 content and recompute identity, not grounding truth."""

    value = dict(decision, **changes)
    value["decision_id"] = binding.m02_grounding_decision_id(value)
    return value


class CallerContractTests(unittest.TestCase):
    def assert_refusal(self, result, reason):
        self.assertEqual(result["schema"], binding.CALLER_RESULT_SCHEMA)
        self.assertEqual(result["source_refs"], ["PRODUCT:F02", "PRODUCT:F04"])
        self.assertEqual(result["status"], binding.REFUSED)
        self.assertFalse(result["accepted"])
        self.assertTrue(result["refused"])
        self.assertEqual(result["reason"], reason)
        self.assertIsNone(result["provenance_receipt"])

    def test_fresh_grounding_is_passed_to_m04_and_bound_to_the_chat_turn(self):
        observed = []

        def factory(turn, decision):
            observed.append((deepcopy(turn), deepcopy(decision)))
            return binding.make_m04_provenance_receipt(turn, decision)

        turn = chat_turn()
        decision = m02_decision()
        result = binding.chat_caller(
            turn, decision, now=NOW, m04_receipt_factory=factory
        )

        self.assertEqual(result["status"], binding.ACCEPTED)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["refused"])
        self.assertIsNone(result["reason"])
        self.assertEqual(result["chat_turn_id"], CHAT_TURN_ID)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0], (turn, decision))
        receipt = result["provenance_receipt"]
        self.assertEqual(receipt["m02_decision_id"], decision["decision_id"])
        self.assertEqual(receipt["chat_turn_id"], CHAT_TURN_ID)
        self.assertEqual(receipt["request"], CHAT_TURN_ID)
        self.assertEqual(receipt["context_sha256"], CONTEXT)
        self.assertEqual(receipt["documents"], turn["documents"])
        self.assertEqual(receipt["model"], "synthetic-model")

    def test_existing_bound_receipt_passes_direct_chat_boundary_validation(self):
        result = binding.check_chat_provenance_receipt(
            chat_turn(), m02_decision(), bound_receipt(), now=NOW
        )
        self.assertEqual(result, bound_receipt())
        self.assertIsNot(result, bound_receipt())

    def test_caller_does_not_mutate_or_alias_its_inputs_or_output(self):
        turn = chat_turn()
        decision = m02_decision()
        original_turn = deepcopy(turn)
        original_decision = deepcopy(decision)

        first = binding.chat_caller(turn, decision, now=NOW)
        first["provenance_receipt"]["documents"][0]["name"] = "changed"
        second = binding.chat_caller(turn, decision, now=NOW)

        self.assertEqual(turn, original_turn)
        self.assertEqual(decision, original_decision)
        self.assertEqual(second["provenance_receipt"]["documents"], [DOCUMENT])
        self.assertNotEqual(
            first["provenance_receipt"], second["provenance_receipt"]
        )

    def test_explicit_integration_aliases_execute_the_same_boundary(self):
        self.assertIs(binding.emit_chat_provenance_receipt, binding.chat_caller)
        self.assertIs(
            binding.validate_chat_grounding_binding,
            binding.check_chat_provenance_receipt,
        )
        self.assertIs(
            binding.make_grounding_decision, binding.make_m02_grounding_decision
        )
        result = binding.emit_chat_provenance_receipt(
            chat_turn(), m02_decision(), now=NOW
        )
        self.assertTrue(result["accepted"])


class FreshnessAndGroundingTests(unittest.TestCase):
    def setUp(self):
        self.factory_calls = []

        def factory(turn, decision):
            self.factory_calls.append((turn, decision))
            return binding.make_m04_provenance_receipt(turn, decision)

        self.factory = factory

    def assert_refusal_without_m04_call(self, decision, now, reason):
        result = binding.chat_caller(
            chat_turn(), decision, now=now, m04_receipt_factory=self.factory
        )
        CallerContractTests.assert_refusal(self, result, reason)
        self.assertEqual(self.factory_calls, [])

    def test_stale_m02_cannot_be_masked_by_an_otherwise_valid_m04_receipt(self):
        # Regression counterexample: M04 can construct a valid receipt, but the
        # caller refuses before M04 when the M02 context is stale.
        self.assert_refusal_without_m04_call(
            m02_decision(), VALID_UNTIL, binding.REASON_M02_STALE
        )

    def test_stale_prebuilt_valid_m04_receipt_is_refused_with_no_output(self):
        with self.assertRaises(binding.ChatGroundingRefusal) as caught:
            binding.check_chat_provenance_receipt(
                chat_turn(), m02_decision(), bound_receipt(), now=VALID_UNTIL + 1
            )
        self.assertEqual(caught.exception.reason, binding.REASON_M02_STALE)
        self.assertEqual(self.factory_calls, [])

    def test_missing_m02_decision_fails_closed_before_m04(self):
        self.assert_refusal_without_m04_call(None, NOW, binding.REASON_MISSING_M02)

    def test_ungrounded_m02_decision_fails_closed_before_m04(self):
        self.assert_refusal_without_m04_call(
            m02_decision(grounded=False), NOW, binding.REASON_NOT_GROUNDED
        )

    def test_future_m02_decision_is_not_current_grounding_evidence(self):
        self.assert_refusal_without_m04_call(
            m02_decision(), ISSUED_AT - 1, binding.REASON_M02_FUTURE
        )

    def test_issue_and_last_fresh_instants_are_accepted(self):
        at_issue = binding.chat_caller(
            chat_turn(), m02_decision(), now=ISSUED_AT,
            m04_receipt_factory=self.factory,
        )
        just_before_expiry = binding.chat_caller(
            chat_turn(), m02_decision(), now=VALID_UNTIL - 1,
            m04_receipt_factory=self.factory,
        )
        self.assertTrue(at_issue["accepted"])
        self.assertTrue(just_before_expiry["accepted"])
        self.assertEqual(len(self.factory_calls), 2)

    def test_expiry_is_an_exclusive_upper_bound(self):
        self.assert_refusal_without_m04_call(
            m02_decision(), VALID_UNTIL, binding.REASON_M02_STALE
        )

    def test_invalid_evaluation_clock_fails_closed(self):
        for value in (None, True, False, -1, 1.0, str(NOW)):
            with self.subTest(now=value):
                self.assert_refusal_without_m04_call(
                    m02_decision(), value, binding.REASON_TIME_INVALID
                )

    def test_m02_turn_conversation_and_context_must_all_match(self):
        cases = (
            ({"chat_turn_id": OTHER_CHAT_TURN_ID}, binding.REASON_M02_TURN_MISMATCH),
            ({"conversation": OTHER_CONVERSATION}, binding.REASON_M02_CONVERSATION_MISMATCH),
            ({"context_sha256": OTHER_CONTEXT}, binding.REASON_M02_CONTEXT_MISMATCH),
        )
        for changes, reason in cases:
            with self.subTest(changes=changes):
                self.assert_refusal_without_m04_call(
                    m02_decision(**changes), NOW, reason
                )


class MissingAndMismatchedBindingTests(unittest.TestCase):
    def assert_refusal(self, result, reason):
        CallerContractTests.assert_refusal(self, result, reason)

    def call_with_receipt(self, receipt):
        return binding.chat_caller(
            chat_turn(), m02_decision(), now=NOW,
            m04_receipt_factory=lambda _turn, _decision: receipt,
        )

    def test_current_unbound_candidate_is_rejected_despite_valid_m04_fields(self):
        result = binding.chat_caller(
            chat_turn(), m02_decision(), now=NOW,
            m04_receipt_factory=binding.current_candidate_receipt_factory,
        )
        self.assert_refusal(result, binding.REASON_MISSING_M02_ID)

    def test_missing_m02_decision_id_is_never_silently_defaulted(self):
        receipt = bound_receipt()
        del receipt["m02_decision_id"]
        self.assert_refusal(
            self.call_with_receipt(receipt), binding.REASON_MISSING_M02_ID
        )
        with self.assertRaises(binding.ChatGroundingRefusal) as caught:
            binding.check_chat_provenance_receipt(
                chat_turn(), m02_decision(), receipt, now=NOW
            )
        self.assertEqual(caught.exception.reason, binding.REASON_MISSING_M02_ID)

    def test_missing_chat_turn_id_is_never_silently_defaulted(self):
        receipt = bound_receipt()
        del receipt["chat_turn_id"]
        self.assert_refusal(
            self.call_with_receipt(receipt), binding.REASON_MISSING_CHAT_TURN_ID
        )

    def test_null_binding_fields_are_also_missing(self):
        for field, reason in (
            ("m02_decision_id", binding.REASON_MISSING_M02_ID),
            ("chat_turn_id", binding.REASON_MISSING_CHAT_TURN_ID),
        ):
            with self.subTest(field=field):
                self.assert_refusal(
                    self.call_with_receipt(bound_receipt(**{field: None})), reason
                )

    def test_well_formed_but_wrong_m02_decision_id_is_rejected(self):
        self.assert_refusal(
            self.call_with_receipt(bound_receipt(m02_decision_id="0" * 64)),
            binding.REASON_M02_ID_MISMATCH,
        )

    def test_well_formed_but_wrong_chat_turn_id_is_rejected(self):
        self.assert_refusal(
            self.call_with_receipt(bound_receipt(chat_turn_id=OTHER_CHAT_TURN_ID)),
            binding.REASON_CHAT_TURN_ID_MISMATCH,
        )

    def test_m04_cannot_substitute_another_turns_core_receipt_fields(self):
        for field, replacement in (
            ("request", OTHER_CHAT_TURN_ID),
            ("conversation", OTHER_CONVERSATION),
            ("context_sha256", OTHER_CONTEXT),
            ("question_sha256", "0" * 64),
            ("answer_sha256", "0" * 64),
            ("documents", []),
            ("citations", []),
        ):
            with self.subTest(field=field):
                self.assert_refusal(
                    self.call_with_receipt(bound_receipt(**{field: replacement})),
                    binding.REASON_M04_TURN_MISMATCH,
                )

    def test_malformed_binding_field_types_are_rejected(self):
        cases = (
            ({"m02_decision_id": "A" * 64}, binding.REASON_M04_INVALID),
            ({"m02_decision_id": 42}, binding.REASON_M04_INVALID),
            ({"chat_turn_id": "1" * 31}, binding.REASON_M04_INVALID),
            ({"chat_turn_id": True}, binding.REASON_M04_INVALID),
        )
        for changes, reason in cases:
            with self.subTest(changes=changes):
                self.assert_refusal(self.call_with_receipt(bound_receipt(**changes)), reason)


class AdversarialInputTests(unittest.TestCase):
    def assert_refusal(self, result, reason):
        CallerContractTests.assert_refusal(self, result, reason)

    def test_tampered_m02_content_cannot_reuse_the_original_decision_id(self):
        for changes in (
            {"grounded": False},
            {"context_sha256": OTHER_CONTEXT},
            {"issued_at": ISSUED_AT - 1},
            {"valid_until": VALID_UNTIL + 100},
        ):
            with self.subTest(changes=changes):
                decision = dict(m02_decision(), **changes)
                result = binding.chat_caller(chat_turn(), decision, now=NOW)
                self.assert_refusal(result, binding.REASON_M02_DIGEST)

    def test_malformed_m02_decisions_fail_closed(self):
        missing_id = m02_decision()
        del missing_id["decision_id"]
        extra = m02_decision()
        extra["fresh"] = True
        malformed = (
            "decision",
            [],
            {},
            missing_id,
            extra,
            dict(m02_decision(), schema="OTHER/1"),
            dict(m02_decision(), decision_id="X" * 64),
            dict(m02_decision(), grounded="true"),
            dict(m02_decision(), issued_at=True),
            dict(m02_decision(), valid_until=ISSUED_AT),
        )
        for decision in malformed:
            with self.subTest(decision=decision):
                result = binding.chat_caller(chat_turn(), decision, now=NOW)
                self.assertIn(result["reason"], {
                    binding.REASON_M02_INVALID,
                    binding.REASON_M02_DIGEST,
                })
                self.assertIsNone(result["provenance_receipt"])

    def test_m02_builder_rejects_invalid_construction_arguments(self):
        invalid = (
            {"chat_turn_id": "1" * 31},
            {"conversation": "A" * 32},
            {"context_sha256": "C" * 64},
            {"grounded": 1},
            {"issued_at": True},
            {"valid_until": 1.0},
            {"valid_until": ISSUED_AT},
            {"issued_at": ISSUED_AT + 1, "valid_until": ISSUED_AT},
        )
        for changes in invalid:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    m02_decision(**changes)

    def test_malformed_chat_turns_fail_closed_before_m04(self):
        called = []

        def factory(turn, decision):
            called.append((turn, decision))
            return bound_receipt()

        missing = chat_turn()
        del missing["request"]
        bad_documents = chat_turn(documents=[{"name": "x", "sha256": "bad"}])
        bad_citations = chat_turn(citations=[{"number": 2, **DOCUMENT}])
        mismatched_citation = chat_turn(
            citations=[{"number": 1, "name": "other", "sha256": DOCUMENT["sha256"]}]
        )
        duplicate_citations = chat_turn(citations=[{"number": 1, **DOCUMENT}] * 2)
        malformed = (
            None,
            "turn",
            [],
            {},
            missing,
            chat_turn(request="1" * 31),
            chat_turn(conversation=True),
            chat_turn(context_sha256="not-a-hash"),
            chat_turn(documents={}),
            bad_documents,
            bad_citations,
            mismatched_citation,
            duplicate_citations,
        )
        for turn in malformed:
            with self.subTest(turn=turn):
                result = binding.chat_caller(
                    turn, m02_decision(), now=NOW, m04_receipt_factory=factory
                )
                self.assert_refusal(result, binding.REASON_CHAT_TURN_INVALID)
        self.assertEqual(called, [])

    def test_invalid_m04_factory_and_factory_failure_return_no_receipt(self):
        not_callable = binding.chat_caller(
            chat_turn(), m02_decision(), now=NOW, m04_receipt_factory=None
        )
        self.assert_refusal(not_callable, binding.REASON_FACTORY_INVALID)

        def broken_factory(_turn, _decision):
            raise RuntimeError("synthetic M04 failure")

        broken = binding.chat_caller(
            chat_turn(), m02_decision(), now=NOW,
            m04_receipt_factory=broken_factory,
        )
        self.assert_refusal(broken, binding.REASON_M04_INVALID)

    def test_malformed_m04_factory_results_are_refused(self):
        for receipt in (None, "receipt", [], {}, {1: "non-string key"}):
            with self.subTest(receipt=receipt):
                result = binding.chat_caller(
                    chat_turn(), m02_decision(), now=NOW,
                    m04_receipt_factory=lambda _turn, _decision, r=receipt: r,
                )
                self.assertIn(result["reason"], {
                    binding.REASON_M04_INVALID,
                    binding.REASON_MISSING_M02_ID,
                })
                self.assertIsNone(result["provenance_receipt"])

    def test_decision_identity_is_deterministic_and_covers_all_decision_data(self):
        first = m02_decision()
        second = m02_decision()
        changed = reidentified(first, grounded=False)
        self.assertEqual(first, second)
        self.assertEqual(
            binding.m02_grounding_decision_id(first), first["decision_id"]
        )
        self.assertNotEqual(first["decision_id"], changed["decision_id"])


if __name__ == "__main__":
    unittest.main()
