"""Tests for the V27 M05 cockpit confirmation turn binding gate.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- the cockpit action caller binds the confirmation to the
                  exact conversation turn id and paraphrase digest: the
                  execution receipt carries both verbatim and is sealed.
* N  nominal   -- a second turn after ``advance`` executes with its own
                  confirmation; restart replay of the execution log
                  reproduces the same canonical digest.
* R  regression -- the fixture whose confirmation turn id differs from the
                  action request FAILS on every forged pair
                  (``TURN_MISMATCH``), while the correctly bound control
                  pair is ``BOUND`` (the regression never passes).
* X  negative  -- a replayed confirmation from an older turn is rejected
                  without side effects: consumed confirmation id and
                  stale (never-executed) confirmation for an older turn
                  both leave ``executions``, ``current_turn`` and
                  ``digest`` byte-identical.
* X  negative  -- a missing paraphrase digest on the request or on the
                  confirmation blocks action execution (no receipt, no
                  state); a forged digest or unbound confirmation digest
                  is refused too.
* B  boundary  -- exact 32-hex id bounds, 64-hex seal shape, the
                  6000-byte paraphrase bound, explicitness, schema
                  separation and strict field sets.
* C  determinism -- canonical JSON export, restart digest parity, digest
                  changes when the executed confirmation changes.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
No filesystem write, no network, no subprocess, no wall clock.
"""

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m05_cockpit_confirmation_turn_binding_gate as gate  # noqa: E402

CONVERSATION = "c" * 32
TURN_A = "a" * 32
TURN_B = "b" * 32
ACTION_ID = "e" * 32
CONF_ID = "f" * 32
PARAPHRASE = "Exécute l'export cockpit du jour dans le périmètre autorisé."


def make_request(
    turn=TURN_A,
    conversation=CONVERSATION,
    action_id=ACTION_ID,
    paraphrase=PARAPHRASE,
    action="cockpit.export",
):
    """One cockpit action request (caller side input)."""
    return gate.build_action_request(
        action,
        conversation=conversation,
        turn=turn,
        action_id=action_id,
        paraphrase=paraphrase,
    )


def make_confirmation(request=None, confirmation_id=CONF_ID, **overrides):
    """Seal a confirmation, optionally retargeted field-by-field by ``overrides``."""
    req = request if request is not None else make_request()
    base = gate.confirm_for_request(req, confirmation_id)
    forged = dict(base, **overrides)
    if any(k in overrides for k in ("conversation", "turn", "action_id",
                                    "paraphrase_sha256", "explicit")):
        # Re-seal so the forgery is only in the *binding*, never in the seal:
        # the gate must refuse it on the binding check, not on seal shape.
        return gate.build_confirmation(
            conversation=forged["conversation"],
            turn=forged["turn"],
            action_id=forged["action_id"],
            paraphrase_sha256=forged["paraphrase_sha256"],
            confirmation_id=forged["confirmation_id"],
            explicit=forged["explicit"],
        )
    return forged


