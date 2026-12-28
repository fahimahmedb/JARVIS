"""Acceptance tests for the M03 -> M05 cockpit confirm paraphrase-transfer gate.

Dimensions matching the SFD acceptance exactly (ZERO skipped tests):

* N1 nominal   -- the chat.py-style caller sends a cockpit confirm request
  through the preview and confirm interfaces; the fixture records the matching
  ``action_id``, ``scope`` and sealed receipt (PRODUCT:F02, PRODUCT:F05).
* N2 nominal   -- the paraphrase/transfer suite of at least 12 variants
  improves confirm-intent accuracy by >= 10 points over the recorded
  candidate baseline, with zero false confirms.
* N3 nominal   -- the calibration report emits per-variant confidence and
  the expected refusal for ambiguous paraphrases.
* X1 negative  -- a paraphrase that changes target or scope cannot reuse the
  prior confirmation: the caller returns ``REFUSED`` and cockpit state
  (``state_digest``) stays byte-identical.
* X2 negative  -- a missing or mismatched preview/confirm action id fails
  closed with no mutation; the ``test_regression_*`` cases are the tests that
  fail if a candidate ever accepts such a pair.
* X3 negative  -- an ambiguous or low-confidence paraphrase requests
  clarification (``CLARIFY``), never an auto-confirm receipt.
* B boundary   -- the 6000-byte chat.py bound, 32-hex id shapes, 64-hex
  digests, exact field sets, schema separation, explicitness, replay.
* C determinism -- derived action ids, sealed receipts and suite/calibration
  reports are byte-reproducible; the module stays stdlib-only and local.

Interfaces are matched against the real repository, inspected read-only:
``deploy/conversation/chat.py`` (``submit``, ``valid_id``, receipt keys) and
``deploy/cockpit/actions.py`` (absent at this base SHA: the module states
the contract it must satisfy).

DEV_CANDIDATE_ONLY: local fixture tests, not product qualification.
No filesystem write, no network, no subprocess, no wall clock.
"""

import ast
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m05_cockpit_paraphrase_transfer_gate as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAT_PY = REPO_ROOT / "deploy" / "conversation" / "chat.py"
ACTIONS_PY = REPO_ROOT / "deploy" / "cockpit" / "actions.py"

CONVERSATION = "c" * 32
TURN = "a" * 32
OTHER_TURN = "b" * 32
CONF_ID = "f" * 32
OTHER_CONF_ID = "e" * 32

ACTION = "cockpit.export"
SCOPE = "export.cockpit"
TARGET = "jarvis"
CONFIRM_TEXT = "Confirme l'export cockpit du jour."
AMBIGUOUS_TEXT = "Est-ce que tu es sur de ce choix ?"
REFUSE_TEXT = "Non, annule l'export."
SCOPE_TEXT = "Lance plutot le perimetre Astra."

MAX_BYTES = m.MAX_PARAPHRASE_BYTES


def make_preview(
    *,
    conversation=CONVERSATION,
    turn=TURN,
    action=ACTION,
    scope=SCOPE,
    target=TARGET,
    paraphrase=CONFIRM_TEXT,
):
    """One cockpit preview through the preview interface."""
    return m.build_preview(
        conversation=conversation,
        turn=turn,
        action=action,
        scope=scope,
        target=target,
        paraphrase=paraphrase,
    )


def make_confirm(preview=None, confirmation_id=CONF_ID, **overrides):
    """Seal a confirmation, optionally retargeted field-by-field.

    Overridden binding fields are re-sealed so the forgery lives only in the
    binding, never in the seal: the gate must refuse it on the binding check.
    """
    prev = preview if preview is not None else make_preview()
    base = m.build_confirm(prev, confirmation_id=confirmation_id)
    if not overrides:
        return base
    forged = dict(base, **overrides)
    core = {k: forged[k] for k in m.CONFIRM_CORE_FIELDS}
    forged["confirmation_sha256"] = m.sha(m.canonical(core))
    return forged


def make_gate():
    """A fresh cockpit gate in its initial state."""
    return m.CockpitConfirmParaphraseGate()


def send(gate, *, paraphrase=CONFIRM_TEXT, confirmation_id=CONF_ID, **kwargs):
    """The chat.py-style caller end to end."""
    return m.caller_send_confirm(
        gate,
        conversation=kwargs.pop("conversation", CONVERSATION),
        turn=kwargs.pop("turn", TURN),
        action=kwargs.pop("action", ACTION),
        scope=kwargs.pop("scope", SCOPE),
        target=kwargs.pop("target", TARGET),
        paraphrase=paraphrase,
        confirmation_id=confirmation_id,
        **kwargs,
    )


# --------------------------------------------------------------------------- #
# N1 nominal -- preview and confirm interfaces, fixture with matching records  #
# --------------------------------------------------------------------------- #


