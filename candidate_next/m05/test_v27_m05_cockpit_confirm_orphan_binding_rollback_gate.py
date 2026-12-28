"""Tests for the V27 M05 cockpit confirm orphan-binding rollback gate.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- a confirmation bound to a turn already rolled back by the
                   M03 conversation turn crash idempotent rollback is refused
                   (``TURN_ROLLED_BACK``) and emits no confirmation receipt.
* N  nominal   -- replaying the same crashed turn id after rollback returns
                   the original rollback record without creating a second
                   cockpit confirmation binding.
* X  negative  -- a stale cockpit confirmation using the pre-rollback turn
                   id fails closed with a ``TURN_NOT_ACTIVE`` refusal and
                   does not mutate cockpit state (with or without a pre
                   rollback binding: fail closed dominates idempotent replay).
* X  negative  -- a duplicate crash-rollback replay (same M03 receipt
                   re-recorded, gate replay, or M03 duplicate replay) never
                   deletes a newer valid confirmation binding for a different
                   turn id and never re-disarms the re-armed conversation.
* B  boundary  -- M03 receipt field set / seal / semantics, 32-hex id bounds,
                   commit-after-rollback and rollback-for-active-turn
                   conflicts, duplicate-binding refusal, cross-conversation
                   isolation, no-active-turn state.
* C  determinism -- canonical export round-trip, identical operation
                   sequences produce identical digests, every refusal leaves
                   the cockpit digest byte-identical.

The M03 evidence is produced by the REAL boundary module
``candidate_next/m03/v27_m03_conversation_turn_crash_idempotent_rollback.py``
driven through a genuine commit -> simulated crash -> restart recovery
sequence; the gate only ever sees durable receipts, exactly like production.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
No filesystem write, no network, no subprocess, no wall clock.
"""

from __future__ import annotations

import json
import pathlib
import sys
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "m03"))

import v27_m05_cockpit_confirm_orphan_binding_rollback_gate as orphan_gate  # noqa: E402
import v27_m05_cockpit_confirmation_turn_binding_gate as binding_gate  # noqa: E402
import v27_m03_conversation_turn_crash_idempotent_rollback as m03  # noqa: E402

CONVERSATION = "c" * 32
OTHER_CONVERSATION = "d" * 32
TURN_1 = "1" * 32
TURN_2 = "2" * 32
TURN_3 = "3" * 32
TURN_4 = "4" * 32
TURN_5 = "5" * 32
TURN_6 = "6" * 32
ACTION_ID = "e" * 32
CONF_ID_1 = "f" * 32
CONF_ID_2 = "a" * 32
CONF_ID_3 = "b" * 32
CONF_ID_4 = "0" * 32
CONF_ID_5 = "9" * 32
CONF_ID_6 = "7" * 32
PARAPHRASE = "Confirme l'action cockpit pour ce tour de conversation exact."
ACTION = "cockpit.export"


# --- M03 fixture helpers (real boundary, real receipts) ---------------------


def m3_turn(key, payload):
    """One exact M03 conversation-turn envelope."""
    return {
        "schema": m03.SCHEMA,
        "conversation_id": CONVERSATION,
        "idempotency_key": key,
        "epoch": 0,
        "request": payload,
    }


def ok_consumer(request):
    return {"applied": True, "echo": request}


class CrashFixture:
    """Drives the real M03 boundary through commit / crash / recovery."""

    def __init__(self):
        self.store = m03.TurnStore()
        self.state = m03.ConversationState()
        self.boundary = m03.ConversationTurnBoundary(self.store, self.state, epoch=0)

    def commit(self, key, payload):
        ack = self.boundary.submit(m3_turn(key, payload), ok_consumer)
        if ack.get("status") != m03.STATUS_ACKNOWLEDGED:
            raise AssertionError(f"fixture commit {key} not acknowledged: {ack!r}")
        receipt = self.store.receipts[key]
        if receipt.get("status") != m03.RECEIPT_COMMITTED:
            raise AssertionError(f"fixture commit {key} has no committed receipt")
        return receipt

    def crash_and_rollback(self, key, payload):
        """Crash after the side effect, restart, recover: a ROLLED_BACK receipt."""
        self.state.crash_after_effect = True
        try:
            self.boundary.submit(m3_turn(key, payload), ok_consumer)
        except m03.SimulatedCrash:
            pass
        else:
            raise AssertionError(f"fixture expected SimulatedCrash for {key}")
        self.state.crash_after_effect = False
        acks = self.boundary.recover()
        if not acks or acks[-1].get("status") != m03.STATUS_ABSTAINED:
            raise AssertionError(f"fixture recovery for {key} did not abstain: {acks!r}")
        receipt = self.store.receipts[key]
        if receipt.get("status") != m03.RECEIPT_ROLLED_BACK:
            raise AssertionError(f"fixture {key} has no rolled-back receipt")
        return receipt

    def replay_rejected(self, key, payload):
        """Replay a crashed turn id through M03 after its rollback."""
        return self.boundary.submit(m3_turn(key, payload), ok_consumer)


