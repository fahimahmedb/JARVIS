"""Substantive positive/negative tests for the typed resolution outcome candidate.

Stdlib unittest only. No skips, no network, no provider, no production file is
executed or modified: the real workshop.py/chat.py are only read as static
contract anchors, mirroring the mission requirement to reuse the actual
interfaces rather than invent incompatible ones.

Verification:
    python3 -m unittest discover -s candidate_next/m03 \
        -p test_owner3_m03_workshop_resolution_outcome.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner3_m03_workshop_resolution_outcome as cand
from owner3_m03_workshop_resolution_outcome import (  # noqa: F401
    ACTION_EMIT_RULE_TEXT,
    ACTION_HOLD_NO_MODEL_PERMISSION,
    ACTION_HOLD_UNKNOWN,
    ACTION_MODEL_FALLBACK,
    ACTION_REJECT_REVOKED,
    NO_RULE,
    REJECTED_REVOKED,
    REASON_INTEGRITY_UNVERIFIED,
    REASON_MODEL_PERMISSION_STALE,
    REASON_MODEL_UNAVAILABLE,
    REASON_NO_ACTIVE_RULE,
    REASON_RULE_VERIFIED,
    REASON_SOURCE_REVOKED,
    ROLLBACK_REASON,
    UNKNOWN,
    VALID,
    Blocked,
    Decision,
    ModelPermission,
    ResolutionLedger,
    ResolutionOutcome,
    RollbackWitness,
    advance,
    choose_next_action,
    resolve_typed,
)

ROOT = Path(__file__).resolve().parents[2]
WORKSHOP_SRC = (ROOT / "deploy" / "conversation" / "workshop.py").read_text(
    encoding="utf-8"
)
CHAT_SRC = (ROOT / "deploy" / "conversation" / "chat.py").read_text(encoding="utf-8")

TURN = "turn-1"
OPEN_GATE = ModelPermission(ready=True, authorized=True, fresh_for=TURN)
LIVE_ROW = {
    "id": "ab12",
    "epoch": 1,
    "target": "bilan",
    "status": "live",
    "build": "rel-7",
    "candidate": "fingerprint-x",
}


class FakeHooks:
    """Exact real call surface of workshop.resolve(), driven by fixtures."""

    def __init__(
        self,
        *,
        selected=("M05", "bilan"),
        active_key="ab12",
        row=None,
        get_error=None,
        verify_error=None,
        run_error=None,
        text="Texte exact de la règle",
        report=None,
    ):
        self.selected = selected
        self.active_key = active_key
        self.row = dict(LIVE_ROW) if row is None else row
        self.get_error = get_error
        self.verify_error = verify_error
        self.run_error = run_error
        self.text = text
        self.report = {"candidate": "fingerprint-x"} if report is None else report
        self.rollbacks = []

    def select(self, question):
        return self.selected

    def current(self, db, epoch, target):
        return self.active_key

    def get(self, db, epoch, key):
        if self.get_error is not None:
            raise self.get_error
        return dict(self.row)

    def verify(self, row):
        if self.verify_error is not None:
            raise self.verify_error
        return {"target": row["target"]}, dict(self.report)

    def run(self, plan, role, docs):
        if self.run_error is not None:
            raise self.run_error
        return self.text

    def rollback(self, db, row, reason):
        self.rollbacks.append((row.get("id"), reason))


def valid_outcome(text="Texte exact de la règle"):
    return ResolutionOutcome(
        status=VALID,
        reason=REASON_RULE_VERIFIED,
        text=text,
        receipt={
            "skill": "ab12",
            "candidate": "fingerprint-x",
            "version": "rel-7",
            "model": None,
            "model_evidence": "verified_git_fields",
            "model_calls": 0,
        },
        trial="ab12",
        role="M05",
        target="bilan",
    )


def uncertain_outcome(status=UNKNOWN):
    reason = (
        REASON_INTEGRITY_UNVERIFIED if status == UNKNOWN else REASON_SOURCE_REVOKED
    )
    stage = "verify_run" if status == UNKNOWN else "status"
    return ResolutionOutcome(
        status=status,
        reason=reason,
        trial="ab12",
        role="M05",
        target="bilan",
        rollback=RollbackWitness(
            trial="ab12", stage=stage, error="Blocked: Résultat non conforme"
        ),
    )


class TypedResolutionTests(unittest.TestCase):
    def resolve(self, hooks, question="/jalon M05", docs=None):
        return resolve_typed(None, 1, question, [] if docs is None else docs, hooks)

    def test_no_rule_when_nothing_selected(self):
        outcome = self.resolve(FakeHooks(selected=None))
        self.assertEqual(outcome.status, NO_RULE)
        self.assertEqual(outcome.reason, REASON_NO_ACTIVE_RULE)
        self.assertIsNone(outcome.text)
        self.assertIsNone(outcome.receipt)
        self.assertIsNone(outcome.rollback)

    def test_no_rule_when_no_active_key(self):
        outcome = self.resolve(FakeHooks(active_key=""))
        self.assertEqual(outcome.status, NO_RULE)
        self.assertIsNone(outcome.rollback)

    def test_no_rule_rollback_witness_is_forbidden(self):
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=NO_RULE,
                reason=REASON_NO_ACTIVE_RULE,
                rollback=RollbackWitness(trial="ab12", stage="status", error="x"),
            )

    def test_valid_emits_exact_text_and_zero_model_receipt(self):
        hooks = FakeHooks()
        outcome = self.resolve(hooks)
        self.assertEqual(outcome.status, VALID)
        self.assertEqual(outcome.text, hooks.text)  # exact text, byte for byte
        self.assertEqual(
            set(outcome.receipt),
            {"skill", "candidate", "version", "model", "model_evidence", "model_calls"},
        )
        self.assertIsNone(outcome.receipt["model"])
        self.assertEqual(outcome.receipt["model_calls"], 0)
        self.assertEqual(outcome.receipt["model_evidence"], "verified_git_fields")
        self.assertEqual(outcome.receipt["skill"], "ab12")
        self.assertEqual(outcome.receipt["version"], "rel-7")
        self.assertEqual(hooks.rollbacks, [])

    def test_valid_decision_needs_no_model_permission(self):
        outcome = self.resolve(FakeHooks())
        decision = choose_next_action(outcome, TURN, permission=None)
        self.assertEqual(decision.action, ACTION_EMIT_RULE_TEXT)
        self.assertEqual(decision.reason, REASON_RULE_VERIFIED)
        self.assertFalse(decision.allows_model_call)

    def test_revoked_source_maps_rejected_revoked_with_witness(self):
        hooks = FakeHooks(row={**LIVE_ROW, "status": "rolled_back"})
        outcome = self.resolve(hooks)
        self.assertEqual(outcome.status, REJECTED_REVOKED)
        self.assertEqual(outcome.reason, REASON_SOURCE_REVOKED)
        self.assertIsNotNone(outcome.rollback)
        self.assertEqual(outcome.rollback.stage, "status")
        self.assertEqual(outcome.rollback.error, "Version inactive")
        self.assertEqual(hooks.rollbacks, [("ab12", ROLLBACK_REASON)])

    def test_invalid_build_maps_unknown_with_witness(self):
        hooks = FakeHooks(verify_error=Blocked("La version du service a changé"))
        outcome = self.resolve(hooks)
        self.assertEqual(outcome.status, UNKNOWN)
        self.assertEqual(outcome.reason, REASON_INTEGRITY_UNVERIFIED)
        self.assertEqual(outcome.rollback.stage, "verify_run")
        self.assertIn("La version du service a changé", outcome.rollback.error)
        self.assertEqual(hooks.rollbacks, [("ab12", ROLLBACK_REASON)])

    def test_invalid_plan_or_report_maps_unknown(self):
        # report missing "candidate" -> KeyError, exactly like the real receipt build.
        outcome = self.resolve(FakeHooks(report={"other": 1}))
        self.assertEqual(outcome.status, UNKNOWN)
        self.assertIsNone(outcome.text)
        self.assertIsNone(outcome.receipt)

    def test_nonconforming_report_maps_unknown(self):
        outcome = self.resolve(
            FakeHooks(verify_error=Blocked("Résultat non conforme"))
        )
        self.assertEqual(outcome.status, UNKNOWN)

    def test_execution_failure_maps_unknown(self):
        outcome = self.resolve(FakeHooks(run_error=ValueError("boom")))
        self.assertEqual(outcome.status, UNKNOWN)
        self.assertIn("ValueError: boom", outcome.rollback.error)

    def test_integrity_witness_can_never_authorize_fallback(self):
        with self.assertRaises(Blocked):
            RollbackWitness(
                trial="ab12",
                stage="verify_run",
                error="x",
                model_fallback_authorized=True,
            )

    def test_unknown_trial_error_propagates_like_real_get(self):
        hooks = FakeHooks(get_error=Blocked("Essai inconnu"))
        with self.assertRaisesRegex(Blocked, "Essai inconnu"):
            self.resolve(hooks)
        self.assertEqual(hooks.rollbacks, [])


class NextActionChooserTests(unittest.TestCase):
    def test_no_rule_fallback_requires_fresh_ready_authorized_permission(self):
        outcome = resolve_typed(
            None, 1, "/jalon M05", [], FakeHooks(selected=None, active_key="")
        )
        decision = choose_next_action(outcome, TURN, OPEN_GATE)
        self.assertEqual(decision.action, ACTION_MODEL_FALLBACK)
        self.assertEqual(decision.reason, REASON_NO_ACTIVE_RULE)
        self.assertTrue(decision.allows_model_call)

    def test_no_rule_holds_without_permission_object(self):
        outcome = resolve_typed(None, 1, "q", [], FakeHooks(selected=None))
        decision = choose_next_action(outcome, TURN, permission=None)
        self.assertEqual(decision.action, ACTION_HOLD_NO_MODEL_PERMISSION)
        self.assertEqual(decision.reason, REASON_MODEL_PERMISSION_STALE)
        self.assertFalse(decision.allows_model_call)

    def test_no_rule_fallback_refused_when_not_ready(self):
        outcome = resolve_typed(None, 1, "q", [], FakeHooks(selected=None))
        gate = ModelPermission(ready=False, authorized=True, fresh_for=TURN)
        decision = choose_next_action(outcome, TURN, gate)
        self.assertEqual(decision.action, ACTION_HOLD_NO_MODEL_PERMISSION)
        self.assertFalse(decision.allows_model_call)

    def test_no_rule_fallback_refused_when_not_authorized(self):
        outcome = resolve_typed(None, 1, "q", [], FakeHooks(selected=None))
        gate = ModelPermission(ready=True, authorized=False, fresh_for=TURN)
        decision = choose_next_action(outcome, TURN, gate)
        self.assertEqual(decision.action, ACTION_HOLD_NO_MODEL_PERMISSION)
        self.assertFalse(decision.allows_model_call)

    def test_no_rule_fallback_refused_when_permission_not_fresh(self):
        outcome = resolve_typed(None, 1, "q", [], FakeHooks(selected=None))
        stale = ModelPermission(ready=True, authorized=True, fresh_for="another-turn")
        decision = choose_next_action(outcome, TURN, stale)
        self.assertEqual(decision.action, ACTION_HOLD_NO_MODEL_PERMISSION)
        self.assertFalse(decision.allows_model_call)

    def test_revoked_rule_never_reaches_model_even_with_open_gate(self):
        outcome = resolve_typed(
            None, 1, "q", [], FakeHooks(row={**LIVE_ROW, "status": "revoked"})
        )
        decision = choose_next_action(outcome, TURN, OPEN_GATE)
        self.assertEqual(decision.action, ACTION_REJECT_REVOKED)
        self.assertEqual(decision.reason, REASON_SOURCE_REVOKED)
        self.assertFalse(decision.allows_model_call)

    def test_unknown_rule_never_reaches_model_even_with_open_gate(self):
        outcome = resolve_typed(
            None, 1, "q", [], FakeHooks(verify_error=Blocked("Résultat non conforme"))
        )
        decision = choose_next_action(outcome, TURN, OPEN_GATE)
        self.assertEqual(decision.action, ACTION_HOLD_UNKNOWN)
        self.assertEqual(decision.reason, REASON_INTEGRITY_UNVERIFIED)
        self.assertFalse(decision.allows_model_call)

    def test_rejection_reasons_are_distinct_from_unavailable_model(self):
        self.assertNotIn(REASON_SOURCE_REVOKED, cand.MODEL_REASONS)
        self.assertNotIn(REASON_INTEGRITY_UNVERIFIED, cand.MODEL_REASONS)
        self.assertNotEqual(REASON_SOURCE_REVOKED, REASON_MODEL_UNAVAILABLE)
        self.assertNotEqual(REASON_INTEGRITY_UNVERIFIED, REASON_MODEL_UNAVAILABLE)
        self.assertNotEqual(REASON_SOURCE_REVOKED, REASON_INTEGRITY_UNVERIFIED)
        self.assertIn(REASON_MODEL_UNAVAILABLE, cand.MODEL_REASONS)
        self.assertIn(REASON_MODEL_PERMISSION_STALE, cand.MODEL_REASONS)

    def test_advance_emits_receipt_only_for_valid(self):
        ledger = ResolutionLedger()
        valid = valid_outcome()
        decision, receipt = advance(valid, TURN, OPEN_GATE, ledger)
        self.assertEqual(decision.action, ACTION_EMIT_RULE_TEXT)
        self.assertEqual(receipt, valid.receipt)
        self.assertEqual(ledger.emit_count, 1)
        for outcome in (uncertain_outcome(UNKNOWN), uncertain_outcome(REJECTED_REVOKED)):
            decision, receipt = advance(outcome, TURN, OPEN_GATE, ledger)
            self.assertIsNone(receipt)
            self.assertFalse(decision.allows_model_call)
        self.assertEqual(ledger.emit_count, 1)

    def test_decision_construction_rejects_mismatched_pairings(self):
        with self.assertRaises(Blocked):
            Decision(ACTION_MODEL_FALLBACK, REASON_INTEGRITY_UNVERIFIED, UNKNOWN, True)
        with self.assertRaises(Blocked):
            Decision(ACTION_REJECT_REVOKED, REASON_MODEL_UNAVAILABLE, REJECTED_REVOKED, False)
        with self.assertRaises(Blocked):
            Decision(ACTION_EMIT_RULE_TEXT, REASON_RULE_VERIFIED, VALID, True)


class ReplayIdempotenceTests(unittest.TestCase):
    def test_repeated_emit_does_not_duplicate_side_effect(self):
        ledger = ResolutionLedger()
        outcome = valid_outcome()
        first = ledger.emit_once(outcome)
        second = ledger.emit_once(outcome)
        third = ledger.emit_once(valid_outcome())
        self.assertEqual(first, second)
        self.assertEqual(first, third)
        self.assertEqual(ledger.emit_count, 1)

    def test_repeated_outcome_resolution_is_stable(self):
        hooks = FakeHooks(verify_error=Blocked("Résultat non conforme"))
        first = resolve_typed(None, 1, "q", [], hooks)
        second = resolve_typed(None, 1, "q", [], hooks)
        self.assertEqual(first.status, second.status)
        self.assertEqual(first.id, second.id)
        self.assertEqual(first.rollback.id, second.rollback.id)

    def test_repeated_rollback_evidence_does_not_duplicate_side_effect(self):
        hooks = FakeHooks(verify_error=Blocked("Résultat non conforme"))
        ledger = ResolutionLedger()
        outcome = resolve_typed(None, 1, "q", [], hooks, ledger)
        self.assertEqual(ledger.note_rollback(outcome.rollback), 1)
        self.assertEqual(ledger.note_rollback(outcome.rollback), 1)
        replay = resolve_typed(None, 1, "q", [], hooks, ledger)
        self.assertEqual(ledger.note_rollback(replay.rollback), 1)
        self.assertEqual(ledger.rollback_count, 1)
        # The rollback side effect itself ran exactly once despite the replay.
        self.assertEqual(hooks.rollbacks, [("ab12", ROLLBACK_REASON)])
        self.assertEqual(outcome.id, replay.id)

    def test_replay_of_revoked_outcome_rolls_back_once(self):
        hooks = FakeHooks(row={**LIVE_ROW, "status": "revoked"})
        ledger = ResolutionLedger()
        resolve_typed(None, 1, "q", [], hooks, ledger)
        resolve_typed(None, 1, "q", [], hooks, ledger)
        self.assertEqual(hooks.rollbacks, [("ab12", ROLLBACK_REASON)])
        self.assertEqual(ledger.rollback_count, 1)

    def test_replay_never_promotes_uncertain_rule(self):
        ledger = ResolutionLedger()
        for outcome in (uncertain_outcome(UNKNOWN), uncertain_outcome(REJECTED_REVOKED)):
            self.assertFalse(ledger.promote_once(outcome))
            self.assertFalse(ledger.promote_once(outcome))
        self.assertFalse(
            ledger.promote_once(
                ResolutionOutcome(status=NO_RULE, reason=REASON_NO_ACTIVE_RULE)
            )
        )
        self.assertEqual(ledger.promote_count, 0)

    def test_valid_promotion_happens_at_most_once(self):
        ledger = ResolutionLedger()
        outcome = valid_outcome()
        self.assertTrue(ledger.promote_once(outcome))
        self.assertFalse(ledger.promote_once(outcome))
        self.assertFalse(ledger.promote_once(valid_outcome()))
        self.assertEqual(ledger.promote_count, 1)

    def test_emit_refused_for_uncertain_outcome(self):
        ledger = ResolutionLedger()
        with self.assertRaises(Blocked):
            ledger.emit_once(uncertain_outcome(UNKNOWN))
        with self.assertRaises(Blocked):
            ledger.emit_once(uncertain_outcome(REJECTED_REVOKED))
        with self.assertRaises(Blocked):
            ledger.emit_once(ResolutionOutcome(status=NO_RULE, reason=REASON_NO_ACTIVE_RULE))
        self.assertEqual(ledger.emit_count, 0)
        self.assertEqual(ledger.promote_count, 0)

    def test_rollback_note_requires_witness(self):
        ledger = ResolutionLedger()
        with self.assertRaises(Blocked):
            ledger.note_rollback(None)
        self.assertEqual(ledger.rollback_count, 0)


class CandidateConstructionTests(unittest.TestCase):
    def test_unknown_status_refused(self):
        with self.assertRaises(Blocked):
            ResolutionOutcome(status="PROMOTED", reason=REASON_RULE_VERIFIED)

    def test_valid_without_text_refused(self):
        receipt = dict(valid_outcome().receipt)
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=VALID,
                reason=REASON_RULE_VERIFIED,
                text="",
                receipt=receipt,
                trial="ab12",
            )

    def test_valid_with_nonzero_model_receipt_refused(self):
        receipt = dict(valid_outcome().receipt)
        receipt["model_calls"] = 1
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=VALID,
                reason=REASON_RULE_VERIFIED,
                text="t",
                receipt=receipt,
                trial="ab12",
            )

    def test_valid_with_named_model_refused(self):
        receipt = dict(valid_outcome().receipt)
        receipt["model"] = "Qwen3.5-4B-Q4_K_M"
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=VALID,
                reason=REASON_RULE_VERIFIED,
                text="t",
                receipt=receipt,
                trial="ab12",
            )

    def test_valid_with_rollback_witness_refused(self):
        witness = RollbackWitness(trial="ab12", stage="verify_run", error="x")
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=VALID,
                reason=REASON_RULE_VERIFIED,
                text="t",
                receipt=dict(valid_outcome().receipt),
                trial="ab12",
                rollback=witness,
            )

    def test_active_rule_rejection_without_witness_refused(self):
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=UNKNOWN,
                reason=REASON_INTEGRITY_UNVERIFIED,
                trial="ab12",
            )
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=REJECTED_REVOKED,
                reason=REASON_SOURCE_REVOKED,
                trial="ab12",
            )

    def test_status_and_reason_must_agree(self):
        witness = RollbackWitness(trial="ab12", stage="verify_run", error="x")
        with self.assertRaises(Blocked):
            ResolutionOutcome(
                status=UNKNOWN,
                reason=REASON_SOURCE_REVOKED,
                trial="ab12",
                rollback=witness,
            )

    def test_witness_reason_must_match_real_rollback(self):
        with self.assertRaises(Blocked):
            RollbackWitness(trial="ab12", stage="status", error="x", reason="custom")


class ContractAnchorTests(unittest.TestCase):
    """Static anchors: the candidate mirrors the real, versioned interfaces."""

    def test_workshop_resolve_still_returns_ambiguous_none(self):
        body = WORKSHOP_SRC.split("def resolve(db, epoch, question, docs):", 1)[1]
        body = body.split("def step(", 1)[0]
        self.assertEqual(body.count("return None"), 3)
        self.assertIn('rollback(db, row, "Retour de sécurité, intégrité de la règle ou des sources")', body)
        self.assertIn('require(row["status"] == "live", "Version inactive")', body)
        self.assertIn('"model_calls": 0', body)
        self.assertIn('"model_evidence": "verified_git_fields"', body)

    def test_chat_process_interprets_none_as_model_call(self):
        self.assertIn("elif result is None:", CHAT_SRC)
        self.assertIn(
            "answer, usage, *observations = generate(messages)", CHAT_SRC
        )
        self.assertIn('identity["model_calls"] = 1', CHAT_SRC)
        self.assertIn("answer, identity = result", CHAT_SRC)

    def test_candidate_receipt_matches_real_literal(self):
        real = WORKSHOP_SRC.split("return text, {", 1)[1].split("}", 1)[0]
        for key in ("skill", "candidate", "version", "model", "model_evidence", "model_calls"):
            self.assertIn('"%s"' % key, real)
        self.assertEqual(
            set(cand.RECEIPT_KEYS),
            {"skill", "candidate", "version", "model", "model_evidence", "model_calls"},
        )


if __name__ == "__main__":
    unittest.main()