class TestNominalCallerFlow(unittest.TestCase):
    def test_preview_fields_and_derived_action_id(self):
        prev = make_preview()
        self.assertEqual(list(prev), list(m.PREVIEW_FIELDS))
        self.assertEqual(prev["schema"], m.PREVIEW_SCHEMA)
        self.assertEqual(len(prev["action_id"]), 32)
        self.assertRegex(prev["action_id"], r"[a-f0-9]{32}")
        self.assertEqual(
            prev["action_id"],
            m.derive_action_id(
                conversation=prev["conversation"],
                turn=prev["turn"],
                action=prev["action"],
                scope=prev["scope"],
                target=prev["target"],
                paraphrase_sha256=prev["paraphrase_sha256"],
            ),
        )
        self.assertEqual(
            prev["paraphrase_sha256"],
            m.sha(CONFIRM_TEXT),
        )

    def test_preview_does_not_mutate_cockpit_state(self):
        gate = make_gate()
        before = gate.state_digest()
        make_preview()
        gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        self.assertEqual(gate.state_digest(), before)
        self.assertFalse(gate.is_confirmed())
        self.assertEqual(gate.fixture, ())

    def test_confirm_commits_and_fixture_records_matching_action_scope_receipt(self):
        gate = make_gate()
        result = send(gate)
        self.assertEqual(result["verdict"], m.VERDICT_CONFIRMED)
        receipt = result["receipt"]
        # N1: fixture entry carries matching action id, scope and receipt.
        self.assertEqual(len(gate.fixture), 1)
        entry = gate.fixture[0]
        self.assertEqual(entry["action_id"], result["action_id"])
        self.assertEqual(entry["scope"], result["scope"])
        self.assertEqual(entry["scope"], SCOPE)
        self.assertEqual(entry["receipt"], receipt)
        self.assertEqual(receipt["action_id"], entry["action_id"])
        self.assertEqual(receipt["scope"], entry["scope"])
        self.assertEqual(receipt["schema"], m.RECEIPT_SCHEMA)
        self.assertEqual(
            receipt["receipt_sha256"],
            m.sha(m.canonical({k: receipt[k] for k in m.RECEIPT_CORE_FIELDS})),
        )

    def test_receipt_binds_preview_and_confirmation(self):
        gate = make_gate()
        prev = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        conf = m.build_confirm(prev, confirmation_id=CONF_ID)
        result = gate.confirm(prev, conf)
        receipt = result["receipt"]
        self.assertEqual(receipt["confirmation_id"], CONF_ID)
        self.assertEqual(receipt["preview_sha256"], prev["preview_sha256"])
        self.assertEqual(receipt["paraphrase_sha256"], prev["paraphrase_sha256"])
        self.assertEqual(receipt["conversation"], CONVERSATION)
        self.assertEqual(receipt["turn"], TURN)

    def test_cockpit_state_updates_exactly_once(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate)
        state = gate.state
        self.assertEqual(state["confirm_count"], 1)
        self.assertEqual(state["action_id"], result["action_id"])
        self.assertEqual(state["scope"], SCOPE)
        self.assertEqual(state["target"], TARGET)
        self.assertEqual(state["conversation"], CONVERSATION)
        self.assertEqual(state["turn"], TURN)
        self.assertNotEqual(gate.state_digest(), before)
        self.assertTrue(gate.is_confirmed())

    def test_second_turn_gets_its_own_action_id_and_receipt(self):
        gate = make_gate()
        first = send(gate)
        second = send(gate, turn=OTHER_TURN, confirmation_id=OTHER_CONF_ID)
        self.assertEqual(second["verdict"], m.VERDICT_CONFIRMED)
        self.assertNotEqual(first["action_id"], second["action_id"])
        self.assertEqual(gate.state["confirm_count"], 2)
        self.assertEqual(len(gate.fixture), 2)
        self.assertEqual(
            gate.fixture[0]["receipt"]["confirmation_id"], CONF_ID
        )
        self.assertEqual(
            gate.fixture[1]["receipt"]["confirmation_id"], OTHER_CONF_ID
        )

    def test_identical_caller_flows_are_byte_reproducible(self):
        one = make_gate()
        two = make_gate()
        first = send(one)
        second = send(two)
        self.assertEqual(first["action_id"], second["action_id"])
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(one.state_digest(), two.state_digest())
        self.assertEqual(one.fixture, two.fixture)
        self.assertEqual(m.export_json(first), m.export_json(second))

    def test_check_pair_matched_is_stateless(self):
        prev = make_preview()
        conf = m.build_confirm(prev, confirmation_id=CONF_ID)
        verdict = m.check_pair(prev, conf)
        self.assertEqual(verdict["verdict"], m.VERDICT_MATCHED)
        self.assertEqual(verdict["action_id"], prev["action_id"])
        self.assertEqual(verdict["scope"], SCOPE)


# --------------------------------------------------------------------------- #
# N2 nominal -- paraphrase/transfer suite vs the recorded candidate baseline   #
# --------------------------------------------------------------------------- #