def wire(gate, *receipts):
    """Feed durable M03 receipts into the gate in order."""
    for receipt in receipts:
        if receipt["status"] == m03.RECEIPT_COMMITTED:
            gate.record_m03_commit(receipt)
        else:
            gate.record_m03_rollback(receipt)
    return gate


def fixture_committed_then_rolled_back():
    """TURN_1 committed, TURN_2 crash-rolled-back (the A1/A2/A3 shape)."""
    fix = CrashFixture()
    commit1 = fix.commit(TURN_1, {"n": 1})
    rollback2 = fix.crash_and_rollback(TURN_2, {"n": 2})
    return fix, commit1, rollback2


def fixture_newer_binding_after_rollback():
    """TURN_1/2 committed, TURN_3 crash-rolled-back, TURN_4 committed (A4)."""
    fix = CrashFixture()
    commit1 = fix.commit(TURN_1, {"n": 1})
    commit2 = fix.commit(TURN_2, {"n": 2})
    rollback3 = fix.crash_and_rollback(TURN_3, {"n": 3})
    commit4 = fix.commit(TURN_4, {"n": 4})
    return fix, commit1, commit2, rollback3, commit4


def reseal(receipt, **changes):
    """Re-seal a forged M03 receipt so only its *semantics* are wrong."""
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    body.update(changes)
    body["receipt_sha256"] = m03.sha256_hex(m03.canonical_json(body))
    return body


# --- Cockpit pair helpers (sibling turn-binding contract) -------------------


def make_request(
    turn=TURN_1,
    conversation=CONVERSATION,
    action_id=ACTION_ID,
    paraphrase=PARAPHRASE,
):
    return binding_gate.build_action_request(
        ACTION,
        conversation=conversation,
        turn=turn,
        action_id=action_id,
        paraphrase=paraphrase,
    )


def make_confirmation(request, confirmation_id=CONF_ID_1):
    return binding_gate.confirm_for_request(request, confirmation_id)