class NominalBindingTests(unittest.TestCase):
    def test_execute_binds_confirmation_to_exact_turn_and_digest(self):
        request = make_request()
        confirmation = make_confirmation(request)
        receipt = gate.ConfirmationTurnBindingGate().execute(request, confirmation)
        # Acceptance N: the receipt carries the exact turn id and the exact
        # paraphrase digest of the action request it was bound to.
        self.assertEqual(receipt["turn"], request["turn"])
        self.assertEqual(receipt["conversation"], request["conversation"])
        self.assertEqual(receipt["action_id"], request["action_id"])
        self.assertEqual(receipt["paraphrase_sha256"], request["paraphrase_sha256"])
        self.assertEqual(receipt["confirmation_id"], confirmation["confirmation_id"])
        self.assertEqual(
            receipt["execution_sha256"],
            gate.sha(gate.canonical({k: receipt[k] for k in gate.EXECUTION_CORE_FIELDS})),
        )
        verdict = gate.check_binding(request, confirmation)
        self.assertEqual(verdict["verdict"], gate.VERDICT_BOUND)
        self.assertEqual(verdict["turn"], request["turn"])
        self.assertEqual(verdict["paraphrase_sha256"], request["paraphrase_sha256"])

    def test_receipt_seal_verifies_and_bound_fields_agree(self):
        request = make_request()
        confirmation = make_confirmation(request)
        receipt = gate.ConfirmationTurnBindingGate().execute(request, confirmation)
        # Structural verification is stateless: any gate instance recomputes
        # the same seal over the receipt's canonical core.
        self.assertTrue(gate.ConfirmationTurnBindingGate().verify_receipt(receipt))
        fresh = gate.ConfirmationTurnBindingGate()
        done = fresh.execute(request, confirmation)
        self.assertTrue(fresh.verify_receipt(done))
        self.assertEqual(done, receipt)
        # The confirmation itself is bound to the same paraphrase digest.
        self.assertEqual(confirmation["paraphrase_sha256"], request["paraphrase_sha256"])

    def test_second_turn_after_advance_executes(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        first = executing_gate.execute(make_request(), make_confirmation())
        self.assertEqual(executing_gate.current_turn(CONVERSATION), TURN_A)
        executing_gate.advance(CONVERSATION, TURN_B)
        request_b = make_request(turn=TURN_B)
        second = executing_gate.execute(
            request_b, make_confirmation(request_b, confirmation_id="0" * 32)
        )
        self.assertEqual(second["turn"], TURN_B)
        self.assertNotEqual(first["confirmation_id"], second["confirmation_id"])
        self.assertEqual(executing_gate.side_effect_count, 2)
        self.assertEqual(executing_gate.current_turn(CONVERSATION), TURN_B)

    def test_restart_replay_reproduces_digest(self):
        request = make_request()
        confirmation = make_confirmation(request)
        first = gate.run_restart_execution([(request, confirmation)])
        second = gate.run_restart_execution([(request, confirmation)])
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["executions"], second["executions"])
        self.assertEqual(first["entry_count"], 1)
        self.assertEqual(first["schema"], gate.SCHEMA)
        self.assertEqual(first["source_refs"], list(gate.SOURCE_REFS))
        # The sequential gate agrees byte-for-byte with the restart replay.
        sequential = gate.ConfirmationTurnBindingGate()
        sequential.execute(request, confirmation)
        self.assertEqual(sequential.digest, first["digest"])

    def test_export_json_is_canonical_and_reproducible(self):
        pairs = [(make_request(), make_confirmation())]
        first = gate.export_json(gate.run_restart_execution(pairs))
        second = gate.export_json(gate.run_restart_execution(pairs))
        self.assertEqual(first, second)
        parsed = json.loads(first)
        self.assertEqual(parsed["schema"], gate.SCHEMA)
        self.assertEqual(parsed["execution_schema"], gate.EXECUTION_SCHEMA)

    def test_source_refs_and_schemas_are_distinct(self):
        self.assertEqual(gate.SOURCE_REFS, ("PRODUCT:F06",))
        self.assertIn("PRODUCT:F06", gate.SOURCE_REFS)
        self.assertNotEqual(gate.REQUEST_SCHEMA, gate.CONFIRMATION_SCHEMA)
        self.assertNotEqual(gate.CONFIRMATION_SCHEMA, gate.EXECUTION_SCHEMA)