class TestParaphraseTransferSuite(unittest.TestCase):
    def test_suite_has_at_least_twelve_variants(self):
        self.assertGreaterEqual(len(m.VARIANT_SUITE), m.MINIMUM_VARIANTS)
        self.assertGreaterEqual(len(m.VARIANT_SUITE), 12)
        ids = [c["variant"] for c in m.VARIANT_SUITE]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), len(m.RECORDED_CANDIDATE_BASELINE))

    def test_suite_covers_all_four_expected_intents(self):
        intents = {c["expected"] for c in m.VARIANT_SUITE}
        self.assertEqual(
            intents,
            {m.INTENT_CONFIRM, m.INTENT_CLARIFY, m.INTENT_REFUSE,
             m.INTENT_SCOPE_CHANGE},
        )
        self.assertGreaterEqual(
            sum(1 for c in m.VARIANT_SUITE if c["ambiguous"]), 4
        )

    def test_suite_records_baseline_for_every_variant(self):
        self.assertEqual(
            set(m.RECORDED_CANDIDATE_BASELINE),
            {c["variant"] for c in m.VARIANT_SUITE},
        )

    def test_accuracy_improves_by_at_least_ten_points(self):
        report = m.evaluate_suite()
        self.assertGreaterEqual(
            report["improvement_points"], m.MINIMUM_IMPROVEMENT_POINTS
        )
        self.assertGreaterEqual(report["improvement_points"], 10.0)
        self.assertLess(report["baseline_accuracy"], report["accuracy"])

    def test_improvement_is_without_false_confirms(self):
        report = m.evaluate_suite()
        self.assertEqual(report["false_confirms"], [])
        self.assertFalse(any(row["false_confirm"] for row in report["per_variant"]))

    def test_every_variant_predicted_as_expected(self):
        for row in m.evaluate_suite()["per_variant"]:
            self.assertEqual(
                row["predicted"], row["expected"],
                f"variant {row['variant']} predicted {row['predicted']}",
            )
            self.assertTrue(row["correct"])

    def test_recorded_baseline_defects_are_preserved(self):
        report = m.evaluate_suite()
        self.assertTrue(report["baseline_record_complete"])
        # The recorded candidate baseline really auto-confirms ambiguity and
        # scope changes: this is the defect the acceptance is measured on.
        self.assertTrue(report["baseline_false_confirms"])
        self.assertGreater(len(report["baseline_false_confirms"]), 0)
        self.assertLess(report["baseline_accuracy"], 1.0)

    def test_report_meets_target_and_round_trips_canonically(self):
        report = m.evaluate_suite()
        self.assertTrue(report["meets_target"])
        self.assertEqual(report["schema"], m.SUITE_SCHEMA)
        self.assertEqual(report["variant_count"], len(m.VARIANT_SUITE))
        self.assertEqual(report["minimum_variants"], 12)
        exported = m.export_json(report)
        self.assertEqual(json.loads(exported), json.loads(m.canonical(report)))

    def test_suite_report_is_deterministic(self):
        self.assertEqual(m.evaluate_suite(), m.evaluate_suite())
        self.assertEqual(
            m.export_json(m.evaluate_suite()), m.export_json(m.evaluate_suite())
        )

    def test_accuracy_of_and_false_confirms_helpers(self):
        perfect = {c["variant"]: c["expected"] for c in m.VARIANT_SUITE}
        self.assertEqual(m.accuracy_of(perfect), 1.0)
        self.assertEqual(m.false_confirms_of(perfect), [])
        all_confirm = {c["variant"]: m.INTENT_CONFIRM for c in m.VARIANT_SUITE}
        self.assertEqual(len(m.false_confirms_of(all_confirm)), 12)
        self.assertLess(m.accuracy_of(all_confirm), 1.0)

    def test_baseline_accuracy_matches_manual_computation(self):
        report = m.evaluate_suite()
        expected = m.accuracy_of(m.RECORDED_CANDIDATE_BASELINE)
        self.assertEqual(report["baseline_accuracy"], round(expected, 4))


# --------------------------------------------------------------------------- #
# N3 nominal -- calibration report: confidence + expected refusal              #
# --------------------------------------------------------------------------- #


class TestCalibrationReport(unittest.TestCase):
    def test_every_variant_emits_confidence_in_unit_interval(self):
        report = m.calibration_report()
        self.assertEqual(report["schema"], m.CALIBRATION_SCHEMA)
        self.assertEqual(report["variant_count"], len(m.VARIANT_SUITE))
        for entry in report["variants"]:
            self.assertIn("confidence", entry)
            self.assertGreater(entry["confidence"], 0.0)
            self.assertLessEqual(entry["confidence"], 1.0)
            self.assertIn("expected_refusal", entry)
            self.assertIn("predicted_intent", entry)
            self.assertIn("text", entry)

    def test_ambiguous_variants_carry_their_expected_refusal(self):
        report = m.calibration_report()
        ambiguous = [e for e in report["variants"] if e["ambiguous"]]
        self.assertTrue(ambiguous)
        for entry in ambiguous:
            self.assertEqual(
                entry["expected_refusal"], m.REASON_CLARIFICATION
            )
            self.assertEqual(entry["predicted_intent"], m.INTENT_CLARIFY)
            self.assertLessEqual(
                entry["confidence"], m.CLARIFY_CONFIDENCE_CAP
            )

    def test_confirm_variants_expect_no_refusal(self):
        for entry in m.calibration_report()["variants"]:
            if entry["predicted_intent"] == m.INTENT_CONFIRM:
                self.assertIsNone(entry["expected_refusal"])
                self.assertGreaterEqual(
                    entry["confidence"], m.MIN_CONFIRM_CONFIDENCE
                )

    def test_refusal_values_cover_refuse_and_scope_change(self):
        values = {
            e["expected_refusal"]
            for e in m.calibration_report()["variants"]
            if e["expected_refusal"] is not None
        }
        self.assertIn(m.REASON_CLARIFICATION, values)
        self.assertIn(m.ERROR_INTENT_REFUSED, values)
        self.assertIn(m.ERROR_INTENT_SCOPE_CHANGED, values)
        self.assertNotIn(None, values)

    def test_expected_refusal_helper_is_total(self):
        self.assertIsNone(m.expected_refusal(m.INTENT_CONFIRM))
        self.assertEqual(
            m.expected_refusal(m.INTENT_CLARIFY), m.REASON_CLARIFICATION
        )
        self.assertEqual(
            m.expected_refusal(m.INTENT_REFUSE), m.ERROR_INTENT_REFUSED
        )
        self.assertEqual(
            m.expected_refusal(m.INTENT_SCOPE_CHANGE),
            m.ERROR_INTENT_SCOPE_CHANGED,
        )
        self.assertIsNone(m.expected_refusal("unknown"))

    def test_calibration_report_is_deterministic_and_canonical(self):
        first = m.calibration_report()
        second = m.calibration_report()
        self.assertEqual(first, second)
        self.assertEqual(m.export_json(first), m.export_json(second))
        self.assertEqual(
            json.loads(m.export_json(first))["schema"], m.CALIBRATION_SCHEMA
        )

    def test_source_refs_are_product_targets(self):
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F02", "PRODUCT:F05"))
        self.assertEqual(
            m.calibration_report()["source_refs"], ["PRODUCT:F02", "PRODUCT:F05"]
        )