class M03EvidenceIngestionTests(unittest.TestCase):
    """B boundary -- only well-sealed, well-shaped M03 evidence is ingested."""

    def test_commit_receipt_arms_active_turn(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        record = gate.record_m03_commit(commit1)
        self.assertEqual(record["schema"], orphan_gate.COMMIT_RECORD_SCHEMA)
        self.assertEqual(record["conversation"], CONVERSATION)
        self.assertEqual(record["turn"], TURN_1)
        self.assertEqual(record["receipt_sha256"], commit1["receipt_sha256"])
        self.assertEqual(gate.active_turn(CONVERSATION), TURN_1)
        self.assertEqual(gate.active_turns, {CONVERSATION: TURN_1})

    def test_rollback_receipt_registers_dead_turn_and_disarms(self):
        _, _, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        record = gate.record_m03_rollback(rollback2)
        self.assertEqual(record["schema"], orphan_gate.ROLLBACK_RECORD_SCHEMA)
        self.assertEqual(record["turn"], TURN_2)
        self.assertEqual(record["conversation"], CONVERSATION)
        self.assertEqual(
            record["reason"], m03.REASON_CRASH_AFTER_EFFECT
        )
        self.assertEqual(
            record["rollback_digest"],
            orphan_gate.sha_hex(orphan_gate.canonical(dict(rollback2))),
        )
        self.assertIn(TURN_2, gate.rollback_registry[CONVERSATION])
        # The crash rewound the conversation: no active turn until M03 commits.
        self.assertIsNone(gate.active_turn(CONVERSATION))

    def test_duplicate_commit_registration_is_idempotent(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        first = gate.record_m03_commit(commit1)
        before = gate.digest
        second = gate.record_m03_commit(commit1)
        self.assertEqual(first, second)
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.active_turn(CONVERSATION), TURN_1)

    def test_tampered_receipt_seal_refused(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        before = gate.digest
        tampered = dict(rollback2)
        tampered["receipt_sha256"] = "0" * 64
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.record_m03_rollback(tampered)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_M03_RECEIPT_INVALID)
        # Body tampering without re-sealing is refused the same way.
        retampered = dict(rollback2)
        retampered["reason"] = "FORGED"
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(retampered)
        self.assertEqual(gate.digest, before)
        self.assertNotIn(CONVERSATION, gate.rollback_registry)

    def test_resealed_semantic_forgeries_refused(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        before = gate.digest
        # A rolled-back receipt carrying a turn result is contradictory.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(
                reseal(rollback2, turn_result={"applied": True})
            )
        # A rolled-back receipt must record a refusal reason.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(reseal(rollback2, reason=""))
        # The rollback_safe flag is load-bearing.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(reseal(rollback2, rollback_safe=False))
        # A committed receipt carries no refusal reason and an object result.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_commit(reseal(commit1, reason="unexpected"))
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_commit(reseal(commit1, turn_result="not-an-object"))
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.rollback_registry, {})

    def test_wrong_status_schema_and_field_set_refused(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        # A COMMITTED receipt is not rollback evidence and vice versa.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(commit1)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_commit(rollback2)
        # Unknown M03 schema string.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(
                reseal(rollback2, schema="jarvis.m03.some-other-boundary.v1")
            )
        # Missing field.
        dropped = {k: v for k, v in rollback2.items() if k != "kind"}
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(dropped)
        # Unknown extra field (re-sealed, so only the field set is wrong).
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.record_m03_rollback(reseal(rollback2, extra_field=1))
        self.assertEqual(gate.rollback_registry, {})

    def test_malformed_identities_and_types_refused(self):
        _, _, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        for forged in (
            reseal(rollback2, conversation_id="not-hex"),
            reseal(rollback2, idempotency_key="A" * 32),  # uppercase: refused
            reseal(rollback2, epoch=True),  # bool epoch, never an int
            reseal(rollback2, epoch=-1),
            reseal(rollback2, request_sha256="0" * 63),
            reseal(rollback2, source_refs=[]),
            reseal(rollback2, source_refs="PRODUCT:F02"),
        ):
            with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
                gate.record_m03_rollback(forged)
            self.assertEqual(ctx.exception.reason, orphan_gate.REASON_M03_RECEIPT_INVALID)
        for garbage in (None, "receipt", 42, [], {}):
            with self.assertRaises(orphan_gate.OrphanBindingRefusal):
                gate.record_m03_rollback(garbage)
        self.assertEqual(gate.rollback_registry, {})

    def test_commit_after_rollback_conflict_refused(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        before = gate.digest
        forged_commit2 = reseal(
            rollback2, status=m03.RECEIPT_COMMITTED, reason="",
            turn_result={"applied": True},
        )
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.record_m03_commit(forged_commit2)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_COMMIT_AFTER_ROLLBACK)
        self.assertEqual(gate.digest, before)
        self.assertIsNone(gate.active_turn(CONVERSATION))

    def test_rollback_for_active_turn_conflict_refused(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        before = gate.digest
        forged_rollback1 = reseal(
            commit1, status=m03.RECEIPT_ROLLED_BACK, reason="FORGED",
            turn_result=None,
        )
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.record_m03_rollback(forged_rollback1)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_ROLLBACK_CONFLICT)
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.active_turn(CONVERSATION), TURN_1)

    def test_two_different_commit_receipts_for_same_turn_refused(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        before = gate.digest
        conflicting = reseal(commit1, turn_result={"applied": True, "extra": 1})
        self.assertNotEqual(
            conflicting["receipt_sha256"], commit1["receipt_sha256"]
        )
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.record_m03_commit(conflicting)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_COMMIT_CONFLICT)
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.active_turn(CONVERSATION), TURN_1)