class RegressionTurnMismatchTests(unittest.TestCase):
    """R regression: a confirmation turn id differing from the request fails."""

    def test_turn_id_differs_from_action_request_is_blocked(self):
        request = make_request(turn=TURN_A)
        forged = make_confirmation(request, turn=TURN_B)  # valid seal, wrong turn
        verdict = gate.check_binding(request, forged)
        self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], gate.ERROR_TURN_MISMATCH)
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(request, forged)
        self.assertEqual(ctx.exception.reason, gate.ERROR_TURN_MISMATCH)
        self.assertEqual(executing_gate.side_effect_count, 0)
        self.assertEqual(executing_gate.digest, gate.ConfirmationTurnBindingGate().digest)

    def test_regression_fixture_never_passes_on_forged_turns(self):
        # Every fixture pair whose confirmation turn differs from the action
        # request must be rejected; the correctly bound control pair passes.
        control = gate.check_binding(make_request(), make_confirmation())
        self.assertEqual(control["verdict"], gate.VERDICT_BOUND)
        rejected = 0
        for forged_turn in (TURN_B, "9" * 32, "0" * 32):
            request = make_request(turn=TURN_A)
            forged = make_confirmation(request, turn=forged_turn)
            verdict = gate.check_binding(request, forged)
            self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
            self.assertEqual(verdict["reason"], gate.ERROR_TURN_MISMATCH)
            executing_gate = gate.ConfirmationTurnBindingGate()
            with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                executing_gate.execute(request, forged)
            self.assertEqual(ctx.exception.reason, gate.ERROR_TURN_MISMATCH)
            self.assertEqual(executing_gate.side_effect_count, 0)
            rejected += 1
        self.assertEqual(rejected, 3)

    def test_forged_turn_never_matches_a_different_request_either(self):
        # A confirmation sealed for turn B must not confirm turn A's request,
        # and vice versa -- binding is exact on both sides.
        request_a = make_request(turn=TURN_A)
        request_b = make_request(turn=TURN_B)
        conf_b = make_confirmation(request_b, confirmation_id="1" * 32)
        self.assertEqual(
            gate.check_binding(request_a, conf_b)["reason"], gate.ERROR_TURN_MISMATCH
        )
        conf_a = make_confirmation(request_a, confirmation_id="2" * 32)
        self.assertEqual(
            gate.check_binding(request_b, conf_a)["reason"], gate.ERROR_TURN_MISMATCH
        )


