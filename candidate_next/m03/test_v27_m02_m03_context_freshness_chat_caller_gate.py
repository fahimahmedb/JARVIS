"""Nominal, boundary, replay, restart and adversarial tests for the F02 gate.

All fixtures are local and deterministic.  No test is skipped; no production
module is imported or mutated and no external service is contacted.
"""

from __future__ import annotations

from copy import deepcopy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m03_context_freshness_chat_caller_gate as gate  # noqa: E402

REQUEST = "1" * 32
OTHER_REQUEST = "2" * 32
CONVERSATION = "a" * 32
OTHER_CONVERSATION = "b" * 32
CONTEXT = "c" * 64
OTHER_CONTEXT = "d" * 64
ISSUED_AT = 1_000
VALID_UNTIL = 1_060
NOW = 1_030


def turn(**changes):
    value = {
        "request": REQUEST,
        "conversation": CONVERSATION,
        "question": "Quel est le contexte courant ?",
        "context_sha256": CONTEXT,
    }
    value.update(changes)
    return value


def freshness(**changes):
    options = {
        "request": REQUEST,
        "conversation": CONVERSATION,
        "context_sha256": CONTEXT,
        "issued_at": ISSUED_AT,
        "valid_until": VALID_UNTIL,
    }
    options.update(changes)
    return gate.issue_m02_freshness_receipt(**options)


def reforged(receipt, **changes):
    """Apply changes and recompute only the M02 digest (not freshness truth)."""
    value = dict(receipt, **changes)
    value["receipt_sha256"] = gate.m02_receipt_digest(value)
    return value


def resign_state(state):
    value = deepcopy(state)
    body = {"schema": value["schema"], "records": value["records"]}
    value["state_sha256"] = hash_value(body)
    return value


def hash_value(value):
    import hashlib

    return hashlib.sha256(gate.canonical(value).encode("utf-8")).hexdigest()


class NominalAcceptanceTests(unittest.TestCase):
    def test_fresh_m02_receipt_accepts_and_binds_one_m03_turn(self):
        caller = gate.ContextFreshnessChatCallerGate()
        m02 = freshness()

        decision = caller.decide(turn(), m02, now=NOW)

        self.assertEqual(decision["schema"], gate.DECISION_SCHEMA)
        self.assertEqual(decision["source_refs"], ["PRODUCT:F02"])
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertTrue(decision["accepted"])
        self.assertFalse(decision["abstained"])
        self.assertEqual(decision["request"], REQUEST)
        self.assertEqual(
            decision["m02_receipt_sha256"], m02["receipt_sha256"]
        )
        receipt = decision["turn_receipt"]
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt["request"], REQUEST)
        self.assertEqual(receipt["conversation"], CONVERSATION)
        self.assertEqual(receipt["context_sha256"], CONTEXT)
        self.assertEqual(receipt["m02_receipt_sha256"], m02["receipt_sha256"])
        self.assertEqual(receipt["question_sha256"], gate.question_sha256(turn()["question"]))
        self.assertEqual(receipt["accepted_at"], NOW)
        self.assertEqual(gate.m02_receipt_digest(m02), m02["receipt_sha256"])
        self.assertEqual(
            gate.m03_turn_receipt_digest(receipt), receipt["receipt_sha256"]
        )
        self.assertEqual(
            gate.decision_digest(decision), decision["decision_sha256"]
        )
        self.assertEqual(caller.acceptance_count, 1)
        self.assertEqual(len(caller.turn_receipts), 1)

    def test_exact_replay_returns_prior_decision_without_duplicate_acceptance(self):
        caller = gate.ContextFreshnessChatCallerGate()
        first = caller.decide(turn(), freshness(), now=NOW)
        before = caller.snapshot()

        replay = caller.decide(deepcopy(turn()), deepcopy(freshness()), now=NOW + 1)

        self.assertEqual(replay, first)
        self.assertIsNot(replay, first)
        self.assertEqual(caller.snapshot(), before)
        self.assertEqual(caller.acceptance_count, 1)
        self.assertEqual(len(caller.turn_receipts), 1)

    def test_replay_after_expiry_acknowledges_prior_acceptance_only(self):
        caller = gate.ContextFreshnessChatCallerGate()
        first = caller.decide(turn(), freshness(), now=NOW)

        replay = caller.decide(turn(), freshness(), now=VALID_UNTIL + 500)

        self.assertEqual(replay, first)
        self.assertEqual(replay["turn_receipt"]["accepted_at"], NOW)
        self.assertEqual(caller.acceptance_count, 1)

    def test_independent_requests_have_independent_receipts(self):
        caller = gate.ContextFreshnessChatCallerGate()
        first = caller.decide(turn(), freshness(), now=NOW)
        second_turn = turn(request=OTHER_REQUEST)
        second_m02 = freshness(request=OTHER_REQUEST)

        second = caller.decide(second_turn, second_m02, now=NOW + 1)

        self.assertNotEqual(first["request"], second["request"])
        self.assertNotEqual(
            first["turn_receipt"]["receipt_sha256"],
            second["turn_receipt"]["receipt_sha256"],
        )
        self.assertEqual(caller.acceptance_count, 2)

    def test_alias_api_is_the_same_gate(self):
        self.assertIs(gate.M02M03ContextFreshnessGate, gate.ContextFreshnessChatCallerGate)
        self.assertIs(gate.make_freshness_receipt, gate.issue_m02_freshness_receipt)
        caller = gate.M02M03ContextFreshnessGate()
        decision = caller.accept_turn(turn(), freshness(), now=NOW)
        self.assertTrue(decision["accepted"])