class OrphanBindingRefusalTests(unittest.TestCase):
    """N nominal -- a confirmation bound to a rolled-back turn never executes."""

    def test_confirmation_on_rolled_back_turn_refused_without_receipt(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        request = make_request(turn=TURN_2)
        confirmation = make_confirmation(request, CONF_ID_2)
        digest_before = gate.digest
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, confirmation)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_ROLLED_BACK)
        # Acceptance: no confirmation receipt, no binding, byte-identical state.
        self.assertEqual(gate.confirmation_receipts, {})
        self.assertEqual(gate.binding_count, 0)
        self.assertEqual(gate.digest, digest_before)
        verdict = gate.evaluate(request, confirmation)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_TURN_ROLLED_BACK)
        self.assertTrue(verdict["rolled_back"])
        self.assertIsNone(verdict["active_turn"])

    def test_refusal_detail_carries_rollback_evidence(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        request = make_request(turn=TURN_2)
        confirmation = make_confirmation(request, CONF_ID_2)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, confirmation)
        self.assertIn(TURN_2, ctx.exception.detail)
        record = gate.rollback_registry[CONVERSATION][TURN_2]
        self.assertEqual(record["receipt_sha256"], rollback2["receipt_sha256"])
        self.assertEqual(record["reason"], m03.REASON_CRASH_AFTER_EFFECT)

    def test_rolled_back_turn_precedence_over_turn_currency(self):
        """A dead turn id reports TURN_ROLLED_BACK even when disarmed anyway."""
        _, _, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        gate.record_m03_rollback(rollback2)
        request = make_request(turn=TURN_2)
        confirmation = make_confirmation(request, CONF_ID_2)
        verdict = gate.evaluate(request, confirmation)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_TURN_ROLLED_BACK)
        self.assertTrue(verdict["rolled_back"])

    def test_active_turn_confirmation_still_binds(self):
        """Control: the gate refuses only the orphan case, not everything."""
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        digest_before = gate.digest
        receipt = gate.bind(request, confirmation)
        self.assertEqual(receipt["schema"], orphan_gate.CONFIRMATION_RECEIPT_SCHEMA)
        self.assertEqual(receipt["turn"], TURN_1)
        self.assertEqual(receipt["confirmation_id"], CONF_ID_1)
        self.assertTrue(gate.verify_confirmation_receipt(receipt))
        self.assertEqual(gate.binding_count, 1)
        self.assertEqual(len(gate.confirmation_receipts), 1)
        self.assertNotEqual(gate.digest, digest_before)
        verdict = gate.evaluate(request, confirmation)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_BOUND)
        self.assertTrue(verdict["replay"])

    def test_binding_replay_returns_original_receipt_without_second(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        first = gate.bind(request, confirmation)
        before = gate.digest
        second = gate.bind(request, confirmation)
        self.assertEqual(first, second)
        self.assertEqual(gate.binding_count, 1)
        self.assertEqual(len(gate.confirmation_receipts), 1)
        self.assertEqual(gate.digest, before)

    def test_second_different_confirmation_for_bound_turn_refused(self):
        """One binding per turn: a new confirmation id is refused, purely."""
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        gate.bind(request, make_confirmation(request, CONF_ID_1))
        before = gate.digest
        intruder = make_confirmation(request, CONF_ID_2)
        verdict = gate.evaluate(request, intruder)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_CONFIRMATION_DUPLICATE)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, intruder)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_CONFIRMATION_DUPLICATE)
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.binding_count, 1)
        self.assertEqual(len(gate.confirmation_receipts), 1)


