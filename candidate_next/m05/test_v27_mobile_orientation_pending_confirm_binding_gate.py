"""Acceptance, boundary and adversarial tests for the mobile orientation
pending-confirm binding gate (PRODUCT:F05).

Covers the four acceptance items:
* N nominal -- an orientation-change journey keeps the pending confirmation
  bound to the originating turn and leaves exactly one confirm control
  focused.
* R regression -- the current candidate duplicates confirm on rotation
  while the fixed path emits exactly one receipt.
* X negative -- a stale confirmation after rotation is refused with no
  action and no receipt mutation.
* X negative -- a duplicate confirm after rotation is idempotent and
  produces exactly one receipt.

Zero skipped tests: every case is executed by
``python3 -m unittest discover -s candidate_next/m05
-p test_v27_mobile_orientation_pending_confirm_binding_gate.py``.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import v27_mobile_orientation_pending_confirm_binding_gate as vg


CONV_A = "a" * 32
CONV_B = "b" * 32
TURN_1 = "1" * 32
TURN_2 = "2" * 32
ACTION_ID = "c" * 32
PARAPHRASE = "restart the conversation from the mobile cockpit"
PARAPHRASE_SHA = vg.paraphrase_digest(PARAPHRASE)


def make_request(
    action="restart",
    conversation=CONV_A,
    turn=TURN_1,
    action_id=ACTION_ID,
    paraphrase=PARAPHRASE,
):
    """One well-formed mobile action request."""
    return vg.build_action_request(
        action,
        conversation=conversation,
        turn=turn,
        action_id=action_id,
        paraphrase=paraphrase,
    )


def snapshot(gate):
    """Full observable state of the fixed gate (for no-mutation proofs)."""
    return {
        "receipt_count": gate.receipt_count,
        "receipts": gate.receipts,
        "digest": gate.digest,
        "mounted": gate.mounted_controls(),
        "focused": gate.focused_controls(),
        "pending": gate.pending(),
        "orientation": gate.orientation,
        "readback": gate.read_receipt(),
    }


class TestActionRequestBoundary(unittest.TestCase):
    """Nominal and boundary behaviour of the request schema."""

    def test_build_request_seals_paraphrase_digest(self):
        request = make_request()
        self.assertEqual(
            list(request),
            [
                "schema",
                "conversation",
                "turn",
                "action",
                "action_id",
                "paraphrase",
                "paraphrase_sha256",
            ],
        )
        self.assertEqual(request["schema"], vg.REQUEST_SCHEMA)
        self.assertEqual(request["paraphrase_sha256"], PARAPHRASE_SHA)
        self.assertEqual(request["turn"], TURN_1)

    def test_missing_paraphrase_digest_refused(self):
        request = make_request()
        del request["paraphrase_sha256"]
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_action_request(request)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_MISSING)

    def test_missing_field_refused(self):
        request = make_request()
        del request["action"]
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_action_request(request)
        self.assertEqual(ctx.exception.reason, vg.ERROR_REQUEST_FIELD_MISSING)

    def test_unknown_field_refused(self):
        request = make_request()
        request["extra"] = "1"
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_action_request(request)
        self.assertEqual(ctx.exception.reason, vg.ERROR_REQUEST_FIELD_UNKNOWN)
        self.assertIn("extra", ctx.exception.detail)

    def test_wrong_schema_refused(self):
        request = make_request()
        request["schema"] = "jarvis.other.v1"
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_action_request(request)
        self.assertEqual(ctx.exception.reason, vg.ERROR_REQUEST_SCHEMA_MISMATCH)

    def test_non_mapping_refused(self):
        for value in (None, [], "request", 7, ("turn",)):
            with self.subTest(value=value):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_action_request(value)
                self.assertEqual(ctx.exception.reason, vg.ERROR_NOT_MAPPING)

    def test_paraphrase_digest_mismatch_refused(self):
        request = make_request()
        request["paraphrase_sha256"] = vg.paraphrase_digest("something else")
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_action_request(request)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_MISMATCH)

    def test_paraphrase_digest_shape_refused(self):
        for bad in ("a" * 63, "A" * 64, "z" * 64, "", None, 123):
            with self.subTest(bad=bad):
                request = make_request()
                request["paraphrase_sha256"] = bad
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_action_request(request)
                self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_SHAPE)

    def test_empty_and_blank_paraphrase_refused(self):
        for bad in ("", "   ", "\n", "\t "):
            with self.subTest(bad=bad):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    make_request(paraphrase=bad)
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_PARAPHRASE_TEXT_INVALID
                )

    def test_paraphrase_byte_bound(self):
        # Exactly 6000 bytes (chat.py submit bound): admissible.
        request = make_request(paraphrase="a" * vg.MAX_PARAPHRASE_BYTES)
        self.assertEqual(request["paraphrase"], "a" * 6000)
        # 6001 bytes: refused with the byte count as detail.
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            make_request(paraphrase="a" * (vg.MAX_PARAPHRASE_BYTES + 1))
        self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_TOO_LONG)
        self.assertEqual(ctx.exception.detail, "6001")
        # Multibyte content is counted in UTF-8 bytes, not characters.
        make_request(paraphrase="\u20ac" * 2000)  # exactly 6000 bytes
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            make_request(paraphrase="\u20ac" * 2001)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_TOO_LONG)
        self.assertEqual(ctx.exception.detail, "6003")

    def test_invalid_id_shapes_refused(self):
        variants = ("a" * 31, "a" * 33, "A" * 32, "z" * 32, "", None, 42)
        expected = {
            "conversation": vg.ERROR_CONVERSATION_INVALID,
            "turn": vg.ERROR_TURN_INVALID,
            "action_id": vg.ERROR_ACTION_ID_INVALID,
        }
        for field, reason in expected.items():
            for bad in variants:
                with self.subTest(field=field, bad=bad):
                    kwargs = {
                        "conversation": CONV_A,
                        "turn": TURN_1,
                        "action_id": ACTION_ID,
                    }
                    kwargs[field] = bad
                    with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                        make_request(**kwargs)
                    self.assertEqual(ctx.exception.reason, reason)

    def test_action_name_shapes_refused(self):
        make_request(action="a" * vg.MAX_ACTION_CHARS)  # exact bound admissible
        for bad in (
            "a" * (vg.MAX_ACTION_CHARS + 1),
            "Restart",
            "1restart",
            "",
            "restart now",
            None,
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    make_request(action=bad)
                self.assertEqual(ctx.exception.reason, vg.ERROR_ACTION_INVALID)


class TestConfirmationSealing(unittest.TestCase):
    """Sealed confirmations: structure, seal, explicitness."""

    def test_seal_confirmation_roundtrip(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        checked = vg.require_confirmation(confirmation)
        self.assertEqual(checked, confirmation)
        self.assertIs(checked["explicit"], True)
        self.assertEqual(checked["turn"], TURN_1)
        self.assertEqual(checked["paraphrase_sha256"], PARAPHRASE_SHA)
        self.assertRegex(checked["confirmation_sha256"], r"^[0-9a-f]{64}$")

    def test_build_confirmation_invalid_id_refused(self):
        for bad in ("d" * 31, "D" * 32, "z" * 32, None):
            with self.subTest(bad=bad):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.build_confirmation(
                        conversation=CONV_A,
                        turn=TURN_1,
                        action_id=ACTION_ID,
                        paraphrase_sha256=PARAPHRASE_SHA,
                        confirmation_id=bad,
                    )
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_CONFIRMATION_ID_INVALID
                )

    def test_tampered_confirmation_refused(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        confirmation["action_id"] = "e" * 32
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_SEAL_MISMATCH)

    def test_seal_shape_refused(self):
        for bad in ("0" * 63, "g" * 64, "", None, 7):
            with self.subTest(bad=bad):
                confirmation = vg.seal_confirmation(make_request(), "d" * 32)
                confirmation["confirmation_sha256"] = bad
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_confirmation(confirmation)
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_CONFIRMATION_SEAL_SHAPE
                )

    def test_not_explicit_refused(self):
        for bad in (False, 0, "yes", None):
            with self.subTest(bad=bad):
                confirmation = vg.seal_confirmation(make_request(), "d" * 32)
                confirmation["explicit"] = bad
                confirmation["confirmation_sha256"] = vg.sha(
                    vg.canonical(
                        {
                            k: confirmation[k]
                            for k in vg.CONFIRMATION_CORE_FIELDS
                        }
                    )
                )
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_confirmation(confirmation)
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_CONFIRMATION_NOT_EXPLICIT
                )

    def test_wrong_confirmation_schema_refused(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        confirmation["schema"] = "jarvis.other.v1"
        confirmation["confirmation_sha256"] = vg.sha(
            vg.canonical(
                {k: confirmation[k] for k in vg.CONFIRMATION_CORE_FIELDS}
            )
        )
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_confirmation(confirmation)
        self.assertEqual(
            ctx.exception.reason, vg.ERROR_CONFIRMATION_SCHEMA_MISMATCH
        )

    def test_missing_digest_field_refused(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        del confirmation["paraphrase_sha256"]
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PARAPHRASE_MISSING)

    def test_missing_and_unknown_fields_refused(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        del confirmation["explicit"]
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_confirmation(confirmation)
        self.assertEqual(
            ctx.exception.reason, vg.ERROR_CONFIRMATION_FIELD_MISSING
        )

        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        confirmation["tampered"] = "1"
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            vg.require_confirmation(confirmation)
        self.assertEqual(
            ctx.exception.reason, vg.ERROR_CONFIRMATION_FIELD_UNKNOWN
        )

    def test_non_mapping_confirmation_refused(self):
        for value in (None, [], "confirm", 3):
            with self.subTest(value=value):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_confirmation(value)
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_CONFIRMATION_NOT_MAPPING
                )

    def test_invalid_confirmation_ids_refused(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        for bad in ("d" * 31, "D" * 32, "z" * 32):
            with self.subTest(bad=bad):
                confirmation["confirmation_id"] = bad
                confirmation["confirmation_sha256"] = vg.sha(
                    vg.canonical(
                        {
                            k: confirmation[k]
                            for k in vg.CONFIRMATION_CORE_FIELDS
                        }
                    )
                )
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    vg.require_confirmation(confirmation)
                self.assertEqual(
                    ctx.exception.reason, vg.ERROR_CONFIRMATION_ID_INVALID
                )


class TestStatelessBinding(unittest.TestCase):
    """check_binding: stable verdicts, no side effects, no turn currency."""

    def test_bound_verdict_on_exact_pair(self):
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        verdict = vg.check_binding(make_request(), confirmation)
        self.assertEqual(verdict["verdict"], vg.VERDICT_BOUND)
        self.assertEqual(verdict["confirmation_id"], "d" * 32)
        self.assertEqual(verdict["turn"], TURN_1)
        self.assertEqual(verdict["paraphrase_sha256"], PARAPHRASE_SHA)

    def test_forged_turn_blocked_as_turn_mismatch(self):
        confirmation = vg.build_confirmation(
            conversation=CONV_A,
            turn=TURN_2,
            action_id=ACTION_ID,
            paraphrase_sha256=PARAPHRASE_SHA,
            confirmation_id="d" * 32,
        )
        verdict = vg.check_binding(make_request(), confirmation)
        self.assertEqual(verdict["verdict"], vg.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], vg.ERROR_CONFIRMATION_TURN_MISMATCH)
        self.assertIsNone(verdict["confirmation_id"])

    def test_forged_fields_blocked_with_stable_reasons(self):
        cases = [
            (
                vg.build_confirmation(
                    conversation=CONV_B,
                    turn=TURN_1,
                    action_id=ACTION_ID,
                    paraphrase_sha256=PARAPHRASE_SHA,
                    confirmation_id="d" * 32,
                ),
                vg.ERROR_CONFIRMATION_CONVERSATION_MISMATCH,
            ),
            (
                vg.build_confirmation(
                    conversation=CONV_A,
                    turn=TURN_1,
                    action_id="e" * 32,
                    paraphrase_sha256=PARAPHRASE_SHA,
                    confirmation_id="d" * 32,
                ),
                vg.ERROR_CONFIRMATION_ACTION_MISMATCH,
            ),
            (
                vg.build_confirmation(
                    conversation=CONV_A,
                    turn=TURN_1,
                    action_id=ACTION_ID,
                    paraphrase_sha256=vg.paraphrase_digest("other"),
                    confirmation_id="d" * 32,
                ),
                vg.ERROR_CONFIRMATION_PARAPHRASE_BOND,
            ),
        ]
        for confirmation, reason in cases:
            with self.subTest(reason=reason):
                verdict = vg.check_binding(make_request(), confirmation)
                self.assertEqual(verdict["verdict"], vg.VERDICT_BLOCKED)
                self.assertEqual(verdict["reason"], reason)

    def test_none_confirmation_blocked(self):
        verdict = vg.check_binding(make_request(), None)
        self.assertEqual(verdict["verdict"], vg.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], vg.ERROR_CONFIRMATION_MISSING)

    def test_request_without_digest_blocked(self):
        request = make_request()
        del request["paraphrase_sha256"]
        confirmation = vg.seal_confirmation(make_request(), "d" * 32)
        verdict = vg.check_binding(request, confirmation)
        self.assertEqual(verdict["verdict"], vg.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], vg.ERROR_PARAPHRASE_MISSING)


class TestOrientationJourneyNominal(unittest.TestCase):
    """Acceptance N: rotation preserves binding and single focus."""

    def test_journey_keeps_pending_bound_and_single_focus(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        sealed_before = gate.pending_confirmation
        self.assertEqual(gate.orientation, vg.ORIENTATION_PORTRAIT)
        self.assertEqual(gate.mounted_controls(), ("confirm-1",))
        self.assertEqual(gate.focused_controls(), ("confirm-1",))

        for orientation in (
            vg.ORIENTATION_LANDSCAPE,
            vg.ORIENTATION_PORTRAIT,
            vg.ORIENTATION_LANDSCAPE,
        ):
            gate.rotate(orientation)
            self.assertEqual(gate.orientation, orientation)
            with self.subTest(orientation=orientation):
                pending = gate.pending()
                # Bound to the originating turn, still exactly one focus.
                self.assertEqual(pending["turn"], TURN_1)
                self.assertEqual(pending["conversation"], CONV_A)
                self.assertEqual(pending["action_id"], ACTION_ID)
                self.assertEqual(pending["paraphrase_sha256"], PARAPHRASE_SHA)
                self.assertEqual(pending["mounted_controls"], ("confirm-1",))
                self.assertEqual(pending["focused_controls"], ("confirm-1",))
                self.assertEqual(len(pending["focused_controls"]), 1)
                self.assertEqual(len(pending["mounted_controls"]), 1)
                # The sealed confirmation itself never changes on rotation.
                self.assertEqual(gate.pending_confirmation, sealed_before)
                # Stateless binding stays BOUND across the rotation.
                verdict = vg.check_binding(make_request(), gate.pending_confirmation)
                self.assertEqual(verdict["verdict"], vg.VERDICT_BOUND)
        self.assertEqual(gate.rotations, 3)
        self.assertEqual(gate.receipt_count, 0)

    def test_receipt_readback_after_rotation(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        receipt = gate.confirm(gate.pending_confirmation)
        self.assertEqual(receipt["turn"], TURN_1)
        self.assertEqual(receipt["conversation"], CONV_A)
        self.assertEqual(receipt["action"], "restart")
        self.assertEqual(receipt["confirmation_id"], gate.pending()["confirmation_id"])
        self.assertEqual(receipt["paraphrase_sha256"], PARAPHRASE_SHA)
        self.assertTrue(vg.verify_receipt(receipt))
        readback = gate.read_receipt()
        self.assertEqual(readback, receipt)
        self.assertIsNone(gate.read_receipt("f" * 32))
        digest = gate.digest
        gate.read_receipt()
        self.assertEqual(gate.digest, digest)

    def test_verify_receipt_rejects_mutation_and_junk(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        receipt = gate.confirm(gate.pending_confirmation)
        mutated = dict(receipt)
        mutated["turn"] = TURN_2
        self.assertFalse(vg.verify_receipt(mutated))
        self.assertFalse(vg.verify_receipt(None))
        self.assertFalse(vg.verify_receipt({}))
        self.assertFalse(vg.verify_receipt({"schema": vg.RECEIPT_SCHEMA}))
        self.assertTrue(vg.verify_receipt(receipt))

    def test_deterministic_fixed_journey(self):
        first = vg.run_fixed_journey(make_request())
        second = vg.run_fixed_journey(make_request())
        self.assertEqual(first, second)
        self.assertEqual(first["path"], "fixed")
        self.assertEqual(first["schema"], vg.SCHEMA)
        self.assertEqual(first["source_refs"], ["PRODUCT:F05"])
        self.assertEqual(first["receipt_count"], 1)
        self.assertRegex(first["digest"], r"^[0-9a-f]{64}$")
        self.assertTrue(first["verify_receipt"])

    def test_export_json_roundtrip(self):
        report = vg.run_fixed_journey(make_request())
        exported = vg.export_json(report)
        self.assertEqual(json.loads(exported), report)
        self.assertNotIn("NaN", exported)

    def test_begin_twice_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.begin(make_request())
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_ALREADY_OPEN)

    def test_rotate_before_begin_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.rotate(vg.ORIENTATION_LANDSCAPE)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_MISSING)

    def test_confirm_before_begin_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(vg.seal_confirmation(make_request(), "d" * 32))
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_MISSING)

    def test_begin_stale_turn_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.advance(CONV_A, TURN_2)
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.begin(make_request(turn=TURN_1))
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_TURN_STALE)
        self.assertIsNone(gate.pending())

    def test_advance_invalid_ids_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        before = snapshot(gate)
        for conversation, turn in ((None, TURN_2), (CONV_A, "2" * 31), ("x", TURN_2)):
            with self.subTest(conversation=conversation, turn=turn):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    gate.advance(conversation, turn)
                self.assertIn(
                    ctx.exception.reason,
                    (vg.ERROR_CONVERSATION_INVALID, vg.ERROR_TURN_INVALID),
                )
        self.assertEqual(snapshot(gate), before)

    def test_invalid_orientation_variants_refused(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        before = snapshot(gate)
        for bad in ("landscapee", "", None, "Portrait", "portrait ", 0):
            with self.subTest(bad=bad):
                with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
                    gate.rotate(bad)
                self.assertEqual(ctx.exception.reason, vg.ERROR_ORIENTATION_INVALID)
        self.assertEqual(snapshot(gate), before)


class TestRegressionDuplicateConfirm(unittest.TestCase):
    """Acceptance R: current candidate duplicates; fixed path emits one."""

    def test_current_candidate_duplicates_confirm_on_rotation(self):
        report = vg.run_current_candidate_journey(make_request())
        self.assertEqual(report["path"], "current_candidate")
        self.assertEqual(report["orientation"], vg.ORIENTATION_LANDSCAPE)
        # The bug: rotation mounted a second confirm control over the same
        # pending action, and the journey then emitted two receipts.
        self.assertEqual(report["mounted_controls"], ["confirm-1", "confirm-2"])
        self.assertEqual(report["receipt_count"], 2)
        self.assertEqual(len(report["receipts"]), 2)
        confirmation_ids = [r["confirmation_id"] for r in report["receipts"]]
        self.assertEqual(len(set(confirmation_ids)), 2)
        for receipt in report["receipts"]:
            self.assertTrue(vg.verify_receipt(receipt))
            self.assertEqual(receipt["turn"], TURN_1)

    def test_fixed_path_emits_exactly_one_receipt(self):
        report = vg.run_fixed_journey(make_request())
        self.assertEqual(report["path"], "fixed")
        self.assertEqual(report["orientation"], vg.ORIENTATION_LANDSCAPE)
        self.assertEqual(report["mounted_controls"], ["confirm-1"])
        self.assertEqual(report["focused_controls"], ["confirm-1"])
        self.assertEqual(len(report["focused_controls"]), 1)
        self.assertEqual(report["receipt_count"], 1)
        self.assertEqual(len(report["receipts"]), 1)
        self.assertEqual(report["turn"], TURN_1)
        self.assertEqual(report["pending"]["turn"], TURN_1)

    def test_same_journey_diverges_only_on_duplicate_receipts(self):
        legacy = vg.run_current_candidate_journey(make_request())
        fixed = vg.run_fixed_journey(make_request())
        self.assertGreater(legacy["receipt_count"], fixed["receipt_count"])
        self.assertEqual(fixed["receipt_count"], 1)
        self.assertGreater(len(legacy["mounted_controls"]), len(fixed["mounted_controls"]))
        self.assertEqual(len(fixed["mounted_controls"]), 1)
        self.assertNotEqual(legacy["digest"], fixed["digest"])


class TestStaleConfirmationRefused(unittest.TestCase):
    """Acceptance X: stale confirmation refused, no action, no mutation."""

    def _journey_to_stale(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        gate.advance(CONV_A, TURN_2)  # user sent a new message
        return gate

    def test_stale_confirmation_after_rotation_refused_without_mutation(self):
        gate = self._journey_to_stale()
        before = snapshot(gate)
        self.assertEqual(before["receipt_count"], 0)
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(gate.pending_confirmation)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_STALE)
        self.assertIn(TURN_1, ctx.exception.detail)
        self.assertIn(TURN_2, ctx.exception.detail)
        # No action executed, no receipt mutation, focus untouched.
        self.assertEqual(snapshot(gate), before)
        self.assertIsNone(gate.read_receipt())
        # The pending confirmation still documents the originating turn.
        self.assertEqual(gate.pending()["turn"], TURN_1)
        # Stateless binding is unaffected by turn currency (by design).
        verdict = vg.check_binding(make_request(), gate.pending_confirmation)
        self.assertEqual(verdict["verdict"], vg.VERDICT_BOUND)

    def test_injected_confirmation_for_stale_turn_refused(self):
        gate = self._journey_to_stale()
        before = snapshot(gate)
        injected = vg.build_confirmation(
            conversation=CONV_A,
            turn=TURN_1,
            action_id=ACTION_ID,
            paraphrase_sha256=PARAPHRASE_SHA,
            confirmation_id="e" * 32,
        )
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(injected)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_NOT_PENDING)
        self.assertEqual(snapshot(gate), before)

    def test_currency_restored_then_confirm_succeeds(self):
        gate = self._journey_to_stale()
        with self.assertRaises(vg.OrientationBindingRefusal):
            gate.confirm(gate.pending_confirmation)
        # The refusal was pure turn currency: once the originating turn is
        # current again the very same confirmation executes exactly once.
        gate.advance(CONV_A, TURN_1)
        receipt = gate.confirm(gate.pending_confirmation)
        self.assertEqual(receipt["turn"], TURN_1)
        self.assertEqual(gate.receipt_count, 1)
        self.assertTrue(vg.verify_receipt(receipt))


class TestDuplicateConfirmIdempotent(unittest.TestCase):
    """Acceptance X: duplicate confirm after rotation yields one receipt."""

    def test_duplicate_confirm_after_rotation_idempotent(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        first = gate.confirm(gate.pending_confirmation)
        state_after_first = snapshot(gate)
        second = gate.confirm(gate.pending_confirmation)
        self.assertEqual(second, first)
        self.assertIsNot(second, first)
        # Exactly one receipt; nothing else moved.
        self.assertEqual(gate.receipt_count, 1)
        self.assertEqual(len(gate.receipts), 1)
        self.assertEqual(snapshot(gate), state_after_first)
        self.assertEqual(gate.digest, state_after_first["digest"])

    def test_duplicate_confirm_across_further_rotation_stays_one(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        first = gate.confirm(gate.pending_confirmation)
        gate.rotate(vg.ORIENTATION_PORTRAIT)
        third = gate.confirm(gate.pending_confirmation)
        self.assertEqual(third, first)
        self.assertEqual(gate.receipt_count, 1)
        self.assertEqual(gate.mounted_controls(), ("confirm-1",))
        self.assertEqual(gate.focused_controls(), ("confirm-1",))
        self.assertEqual(gate.pending()["turn"], TURN_1)


class TestAdversarialRefusals(unittest.TestCase):
    """Adversarial confirmations against the fixed path."""

    def _open_gate(self):
        gate = vg.OrientationPendingConfirmGate()
        gate.begin(make_request())
        gate.rotate(vg.ORIENTATION_LANDSCAPE)
        return gate

    def test_injected_duplicate_confirmation_not_pending(self):
        gate = self._open_gate()
        before = snapshot(gate)
        duplicate = vg.build_confirmation(
            conversation=CONV_A,
            turn=TURN_1,
            action_id=ACTION_ID,
            paraphrase_sha256=PARAPHRASE_SHA,
            confirmation_id="e" * 32,
        )
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(duplicate)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_NOT_PENDING)
        self.assertEqual(snapshot(gate), before)

    def test_forged_pending_id_with_other_conversation_refused(self):
        gate = self._open_gate()
        before = snapshot(gate)
        pending = gate.pending_confirmation
        forged = vg.build_confirmation(
            conversation=CONV_B,
            turn=pending["turn"],
            action_id=pending["action_id"],
            paraphrase_sha256=pending["paraphrase_sha256"],
            confirmation_id=pending["confirmation_id"],
        )
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(forged)
        self.assertEqual(
            ctx.exception.reason, vg.ERROR_CONFIRMATION_CONVERSATION_MISMATCH
        )
        self.assertEqual(snapshot(gate), before)

    def test_forged_pending_id_with_other_turn_refused(self):
        gate = self._open_gate()
        before = snapshot(gate)
        pending = gate.pending_confirmation
        forged = vg.build_confirmation(
            conversation=CONV_A,
            turn=TURN_2,
            action_id=pending["action_id"],
            paraphrase_sha256=pending["paraphrase_sha256"],
            confirmation_id=pending["confirmation_id"],
        )
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(forged)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_TURN_MISMATCH)
        self.assertEqual(snapshot(gate), before)

    def test_tampered_pending_confirmation_refused(self):
        gate = self._open_gate()
        before = snapshot(gate)
        tampered = dict(gate.pending_confirmation)
        tampered["paraphrase_sha256"] = vg.paraphrase_digest("other")
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(tampered)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_SEAL_MISMATCH)
        self.assertEqual(snapshot(gate), before)

    def test_none_confirmation_refused(self):
        gate = self._open_gate()
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            gate.confirm(None)
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONFIRMATION_MISSING)
        self.assertEqual(gate.receipt_count, 0)

    def test_legacy_unknown_control_refused(self):
        path = vg.CurrentCandidateOrientationPath()
        path.begin(make_request())
        path.rotate(vg.ORIENTATION_LANDSCAPE)
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            path.confirm("confirm-9")
        self.assertEqual(ctx.exception.reason, vg.ERROR_CONTROL_UNKNOWN)
        self.assertEqual(path.receipt_count, 0)

    def test_legacy_lifecycle_guards(self):
        path = vg.CurrentCandidateOrientationPath()
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            path.rotate(vg.ORIENTATION_LANDSCAPE)
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_MISSING)
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            path.confirm("confirm-1")
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_MISSING)
        path.begin(make_request())
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            path.begin(make_request())
        self.assertEqual(ctx.exception.reason, vg.ERROR_PENDING_ALREADY_OPEN)
        with self.assertRaises(vg.OrientationBindingRefusal) as ctx:
            path.rotate("sideways")
        self.assertEqual(ctx.exception.reason, vg.ERROR_ORIENTATION_INVALID)
        self.assertEqual(path.mounted_controls(), ("confirm-1",))


if __name__ == "__main__":
    unittest.main()