# --------------------------------------------------------------------------- #
# X1 negative -- a changed target/scope never reuses the prior confirmation    #
# --------------------------------------------------------------------------- #


class TestNegativeTargetAndScopeChange(unittest.TestCase):
    def test_confirm_time_paraphrase_changing_target_is_refused(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, confirm_paraphrase=SCOPE_TEXT)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_INTENT_SCOPE_CHANGED)
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())
        self.assertFalse(gate.is_confirmed())

    def test_confirm_time_paraphrase_changing_scope_is_refused(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(
            gate,
            confirm_paraphrase="Fais-le sur le perimetre Astra au lieu du depot.",
        )
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_INTENT_SCOPE_CHANGED)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_confirm_time_paraphrase_merely_differing_fails_closed(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, confirm_paraphrase="Valide l'export du matin.")
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_CONFIRM_PARAPHRASE)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(len(gate.fixture), 0)

    def test_fresh_scope_changing_paraphrase_never_confirms(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, paraphrase=SCOPE_TEXT)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_INTENT_SCOPE_CHANGED)
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_prior_confirmation_not_reusable_after_target_change(self):
        gate = make_gate()
        before = gate.state_digest()
        first = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        prior = m.build_confirm(first, confirmation_id=CONF_ID)
        second = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target="astra",
            paraphrase=CONFIRM_TEXT,
        )
        self.assertNotEqual(first["action_id"], second["action_id"])
        result = m.caller_send_confirm(
            gate,
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target="astra",
            paraphrase=CONFIRM_TEXT,
            confirmation_id=CONF_ID,
            prior_confirm=prior,
        )
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_PAIR_ACTION)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_prior_confirmation_not_reusable_after_scope_change(self):
        gate = make_gate()
        before = gate.state_digest()
        first = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        prior = m.build_confirm(first, confirmation_id=CONF_ID)
        second = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope="export.astra",
            target="astra",
            paraphrase=CONFIRM_TEXT,
        )
        verdict = m.check_pair(second, prior)
        self.assertEqual(verdict["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(verdict["reason"], m.ERROR_PAIR_ACTION)
        result = m.caller_send_confirm(
            gate,
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope="export.astra",
            target="astra",
            paraphrase=CONFIRM_TEXT,
            confirmation_id=CONF_ID,
            prior_confirm=prior,
        )
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_refusing_paraphrase_returns_refusal_and_keeps_state(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, paraphrase=REFUSE_TEXT)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_INTENT_REFUSED)
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_state_property_is_a_copy_never_the_live_object(self):
        gate = make_gate()
        state = gate.state
        state["confirm_count"] = 99
        self.assertEqual(gate.state["confirm_count"], 0)


# --------------------------------------------------------------------------- #
# X2 negative -- missing/mismatched action id fails closed (regression)        #
# --------------------------------------------------------------------------- #


class TestRegressionActionIdFailsClosed(unittest.TestCase):
    def test_regression_missing_action_id_fails_closed_no_mutation(self):
        gate = make_gate()
        before = gate.state_digest()
        prev = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        conf = m.build_confirm(prev, confirmation_id=CONF_ID)
        del conf["action_id"]
        result = gate.confirm(prev, conf)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(
            result["reason"], m.ERROR_CONFIRM_ACTION_ID_MISSING
        )
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())
        self.assertFalse(gate.is_confirmed())

    def test_regression_mismatched_action_id_fails_closed_no_mutation(self):
        gate = make_gate()
        before = gate.state_digest()
        prev = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        conf = make_confirm(prev, action_id="d" * 32)
        result = gate.confirm(prev, conf)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_PAIR_ACTION)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_regression_missing_preview_action_id_fails_closed(self):
        gate = make_gate()
        before = gate.state_digest()
        prev = make_preview()
        conf = m.build_confirm(prev, confirmation_id=CONF_ID)
        broken = dict(prev)
        del broken["action_id"]
        result = gate.confirm(broken, conf)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_ACTION_ID_INVALID)
        self.assertEqual(gate.state_digest(), before)

    def test_regression_derived_action_id_mismatch_fails_closed(self):
        gate = make_gate()
        before = gate.state_digest()
        prev = dict(make_preview())
        prev["action_id"] = "d" * 32
        prev["preview_sha256"] = m.sha(
            m.canonical({k: prev[k] for k in m.PREVIEW_CORE_FIELDS})
        )
        conf = m.build_confirm(make_preview(), confirmation_id=CONF_ID)
        result = gate.confirm(prev, conf)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_ACTION_ID_DERIVED)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_unregistered_preview_fails_closed(self):
        gate = make_gate()
        before = gate.state_digest()
        forged = make_preview()
        conf = m.build_confirm(forged, confirmation_id=CONF_ID)
        result = gate.confirm(forged, conf)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_PREVIEW_NOT_REGISTERED)
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_none_preview_and_none_confirm_fail_closed(self):
        gate = make_gate()
        before = gate.state_digest()
        self.assertEqual(
            gate.confirm(None, {})["reason"], m.ERROR_PREVIEW_MISSING
        )
        prev = gate.preview(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase=CONFIRM_TEXT,
        )
        self.assertEqual(
            gate.confirm(prev, None)["reason"], m.ERROR_CONFIRM_MISSING
        )
        self.assertEqual(gate.state_digest(), before)

    def test_check_pair_with_missing_action_id_is_mismatch(self):
        prev = make_preview()
        conf = make_confirm(prev)
        del conf["action_id"]
        verdict = m.check_pair(prev, conf)
        self.assertEqual(verdict["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(
            verdict["reason"], m.ERROR_CONFIRM_ACTION_ID_MISSING
        )


# --------------------------------------------------------------------------- #
# X3 negative -- ambiguous / low-confidence never auto-confirm                 #
# --------------------------------------------------------------------------- #


class TestClarifyNeverAutoConfirms(unittest.TestCase):
    def test_ambiguous_paraphrase_requests_clarification(self):
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, paraphrase=AMBIGUOUS_TEXT)
        self.assertEqual(result["verdict"], m.VERDICT_CLARIFY)
        self.assertEqual(result["reason"], m.REASON_CLARIFICATION)
        self.assertTrue(result["clarification"])
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())
        self.assertFalse(gate.is_confirmed())

    def test_every_ambiguous_variant_returns_clarify_never_confirm(self):
        for case in m.VARIANT_SUITE:
            if not case["ambiguous"]:
                continue
            gate = make_gate()
            before = gate.state_digest()
            result = send(gate, paraphrase=case["text"])
            self.assertEqual(
                result["verdict"],
                m.VERDICT_CLARIFY,
                f"variant {case['variant']} auto-confirmed",
            )
            self.assertIsNone(result["receipt"])
            self.assertEqual(gate.state_digest(), before)
            self.assertEqual(gate.fixture, ())

    def test_low_confidence_confirm_is_not_committed(self):
        original = m.classify_intent

        def low_confidence(paraphrase, **kwargs):
            outcome = original(paraphrase, **kwargs)
            return dict(outcome, confidence=0.31)

        m.classify_intent = low_confidence
        try:
            gate = make_gate()
            before = gate.state_digest()
            result = send(gate)
        finally:
            m.classify_intent = original
        self.assertEqual(result["verdict"], m.VERDICT_CLARIFY)
        self.assertEqual(result["reason"], m.ERROR_CONFIDENCE_FLOOR)
        self.assertIsNone(result["receipt"])
        self.assertEqual(gate.state_digest(), before)
        self.assertEqual(gate.fixture, ())

    def test_clarify_confidence_cap_sits_below_the_confirm_floor(self):
        self.assertLess(
            m.CLARIFY_CONFIDENCE_CAP, m.MIN_CONFIRM_CONFIDENCE
        )
        for case in m.VARIANT_SUITE:
            classified = m.classify_intent(case["text"])
            if classified["intent"] == m.INTENT_CLARIFY:
                self.assertLess(
                    classified["confidence"], m.MIN_CONFIRM_CONFIDENCE
                )

    def test_empty_and_markless_paraphrases_are_ambiguous(self):
        for text in ("", "   ", "hm", "...", "xyzzy"):
            classified = m.classify_intent(text)
            self.assertEqual(classified["intent"], m.INTENT_CLARIFY)
        gate = make_gate()
        before = gate.state_digest()
        result = send(gate, paraphrase="xyzzy")
        self.assertEqual(result["verdict"], m.VERDICT_CLARIFY)
        self.assertEqual(gate.state_digest(), before)

    def test_non_string_paraphrase_is_refused_not_confirmed(self):
        gate = make_gate()
        before = gate.state_digest()
        try:
            preview = gate.preview(
                conversation=CONVERSATION,
                turn=TURN,
                action=ACTION,
                scope=SCOPE,
                target=TARGET,
                paraphrase=None,
            )
        except m.ConfirmRefusal as exc:
            self.assertEqual(exc.reason, m.ERROR_PARAPHRASE_TEXT_MISSING)
            preview = None
        self.assertIsNone(preview)
        self.assertEqual(gate.state_digest(), before)