class CrashedTurnReplayTests(unittest.TestCase):
    """N nominal -- replaying a crashed turn id returns the original rollback."""

    def test_replay_returns_original_rollback_record(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        original = gate.rollback_registry[CONVERSATION][TURN_2]
        before = gate.digest
        first = gate.replay_rolled_back_turn(CONVERSATION, TURN_2)
        second = gate.replay_rolled_back_turn(CONVERSATION, TURN_2)
        self.assertEqual(first, original)
        self.assertEqual(second, original)
        self.assertEqual(first["receipt_sha256"], rollback2["receipt_sha256"])
        self.assertEqual(first["reason"], m03.REASON_CRASH_AFTER_EFFECT)
        # No second confirmation binding, no mutation at all.
        self.assertEqual(gate.binding_count, 0)
        self.assertEqual(gate.confirmation_receipts, {})
        self.assertEqual(gate.digest, before)

    def test_m03_duplicate_replay_is_rejected_and_gate_untouched(self):
        fix, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        before = gate.digest
        ack = fix.replay_rejected(TURN_2, {"n": 2})
        self.assertEqual(ack["schema"], m03.ACK_SCHEMA)
        self.assertEqual(ack["status"], m03.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m03.REASON_ROLLBACK_REPLAY)
        self.assertEqual(ack["idempotency_key"], TURN_2)
        self.assertEqual(gate.digest, before)
        # The gate still refuses a confirmation bound to the crashed turn id.
        request = make_request(turn=TURN_2)
        confirmation = make_confirmation(request, CONF_ID_2)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, confirmation)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_ROLLED_BACK)
        self.assertEqual(
            gate.replay_rolled_back_turn(CONVERSATION, TURN_2)["receipt_sha256"],
            rollback2["receipt_sha256"],
        )

    def test_replay_does_not_revive_or_rebind_the_dead_turn(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        gate.replay_rolled_back_turn(CONVERSATION, TURN_2)
        gate.replay_rolled_back_turn(CONVERSATION, TURN_2)
        request = make_request(turn=TURN_2)
        confirmation = make_confirmation(request, CONF_ID_2)
        verdict = gate.evaluate(request, confirmation)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_TURN_ROLLED_BACK)
        self.assertEqual(gate.binding_count, 0)

    def test_replay_unknown_or_malformed_turn_refused(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        before = gate.digest
        # A committed-but-never-rolled-back turn has nothing to replay.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.replay_rolled_back_turn(CONVERSATION, TURN_1)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ROLLED_BACK)
        # The rollback of another conversation does not carry over.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.replay_rolled_back_turn(OTHER_CONVERSATION, TURN_2)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ROLLED_BACK)
        # Malformed 32-hex identities are refused before any lookup.
        for conversation, turn in (
            ("nope", TURN_2),
            (CONVERSATION, "zz"),
            (None, TURN_2),
            (CONVERSATION, 42),
        ):
            with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
                gate.replay_rolled_back_turn(conversation, turn)
            self.assertEqual(ctx.exception.reason, orphan_gate.REASON_ID_INVALID)
        self.assertEqual(gate.digest, before)


class StaleConfirmationFailClosedTests(unittest.TestCase):
    """X negative -- the pre-rollback confirmation fails closed, unmutated."""

    def test_stale_pre_rollback_confirmation_refused_turn_not_active(self):
        fix, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        # Before the rollback reaches the gate the pair would bind.
        self.assertEqual(gate.evaluate(request, confirmation)["status"],
                         orphan_gate.VERDICT_BOUND)
        gate.record_m03_rollback(rollback2)
        digest_before = gate.digest
        verdict = gate.evaluate(request, confirmation)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_TURN_NOT_ACTIVE)
        self.assertFalse(verdict["rolled_back"])
        self.assertIsNone(verdict["active_turn"])
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, confirmation)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ACTIVE)
        self.assertEqual(gate.digest, digest_before)
        self.assertEqual(gate.confirmation_receipts, {})
        self.assertEqual(gate.binding_count, 0)

    def test_pre_rollback_binding_survives_but_is_unusable(self):
        """Fail closed dominates replay: no reuse after the rollback."""
        fix, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        receipt = gate.bind(request, confirmation)
        gate.record_m03_rollback(rollback2)
        digest_before = gate.digest
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            gate.bind(request, confirmation)
        # Not a replay: the conversation is disarmed, so the stale pair is
        # refused with TURN_NOT_ACTIVE even though the binding still exists.
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ACTIVE)
        self.assertEqual(gate.digest, digest_before)
        # Non-deletion: the earlier binding and its receipt are preserved.
        self.assertEqual(gate.binding_count, 1)
        self.assertEqual(gate.confirmation_receipts[CONF_ID_1], receipt)
        self.assertTrue(gate.verify_confirmation_receipt(receipt))

    def test_no_active_turn_refuses_every_confirmation(self):
        _, _, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        gate.record_m03_rollback(rollback2)
        before = gate.digest
        cases = (
            (TURN_1, orphan_gate.REASON_TURN_NOT_ACTIVE),
            # Precedence: the crashed turn id reports the orphan reason.
            (TURN_2, orphan_gate.REASON_TURN_ROLLED_BACK),
            (TURN_4, orphan_gate.REASON_TURN_NOT_ACTIVE),
        )
        for turn, expected_reason in cases:
            request = make_request(turn=turn)
            confirmation = make_confirmation(request, CONF_ID_1)
            verdict = gate.evaluate(request, confirmation)
            self.assertEqual(verdict["reason"], expected_reason)
            with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
                gate.bind(request, confirmation)
            self.assertEqual(ctx.exception.reason, expected_reason)
        self.assertEqual(gate.digest, before)
        self.assertEqual(gate.binding_count, 0)

    def test_repeated_stale_refusals_are_pure(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        digests = set()
        for _ in range(3):
            with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
                gate.bind(request, confirmation)
            self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ACTIVE)
            digests.add(gate.digest)
        self.assertEqual(len(digests), 1)
        self.assertEqual(gate.confirmation_receipts, {})

    def test_rollback_disarms_only_its_own_conversation(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        # Another conversation was never armed: refused there too...
        other_request = make_request(turn=TURN_1, conversation=OTHER_CONVERSATION)
        other_confirmation = make_confirmation(other_request, CONF_ID_2)
        verdict = gate.evaluate(other_request, other_confirmation)
        self.assertEqual(verdict["reason"], orphan_gate.REASON_TURN_NOT_ACTIVE)
        # ...but the rollback registry holds only the crashed conversation.
        self.assertEqual(list(gate.rollback_registry), [CONVERSATION])
        self.assertEqual(gate.confirmation_receipts, {})


class NewerBindingPreservationTests(unittest.TestCase):
    """X negative -- a duplicate crash-rollback replay deletes nothing."""

    def setUp(self):
        (
            self.fix,
            self.commit1,
            self.commit2,
            self.rollback3,
            self.commit4,
        ) = fixture_newer_binding_after_rollback()
        self.gate = wire(
            orphan_gate.CockpitOrphanBindingRollbackGate(),
            self.commit1,
            self.commit2,
            self.rollback3,
            self.commit4,
        )
        self.request4 = make_request(turn=TURN_4)
        self.confirmation4 = make_confirmation(self.request4, CONF_ID_4)
        self.receipt4 = self.gate.bind(self.request4, self.confirmation4)
        self.original_record = self.gate.rollback_registry[CONVERSATION][TURN_3]

    def test_duplicate_rollback_replay_preserves_newer_binding(self):
        before = self.gate.digest
        replayed = self.gate.replay_rolled_back_turn(CONVERSATION, TURN_3)
        rerecorded = self.gate.record_m03_rollback(self.rollback3)
        self.assertEqual(replayed, self.original_record)
        self.assertEqual(rerecorded, self.original_record)
        # Idempotent: the duplicate replay mutates nothing at all.
        self.assertEqual(self.gate.digest, before)
        # The re-armed conversation is NOT disarmed by the duplicate.
        self.assertEqual(self.gate.active_turn(CONVERSATION), TURN_4)
        # The newer valid binding for a different turn id survives intact.
        binding4 = self.gate.bindings[CONVERSATION][TURN_4]
        self.assertEqual(
            binding4["binding_sha256"],
            orphan_gate.sha_hex(
                orphan_gate.canonical(
                    {k: binding4[k] for k in orphan_gate.BINDING_CORE_FIELDS}
                )
            ),
        )
        self.assertEqual(self.gate.confirmation_receipts[CONF_ID_4], self.receipt4)
        self.assertTrue(self.gate.verify_confirmation_receipt(self.receipt4))
        self.assertEqual(self.gate.binding_count, 1)
        # The same confirmation still replays against the preserved binding.
        again = self.gate.bind(self.request4, self.confirmation4)
        self.assertEqual(again, self.receipt4)
        self.assertEqual(self.gate.binding_count, 1)

    def test_m03_duplicate_replay_does_not_touch_gate_binding(self):
        before = self.gate.digest
        ack = self.fix.replay_rejected(TURN_3, {"n": 3})
        self.assertEqual(ack["status"], m03.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m03.REASON_ROLLBACK_REPLAY)
        self.assertEqual(self.gate.digest, before)
        self.assertEqual(self.gate.active_turn(CONVERSATION), TURN_4)
        self.assertEqual(self.gate.binding_count, 1)
        request3 = make_request(turn=TURN_3)
        confirmation3 = make_confirmation(request3, CONF_ID_3)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            self.gate.bind(request3, confirmation3)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_ROLLED_BACK)

    def test_forged_duplicate_rollback_refused_and_binding_intact(self):
        before = self.gate.digest
        forged = reseal(self.rollback3, reason="DIFFERENT_CRASH")
        self.assertNotEqual(forged["receipt_sha256"], self.rollback3["receipt_sha256"])
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            self.gate.record_m03_rollback(forged)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_ROLLBACK_CONFLICT)
        self.assertEqual(self.gate.digest, before)
        self.assertEqual(self.gate.binding_count, 1)
        self.assertEqual(
            self.gate.rollback_registry[CONVERSATION][TURN_3], self.original_record
        )

    def test_new_rollback_rearms_fail_closed_and_preserves_binding(self):
        """A *new* crash disarms the conversation but deletes no binding."""
        rollback5 = self.fix.crash_and_rollback(TURN_5, {"n": 5})
        self.gate.record_m03_rollback(rollback5)
        self.assertIsNone(self.gate.active_turn(CONVERSATION))
        # The TURN_4 binding can no longer be used -- but is not deleted.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            self.gate.bind(self.request4, self.confirmation4)
        self.assertEqual(ctx.exception.reason, orphan_gate.REASON_TURN_NOT_ACTIVE)
        self.assertEqual(self.gate.binding_count, 1)
        self.assertIn(CONF_ID_4, self.gate.confirmation_receipts)
        # A later commit re-arms the conversation on a fresh turn.
        commit6 = self.fix.commit(TURN_6, {"n": 6})
        self.gate.record_m03_commit(commit6)
        self.assertEqual(self.gate.active_turn(CONVERSATION), TURN_6)
        request6 = make_request(turn=TURN_6)
        confirmation6 = make_confirmation(request6, CONF_ID_6)
        receipt6 = self.gate.bind(request6, confirmation6)
        self.assertEqual(receipt6["turn"], TURN_6)
        self.assertEqual(self.gate.binding_count, 2)
        # Both bindings for their different turn ids coexist.
        self.assertIn(TURN_4, self.gate.bindings[CONVERSATION])
        self.assertIn(TURN_6, self.gate.bindings[CONVERSATION])