class ReplayNegativeTests(unittest.TestCase):
    """X negative: replayed confirmation from an older turn, no side effects."""

    def _started_gate(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        request = make_request()
        confirmation = make_confirmation(request)
        executing_gate.execute(request, confirmation)
        return executing_gate, request, confirmation

    def test_replayed_confirmation_after_advance_rejected_no_side_effects(self):
        executing_gate, request, confirmation = self._started_gate()
        before_digest = executing_gate.digest
        before_count = executing_gate.side_effect_count
        executing_gate.advance(CONVERSATION, TURN_B)
        # The conversation moved on; the old confirmation is replayed as-is.
        old_request = make_request(turn=TURN_A)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(old_request, confirmation)
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_REPLAYED)
        self.assertEqual(executing_gate.digest, before_digest)
        self.assertEqual(executing_gate.side_effect_count, before_count)
        self.assertEqual(executing_gate.current_turn(CONVERSATION), TURN_B)
        self.assertEqual(list(executing_gate.executions), [CONF_ID])

    def test_fresh_confirmation_for_older_turn_rejected_no_side_effects(self):
        executing_gate, request, confirmation = self._started_gate()
        before_digest = executing_gate.digest
        executing_gate.advance(CONVERSATION, TURN_B)
        # A brand-new confirmation (new id, valid seal) aimed at the older turn.
        stale = make_confirmation(make_request(turn=TURN_A), confirmation_id="3" * 32)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(make_request(turn=TURN_A), stale)
        self.assertEqual(ctx.exception.reason, gate.ERROR_TURN_STALE)
        self.assertEqual(executing_gate.digest, before_digest)
        self.assertEqual(executing_gate.side_effect_count, 1)
        self.assertNotIn("3" * 32, executing_gate.executions)

    def test_same_turn_replay_of_consumed_confirmation_rejected(self):
        executing_gate, request, confirmation = self._started_gate()
        before_digest = executing_gate.digest
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(request, confirmation)
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_REPLAYED)
        self.assertEqual(executing_gate.digest, before_digest)
        self.assertEqual(executing_gate.side_effect_count, 1)

    def test_failed_execute_leaves_all_state_unchanged(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        good_request = make_request()
        good_confirmation = make_confirmation(good_request)
        executing_gate.execute(good_request, good_confirmation)
        before_digest = executing_gate.digest
        before_turn = executing_gate.current_turn(CONVERSATION)
        bad_requests = [
            (make_request(turn=TURN_A), None, gate.ERROR_CONFIRMATION_MISSING),
            (dict(good_request, paraphrase_sha256=None), make_confirmation(),
             gate.ERROR_PARAPHRASE_SHAPE),
            (["not", "a", "request"], make_confirmation(), gate.ERROR_NOT_MAPPING),
            (make_request(), "green", gate.ERROR_CONFIRMATION_NOT_MAPPING),
            (make_request(), dict(make_confirmation(), confirmation_sha256="0" * 64),
             gate.ERROR_CONFIRMATION_SEAL_MISMATCH),
        ]
        for bad_request, bad_confirmation, reason in bad_requests:
            with self.subTest(reason=reason):
                with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                    executing_gate.execute(bad_request, bad_confirmation)
                self.assertEqual(ctx.exception.reason, reason)
                self.assertEqual(executing_gate.digest, before_digest)
                self.assertEqual(executing_gate.side_effect_count, 1)
                self.assertEqual(executing_gate.current_turn(CONVERSATION), before_turn)

    def test_first_failed_execute_never_seeds_the_turn_table(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal):
            executing_gate.execute(
                dict(make_request(), paraphrase_sha256="0" * 64),
                make_confirmation(),
            )
        self.assertIsNone(executing_gate.current_turn(CONVERSATION))
        self.assertEqual(executing_gate.digest, gate.ConfirmationTurnBindingGate().digest)

    def test_invalid_log_entry_refuses_without_touching_fresh_gate(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.run_restart_execution([(make_request(),)])
        self.assertEqual(ctx.exception.reason, gate.ERROR_NOT_MAPPING)


class ParaphraseDigestTests(unittest.TestCase):
    """X negative: missing / forged paraphrase digest blocks execution."""

    def test_missing_paraphrase_digest_on_request_blocks_execution(self):
        request = make_request()
        del request["paraphrase_sha256"]
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_action_request(request)
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_MISSING)
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(request, make_confirmation())
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_MISSING)
        self.assertEqual(executing_gate.side_effect_count, 0)
        verdict = gate.check_binding(request, make_confirmation())
        self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], gate.ERROR_PARAPHRASE_MISSING)

    def test_missing_paraphrase_digest_on_confirmation_blocks_execution(self):
        confirmation = make_confirmation()
        del confirmation["paraphrase_sha256"]
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(confirmation)
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_MISSING)
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(make_request(), confirmation)
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_MISSING)
        self.assertEqual(executing_gate.side_effect_count, 0)

    def test_forged_digest_mismatching_paraphrase_bytes_refused(self):
        request = make_request()
        request["paraphrase_sha256"] = gate.sha("une autre paraphrase")
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_action_request(request)
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_MISMATCH)

    def test_confirmation_digest_from_other_paraphrase_unbound(self):
        request = make_request()
        forged = make_confirmation(
            request, paraphrase_sha256=gate.sha("phraséologie différente")
        )
        verdict = gate.check_binding(request, forged)
        self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], gate.ERROR_PARAPHRASE_BOND)
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute(request, forged)
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_BOND)
        self.assertEqual(executing_gate.side_effect_count, 0)

    def test_digest_changes_when_paraphrase_changes(self):
        a = make_request()
        b = make_request(paraphrase="Autre paraphrase du même geste.")
        self.assertNotEqual(a["paraphrase_sha256"], b["paraphrase_sha256"])
        self.assertEqual(a["paraphrase_sha256"], gate.paraphrase_digest(PARAPHRASE))
        # The confirmation of one paraphrase never binds the other.
        self.assertEqual(
            gate.check_binding(a, make_confirmation(b))["reason"],
            gate.ERROR_TURN_MISMATCH if b["turn"] != a["turn"] else gate.ERROR_PARAPHRASE_BOND,
        )