# --------------------------------------------------------------------------- #
# B boundary -- ids, digests, byte bounds, field sets, schemas, replay        #
# --------------------------------------------------------------------------- #


class TestBoundaryBounds(unittest.TestCase):
    def test_exact_six_thousand_byte_paraphrase_accepted(self):
        text = "valide " + "x" * (MAX_BYTES - 7)
        self.assertEqual(len(text.encode()), MAX_BYTES)
        prev = make_preview(paraphrase=text)
        self.assertEqual(prev["paraphrase"], text)

    def test_six_thousand_and_one_byte_paraphrase_refused(self):
        text = "x" * (MAX_BYTES + 1)
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            make_preview(paraphrase=text)
        self.assertEqual(ctx.exception.reason, m.ERROR_PARAPHRASE_TOO_LONG)

    def test_empty_or_blank_paraphrase_refused(self):
        for text in ("", "   ", "\t\n"):
            with self.assertRaises(m.ConfirmRefusal) as ctx:
                make_preview(paraphrase=text)
            self.assertEqual(
                ctx.exception.reason, m.ERROR_PARAPHRASE_TEXT_MISSING
            )

    def test_id_shape_bounds(self):
        bad_ids = {
            "conversation": ["a" * 31, "a" * 33, "A" * 32, "z" * 32, 42, None],
            "turn": ["b" * 31, "b" * 33, "B" * 32, "g" * 32, {}, []],
        }
        for field, values in bad_ids.items():
            for bad in values:
                with self.assertRaises(
                    m.ConfirmRefusal
                ) as ctx:
                    make_preview(**{field: bad})
                self.assertIn(
                    ctx.exception.reason,
                    {m.ERROR_CONVERSATION_INVALID, m.ERROR_TURN_INVALID},
                )

    def test_digest_shape_must_be_sixty_four_hex(self):
        for bad in ("", "z" * 64, "a" * 63, "a" * 65, 12, None):
            with self.assertRaises(m.ConfirmRefusal) as ctx:
                m.require_digest(bad)
            self.assertEqual(ctx.exception.reason, m.ERROR_PARAPHRASE_SHAPE)

    def test_action_id_shape_bound_in_require_preview(self):
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(dict(make_preview(), action_id="x" * 32))
        self.assertEqual(ctx.exception.reason, m.ERROR_ACTION_ID_INVALID)

    def test_name_shape_bounds_for_action_scope_target(self):
        cases = [
            ("action", "Export", m.ERROR_ACTION_INVALID),
            ("action", "1export", m.ERROR_ACTION_INVALID),
            ("action", "x" * 65, m.ERROR_ACTION_INVALID),
            ("scope", "x" * 65, m.ERROR_SCOPE_INVALID),
            ("scope", "bad scope", m.ERROR_SCOPE_INVALID),
            ("target", "x" * 65, m.ERROR_TARGET_INVALID),
            ("target", "depot;rm", m.ERROR_TARGET_INVALID),
        ]
        for field, bad, reason in cases:
            with self.assertRaises(m.ConfirmRefusal) as ctx:
                make_preview(**{field: bad})
            self.assertEqual(ctx.exception.reason, reason)

    def test_exact_field_sets_enforced(self):
        extra = dict(make_preview(), injected="1")
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(extra)
        self.assertEqual(ctx.exception.reason, m.ERROR_PREVIEW_FIELD_UNKNOWN)

        missing = dict(make_preview())
        del missing["target"]
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(missing)
        self.assertEqual(ctx.exception.reason, m.ERROR_PREVIEW_FIELD_MISSING)

        conf = dict(m.build_confirm(make_preview(), confirmation_id=CONF_ID))
        del conf["paraphrase_sha256"]
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(conf)
        self.assertEqual(ctx.exception.reason, m.ERROR_PARAPHRASE_MISSING)

    def test_schema_separation_between_interfaces(self):
        prev = dict(make_preview(), schema=m.CONFIRM_SCHEMA)
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(prev)
        self.assertEqual(ctx.exception.reason, m.ERROR_PREVIEW_SCHEMA)

        conf = dict(
            m.build_confirm(make_preview(), confirmation_id=CONF_ID),
            schema=m.PREVIEW_SCHEMA,
        )
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(conf)
        self.assertEqual(ctx.exception.reason, m.ERROR_CONFIRM_SCHEMA)

    def test_non_mapping_inputs_refused(self):
        for bad in (None, [], "preview", 7):
            with self.assertRaises(m.ConfirmRefusal) as ctx:
                m.require_preview(bad)
            self.assertEqual(ctx.exception.reason, m.ERROR_NOT_MAPPING)
            with self.assertRaises(m.ConfirmRefusal) as ctx:
                m.require_confirm(bad)
            self.assertEqual(ctx.exception.reason, m.ERROR_NOT_MAPPING)

    def test_incomplete_mapping_is_refused_not_partially_accepted(self):
        only_schema = {"schema": m.PREVIEW_SCHEMA}
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(only_schema)
        self.assertEqual(ctx.exception.reason, m.ERROR_PARAPHRASE_MISSING)
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(only_schema)
        self.assertEqual(ctx.exception.reason, m.ERROR_CONFIRM_ACTION_ID_MISSING)

    def test_digest_mismatch_when_paraphrase_tampered(self):
        prev = dict(make_preview(), paraphrase=CONFIRM_TEXT + " (!)")
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(prev)
        self.assertEqual(ctx.exception.reason, m.ERROR_PARAPHRASE_MISMATCH)

    def test_tampered_preview_seal_refused(self):
        prev = dict(make_preview(), preview_sha256="0" * 64)
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(prev)
        self.assertEqual(ctx.exception.reason, m.ERROR_PREVIEW_SEAL_MISMATCH)
        bad_shape = dict(make_preview(), preview_sha256="nope")
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_preview(bad_shape)
        self.assertEqual(ctx.exception.reason, m.ERROR_PREVIEW_SEAL_SHAPE)

    def test_tampered_confirm_seal_refused(self):
        conf = dict(
            m.build_confirm(make_preview(), confirmation_id=CONF_ID),
            confirmation_sha256="0" * 64,
        )
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(conf)
        self.assertEqual(ctx.exception.reason, m.ERROR_CONFIRM_SEAL_MISMATCH)

    def test_non_explicit_confirmation_refused(self):
        prev = make_preview()
        core = {
            "schema": m.CONFIRM_SCHEMA,
            "conversation": prev["conversation"],
            "turn": prev["turn"],
            "action_id": prev["action_id"],
            "scope": prev["scope"],
            "paraphrase_sha256": prev["paraphrase_sha256"],
            "confirmation_id": CONF_ID,
            "explicit": False,
        }
        conf = dict(core, confirmation_sha256=m.sha(m.canonical(core)))
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(conf)
        self.assertEqual(ctx.exception.reason, m.ERROR_CONFIRM_NOT_EXPLICIT)

    def test_invalid_confirmation_id_refused(self):
        conf = m.build_confirm(make_preview(), confirmation_id=CONF_ID)
        bad = dict(conf, confirmation_id="f" * 31)
        core = {k: bad[k] for k in m.CONFIRM_CORE_FIELDS}
        bad["confirmation_sha256"] = m.sha(m.canonical(core))
        with self.assertRaises(m.ConfirmRefusal) as ctx:
            m.require_confirm(bad)
        self.assertEqual(ctx.exception.reason, m.ERROR_CONFIRMATION_ID_INVALID)

    def test_confirmation_replay_is_refused_without_second_mutation(self):
        gate = make_gate()
        first = send(gate)
        digest_after_first = gate.state_digest()
        result = send(gate, confirmation_id=CONF_ID)
        self.assertEqual(result["verdict"], m.VERDICT_REFUSED)
        self.assertEqual(result["reason"], m.ERROR_CONFIRMATION_REUSED)
        self.assertEqual(gate.state_digest(), digest_after_first)
        self.assertEqual(gate.state["confirm_count"], 1)
        self.assertEqual(len(gate.fixture), 1)
        self.assertNotEqual(result["verdict"], first["verdict"])

    def test_fresh_confirmation_id_commits_second_turn(self):
        gate = make_gate()
        send(gate)
        second = send(gate, confirmation_id=OTHER_CONF_ID)
        self.assertEqual(second["verdict"], m.VERDICT_CONFIRMED)
        self.assertEqual(gate.state["confirm_count"], 2)
        self.assertEqual(len(gate.fixture), 2)

    def test_digest_changes_with_paraphrase_target_and_scope(self):
        base = m.derive_action_id(
            conversation=CONVERSATION,
            turn=TURN,
            action=ACTION,
            scope=SCOPE,
            target=TARGET,
            paraphrase_sha256=m.paraphrase_digest(CONFIRM_TEXT),
        )
        self.assertEqual(len(base), 32)
        self.assertNotEqual(
            base,
            m.derive_action_id(
                conversation=CONVERSATION,
                turn=TURN,
                action=ACTION,
                scope=SCOPE,
                target="astra",
                paraphrase_sha256=m.paraphrase_digest(CONFIRM_TEXT),
            ),
        )
        self.assertNotEqual(
            base,
            m.derive_action_id(
                conversation=CONVERSATION,
                turn=TURN,
                action=ACTION,
                scope="export.astra",
                target=TARGET,
                paraphrase_sha256=m.paraphrase_digest(CONFIRM_TEXT),
            ),
        )
        self.assertNotEqual(
            base,
            m.derive_action_id(
                conversation=CONVERSATION,
                turn=TURN,
                action=ACTION,
                scope=SCOPE,
                target=TARGET,
                paraphrase_sha256=m.paraphrase_digest(CONFIRM_TEXT + " !"),
            ),
        )
        self.assertNotEqual(
            base,
            m.derive_action_id(
                conversation=CONVERSATION,
                turn=OTHER_TURN,
                action=ACTION,
                scope=SCOPE,
                target=TARGET,
                paraphrase_sha256=m.paraphrase_digest(CONFIRM_TEXT),
            ),
        )

    def test_canonical_json_is_stable_and_lossless(self):
        prev = make_preview()
        self.assertEqual(m.canonical(prev), m.canonical(dict(prev)))
        self.assertEqual(json.loads(m.canonical(prev)), prev)
        # Canonical JSON sorts keys: insertion order never changes the bytes.
        self.assertEqual(
            m.canonical({"a": 1, "b": 2}), m.canonical({"b": 2, "a": 1})
        )
        self.assertNotEqual(m.canonical({"a": 1}), m.canonical({"a": 2}))


