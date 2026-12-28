"""Tests for the M03 -> M05 cockpit branch-switch confirmation focus gate.

Nominal, boundary, adversarial/negative and determinism coverage for
PRODUCT:F02.  Zero skips: every test executes.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m05"))

from v27_m03_m05_cockpit_branch_switch_confirm_focus_gate import (
    CONFIRMATION_SCHEMA,
    ERROR_ACTION_ID_INVALID,
    ERROR_BRANCH_INVALID,
    ERROR_BRANCH_MISMATCH,
    ERROR_BRANCH_NOOP,
    ERROR_CONFIRMATION_DUPLICATE,
    ERROR_CONFIRMATION_FIELD_MISSING,
    ERROR_CONFIRMATION_FIELD_UNKNOWN,
    ERROR_CONFIRMATION_NOT_EXPLICIT,
    ERROR_CONFIRMATION_PENDING_EXISTS,
    ERROR_CONFIRMATION_SCHEMA_MISMATCH,
    ERROR_CONFIRMATION_SEAL_MISMATCH,
    ERROR_CONFIRMATION_SEAL_SHAPE,
    ERROR_CONFIRMATION_TURN_STALE,
    ERROR_CONFIRMATION_UNKNOWN,
    ERROR_CONVERSATION_ALREADY_OPEN,
    ERROR_CONVERSATION_INVALID,
    ERROR_CONVERSATION_UNKNOWN,
    ERROR_FIELD_MISSING,
    ERROR_FIELD_UNKNOWN,
    ERROR_FOCUS_INVALID,
    ERROR_INVALIDATOR_FAILED,
    ERROR_NOT_MAPPING,
    ERROR_PARAPHRASE_MISSING,
    ERROR_PARAPHRASE_SHAPE,
    ERROR_SCHEMA_MISMATCH,
    ERROR_STALE_CONFIRM,
    ERROR_TURN_INVALID,
    ERROR_TURN_MISMATCH,
    ERROR_TURN_MISSING,
    EVENT_SCHEMA,
    FOCUS_COMPOSER,
    RECEIPT_KIND_STALE,
    RECEIPT_KIND_SWITCH,
    RECEIPT_REJECTED,
    RECEIPT_COMMITTED,
    SCHEMA,
    STEP_BRANCH_APPLIED,
    STEP_FOCUS_RESTORED,
    STEP_INVALIDATED,
    STEP_MATCHED,
    STEP_REJECTED,
    STEP_VALIDATED,
    STEP_VERIFIED,
    CONFIRMATION_PENDING,
    CONFIRMATION_SUPERSEDED,
    BranchSwitchRefusal,
    CockpitBranchSwitchConfirmFocusGate,
    build_branch_switch_event,
    build_confirmation,
    canonical,
    require_branch_switch_event,
    require_pending_confirmation,
    sha,
    verify_receipt,
)
import v27_m05_cockpit_confirmation_turn_binding_gate as m05_binding

# --- Fixtures (all ids: 32 lowercase hex; digests: 64 hex) -----------------

CONV = "1a2b3c4d" * 4
CONV_B = "5e6f7081" * 4
TURN = "2b3c4d5e" * 4
TURN_ALT = "90ab12cd" * 4
ACTION = "3456789a" * 4
CONF_ID = "abcdef01" * 4
CONF_ID_ALT = "13579bdf" * 4
DIGEST = "e3f4a5b6" * 8
BRANCH_A = "main"
BRANCH_B = "feature/cockpit-switch"


def make_event(
    conversation=CONV,
    from_branch=BRANCH_A,
    to_branch=BRANCH_B,
    turn=TURN,
    schema=EVENT_SCHEMA,
):
    return {
        "schema": schema,
        "conversation": conversation,
        "from_branch": from_branch,
        "to_branch": to_branch,
        "turn": turn,
    }


def make_confirmation(
    conversation=CONV,
    turn=TURN,
    action_id=ACTION,
    confirmation_id=CONF_ID,
    paraphrase_sha256=DIGEST,
    explicit=True,
):
    return build_confirmation(
        conversation,
        turn,
        action_id,
        paraphrase_sha256,
        confirmation_id,
        explicit=explicit,
    )


def raw_confirmation(
    conversation=CONV,
    turn=TURN,
    action_id=ACTION,
    confirmation_id=CONF_ID,
    paraphrase_sha256=DIGEST,
    explicit=True,
    schema=CONFIRMATION_SCHEMA,
):
    """Seal a confirmation without validating it, exactly like the raw M05
    builder: lets tests hand structurally defective input to the validator."""
    core = {
        "schema": schema,
        "conversation": conversation,
        "turn": turn,
        "action_id": action_id,
        "paraphrase_sha256": paraphrase_sha256,
        "confirmation_id": confirmation_id,
        "explicit": explicit,
    }
    return {**core, "confirmation_sha256": sha(canonical(core))}


def armed_gate(focus="branch-picker", with_confirmation=True):
    gate = CockpitBranchSwitchConfirmFocusGate(focus=focus)
    gate.open_branch(CONV, BRANCH_A, TURN)
    if with_confirmation:
        gate.arm_confirmation(make_confirmation())
    return gate


# --- Event validation -------------------------------------------------------


class TestEventValidation(unittest.TestCase):
    def test_builder_returns_exact_normalized_event(self):
        event = build_branch_switch_event(CONV, BRANCH_A, BRANCH_B, TURN)
        self.assertEqual(
            event,
            {
                "schema": EVENT_SCHEMA,
                "conversation": CONV,
                "from_branch": BRANCH_A,
                "to_branch": BRANCH_B,
                "turn": TURN,
            },
        )

    def test_builder_rejects_noop_like_require(self):
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            build_branch_switch_event(CONV, BRANCH_A, BRANCH_A, TURN)
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_NOOP)

    def test_not_mapping_variants(self):
        for value in (None, [], "event", 7, 3.5):
            with self.subTest(value=value):
                with self.assertRaises(BranchSwitchRefusal) as ctx:
                    require_branch_switch_event(value)
                self.assertEqual(ctx.exception.reason, ERROR_NOT_MAPPING)

    def test_missing_turn_reported_first(self):
        event = make_event()
        del event["turn"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_TURN_MISSING)

    def test_missing_turn_reported_even_with_other_missing(self):
        event = make_event()
        del event["turn"]
        del event["from_branch"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_TURN_MISSING)

    def test_missing_other_field(self):
        event = make_event()
        del event["to_branch"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_FIELD_MISSING)
        self.assertIn("to_branch", ctx.exception.detail)

    def test_empty_turn_is_invalid_not_missing(self):
        event = make_event(turn="")
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_TURN_INVALID)

    def test_unknown_field_refused(self):
        event = make_event()
        event["focus"] = "composer"
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_FIELD_UNKNOWN)

    def test_wrong_schema_refused(self):
        event = make_event(schema="jarvis.m03-cockpit-branch-switch-event.v2")
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(event)
        self.assertEqual(ctx.exception.reason, ERROR_SCHEMA_MISMATCH)

    def test_invalid_conversation_ids(self):
        for value in ("", "1A" * 16, "ab" * 15, "zz" * 16, 7, None, True):
            with self.subTest(value=value):
                with self.assertRaises(BranchSwitchRefusal) as ctx:
                    require_branch_switch_event(make_event(conversation=value))
                self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_INVALID)

    def test_invalid_turn_ids(self):
        for value in ("", "AB" * 16, "cd" * 15, "zz" * 16, 0, None, False):
            with self.subTest(value=value):
                with self.assertRaises(BranchSwitchRefusal) as ctx:
                    require_branch_switch_event(make_event(turn=value))
                self.assertEqual(ctx.exception.reason, ERROR_TURN_INVALID)

    def test_invalid_branch_names(self):
        bad = ("", "a" * 129, "/x", "x/", "a//b", "a b", "a/../b", "..", ".", 7, None)
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(BranchSwitchRefusal) as ctx:
                    require_branch_switch_event(make_event(to_branch=value))
                self.assertEqual(ctx.exception.reason, ERROR_BRANCH_INVALID)

    def test_branch_length_boundary_128_ok_129_refused(self):
        ok = "b" * 128
        too_long = "b" * 129
        self.assertEqual(
            require_branch_switch_event(make_event(to_branch=ok))["to_branch"], ok
        )
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(make_event(to_branch=too_long))
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_INVALID)

    def test_noop_switch_refused(self):
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_branch_switch_event(make_event(to_branch=BRANCH_A))
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_NOOP)

    def test_valid_event_is_detached_copy(self):
        source = make_event()
        event = require_branch_switch_event(source)
        self.assertEqual(event, source)
        self.assertIsNot(event, source)


# --- Confirmation validation (M05 interface) -------------------------------


class TestConfirmationValidation(unittest.TestCase):
    def test_real_m05_builder_confirmation_validates_here(self):
        confirmation = m05_binding.build_confirmation(
            conversation=CONV,
            turn=TURN,
            action_id=ACTION,
            paraphrase_sha256=DIGEST,
            confirmation_id=CONF_ID,
        )
        core = require_pending_confirmation(confirmation)
        self.assertEqual(confirmation["schema"], m05_binding.CONFIRMATION_SCHEMA)
        self.assertEqual(CONFIRMATION_SCHEMA, m05_binding.CONFIRMATION_SCHEMA)
        # Same field set, same order, byte-compatible shapes.
        self.assertEqual(tuple(core), m05_binding.CONFIRMATION_FIELDS)
        self.assertEqual(tuple(core), tuple(m05_binding.CONFIRMATION_FIELDS))
        self.assertEqual(core["turn"], TURN)

    def test_local_builder_matches_field_set(self):
        core = require_pending_confirmation(make_confirmation())
        self.assertEqual(
            sorted(core),
            sorted(
                [
                    "schema",
                    "conversation",
                    "turn",
                    "action_id",
                    "paraphrase_sha256",
                    "confirmation_id",
                    "explicit",
                    "confirmation_sha256",
                ]
            ),
        )

    def test_not_mapping(self):
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation([1, 2])
        self.assertEqual(ctx.exception.reason, "CONFIRMATION_NOT_MAPPING")

    def test_missing_turn(self):
        confirmation = make_confirmation()
        del confirmation["turn"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_TURN_MISSING)

    def test_missing_paraphrase_digest(self):
        confirmation = make_confirmation()
        del confirmation["paraphrase_sha256"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_PARAPHRASE_MISSING)

    def test_missing_other_field(self):
        confirmation = make_confirmation()
        del confirmation["action_id"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_FIELD_MISSING)
        self.assertIn("action_id", ctx.exception.detail)

    def test_unknown_field(self):
        confirmation = make_confirmation()
        confirmation["note"] = "extra"
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_FIELD_UNKNOWN)

    def test_wrong_schema(self):
        confirmation = make_confirmation()
        confirmation["schema"] = "jarvis.m05-cockpit-confirmation.v2"
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_SCHEMA_MISMATCH)

    def test_invalid_ids(self):
        confirmation = raw_confirmation(action_id="not-hex")
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_ACTION_ID_INVALID)

        confirmation = raw_confirmation(conversation="AB" * 16)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_INVALID)

        confirmation = raw_confirmation(confirmation_id="nope")
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, "CONFIRMATION_ID_INVALID")

    def test_explicit_false_refused(self):
        confirmation = raw_confirmation(explicit=False)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_NOT_EXPLICIT)

    def test_explicit_int_one_refused(self):
        confirmation = raw_confirmation(explicit=1)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_NOT_EXPLICIT)

    def test_seal_shape(self):
        confirmation = make_confirmation()
        confirmation["confirmation_sha256"] = "nope"
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_SEAL_SHAPE)

    def test_seal_mismatch_on_tampered_turn(self):
        confirmation = make_confirmation()
        confirmation["turn"] = TURN_ALT  # seal no longer covers this turn
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_SEAL_MISMATCH)

    def test_seal_mismatch_on_tampered_confirmation_id(self):
        confirmation = make_confirmation()
        confirmation["confirmation_id"] = CONF_ID_ALT
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            require_pending_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_SEAL_MISMATCH)

    def test_paraphrase_digest_shape(self):
        for value in ("z" * 64, DIGEST[:-1], 12345):
            with self.subTest(value=value):
                confirmation = raw_confirmation(paraphrase_sha256=value)
                with self.assertRaises(BranchSwitchRefusal) as ctx:
                    require_pending_confirmation(confirmation)
                self.assertEqual(ctx.exception.reason, ERROR_PARAPHRASE_SHAPE)


# --- Opening and arming ----------------------------------------------------


class TestOpenAndArm(unittest.TestCase):
    def test_open_nominal(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        record = gate.open_branch(CONV, BRANCH_A, TURN)
        self.assertEqual(record, {"branch": BRANCH_A, "turn": TURN})
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)
        self.assertEqual(gate.current_turn(CONV), TURN)

    def test_open_idempotent(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        gate.open_branch(CONV, BRANCH_A, TURN)
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)

    def test_open_conflict_refused(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.open_branch(CONV, BRANCH_B, TURN)
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_ALREADY_OPEN)

    def test_open_invalid_inputs(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.open_branch("BAD", BRANCH_A, TURN)
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_INVALID)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.open_branch(CONV, "bad branch", TURN)
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_INVALID)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.open_branch(CONV, BRANCH_A, "nope")
        self.assertEqual(ctx.exception.reason, ERROR_TURN_INVALID)

    def test_arm_nominal(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        armed = gate.arm_confirmation(make_confirmation())
        self.assertEqual(armed["confirmation_id"], CONF_ID)
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)
        pending = gate.pending_confirmation(CONV)
        self.assertIsNotNone(pending)
        self.assertEqual(pending["turn"], TURN)

    def test_arm_unknown_conversation(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.arm_confirmation(make_confirmation())
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_UNKNOWN)

    def test_arm_stale_turn_refused(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.arm_confirmation(make_confirmation(turn=TURN_ALT))
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_TURN_STALE)
        self.assertIsNone(gate.pending_confirmation(CONV))

    def test_arm_duplicate_confirmation_id_refused(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        gate.arm_confirmation(make_confirmation())
        gate.invalidate_pending(CONV, TURN)
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.arm_confirmation(make_confirmation())
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_DUPLICATE)

    def test_arm_second_pending_refused(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        gate.arm_confirmation(make_confirmation())
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.arm_confirmation(make_confirmation(confirmation_id=CONF_ID_ALT))
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_PENDING_EXISTS)

    def test_arm_invalid_confirmation_refused(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        broken = make_confirmation()
        broken["confirmation_sha256"] = "0" * 64
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.arm_confirmation(broken)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_SEAL_MISMATCH)

    def test_confirmation_status_unknown(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.confirmation_status(CONF_ID)
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_UNKNOWN)

    def test_set_focus(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        self.assertEqual(gate.focus, FOCUS_COMPOSER)
        self.assertEqual(gate.set_focus("branch-picker"), "branch-picker")
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.set_focus("Composer!")
        self.assertEqual(ctx.exception.reason, ERROR_FOCUS_INVALID)

    def test_invalid_constructor_focus(self):
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            CockpitBranchSwitchConfirmFocusGate(focus="PICKER")
        self.assertEqual(ctx.exception.reason, ERROR_FOCUS_INVALID)


# --- Nominal acceptance -----------------------------------------------------


class TestNominalSwitch(unittest.TestCase):
    def test_switch_invalidates_before_focus_and_records_superseded_turn(self):
        gate = armed_gate()
        receipt = gate.switch_branch(make_event())
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertEqual(receipt["kind"], RECEIPT_KIND_SWITCH)
        self.assertEqual(receipt["reason"], "")
        # N2: the receipt records the superseded turn id.
        self.assertEqual(receipt["superseded_turn"], TURN)
        self.assertEqual(receipt["confirmation_id"], CONF_ID)
        self.assertTrue(receipt["confirmation_invalidated"])
        self.assertEqual(receipt["stale_confirm_count"], 0)
        self.assertEqual(receipt["focus"], FOCUS_COMPOSER)
        self.assertTrue(receipt["focus_restored"])
        # State: new branch, composer focus, confirmation superseded.
        self.assertEqual(gate.current_branch(CONV), BRANCH_B)
        self.assertEqual(gate.focus, FOCUS_COMPOSER)
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_SUPERSEDED)
        self.assertIsNone(gate.pending_confirmation(CONV))

    def test_invalidation_occurs_before_focus_restoration(self):
        gate = armed_gate()
        focus_at_invalidation = []
        status_at_invalidation = []

        def port(conversation, turn):
            focus_at_invalidation.append(gate.focus)
            pending = gate.pending_confirmation(conversation)
            status_at_invalidation.append(
                None if pending is None else pending["confirmation_id"]
            )
            gate.invalidate_pending(conversation, turn)

        receipt = gate.switch_branch(make_event(), invalidate=port)
        # When the invalidation port ran, focus had not been restored yet...
        self.assertEqual(focus_at_invalidation, ["branch-picker"])
        # ...and the confirmation was still pending at that moment.
        self.assertEqual(status_at_invalidation, [CONF_ID])
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertEqual(gate.focus, FOCUS_COMPOSER)

    def test_trace_orders_invalidation_before_focus_restore(self):
        gate = armed_gate()
        gate.switch_branch(make_event())
        trace = gate.trace
        for step in (
            STEP_VALIDATED,
            STEP_MATCHED,
            STEP_INVALIDATED,
            STEP_VERIFIED,
            STEP_BRANCH_APPLIED,
            STEP_FOCUS_RESTORED,
        ):
            self.assertIn(step, trace)
        self.assertLess(trace.index(STEP_INVALIDATED), trace.index(STEP_FOCUS_RESTORED))
        self.assertLess(trace.index(STEP_VERIFIED), trace.index(STEP_BRANCH_APPLIED))
        self.assertNotIn(STEP_REJECTED, trace)

    def test_focus_restoration_record_has_zero_stale_count(self):
        gate = armed_gate()
        gate.switch_branch(make_event())
        records = gate.focus_restorations()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["focus"], FOCUS_COMPOSER)
        self.assertEqual(record["stale_confirm_count"], 0)
        self.assertEqual(record["conversation"], CONV)
        self.assertEqual(record["superseded_confirmation_id"], CONF_ID)
        self.assertEqual(gate.stale_confirm_count, 0)

    def test_switch_without_pending_confirmation(self):
        gate = armed_gate(with_confirmation=False)
        receipt = gate.switch_branch(make_event())
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertIsNone(receipt["confirmation_id"])
        self.assertFalse(receipt["confirmation_invalidated"])
        self.assertEqual(receipt["superseded_turn"], TURN)
        self.assertEqual(receipt["stale_confirm_count"], 0)
        self.assertTrue(receipt["focus_restored"])
        self.assertEqual(gate.focus, FOCUS_COMPOSER)
        self.assertEqual(gate.current_branch(CONV), BRANCH_B)
        self.assertEqual(gate.focus_restorations()[0]["superseded_confirmation_id"], None)

    def test_second_switch_back_commits(self):
        gate = armed_gate()
        gate.switch_branch(make_event())
        second = gate.switch_branch(
            make_event(from_branch=BRANCH_B, to_branch=BRANCH_A)
        )
        self.assertEqual(second["status"], RECEIPT_COMMITTED)
        self.assertEqual(second["superseded_turn"], TURN)
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)
        self.assertEqual(gate.focus, FOCUS_COMPOSER)

    def test_receipt_seal_verifies_and_tampering_detected(self):
        gate = armed_gate()
        receipt = gate.switch_branch(make_event())
        self.assertTrue(verify_receipt(receipt))
        tampered = dict(receipt)
        tampered["superseded_turn"] = TURN_ALT
        self.assertFalse(verify_receipt(tampered))
        self.assertFalse(verify_receipt({**receipt, "receipt_sha256": "0" * 64}))
        self.assertFalse(verify_receipt("not-a-receipt"))
        self.assertFalse(verify_receipt(None))

    def test_receipts_accessor_returns_copies(self):
        gate = armed_gate()
        gate.switch_branch(make_event())
        receipts = gate.receipts()
        receipts[0]["status"] = "HACKED"
        self.assertEqual(gate.receipts()[0]["status"], RECEIPT_COMMITTED)

    def test_identical_operations_are_byte_deterministic(self):
        def run():
            gate = armed_gate()
            return gate.switch_branch(make_event()), gate.digest

        receipt_a, digest_a = run()
        receipt_b, digest_b = run()
        self.assertEqual(canonical(receipt_a), canonical(receipt_b))
        self.assertEqual(digest_a, digest_b)
        self.assertEqual(receipt_a["receipt_sha256"], receipt_b["receipt_sha256"])


# --- Negative acceptance 1: stale-confirm rejection -------------------------


class TestStaleConfirmRejection(unittest.TestCase):
    def test_noop_invalidator_rejected_with_stale_receipt(self):
        gate = armed_gate()
        before_branch = gate.current_branch(CONV)
        receipt = gate.switch_branch(make_event(), invalidate=lambda conv, turn: None)
        self.assertEqual(receipt["status"], RECEIPT_REJECTED)
        self.assertEqual(receipt["kind"], RECEIPT_KIND_STALE)
        self.assertEqual(receipt["reason"], ERROR_STALE_CONFIRM)
        self.assertFalse(receipt["focus_restored"])
        self.assertFalse(receipt["confirmation_invalidated"])
        self.assertIsNone(receipt["superseded_turn"])
        self.assertEqual(receipt["confirmation_id"], CONF_ID)
        self.assertEqual(receipt["stale_confirm_count"], 1)
        # Focus never restored and branch never changed.
        self.assertEqual(gate.focus, "branch-picker")
        self.assertEqual(receipt["focus"], "branch-picker")
        self.assertEqual(gate.current_branch(CONV), before_branch)
        self.assertEqual(gate.focus_restorations(), [])
        # The old confirmation is still actionable -- that is the defect.
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)
        self.assertIsNotNone(gate.pending_confirmation(CONV))
        self.assertEqual(gate.stale_confirm_count, 1)
        self.assertTrue(verify_receipt(receipt))

    def test_partial_invalidator_scoped_to_other_conversation_rejected(self):
        gate = armed_gate()
        receipt = gate.switch_branch(
            make_event(), invalidate=lambda conv, turn: None if conv == CONV_B else None
        )
        self.assertEqual(receipt["status"], RECEIPT_REJECTED)
        self.assertEqual(gate.focus, "branch-picker")
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)

    def test_invalidator_failing_raises_without_mutation(self):
        gate = armed_gate()

        def port(conv, turn):
            raise RuntimeError("invalidation backend unavailable")

        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(), invalidate=port)
        self.assertEqual(ctx.exception.reason, ERROR_INVALIDATOR_FAILED)
        self.assertEqual(gate.focus, "branch-picker")
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)
        self.assertEqual(gate.receipts(), [])
        self.assertEqual(gate.focus_restorations(), [])

    def test_invalidator_not_callable_refused(self):
        gate = armed_gate()
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(), invalidate="not-callable")
        self.assertEqual(ctx.exception.reason, ERROR_INVALIDATOR_FAILED)
        self.assertEqual(gate.focus, "branch-picker")
        self.assertEqual(gate.trace, [])

    def test_rejected_receipt_recorded_and_recovery_still_possible(self):
        gate = armed_gate()
        gate.switch_branch(make_event(), invalidate=lambda conv, turn: None)
        self.assertEqual(len(gate.receipts()), 1)
        # Re-issuing with a working port recovers.
        recovery = gate.switch_branch(make_event())
        self.assertEqual(recovery["status"], RECEIPT_COMMITTED)
        self.assertEqual(gate.focus, FOCUS_COMPOSER)
        self.assertEqual(gate.stale_confirm_count, 1)

    def test_trace_records_rejection_path(self):
        gate = armed_gate()
        gate.switch_branch(make_event(), invalidate=lambda conv, turn: None)
        trace = gate.trace
        self.assertIn(STEP_REJECTED, trace)
        self.assertNotIn(STEP_BRANCH_APPLIED, trace)
        self.assertNotIn(STEP_FOCUS_RESTORED, trace)


# --- Negative acceptance 2: fail closed on turn-id defects -----------------


class TestFailClosedTurnId(unittest.TestCase):
    def assert_focus_and_state_untouched(self, gate, digest_before):
        self.assertEqual(gate.focus, "branch-picker")
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)
        self.assertEqual(gate.current_turn(CONV), TURN)
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)
        self.assertEqual(gate.receipts(), [])
        self.assertEqual(gate.focus_restorations(), [])
        self.assertEqual(gate.digest, digest_before)

    def test_missing_turn_id_fails_closed(self):
        gate = armed_gate()
        digest_before = gate.digest
        event = make_event()
        del event["turn"]
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(event)
        self.assertEqual(ctx.exception.reason, ERROR_TURN_MISSING)
        self.assert_focus_and_state_untouched(gate, digest_before)
        self.assertEqual(gate.trace, [])

    def test_mismatched_turn_id_fails_closed(self):
        gate = armed_gate()
        digest_before = gate.digest
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(turn=TURN_ALT))
        self.assertEqual(ctx.exception.reason, ERROR_TURN_MISMATCH)
        self.assert_focus_and_state_untouched(gate, digest_before)
        # Context matching never completed.
        self.assertEqual(gate.trace, [STEP_VALIDATED])

    def test_invalid_shape_turn_id_fails_closed(self):
        gate = armed_gate()
        digest_before = gate.digest
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(turn="XYZ"))
        self.assertEqual(ctx.exception.reason, ERROR_TURN_INVALID)
        self.assert_focus_and_state_untouched(gate, digest_before)

    def test_unknown_conversation_fails_closed(self):
        gate = armed_gate()
        digest_before = gate.digest
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(conversation=CONV_B))
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_UNKNOWN)
        self.assert_focus_and_state_untouched(gate, digest_before)

    def test_branch_mismatch_fails_closed(self):
        gate = armed_gate()
        digest_before = gate.digest
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(
                make_event(from_branch=BRANCH_B, to_branch="release/1.0")
            )
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_MISMATCH)
        self.assert_focus_and_state_untouched(gate, digest_before)

    def test_structural_event_error_fails_closed_at_switch_level(self):
        gate = armed_gate()
        digest_before = gate.digest
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(make_event(to_branch=BRANCH_A))
        self.assertEqual(ctx.exception.reason, ERROR_BRANCH_NOOP)
        self.assert_focus_and_state_untouched(gate, digest_before)
        self.assertEqual(gate.trace, [])

    def test_recovery_after_failed_attempt(self):
        gate = armed_gate()
        with self.assertRaises(BranchSwitchRefusal):
            gate.switch_branch(make_event(turn=TURN_ALT))
        receipt = gate.switch_branch(make_event())
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertEqual(gate.current_branch(CONV), BRANCH_B)
        self.assertEqual(gate.focus, FOCUS_COMPOSER)


# --- Conversation isolation and bounds -------------------------------------


class TestIsolationAndBounds(unittest.TestCase):
    def test_pending_confirmation_of_other_conversation_untouched(self):
        gate = CockpitBranchSwitchConfirmFocusGate(focus="branch-picker")
        gate.open_branch(CONV, BRANCH_A, TURN)
        gate.open_branch(CONV_B, BRANCH_A, TURN)
        gate.arm_confirmation(make_confirmation())
        receipt = gate.switch_branch(
            make_event(conversation=CONV_B, from_branch=BRANCH_A, to_branch=BRANCH_B)
        )
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertIsNone(receipt["confirmation_id"])
        self.assertEqual(receipt["conversation"], CONV_B)
        # Conversation CONV keeps its actionable confirmation.
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)
        self.assertIsNotNone(gate.pending_confirmation(CONV))
        self.assertIsNone(gate.pending_confirmation(CONV_B))
        self.assertEqual(gate.current_branch(CONV), BRANCH_A)
        self.assertEqual(gate.stale_confirm_count, 0)

    def test_switch_on_unopened_conversation_never_touches_focus(self):
        gate = armed_gate()
        with self.assertRaises(BranchSwitchRefusal) as ctx:
            gate.switch_branch(
                make_event(conversation=CONV_B, from_branch=BRANCH_A)
            )
        self.assertEqual(ctx.exception.reason, ERROR_CONVERSATION_UNKNOWN)
        self.assertEqual(gate.focus, "branch-picker")

    def test_confirmation_bound_to_other_conversation_not_invalidated(self):
        gate = CockpitBranchSwitchConfirmFocusGate()
        gate.open_branch(CONV, BRANCH_A, TURN)
        gate.open_branch(CONV_B, BRANCH_A, TURN)
        gate.arm_confirmation(make_confirmation())  # conversation CONV
        receipt = gate.switch_branch(
            make_event(conversation=CONV_B, from_branch=BRANCH_A, to_branch=BRANCH_B)
        )
        self.assertEqual(receipt["status"], RECEIPT_COMMITTED)
        self.assertEqual(gate.confirmation_status(CONF_ID), CONFIRMATION_PENDING)

    def test_digest_tracks_state(self):
        gate = armed_gate()
        digest_open = gate.digest
        receipt = gate.switch_branch(make_event())
        self.assertNotEqual(gate.digest, digest_open)
        self.assertEqual(gate.receipts()[0]["receipt_sha256"], receipt["receipt_sha256"])
        # A raising refusal leaves the digest untouched (checked in
        # TestFailClosedTurnId); a committed receipt always changes it.
        gate2 = armed_gate()
        gate2.switch_branch(make_event())
        self.assertEqual(gate.digest, gate2.digest)

    def test_schema_constants_are_distinct(self):
        from v27_m03_m05_cockpit_branch_switch_confirm_focus_gate import (
            FOCUS_SCHEMA,
            RECEIPT_SCHEMA,
        )

        names = {SCHEMA, EVENT_SCHEMA, RECEIPT_SCHEMA, FOCUS_SCHEMA, CONFIRMATION_SCHEMA}
        self.assertEqual(len(names), 5)

    def test_canonical_rejects_nan(self):
        with self.assertRaises(ValueError):
            canonical({"x": float("nan")})


if __name__ == "__main__":
    unittest.main()