class StructuralAndBoundaryTests(unittest.TestCase):
    """B boundary -- sibling contract reasons propagate; garbage never binds."""

    def setUp(self):
        _, self.commit1, self.rollback2 = fixture_committed_then_rolled_back()
        self.gate = wire(
            orphan_gate.CockpitOrphanBindingRollbackGate(), self.commit1,
            self.rollback2,
        )

    def assert_refused(self, request, confirmation, reason):
        before = self.gate.digest
        verdict = self.gate.evaluate(request, confirmation)
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], reason)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal) as ctx:
            self.gate.bind(request, confirmation)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(self.gate.digest, before)
        self.assertEqual(self.gate.confirmation_receipts, {})

    def test_turn_mismatch_between_request_and_confirmation(self):
        request = make_request(turn=TURN_1)
        other = make_request(turn=TURN_2)
        confirmation = make_confirmation(other, CONF_ID_2)
        self.assert_refused(
            request, confirmation, binding_gate.ERROR_TURN_MISMATCH
        )

    def test_missing_paraphrase_digest_blocks_execution(self):
        request = make_request(turn=TURN_1)
        broken = {k: v for k, v in request.items() if k != "paraphrase_sha256"}
        confirmation = make_confirmation(request, CONF_ID_1)
        self.assert_refused(
            broken, confirmation, binding_gate.ERROR_PARAPHRASE_MISSING
        )

    def test_forged_confirmation_seal_refused(self):
        request = make_request(turn=TURN_1)
        confirmation = dict(make_confirmation(request, CONF_ID_1))
        confirmation["confirmation_sha256"] = "0" * 64
        self.assert_refused(
            request, confirmation, binding_gate.ERROR_CONFIRMATION_SEAL_MISMATCH
        )

    def test_not_explicit_confirmation_refused(self):
        request = make_request(turn=TURN_1)
        confirmation = binding_gate.build_confirmation(
            conversation=request["conversation"],
            turn=request["turn"],
            action_id=request["action_id"],
            paraphrase_sha256=request["paraphrase_sha256"],
            confirmation_id=CONF_ID_1,
            explicit=False,
        )
        self.assert_refused(
            request, confirmation, binding_gate.ERROR_CONFIRMATION_NOT_EXPLICIT
        )

    def test_malformed_ids_and_non_mapping_inputs_refused(self):
        # A raw dict with a malformed turn id (not validated at build time).
        broken_turn = dict(make_request(turn=TURN_1))
        broken_turn["turn"] = "nope"
        self.assert_refused(broken_turn, None, binding_gate.ERROR_TURN_INVALID)
        self.assert_refused(None, None, binding_gate.ERROR_NOT_MAPPING)
        verdict = self.gate.evaluate("not-a-request", ["nope"])
        self.assertEqual(verdict["status"], orphan_gate.VERDICT_REFUSED)
        self.assertEqual(verdict["reason"], binding_gate.ERROR_NOT_MAPPING)

    def test_action_mismatch_and_paraphrase_unbound(self):
        request = make_request(turn=TURN_1)
        other_action = make_request(turn=TURN_1, action_id="a" * 32)
        confirmation = make_confirmation(other_action, CONF_ID_1)
        self.assert_refused(request, confirmation, binding_gate.ERROR_ACTION_MISMATCH)
        other_paraphrase = make_request(turn=TURN_1, paraphrase="Autre intention.")
        confirmation = make_confirmation(other_paraphrase, CONF_ID_1)
        self.assert_refused(
            request, confirmation, binding_gate.ERROR_PARAPHRASE_BOND
        )

    def test_gate_schema_and_boundary_purity(self):
        self.assertEqual(orphan_gate.SCHEMA,
                         "jarvis.m05-cockpit-confirm-orphan-binding-rollback-gate.v1")
        self.assertEqual(list(orphan_gate.SOURCE_REFS), ["PRODUCT:F05"])
        # Schema separation from both integration targets.
        self.assertNotEqual(orphan_gate.SCHEMA, binding_gate.SCHEMA)
        self.assertNotEqual(orphan_gate.SCHEMA, m03.SCHEMA)
        self.assertNotEqual(
            orphan_gate.CONFIRMATION_RECEIPT_SCHEMA, binding_gate.EXECUTION_SCHEMA
        )
        # Stdlib-first purity: the module imports nothing beyond the allowed
        # stdlib helpers and its REUSEd sibling contract.
        imported = {
            name
            for name, value in vars(orphan_gate).items()
            if isinstance(value, types.ModuleType)
        }
        self.assertEqual(
            imported, {"json", "hashlib", "re", "copy", "binding_gate"}
        )