class BoundaryTests(unittest.TestCase):
    def test_id_bounds_exactly_32_hex(self):
        for field, reason in (
            ("conversation", gate.ERROR_CONVERSATION_INVALID),
            ("turn", gate.ERROR_TURN_INVALID),
            ("action_id", gate.ERROR_ACTION_ID_INVALID),
        ):
            for bad in ("g" * 32, "a" * 31, "a" * 33, 42):
                with self.subTest(field=field, bad=bad):
                    with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                        make_request(**{field: bad})
                    self.assertEqual(ctx.exception.reason, reason)

    def test_confirmation_id_bound_is_32_hex(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(
                dict(make_confirmation(), confirmation_id="not-hex")
            )
        self.assertEqual(ctx.exception.reason, "CONFIRMATION_ID_INVALID")
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(dict(make_confirmation(), confirmation_id="a" * 33))
        self.assertEqual(ctx.exception.reason, "CONFIRMATION_ID_INVALID")

    def test_seal_shape_exactly_64_hex(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(
                dict(make_confirmation(), confirmation_sha256="f" * 63)
            )
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_SEAL_SHAPE)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(
                dict(make_confirmation(), confirmation_sha256="Z" * 64)
            )
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_SEAL_SHAPE)

    def test_paraphrase_byte_bound_6000_passes_one_over_refused(self):
        ok = make_request(paraphrase="a" * gate.MAX_PARAPHRASE_BYTES)
        self.assertEqual(
            ok["paraphrase_sha256"], gate.sha("a" * gate.MAX_PARAPHRASE_BYTES)
        )
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            make_request(paraphrase="a" * (gate.MAX_PARAPHRASE_BYTES + 1))
        self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_TOO_LONG)

    def test_empty_or_non_string_paraphrase_refused(self):
        for bad in ("", "   ", None, 7):
            with self.subTest(bad=bad):
                with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                    gate.build_action_request(
                        "cockpit.export",
                        conversation=CONVERSATION,
                        turn=TURN_A,
                        action_id=ACTION_ID,
                        paraphrase=bad,
                    )
                self.assertEqual(ctx.exception.reason, gate.ERROR_PARAPHRASE_TEXT_INVALID)

    def test_explicitness_required(self):
        for bad in (False, "true", 1, None):
            with self.subTest(bad=bad):
                with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                    gate.require_confirmation(make_confirmation(explicit=bad))
                self.assertEqual(
                    ctx.exception.reason, gate.ERROR_CONFIRMATION_NOT_EXPLICIT
                )

    def test_schema_separation_enforced(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_action_request(dict(make_request(), schema=gate.CONFIRMATION_SCHEMA))
        self.assertEqual(ctx.exception.reason, gate.ERROR_REQUEST_SCHEMA_MISMATCH)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(dict(make_confirmation(), schema=gate.REQUEST_SCHEMA))
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_SCHEMA_MISMATCH)

    def test_strict_field_sets(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_action_request(dict(make_request(), injected="x"))
        self.assertEqual(ctx.exception.reason, gate.ERROR_REQUEST_FIELD_UNKNOWN)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(dict(make_confirmation(), injected="x"))
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_FIELD_UNKNOWN)
        missing_request = dict(make_request())
        del missing_request["action_id"]
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_action_request(missing_request)
        self.assertEqual(ctx.exception.reason, gate.ERROR_REQUEST_FIELD_MISSING)
        missing_confirmation = dict(make_confirmation())
        del missing_confirmation["confirmation_id"]
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(missing_confirmation)
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_FIELD_MISSING)

    def test_action_name_pattern(self):
        for bad in ("", "Cockpit.Export", "a" * 65, " export"):
            with self.subTest(bad=bad):
                with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
                    make_request(action=bad)
                self.assertEqual(ctx.exception.reason, gate.ERROR_ACTION_INVALID)