class RestartAndDurabilityTests(unittest.TestCase):
    def test_restart_between_m02_emission_and_acceptance_creates_one_turn(self):
        m02 = freshness()
        before_restart = gate.ContextFreshnessChatCallerGate()
        durable = before_restart.export_state()

        after_restart = gate.ContextFreshnessChatCallerGate.from_state(durable)
        accepted = after_restart.decide(turn(), m02, now=NOW)
        replayed_after_second_restart = gate.ContextFreshnessChatCallerGate.from_state(
            after_restart.export_state()
        ).decide(turn(), m02, now=NOW + 1)

        self.assertTrue(accepted["accepted"])
        self.assertEqual(replayed_after_second_restart, accepted)
        self.assertEqual(after_restart.acceptance_count, 1)
        self.assertEqual(len(after_restart.turn_receipts), 1)
        for decision in after_restart.decisions:
            self.assertEqual(decision["request"], accepted["request"])
            self.assertIs(decision["turn_receipt"], decision["turn_receipt"])
            self.assertEqual(
                decision["turn_receipt"]["request"], decision["request"]
            )

    def test_restart_replay_does_not_duplicate_or_orphan_receipt(self):
        caller = gate.ContextFreshnessChatCallerGate()
        accepted = caller.decide(turn(), freshness(), now=NOW)
        restored = gate.ContextFreshnessChatCallerGate.restore(caller.snapshot())

        replay = restored.decide(turn(), freshness(), now=NOW + 20)

        self.assertEqual(replay, accepted)
        self.assertEqual(restored.acceptance_count, 1)
        self.assertEqual(restored.export_state(), caller.export_state())
        self.assertEqual(
            [r["request"] for r in restored.turn_receipts], [REQUEST]
        )

    def test_missing_m02_after_restart_abstains_before_acceptance(self):
        caller = gate.ContextFreshnessChatCallerGate()
        restored = gate.ContextFreshnessChatCallerGate.from_snapshot(caller.snapshot())
        before = restored.snapshot()

        decision = restored.decide(turn(), None, now=NOW)

        self.assertEqual(decision["verdict"], gate.ABSTAINED)
        self.assertTrue(decision["abstained"])
        self.assertFalse(decision["accepted"])
        self.assertEqual(decision["reason"], gate.REASON_MISSING)
        self.assertIsNone(decision["turn_receipt"])
        self.assertEqual(restored.snapshot(), before)
        self.assertEqual(restored.acceptance_count, 0)
        self.assertEqual(restored.turn_receipts, ())

    def test_stale_m02_after_restart_fails_closed_with_no_acceptance_receipt(self):
        caller = gate.ContextFreshnessChatCallerGate()
        restored = gate.ContextFreshnessChatCallerGate.from_state(caller.export_state())
        before = restored.snapshot()

        decision = restored.decide(turn(), freshness(), now=VALID_UNTIL)

        self.assertEqual(decision["verdict"], gate.ABSTAINED)
        self.assertEqual(decision["reason"], gate.REASON_STALE)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["abstained"])
        self.assertIsNone(decision["turn_receipt"])
        self.assertEqual(restored.snapshot(), before)
        self.assertEqual(restored.turn_receipts, ())

    def test_state_round_trip_is_deterministic_and_json_safe(self):
        caller = gate.ContextFreshnessChatCallerGate()
        caller.decide(turn(), freshness(), now=NOW)

        encoded = caller.export_state()
        restored = gate.ContextFreshnessChatCallerGate.from_state(encoded)

        self.assertEqual(json.loads(encoded), caller.snapshot())
        self.assertEqual(restored.export_state(), encoded)
        self.assertEqual(restored.decisions, caller.decisions)