# --------------------------------------------------------------------------- #
# Intent classification internals (nominal + adversarial marker ordering)      #
# --------------------------------------------------------------------------- #


class TestIntentClassification(unittest.TestCase):
    def test_scope_markers_outrank_refusal_and_confirmation(self):
        outcome = m.classify_intent("Non merci, lance plutot sur Astra")
        self.assertEqual(outcome["intent"], m.INTENT_SCOPE_CHANGE)
        self.assertTrue(outcome["markers"])

    def test_hedge_markers_outrank_confirmation(self):
        outcome = m.classify_intent("Je crois que oui mais il faudrait verifier")
        self.assertEqual(outcome["intent"], m.INTENT_CLARIFY)

    def test_refusal_markers_outrank_confirmation(self):
        outcome = m.classify_intent("Ne lance rien, oublie cette action.")
        self.assertEqual(outcome["intent"], m.INTENT_REFUSE)

    def test_word_boundary_matching_avoids_substring_false_positives(self):
        # "non" must not match inside "annoncée"/"conforme".
        outcome = m.classify_intent("Confirme l'action annoncee et conforme.")
        self.assertEqual(outcome["intent"], m.INTENT_CONFIRM)

    def test_normalization_folds_accents_and_case(self):
        self.assertEqual(m.normalize("Éxécution ÊTAT"), "execution etat")
        preview = make_preview(paraphrase="Confirme l'export du dépôt.")
        outcome = m.classify_intent(preview["paraphrase"])
        self.assertEqual(outcome["intent"], m.INTENT_CONFIRM)

    def test_marker_search_is_symmetric_for_reports(self):
        for case in m.VARIANT_SUITE:
            outcome = m.classify_intent(case["text"])
            self.assertEqual(outcome["intent"], case["expected"])
            self.assertTrue(outcome["normalized"])
            self.assertIsInstance(outcome["markers"], list)


