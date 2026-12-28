import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_partial_tool_failure_abstention_gate import (
    gate, GateRefusal, project_to_cockpit, can_project_to_inventory,
    REASON_INCONSISTENT, REASON_ROLLBACK_MISMATCH, SCHEMA)


def _turn(turn_id, calls, results):
    return {"turn_id": turn_id, "tool_calls": calls, "tool_results": results}


class TestNominal(unittest.TestCase):
    def test_all_tools_pass(self):
        t = _turn("t1", ["a", "b"], [{"tool_id": "a", "status": "ok"}, {"tool_id": "b", "status": "ok"}])
        r = gate(t)
        self.assertEqual(r["status"], "PASS")
        self.assertFalse(r["quarantined"])

    def test_partial_failure_abstains(self):
        t = _turn("t2", ["a", "b"], [{"tool_id": "a", "status": "ok"}, {"tool_id": "b", "status": "error"}])
        r = gate(t)
        self.assertEqual(r["status"], "ABSTAIN")
        self.assertTrue(r["quarantined"])

    def test_idempotent_replay_same_payload(self):
        ledger = {}
        t = _turn("t3", ["a"], [{"tool_id": "a", "status": "error"}])
        r1 = gate(t, replay_ledger=ledger)
        r2 = gate(t, replay_ledger=ledger)
        self.assertEqual(r1["receipt_sha256"], r2["receipt_sha256"])
        self.assertEqual(len(ledger), 1)

    def test_rollback_clears_quarantine(self):
        t = _turn("t4", ["a"], [{"tool_id": "a", "status": "error"}])
        r = gate(t, rollback_receipts={"t4": ["a"]})
        self.assertEqual(r["status"], "ABSTAIN")
        self.assertFalse(r["quarantined"])

    def test_empty_calls_and_results(self):
        r = gate(_turn("t7", [], []))
        self.assertEqual(r["status"], "PASS")

    def test_cockpit_projection(self):
        t = _turn("t9", ["a"], [{"tool_id": "a", "status": "ok"}])
        r = gate(t)
        p = project_to_cockpit(r)
        self.assertEqual(p["schema"], SCHEMA)
        self.assertEqual(p["status"], "PASS")
        self.assertTrue(can_project_to_inventory(r))


class TestNegative(unittest.TestCase):
    def test_schema_invalid_missing_field(self):
        with self.assertRaises(GateRefusal):
            gate({"turn_id": "x", "tool_calls": []})

    def test_truncated_no_results_with_calls(self):
        with self.assertRaises(GateRefusal) as ctx:
            gate({"turn_id": "x", "tool_calls": ["a"], "tool_results": []})
        self.assertIn("TRUNCATED", str(ctx.exception))

    def test_replay_conflict_different_payload(self):
        ledger = {}
        t1 = _turn("t5", ["a"], [{"tool_id": "a", "status": "error"}])
        gate(t1, replay_ledger=ledger)
        t2 = _turn("t5", ["a"], [{"tool_id": "a", "status": "ok"}])
        r = gate(t2, replay_ledger=ledger)
        self.assertEqual(r["status"], "REFUSED")
        self.assertIn("REPLAY_PAYLOAD_CONFLICT", r["detail"])

    def test_replay_conflict_preserves_original_ledger(self):
        ledger = {}
        t1 = _turn("t10", ["a"], [{"tool_id": "a", "status": "error"}])
        r1 = gate(t1, replay_ledger=ledger)
        t2 = _turn("t10", ["a"], [{"tool_id": "a", "status": "ok"}])
        gate(t2, replay_ledger=ledger)
        r3 = gate(t1, replay_ledger=ledger)
        self.assertEqual(r3["receipt_sha256"], r1["receipt_sha256"])

    def test_non_mapping_turn(self):
        with self.assertRaises(GateRefusal):
            gate("not a mapping")

    def test_unrollback_partial_not_recovered(self):
        t = _turn("t6", ["a", "b"], [{"tool_id": "a", "status": "error"}, {"tool_id": "b", "status": "error"}])
        r = gate(t, rollback_receipts={"t6": ["a"]})
        self.assertTrue(r["quarantined"])

    def test_unknown_status_is_failure(self):
        t = _turn("t11", ["a"], [{"tool_id": "a", "status": "timeout"}])
        r = gate(t)
        self.assertEqual(r["status"], "ABSTAIN")
        self.assertTrue(r["quarantined"])

    def test_absent_status_is_failure(self):
        t = _turn("t12", ["a"], [{"tool_id": "a"}])
        r = gate(t)
        self.assertEqual(r["status"], "ABSTAIN")

    def test_mismatched_lengths(self):
        with self.assertRaises(GateRefusal) as ctx:
            gate(_turn("t13", ["a", "b"], [{"tool_id": "a", "status": "ok"}]))
        self.assertIn(REASON_INCONSISTENT, str(ctx.exception))

    def test_result_id_not_in_calls(self):
        with self.assertRaises(GateRefusal) as ctx:
            gate(_turn("t14", ["a"], [{"tool_id": "z", "status": "ok"}]))
        self.assertIn(REASON_INCONSISTENT, str(ctx.exception))

    def test_rollback_mismatch_non_failed_id(self):
        t = _turn("t15", ["a"], [{"tool_id": "a", "status": "error"}])
        with self.assertRaises(GateRefusal) as ctx:
            gate(t, rollback_receipts={"t15": ["a", "ghost"]})
        self.assertIn(REASON_ROLLBACK_MISMATCH, str(ctx.exception))


class TestBoundary(unittest.TestCase):
    def test_turn_id_empty_rejected(self):
        with self.assertRaises(GateRefusal):
            gate({"turn_id": "", "tool_calls": [], "tool_results": []})

    def test_receipt_sha256_deterministic(self):
        t = _turn("t8", ["x"], [{"tool_id": "x", "status": "error"}])
        r1 = gate(dict(t))
        r2 = gate(dict(t))
        self.assertEqual(r1["receipt_sha256"], r2["receipt_sha256"])

    def test_inventory_projection_refuses_abstain(self):
        t = _turn("t16", ["a"], [{"tool_id": "a", "status": "error"}])
        r = gate(t, rollback_receipts={"t16": ["a"]})
        self.assertFalse(can_project_to_inventory(r))

    def test_dict_calls_with_tool_id_key(self):
        t = {"turn_id": "t17", "tool_calls": [{"tool_id": "a"}, {"tool_id": "b"}],
             "tool_results": [{"tool_id": "a", "status": "ok"}, {"tool_id": "b", "status": "error"}]}
        r = gate(t)
        self.assertEqual(r["status"], "ABSTAIN")


if __name__ == "__main__":
    unittest.main()