class NegativeAndAdversarialTests(unittest.TestCase):
    def assert_abstains_without_effect(self, turn_value, receipt, now, reason):
        caller = gate.ContextFreshnessChatCallerGate()
        before = caller.snapshot()
        decision = caller.decide(turn_value, receipt, now=now)
        self.assertEqual(decision["verdict"], gate.ABSTAINED, decision)
        self.assertEqual(decision["reason"], reason, decision)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["abstained"])
        self.assertIsNone(decision["turn_receipt"])
        self.assertEqual(caller.snapshot(), before)
        self.assertEqual(caller.acceptance_count, 0)
        self.assertEqual(caller.turn_receipts, ())
        self.assertEqual(gate.decision_digest(decision), decision["decision_sha256"])
        return decision

    def test_stale_receipt_with_otherwise_valid_turn_is_refused(self):
        self.assert_abstains_without_effect(
            turn(), freshness(), VALID_UNTIL + 1, gate.REASON_STALE
        )

    def test_future_receipt_is_not_fresh_evidence(self):
        self.assert_abstains_without_effect(
            turn(), freshness(), ISSUED_AT - 1, gate.REASON_FUTURE
        )

    def test_request_mismatch_is_refused_despite_valid_digest(self):
        self.assert_abstains_without_effect(
            turn(), freshness(request=OTHER_REQUEST), NOW, gate.REASON_REQUEST
        )

    def test_conversation_mismatch_is_refused(self):
        self.assert_abstains_without_effect(
            turn(),
            freshness(conversation=OTHER_CONVERSATION),
            NOW,
            gate.REASON_CONVERSATION,
        )

    def test_context_mismatch_is_refused(self):
        self.assert_abstains_without_effect(
            turn(), freshness(context_sha256=OTHER_CONTEXT), NOW, gate.REASON_CONTEXT
        )

    def test_tampered_m02_content_fails_digest_validation(self):
        tampered = dict(freshness(), issued_at=ISSUED_AT - 10)
        self.assert_abstains_without_effect(
            turn(), tampered, NOW, gate.REASON_DIGEST
        )

    def test_malformed_receipts_fail_closed(self):
        malformed = [
            "receipt",
            [],
            {},
            dict(freshness(), schema="other"),
            dict(freshness(), valid_until=ISSUED_AT),
            dict(freshness(), issued_at=True),
            dict(freshness(), receipt_sha256="0" * 64),
        ]
        for value in malformed:
            with self.subTest(value=value):
                expected = (
                    gate.REASON_DIGEST
                    if isinstance(value, dict)
                    and value.get("receipt_sha256") == "0" * 64
                    and value.get("schema") == gate.M02_RECEIPT_SCHEMA
                    and value.get("valid_until", VALID_UNTIL) > ISSUED_AT
                    and value.get("issued_at") is not True
                    else gate.REASON_RECEIPT_INVALID
                )
                self.assert_abstains_without_effect(turn(), value, NOW, expected)

    def test_malformed_turns_fail_closed(self):
        malformed = [
            None,
            "turn",
            [],
            {},
            turn(request="A" * 32),
            turn(conversation=True),
            turn(context_sha256="not-a-hash"),
            turn(question=""),
            turn(question=" \n"),
            turn(question=42),
            turn(extra="not-admitted"),
        ]
        for value in malformed:
            with self.subTest(value=value):
                self.assert_abstains_without_effect(
                    value, freshness(), NOW, gate.REASON_TURN_INVALID
                )

    def test_invalid_evaluation_clock_fails_closed(self):
        for value in (None, True, False, -1, 1.0, str(NOW)):
            with self.subTest(now=value):
                self.assert_abstains_without_effect(
                    turn(), freshness(), value, gate.REASON_TIME_INVALID
                )

    def test_request_id_cannot_be_reused_for_a_different_turn(self):
        caller = gate.ContextFreshnessChatCallerGate()
        first = caller.decide(turn(), freshness(), now=NOW)
        before = caller.snapshot()

        conflict = caller.decide(
            turn(question="Une autre question"), freshness(), now=NOW + 1
        )

        self.assertEqual(conflict["reason"], gate.REASON_REPLAY_CONFLICT)
        self.assertIsNone(conflict["turn_receipt"])
        self.assertEqual(caller.snapshot(), before)
        self.assertEqual(caller.acceptance_count, 1)
        original_replay = caller.decide(turn(), freshness(), now=NOW + 2)
        self.assertEqual(original_replay, first)

    def test_request_id_cannot_be_replayed_with_different_m02_evidence(self):
        caller = gate.ContextFreshnessChatCallerGate()
        caller.decide(turn(), freshness(), now=NOW)
        changed_m02 = freshness(issued_at=ISSUED_AT + 1, valid_until=VALID_UNTIL + 1)

        conflict = caller.decide(turn(), changed_m02, now=NOW + 1)

        self.assertEqual(conflict["reason"], gate.REASON_REPLAY_CONFLICT)
        self.assertEqual(caller.acceptance_count, 1)

    def test_refusal_is_not_durable_so_genuinely_fresh_retry_can_be_admitted(self):
        caller = gate.ContextFreshnessChatCallerGate()
        stale = caller.decide(turn(), freshness(), now=VALID_UNTIL)
        self.assertEqual(stale["reason"], gate.REASON_STALE)
        renewed = freshness(issued_at=VALID_UNTIL, valid_until=VALID_UNTIL + 60)

        accepted = caller.decide(turn(), renewed, now=VALID_UNTIL + 1)

        self.assertTrue(accepted["accepted"])
        self.assertEqual(caller.acceptance_count, 1)