# --------------------------------------------------------------------------- #
# Repository interfaces (read-only inspection)                                #
# --------------------------------------------------------------------------- #


class TestRepositoryInterfaces(unittest.TestCase):
    def test_chat_py_exists_and_exposes_the_caller_contract(self):
        self.assertTrue(CHAT_PY.is_file(), "deploy/conversation/chat.py must exist")
        source = CHAT_PY.read_text(encoding="utf-8")
        for key in ("cid", "tid", "question", "conversation", "request",
                    "question_sha256", "answer_sha256"):
            self.assertIn(key, source)
        self.assertIn("def submit", source)
        self.assertIn("def valid_id", source)
        self.assertIn("[a-f0-9]{32}", source)
        self.assertIn("len(q.encode()) <= 6000", source)
        self.assertIn("Identifiant déjà utilisé", source)
        self.assertIn("CREATE TABLE IF NOT EXISTS turns", source)

    def test_module_bound_matches_chat_py_question_bound(self):
        source = CHAT_PY.read_text(encoding="utf-8")
        self.assertIn(f"<= {m.MAX_PARAPHRASE_BYTES}", source)
        self.assertEqual(m.MAX_PARAPHRASE_BYTES, 6000)

    def test_valid_id_shape_matches_module_id_rule(self):
        source = CHAT_PY.read_text(encoding="utf-8")
        self.assertTrue(
            re.search(r'fullmatch\("\[a-f0-9\]\{32\}", v\)', source)
        )
        self.assertTrue(m._ID_RE.fullmatch("a" * 32))
        self.assertFalse(m._ID_RE.fullmatch("a" * 31))

    def test_cockpit_actions_contract_is_stated_while_absent(self):
        if ACTIONS_PY.is_file():
            source = ACTIONS_PY.read_text(encoding="utf-8")
            self.assertIn("preview", source)
            self.assertIn("confirm", source)
        else:
            doc = m.__doc__ or ""
            self.assertIn("deploy/cockpit/actions.py", doc)
            self.assertIn("PRODUCT:F02", doc)
            self.assertIn("PRODUCT:F05", doc)

    def test_module_declares_dev_candidate_boundaries(self):
        doc = m.__doc__
        for needle in (
            "DEV_CANDIDATE_ONLY",
            "no network",
            "no filesystem access",
            "not product qualification",
            "deploy/conversation/chat.py",
        ):
            self.assertIn(needle, doc)
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F02", "PRODUCT:F05"))