class AdversarialTests(unittest.TestCase):
    def test_tampered_confirmation_breaks_seal(self):
        tampered = dict(make_confirmation(), confirmation_id="4" * 32)
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(tampered)
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONFIRMATION_SEAL_MISMATCH)

    def test_confirmation_for_other_action_refused(self):
        request = make_request()
        forged = make_confirmation(request, action_id="9" * 32)
        verdict = gate.check_binding(request, forged)
        self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], gate.ERROR_ACTION_MISMATCH)

    def test_confirmation_from_other_conversation_refused(self):
        request = make_request()
        forged = make_confirmation(request, conversation="d" * 32)
        verdict = gate.check_binding(request, forged)
        self.assertEqual(verdict["verdict"], gate.VERDICT_BLOCKED)
        self.assertEqual(verdict["reason"], gate.ERROR_CONVERSATION_MISMATCH)

    def test_check_binding_on_non_mapping_inputs(self):
        self.assertEqual(
            gate.check_binding(["x"], make_confirmation())["reason"],
            gate.ERROR_NOT_MAPPING,
        )
        self.assertEqual(
            gate.check_binding(make_request(), 42)["reason"],
            gate.ERROR_CONFIRMATION_NOT_MAPPING,
        )

    def test_execute_on_non_mapping_request_blocked_without_side_effects(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            executing_gate.execute("green", make_confirmation())
        self.assertEqual(ctx.exception.reason, gate.ERROR_NOT_MAPPING)
        self.assertEqual(executing_gate.side_effect_count, 0)

    def test_digest_changes_when_executed_confirmation_changes(self):
        request = make_request()
        base = gate.run_restart_execution([(request, make_confirmation(request))])
        other = gate.run_restart_execution(
            [(request, make_confirmation(request, confirmation_id="5" * 32))]
        )
        self.assertNotEqual(base["digest"], other["digest"])
        # An empty gate has the canonical empty-state digest.
        self.assertNotEqual(base["digest"], gate.ConfirmationTurnBindingGate().digest)

    def test_verify_receipt_rejects_foreign_payloads(self):
        executing_gate = gate.ConfirmationTurnBindingGate()
        receipt = executing_gate.execute(make_request(), make_confirmation())
        self.assertFalse(executing_gate.verify_receipt(None))
        self.assertFalse(executing_gate.verify_receipt(["not", "a", "receipt"]))
        self.assertFalse(
            executing_gate.verify_receipt(dict(receipt, execution_sha256="0" * 64))
        )
        self.assertFalse(
            executing_gate.verify_receipt(dict(receipt, schema="jarvis.other.v9"))
        )
        self.assertFalse(
            executing_gate.verify_receipt(dict(receipt, execution_sha256="short"))
        )

    def test_non_hex_conversation_refused_at_confirmation_boundary(self):
        with self.assertRaises(gate.ConfirmationBindingRefusal) as ctx:
            gate.require_confirmation(dict(make_confirmation(), conversation="NOT HEX!"))
        self.assertEqual(ctx.exception.reason, gate.ERROR_CONVERSATION_INVALID)

    def test_restart_replay_is_order_independent(self):
        request_a = make_request()
        request_b = make_request(turn=TURN_A, action_id="6" * 32,
                                 paraphrase="Second geste cockpit distinct.")
        pairs = [
            (request_a, make_confirmation(request_a, confirmation_id="7" * 32)),
            (request_b, make_confirmation(request_b, confirmation_id="8" * 32)),
        ]
        forward = gate.run_restart_execution(pairs)
        backward = gate.run_restart_execution(list(reversed(pairs)))
        self.assertEqual(forward["digest"], backward["digest"])
        self.assertEqual(forward["executions"], backward["executions"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