class BoundaryTests(unittest.TestCase):
    def test_freshness_window_bounds_are_exact(self):
        at_issue = gate.ContextFreshnessChatCallerGate().decide(
            turn(), freshness(), now=ISSUED_AT
        )
        just_before_expiry = gate.ContextFreshnessChatCallerGate().decide(
            turn(), freshness(), now=VALID_UNTIL - 1
        )
        at_expiry = gate.ContextFreshnessChatCallerGate().decide(
            turn(), freshness(), now=VALID_UNTIL
        )

        self.assertTrue(at_issue["accepted"])
        self.assertTrue(just_before_expiry["accepted"])
        self.assertEqual(at_expiry["reason"], gate.REASON_STALE)

    def test_chat_question_byte_limit_matches_caller_boundary(self):
        accepted = gate.ContextFreshnessChatCallerGate().decide(
            turn(question="x" * gate.MAX_QUESTION_BYTES), freshness(), now=NOW
        )
        refused = gate.ContextFreshnessChatCallerGate().decide(
            turn(question="x" * (gate.MAX_QUESTION_BYTES + 1)),
            freshness(),
            now=NOW,
        )

        self.assertTrue(accepted["accepted"])
        self.assertEqual(refused["reason"], gate.REASON_TURN_INVALID)

    def test_question_limit_counts_utf8_bytes_not_characters(self):
        exact = "é" * (gate.MAX_QUESTION_BYTES // 2)
        oversized = exact + "é"
        accepted = gate.ContextFreshnessChatCallerGate().decide(
            turn(question=exact), freshness(), now=NOW
        )
        refused = gate.ContextFreshnessChatCallerGate().decide(
            turn(question=oversized), freshness(), now=NOW
        )

        self.assertTrue(accepted["accepted"])
        self.assertEqual(refused["reason"], gate.REASON_TURN_INVALID)

    def test_receipt_builder_rejects_invalid_arguments(self):
        invalid = [
            {"request": "x" * 32},
            {"conversation": "x" * 32},
            {"context_sha256": "C" * 64},
            {"issued_at": True},
            {"valid_until": 1.0},
            {"issued_at": ISSUED_AT, "valid_until": ISSUED_AT},
            {"issued_at": ISSUED_AT, "valid_until": ISSUED_AT - 1},
        ]
        for changes in invalid:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    freshness(**changes)

    def test_returned_decisions_and_snapshots_are_not_ledger_aliases(self):
        caller = gate.ContextFreshnessChatCallerGate()
        decision = caller.decide(turn(), freshness(), now=NOW)
        original_digest = decision["decision_sha256"]

        decision["turn_receipt"]["request"] = OTHER_REQUEST
        exposed = caller.decisions[0]
        exposed["accepted"] = False
        snapshot = caller.snapshot()
        snapshot["records"][0]["decision"]["request"] = OTHER_REQUEST

        replay = caller.decide(turn(), freshness(), now=NOW + 1)
        self.assertEqual(replay["decision_sha256"], original_digest)
        self.assertEqual(replay["turn_receipt"]["request"], REQUEST)
        self.assertEqual(caller.acceptance_count, 1)


class StateValidationTests(unittest.TestCase):
    def accepted_state(self):
        caller = gate.ContextFreshnessChatCallerGate()
        caller.decide(turn(), freshness(), now=NOW)
        return caller.snapshot()

    def assert_rejected_state(self, state):
        with self.assertRaises(gate.GateStateError):
            gate.ContextFreshnessChatCallerGate.from_snapshot(state)

    def test_non_mapping_and_bad_outer_state_are_rejected(self):
        for value in (None, [], {}, dict(self.accepted_state(), schema="other")):
            with self.subTest(value=value):
                self.assert_rejected_state(value)

    def test_outer_digest_tampering_is_rejected(self):
        state = self.accepted_state()
        state["records"][0]["attempt_sha256"] = "0" * 64
        self.assert_rejected_state(state)

    def test_re_signed_state_with_bad_decision_digest_is_rejected(self):
        state = self.accepted_state()
        state["records"][0]["decision"]["reason"] = "FORGED"
        self.assert_rejected_state(resign_state(state))

    def test_re_signed_state_with_orphaned_receipt_is_rejected(self):
        state = self.accepted_state()
        state["records"][0]["decision"]["turn_receipt"]["request"] = OTHER_REQUEST
        self.assert_rejected_state(resign_state(state))

    def test_re_signed_state_with_m02_m03_binding_mismatch_is_rejected(self):
        state = self.accepted_state()
        record = state["records"][0]["decision"]
        record["turn_receipt"]["m02_receipt_sha256"] = "0" * 64
        self.assert_rejected_state(resign_state(state))

    def test_state_cannot_contain_an_abstention_as_an_acceptance(self):
        abstention = gate.ContextFreshnessChatCallerGate().decide(
            turn(), None, now=NOW
        )
        state = {
            "schema": gate.STATE_SCHEMA,
            "records": [{"attempt_sha256": "0" * 64, "decision": abstention}],
        }
        self.assert_rejected_state(resign_state(state))

    def test_duplicate_request_records_are_rejected(self):
        state = self.accepted_state()
        state["records"].append(deepcopy(state["records"][0]))
        self.assert_rejected_state(resign_state(state))

    def test_invalid_encoded_state_is_rejected(self):
        for value in (None, b"{}", "", "{", "[]"):
            with self.subTest(value=value):
                with self.assertRaises(gate.GateStateError):
                    gate.ContextFreshnessChatCallerGate.from_state(value)


if __name__ == "__main__":
    unittest.main()
