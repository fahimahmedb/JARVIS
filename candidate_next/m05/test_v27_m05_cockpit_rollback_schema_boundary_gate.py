"""Tests for v27_m05_cockpit_rollback_schema_boundary_gate (SFD V27-AI-M05-M05-COCKPIT-ROLLBACK-SCHEM-bab408a9).

Covers the four SFD acceptance points with in-memory fixtures only (the one
restart test persists its checkpoint through ``json.dumps``/``json.loads`` into
a ``tempfile`` directory it cleans up itself):

* nominal: a cockpit caller applies a partial update, triggers rollback and
  gets the prior state back with exactly one rollback receipt; a restart during
  rollback resumes from the checkpoint without a duplicate mutation and with
  ``regression_count == 0``;
* negative: a payload outside the schema boundary aborts before any state
  mutation (state, receipt ledger, operation index and ``op_id`` space all stay
  untouched), and a failed rollback leaves ``QUARANTINE_MARKER`` set while
  every later cockpit dispatch is refused.

No network, no subprocess, no filesystem writes outside the temporary restart
fixture, and zero skipped tests: failure injection goes through the module's
own seam (``rollback_hook``) and through directly tampered checkpoints, never
through permission tricks or environment assumptions.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_cockpit_rollback_schema_boundary_gate import (  # noqa: E402
    COCKPIT_SCHEMA,
    QUARANTINE_MARKER,
    SCHEMA_ID,
    SOURCE_REFS,
    CockpitRollbackGate,
    RollbackQuarantined,
    RollbackUnavailable,
    SchemaBoundaryViolation,
    check_schema_boundary,
)

BASE_STATE = {
    "throttle": 40,
    "ratio": 0.5,
    "mode": "hold",
    "label": "alpha",
    "armed": False,
    "flags": {"nav": True},
    "waypoints": ["w0"],
}


def make_gate(state=None, rollback_hook=None):
    """Fresh gate over BASE_STATE (copied, so callers may mutate freely)."""
    return CockpitRollbackGate(
        COCKPIT_SCHEMA,
        copy.deepcopy(BASE_STATE if state is None else state),
        rollback_hook=rollback_hook,
    )


class TestSchemaBoundaryNominal(unittest.TestCase):
    """Admissible payloads pass, including every declared boundary value."""

    def test_valid_partial_payload_passes(self):
        check_schema_boundary(COCKPIT_SCHEMA, {"throttle": 70, "mode": "auto"})

    def test_boundary_values_are_accepted(self):
        for payload in (
            {"throttle": 0},
            {"throttle": 100},
            {"ratio": 0.0},
            {"ratio": 1.0},
            {"label": "x" * 32},
            {"flags": {f"k{i}": i for i in range(8)}},
            {"waypoints": [f"w{i}" for i in range(16)]},
            {"armed": True},
        ):
            with self.subTest(payload=payload):
                check_schema_boundary(COCKPIT_SCHEMA, payload)

    def test_float_field_accepts_int_without_bool_leak(self):
        check_schema_boundary(COCKPIT_SCHEMA, {"ratio": 1})

    def test_schema_id_is_stable(self):
        self.assertEqual(SCHEMA_ID, "jarvis.v27_m05_cockpit_rollback_schema_boundary_gate/1")
        self.assertIn("PRODUCT:F05", SOURCE_REFS)


class TestSchemaBoundaryViolations(unittest.TestCase):
    """Adversarial payloads: every refusal happens before any mutation."""

    def assert_refused(self, payload, fragment):
        gate = make_gate()
        before = copy.deepcopy(gate.state)
        with self.assertRaises(SchemaBoundaryViolation) as ctx:
            gate.dispatch(payload, op_id="bad-1")
        message = str(ctx.exception)
        self.assertIn(fragment, message)
        self.assertTrue(ctx.exception.violations)
        # abort before any state mutation
        self.assertEqual(gate.state, before)
        self.assertEqual(gate.receipts, [])
        self.assertEqual(gate.last_op, None)
        self.assertIsNone(gate.quarantine)
        self.assertEqual(gate.regression_count, 0)

    def test_unknown_key_refused(self):
        self.assert_refused({"thrust": 10}, "outside the schema boundary")

    def test_type_mismatch_refused(self):
        self.assert_refused({"throttle": "70"}, "expected int, got str")

    def test_bool_is_not_an_int(self):
        self.assert_refused({"throttle": True}, "expected int, got bool")

    def test_out_of_range_high_refused(self):
        self.assert_refused({"throttle": 101}, "above maximum 100")

    def test_out_of_range_low_refused(self):
        self.assert_refused({"ratio": -0.01}, "below minimum 0.0")

    def test_disallowed_choice_refused(self):
        self.assert_refused({"mode": "turbo"}, "not in allowed choices")

    def test_oversized_string_refused(self):
        self.assert_refused({"label": "y" * 33}, "above maximum 32")

    def test_oversized_list_refused(self):
        self.assert_refused({"waypoints": ["w"] * 17}, "above maximum 16")

    def test_empty_payload_refused(self):
        self.assert_refused({}, "at least one cockpit field")

    def test_non_mapping_payload_refused(self):
        self.assert_refused([("throttle", 70)], "must be a mapping")

    def test_none_payload_refused(self):
        self.assert_refused(None, "must be a mapping")

    def test_non_string_key_refused(self):
        gate = make_gate()
        with self.assertRaises(SchemaBoundaryViolation):
            gate.dispatch({1: 2}, op_id="bad-key")
        self.assertEqual(gate.receipts, [])

    def test_oversized_payload_refused(self):
        gate = make_gate()
        payload = {"throttle": 1} | {f"pad{i}": i for i in range(9)}
        with self.assertRaises(SchemaBoundaryViolation) as ctx:
            gate.dispatch(payload, op_id="too-big")
        self.assertIn("above the boundary of 8", str(ctx.exception))
        self.assertEqual(gate.state, BASE_STATE)

    def test_multiple_violations_reported_together(self):
        with self.assertRaises(SchemaBoundaryViolation) as ctx:
            check_schema_boundary(
                COCKPIT_SCHEMA, {"throttle": 999, "mode": "turbo", "nope": 1}
            )
        self.assertGreaterEqual(len(ctx.exception.violations), 3)

    def test_refusal_does_not_consume_op_id(self):
        gate = make_gate()
        with self.assertRaises(SchemaBoundaryViolation):
            gate.dispatch({"nope": 1}, op_id="op-9")
        receipt = gate.dispatch({"throttle": 55}, op_id="op-9")
        self.assertEqual(receipt["op_id"], "op-9")
        self.assertEqual(receipt["status"], "applied")
        self.assertNotIn("replayed", receipt)

    def test_invalid_schema_shape_rejected_loudly(self):
        with self.assertRaises(ValueError):
            check_schema_boundary({"no_fields": {}}, {"throttle": 1})
        with self.assertRaises(ValueError):
            CockpitRollbackGate({"no_fields": {}}, {})

    def test_invalid_op_id_refused(self):
        gate = make_gate()
        with self.assertRaises(SchemaBoundaryViolation):
            gate.dispatch({"throttle": 10}, op_id="")
        self.assertEqual(gate.receipts, [])


class TestNominalPartialUpdateAndRollback(unittest.TestCase):
    """Acceptance 1: partial update -> rollback -> prior state, one receipt."""

    def test_partial_update_preserves_untouched_keys(self):
        gate = make_gate()
        receipt = gate.dispatch({"throttle": 70}, op_id="op-1")
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["changed_keys"], ["throttle"])
        self.assertEqual(gate.state["throttle"], 70)
        for key in BASE_STATE:
            if key != "throttle":
                self.assertEqual(gate.state[key], BASE_STATE[key], key)
        self.assertEqual(len(gate.receipts), 1)
        self.assertEqual(gate.last_op, "op-1")

    def test_multi_key_partial_update_is_atomic(self):
        gate = make_gate()
        receipt = gate.dispatch({"throttle": 12, "mode": "auto"}, op_id="op-m")
        self.assertEqual(receipt["changed_keys"], ["mode", "throttle"])
        self.assertEqual(gate.state["throttle"], 12)
        self.assertEqual(gate.state["mode"], "auto")
        self.assertEqual(gate.state["label"], "alpha")

    def test_rollback_restores_prior_state_with_exactly_one_receipt(self):
        gate = make_gate()
        gate.dispatch({"throttle": 90, "mode": "auto"}, op_id="op-1")
        receipt = gate.rollback("op-1", reason="caller abort")
        self.assertEqual(receipt["status"], "rolled_back")
        self.assertEqual(receipt["prior_state"], BASE_STATE)
        self.assertEqual(gate.state, BASE_STATE)
        self.assertIsNone(gate.quarantine)
        # one dispatch receipt + exactly one rollback receipt
        self.assertEqual(len(gate.receipts), 2)
        self.assertEqual(len(gate.rollback_receipts("op-1")), 1)
        rollback_statuses = [r["status"] for r in gate.receipts]
        self.assertEqual(rollback_statuses.count("rolled_back"), 1)

    def test_replayed_rollback_returns_same_receipt_without_duplicate(self):
        gate = make_gate()
        gate.dispatch({"throttle": 90}, op_id="op-1")
        first = gate.rollback("op-1")
        second = gate.rollback("op-1")
        third = gate.rollback("op-1")
        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(len(gate.rollback_receipts("op-1")), 1)
        self.assertEqual(len(gate.receipts), 2)
        self.assertEqual(gate.state, BASE_STATE)

    def test_rollbacks_are_independent_per_operation(self):
        gate = make_gate()
        gate.dispatch({"throttle": 10}, op_id="op-a")
        gate.dispatch({"mode": "auto"}, op_id="op-b")
        receipt = gate.rollback("op-a")
        self.assertEqual(gate.state, BASE_STATE)
        self.assertEqual(receipt["op_id"], "op-a")
        self.assertEqual(len(gate.rollback_receipts("op-a")), 1)
        self.assertEqual(gate.rollback_receipts("op-b"), [])

    def test_rollback_without_history_is_refused(self):
        gate = make_gate()
        with self.assertRaises(RollbackUnavailable):
            gate.rollback("ghost-op")

    def test_dispatch_after_rollback_needs_a_new_op_id(self):
        gate = make_gate()
        gate.dispatch({"throttle": 10}, op_id="op-1")
        gate.rollback("op-1")
        replay = gate.dispatch({"throttle": 10}, op_id="op-1")
        self.assertTrue(replay["replayed"])
        self.assertEqual(gate.state, BASE_STATE)
        fresh = gate.dispatch({"throttle": 20}, op_id="op-2")
        self.assertEqual(fresh["status"], "applied")
        self.assertEqual(gate.state["throttle"], 20)

    def test_auto_op_ids_do_not_collide(self):
        gate = make_gate()
        first = gate.dispatch({"throttle": 1})
        second = gate.dispatch({"throttle": 2})
        self.assertNotEqual(first["op_id"], second["op_id"])
        self.assertEqual(gate.state["throttle"], 2)


class TestRestartDuringRollback(unittest.TestCase):
    """Acceptance 2: resume from checkpoint, no duplicate mutation, zero regressions."""

    def build_interrupted(self):
        """Dispatch, open the rollback checkpoint, then "crash" the gate."""
        gate = make_gate()
        gate.dispatch({"throttle": 88, "mode": "auto"}, op_id="op-1")
        checkpoint = gate.begin_rollback("op-1", reason="restart drill")
        return gate, checkpoint

    def test_checkpoint_is_json_safe_and_marks_phase(self):
        _, checkpoint = self.build_interrupted()
        self.assertEqual(checkpoint["phase"], "rollback_in_progress")
        self.assertEqual(checkpoint["op_id"], "op-1")
        self.assertEqual(checkpoint["prior_state"], BASE_STATE)
        self.assertEqual(checkpoint["mutated_state"]["throttle"], 88)
        self.assertEqual(json.loads(json.dumps(checkpoint)), checkpoint)

    def test_resume_restores_once_without_duplicate_mutation(self):
        gate, checkpoint = self.build_interrupted()
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, checkpoint)
        # state at restart is still the mutated one: rollback had not finished
        self.assertEqual(restarted.state["throttle"], 88)
        receipt = restarted.resume_rollback()
        self.assertEqual(receipt["status"], "rolled_back")
        self.assertEqual(restarted.state, BASE_STATE)
        self.assertEqual(restarted.regression_count, 0)
        self.assertIsNone(restarted.quarantine)
        self.assertEqual(len(restarted.rollback_receipts("op-1")), 1)

        # repeated resume: same receipt, no second mutation, no second receipt
        again = restarted.resume_rollback()
        self.assertEqual(again, receipt)
        self.assertEqual(restarted.state, BASE_STATE)
        self.assertEqual(len(restarted.rollback_receipts("op-1")), 1)
        self.assertEqual(len(restarted.receipts), 2)

        # replaying the original op_id must not re-apply the mutation
        replay = restarted.dispatch({"throttle": 88, "mode": "auto"}, op_id="op-1")
        self.assertTrue(replay["replayed"])
        self.assertEqual(restarted.state, BASE_STATE)
        self.assertEqual(restarted.regression_count, 0)
        self.assertEqual(len(restarted.receipts), 2)

    def test_restart_from_persisted_json_checkpoint(self):
        gate, checkpoint = self.build_interrupted()
        with tempfile.TemporaryDirectory(prefix="v27-m05-ckpt-") as tmp:
            path = pathlib.Path(tmp) / "rollback-checkpoint.json"
            path.write_text(json.dumps(gate.checkpoint), encoding="utf-8")
            loaded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["phase"], "rollback_in_progress")
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, loaded)
        receipt = restarted.resume_rollback()
        self.assertEqual(receipt["status"], "rolled_back")
        self.assertEqual(restarted.state, BASE_STATE)
        self.assertEqual(restarted.regression_count, 0)
        self.assertEqual(len(restarted.rollback_receipts("op-1")), 1)

    def test_snapshot_roundtrip_keeps_ledger_and_counters(self):
        gate = make_gate()
        gate.dispatch({"throttle": 5}, op_id="op-1")
        gate.dispatch({"mode": "auto"}, op_id="op-2")
        clone = CockpitRollbackGate.restore(COCKPIT_SCHEMA, gate.snapshot())
        self.assertEqual(clone.state, gate.state)
        self.assertEqual(clone.receipts, gate.receipts)
        self.assertEqual(clone.last_op, "op-2")
        self.assertEqual(clone.regression_count, 0)
        clone.rollback("op-1")
        self.assertEqual(clone.state, BASE_STATE)
        self.assertEqual(len(clone.rollback_receipts("op-1")), 1)

    def test_resume_without_checkpoint_is_refused(self):
        gate = make_gate()
        with self.assertRaises(RollbackUnavailable):
            gate.resume_rollback()

    def test_begin_rollback_twice_is_refused(self):
        gate, _ = self.build_interrupted()
        with self.assertRaises(RollbackUnavailable):
            gate.begin_rollback("op-1")

    def test_tampered_restart_counts_a_regression_but_still_restores(self):
        _, checkpoint = self.build_interrupted()
        tampered = copy.deepcopy(checkpoint)
        tampered["state"]["throttle"] = 3  # diverges from mutated_state
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, tampered)
        receipt = restarted.resume_rollback()
        self.assertEqual(receipt["status"], "rolled_back")
        self.assertTrue(receipt["diverged"])
        self.assertEqual(restarted.regression_count, 1)
        self.assertEqual(restarted.state, BASE_STATE)
        self.assertIsNone(restarted.quarantine)

    def test_dispatch_works_after_clean_resume(self):
        gate, checkpoint = self.build_interrupted()
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, checkpoint)
        restarted.resume_rollback()
        receipt = restarted.dispatch({"throttle": 33}, op_id="op-2")
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(restarted.state["throttle"], 33)
        self.assertEqual(restarted.regression_count, 0)


class TestRollbackFailureQuarantine(unittest.TestCase):
    """Acceptance 4: failed rollback quarantines and blocks later dispatch."""

    @staticmethod
    def exploding_hook(_state):
        raise RuntimeError("restore backend unavailable")

    @staticmethod
    def divergent_hook(_state):
        return {"throttle": -1}

    @staticmethod
    def nondict_hook(_state):
        return ["not", "a", "dict"]

    def test_failed_rollback_leaves_marker_and_blocks_dispatch(self):
        gate = make_gate(rollback_hook=self.exploding_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        receipt = gate.rollback("op-1")
        self.assertEqual(receipt["status"], "rollback_failed")
        self.assertEqual(receipt["quarantine"], QUARANTINE_MARKER)
        self.assertEqual(gate.quarantine, QUARANTINE_MARKER)
        self.assertTrue(gate.quarantined)
        self.assertEqual(gate.regression_count, 1)
        # state was not falsely reported as restored
        self.assertEqual(gate.state["throttle"], 66)
        with self.assertRaises(RollbackQuarantined):
            gate.dispatch({"throttle": 1}, op_id="op-2")
        with self.assertRaises(RollbackQuarantined):
            gate.dispatch({"mode": "auto"})
        # the failed state is untouched by the refused dispatch
        self.assertEqual(gate.state["throttle"], 66)
        self.assertEqual(len(gate.receipts), 2)

    def test_divergent_hook_quarantines(self):
        gate = make_gate(rollback_hook=self.divergent_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        receipt = gate.rollback("op-1")
        self.assertEqual(receipt["status"], "rollback_failed")
        self.assertIn("divergent state", receipt["error"])
        self.assertTrue(gate.quarantined)

    def test_non_dict_hook_result_quarantines(self):
        gate = make_gate(rollback_hook=self.nondict_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        receipt = gate.rollback("op-1")
        self.assertEqual(receipt["status"], "rollback_failed")
        self.assertTrue(gate.quarantined)

    def test_failed_rollback_during_checkpoint_resume_quarantines(self):
        gate = make_gate(rollback_hook=self.exploding_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        checkpoint = gate.begin_rollback("op-1")
        restarted = CockpitRollbackGate.restore(
            COCKPIT_SCHEMA, checkpoint, rollback_hook=self.exploding_hook
        )
        receipt = restarted.resume_rollback()
        self.assertEqual(receipt["status"], "rollback_failed")
        self.assertEqual(restarted.quarantine, QUARANTINE_MARKER)
        self.assertEqual(restarted.regression_count, 1)
        self.assertEqual(restarted.state["throttle"], 66)
        with self.assertRaises(RollbackQuarantined):
            restarted.resume_rollback()
        with self.assertRaises(RollbackQuarantined):
            restarted.dispatch({"throttle": 1}, op_id="op-2")
        # retrying the open rollback through rollback() is blocked too
        with self.assertRaises(RollbackQuarantined):
            restarted.rollback("op-1")

    def test_quarantine_survives_restart(self):
        gate = make_gate(rollback_hook=self.exploding_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        gate.rollback("op-1")
        clone = CockpitRollbackGate.restore(COCKPIT_SCHEMA, gate.snapshot())
        self.assertEqual(clone.quarantine, QUARANTINE_MARKER)
        with self.assertRaises(RollbackQuarantined):
            clone.dispatch({"throttle": 1}, op_id="op-2")

    def build_failed_checkpoint(self):
        """Dispatch, open a rollback checkpoint, fail it through a restart."""
        gate = make_gate(rollback_hook=None)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        gate.begin_rollback("op-1", reason="restart drill")
        restarted = CockpitRollbackGate.restore(
            COCKPIT_SCHEMA, gate.checkpoint, rollback_hook=self.exploding_hook
        )
        receipt = restarted.resume_rollback()
        self.assertEqual(receipt["status"], "rollback_failed")
        return restarted

    def test_failed_checkpoint_persists_safety_state(self):
        gate = self.build_failed_checkpoint()
        ck = gate.checkpoint
        self.assertEqual(ck["phase"], "rollback_failed")
        self.assertEqual(ck["quarantine"], QUARANTINE_MARKER)
        self.assertEqual(ck["regression_count"], gate.regression_count)
        self.assertEqual(ck["regression_count"], 1)
        failed = [
            r
            for r in ck["receipts"]
            if r.get("status") == "rollback_failed" and r.get("op_id") == "op-1"
        ]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["quarantine"], QUARANTINE_MARKER)
        # the checkpoint stays JSON-safe after the failure update
        self.assertEqual(json.loads(json.dumps(ck)), ck)

    def test_restart_from_failed_checkpoint_keeps_quarantine(self):
        gate = self.build_failed_checkpoint()
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, gate.checkpoint)
        self.assertEqual(restarted.quarantine, QUARANTINE_MARKER)
        self.assertTrue(restarted.quarantined)
        self.assertEqual(restarted.regression_count, 1)
        self.assertEqual(
            len(restarted.rollback_receipts("op-1")), 1
        )  # failure receipt kept in the ledger
        with self.assertRaises(RollbackQuarantined) as ctx:
            restarted.dispatch({"throttle": 1}, op_id="op-2")
        self.assertIn(QUARANTINE_MARKER, str(ctx.exception))
        self.assertNotIn("None marker", str(ctx.exception))
        self.assertEqual(restarted.state["throttle"], 66)
        with self.assertRaises(RollbackQuarantined):
            restarted.dispatch({"mode": "auto"})
        with self.assertRaises(RollbackQuarantined):
            restarted.resume_rollback()
        with self.assertRaises(RollbackQuarantined):
            restarted.rollback("op-1")
        with self.assertRaises(RollbackQuarantined):
            restarted.begin_rollback("op-1")

    def test_restart_from_persisted_failed_checkpoint_json(self):
        gate = self.build_failed_checkpoint()
        with tempfile.TemporaryDirectory(prefix="v27-m05-fail-ckpt-") as tmp:
            path = pathlib.Path(tmp) / "rollback-checkpoint.json"
            path.write_text(json.dumps(gate.checkpoint), encoding="utf-8")
            loaded = json.loads(path.read_text(encoding="utf-8"))
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, loaded)
        self.assertEqual(loaded["phase"], "rollback_failed")
        self.assertEqual(restarted.quarantine, QUARANTINE_MARKER)
        self.assertEqual(restarted.regression_count, 1)
        with self.assertRaises(RollbackQuarantined):
            restarted.dispatch({"throttle": 1}, op_id="op-2")
        # and from the full snapshot of the quarantined gate as well
        from_snapshot = CockpitRollbackGate.restore(COCKPIT_SCHEMA, gate.snapshot())
        self.assertEqual(from_snapshot.quarantine, QUARANTINE_MARKER)
        self.assertEqual(from_snapshot.regression_count, 1)
        with self.assertRaises(RollbackQuarantined):
            from_snapshot.dispatch({"throttle": 1}, op_id="op-2")

    def test_restart_from_minimal_failed_checkpoint_still_blocks(self):
        """Legacy/partial payload: only phase+receipt, no quarantine field."""
        gate = self.build_failed_checkpoint()
        minimal = {
            "state": copy.deepcopy(gate.state),
            "phase": "rollback_failed",
            "op_id": "op-1",
            "receipt": copy.deepcopy(gate.checkpoint["receipt"]),
        }
        self.assertNotIn("quarantine", minimal)
        restarted = CockpitRollbackGate.restore(COCKPIT_SCHEMA, minimal)
        self.assertEqual(restarted.quarantine, QUARANTINE_MARKER)
        self.assertEqual(restarted.regression_count, 1)
        self.assertEqual(len(restarted.rollback_receipts("op-1")), 1)
        with self.assertRaises(RollbackQuarantined):
            restarted.dispatch({"throttle": 1}, op_id="op-2")

    def test_begin_rollback_is_blocked_once_quarantined(self):
        gate = make_gate(rollback_hook=self.exploding_hook)
        gate.dispatch({"throttle": 66}, op_id="op-1")
        gate.rollback("op-1")
        with self.assertRaises(RollbackQuarantined):
            gate.begin_rollback("op-1")

    def test_clean_gate_is_never_quarantined(self):
        gate = make_gate()
        gate.dispatch({"throttle": 66}, op_id="op-1")
        gate.rollback("op-1")
        self.assertIsNone(gate.quarantine)
        self.assertEqual(gate.regression_count, 0)


class TestAdversarialReplay(unittest.TestCase):
    """Replay/tamper probes around idempotency and ledger integrity."""

    def test_replayed_dispatch_does_not_append_receipt_or_mutate(self):
        gate = make_gate()
        first = gate.dispatch({"throttle": 71}, op_id="op-1")
        before = copy.deepcopy(gate.state)
        for _ in range(3):
            replay = gate.dispatch({"throttle": 71}, op_id="op-1")
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["op_id"], first["op_id"])
        self.assertEqual(gate.state, before)
        self.assertEqual(len(gate.receipts), 1)

    def test_replay_with_bad_payload_is_still_refused(self):
        gate = make_gate()
        gate.dispatch({"throttle": 71}, op_id="op-1")
        before = copy.deepcopy(gate.state)
        with self.assertRaises(SchemaBoundaryViolation):
            gate.dispatch({"throttle": 999}, op_id="op-1")
        self.assertEqual(gate.state, before)

    def test_state_and_receipts_are_deep_copied(self):
        gate = make_gate()
        receipt = gate.dispatch({"flags": {"nav": False}}, op_id="op-1")
        # caller-side tampering with a receipt must not reach the gate
        receipt["state"]["flags"]["nav"] = True
        receipt["prior_state"]["throttle"] = -7
        self.assertEqual(gate.state["flags"], {"nav": False})
        stored = gate.rollback_receipts  # receipts are ledger copies only
        self.assertEqual(stored("op-1"), [])
        self.assertEqual(gate.receipts[0]["prior_state"], BASE_STATE)
        # nested values handed to dispatch are copied on the way in
        payload = {"flags": {"nav": "sentinel"}}
        gate.dispatch(payload, op_id="op-2")
        payload["flags"]["nav"] = "mutated-after-send"
        self.assertEqual(gate.state["flags"], {"nav": "sentinel"})

    def test_rollback_receipt_prior_state_is_independent_copy(self):
        gate = make_gate()
        gate.dispatch({"throttle": 50}, op_id="op-1")
        receipt = gate.rollback("op-1")
        receipt["prior_state"]["throttle"] = -7
        self.assertEqual(gate.rollback_receipts("op-1")[0]["prior_state"], BASE_STATE)
        self.assertEqual(gate.state, BASE_STATE)

    def test_begin_rollback_without_history_refused(self):
        gate = make_gate()
        with self.assertRaises(RollbackUnavailable):
            gate.begin_rollback("nothing")

    def test_restore_from_foreign_snapshot_refused(self):
        gate = make_gate()
        with self.assertRaises(ValueError):
            CockpitRollbackGate.restore(COCKPIT_SCHEMA, ["not", "a", "snapshot"])


if __name__ == "__main__":  # pragma: no cover - direct execution helper
    unittest.main()