class DeterminismAndDigestTests(unittest.TestCase):
    """C determinism -- identical sequences, identical digests; refusals pure."""

    def test_same_operation_sequence_yields_same_digest(self):
        _, commit1, _ = fixture_committed_then_rolled_back()
        gate_a = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        gate_b = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        receipt_a = gate_a.bind(request, confirmation)
        receipt_b = gate_b.bind(request, confirmation)
        self.assertEqual(receipt_a, receipt_b)
        self.assertEqual(gate_a.digest, gate_b.digest)
        self.assertEqual(
            orphan_gate.export_json(gate_a.evaluate(request, confirmation)),
            orphan_gate.export_json(gate_b.evaluate(request, confirmation)),
        )

    def test_digest_tracks_commit_binding_and_rollback(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = orphan_gate.CockpitOrphanBindingRollbackGate()
        d0 = gate.digest
        gate.record_m03_commit(commit1)
        d1 = gate.digest
        self.assertNotEqual(d0, d1)
        request = make_request(turn=TURN_1)
        confirmation = make_confirmation(request, CONF_ID_1)
        gate.bind(request, confirmation)
        d2 = gate.digest
        self.assertNotEqual(d1, d2)
        gate.record_m03_rollback(rollback2)
        d3 = gate.digest
        self.assertNotEqual(d2, d3)
        # Every refusal afterwards is pure: the digest stays byte-identical.
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.bind(request, confirmation)  # TURN_NOT_ACTIVE (disarmed)
        with self.assertRaises(orphan_gate.OrphanBindingRefusal):
            gate.bind(
                make_request(turn=TURN_2),
                make_confirmation(make_request(turn=TURN_2), CONF_ID_2),
            )  # TURN_ROLLED_BACK (orphan)
        self.assertEqual(gate.digest, d3)

    def test_export_json_round_trip(self):
        _, commit1, rollback2 = fixture_committed_then_rolled_back()
        gate = wire(orphan_gate.CockpitOrphanBindingRollbackGate(), commit1, rollback2)
        refused = gate.evaluate(make_request(turn=TURN_2),
                                make_confirmation(make_request(turn=TURN_2), CONF_ID_2))
        exported = orphan_gate.export_json(refused)
        self.assertEqual(json.loads(exported), refused)
        self.assertEqual(orphan_gate.export_json(json.loads(exported)), exported)
        record = gate.replay_rolled_back_turn(CONVERSATION, TURN_2)
        self.assertEqual(json.loads(orphan_gate.export_json(record)), record)

    def test_stable_reason_constants(self):
        self.assertEqual(orphan_gate.REASON_TURN_ROLLED_BACK, "TURN_ROLLED_BACK")
        self.assertEqual(orphan_gate.REASON_TURN_NOT_ACTIVE, "TURN_NOT_ACTIVE")
        self.assertEqual(orphan_gate.REASON_CONFIRMATION_DUPLICATE,
                         "CONFIRMATION_DUPLICATE")
        self.assertEqual(orphan_gate.M03_ROLLBACK_REPLAY_REASON,
                         m03.REASON_ROLLBACK_REPLAY)
        self.assertEqual(orphan_gate.M03_RECEIPT_SCHEMA, m03.RECEIPT_SCHEMA)
        self.assertEqual(orphan_gate.M03_STATUS_ROLLED_BACK, m03.RECEIPT_ROLLED_BACK)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