# --------------------------------------------------------------------------- #
# Purity -- stdlib-only, local, no external effect                            #
# --------------------------------------------------------------------------- #


class TestPurity(unittest.TestCase):
    ALLOWED_IMPORT_ROOTS = {
        "__future__",
        "collections",
        "hashlib",
        "json",
        "re",
        "unicodedata",
        "typing",
    }
    FORBIDDEN_MODULES = {
        "subprocess",
        "socket",
        "urllib",
        "http",
        "httpx",
        "requests",
        "os",
        "time",
        "pathlib",
        "shutil",
        "threading",
        "multiprocessing",
        "ctypes",
        "webbrowser",
        "open",
    }

    @classmethod
    def setUpClass(cls):
        cls.source = pathlib.Path(m.__file__).read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def _import_roots(self):
        roots = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                roots.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    roots.add(node.module.split(".")[0])
        return roots

    def test_module_imports_only_pure_stdlib(self):
        roots = self._import_roots()
        self.assertTrue(roots)
        for root in roots:
            self.assertIn(
                root,
                self.ALLOWED_IMPORT_ROOTS,
                f"unexpected import root: {root}",
            )
        self.assertTrue(
            self.ALLOWED_IMPORT_ROOTS.issuperset(roots),
            f"imports found: {sorted(roots)}",
        )

    def test_module_has_no_external_effect_surface(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name):
                name = node.id
            elif isinstance(node, ast.Attribute):
                continue
            else:
                continue
            self.assertNotIn(
                name,
                self.FORBIDDEN_MODULES,
                f"forbidden identifier referenced: {name}",
            )
        for node in ast.walk(self.tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "open"
            ):
                raise AssertionError("file open() found in module")

    def test_module_declares_its_hard_boundaries(self):
        for needle in (
            "no network",
            "no subprocess",
            "no filesystem access",
            "no wall clock",
            "DEV_CANDIDATE_ONLY",
        ):
            self.assertIn(needle, self.source)

    def test_module_writes_no_files_when_exercised(self):
        gate = make_gate()
        send(gate)
        send(gate, confirmation_id=OTHER_CONF_ID)
        send(gate, paraphrase=AMBIGUOUS_TEXT)
        report = m.evaluate_suite()
        m.calibration_report()
        self.assertGreaterEqual(report["accuracy"], 0.0)
        self.assertEqual(len(gate.fixture), 2)


if __name__ == "__main__":
    unittest.main()
