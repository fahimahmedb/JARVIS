"""Tests for M03-M04 scoped tool epoch rollover resume gate."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m04_scoped_tool_epoch_rollover_resume_gate import (
    EpochRolloverResumeGate, GateDecision, compute_scope_digest
)


def executor(scope):
    return {"ok": True, "tool": scope.get("tool", "none")}


class TestNominal(unittest.TestCase):
    def test_proceed_first_call(self):
        gate = EpochRolloverResumeGate()
        r = gate.handle_tool_call("req1", {"tool": "search"}, executor)
        self.assertEqual(r.decision, GateDecision.PROCEED)
        self.assertTrue(r.tool_result["ok"])

    def test_resume_completed_same_epoch(self):
        gate = EpochRolloverResumeGate()
        gate.handle_tool_call("req1", {"tool": "search"}, executor)
        r = gate.handle_tool_call("req1", {"tool": "search"}, executor)
        self.assertEqual(r.decision, GateDecision.RESUME)
        self.assertTrue(r.tool_result["ok"])

    def test_continuity_across_rollover(self):
        gate = EpochRolloverResumeGate()
        gate.handle_tool_call("r42", {"tool": "calc"}, executor)
        gate.rollover()
        r = gate.resume_after_rollover("r42", {"tool": "calc"}, executor)
        self.assertEqual(r.decision, GateDecision.RESUME)
        self.assertEqual(r.request_id, "r42")
        self.assertTrue(r.tool_result["ok"])

    def test_rollover_stale_then_resume(self):
        gate = EpochRolloverResumeGate()
        gate.handle_tool_call("req1", {"tool": "search"}, executor)
        gate.rollover()
        r = gate.resume_after_rollover("req1", {"tool": "search"}, executor)
        self.assertEqual(r.decision, GateDecision.RESUME)
        self.assertTrue(r.tool_result["ok"])


class TestBoundary(unittest.TestCase):
    def test_epoch_increments(self):
        gate = EpochRolloverResumeGate()
        self.assertEqual(gate.epoch, 1)
        gate.rollover()
        self.assertEqual(gate.epoch, 2)

    def test_multiple_rollovers(self):
        gate = EpochRolloverResumeGate()
        for _ in range(5):
            gate.rollover()
        self.assertEqual(gate.epoch, 6)

    def test_scope_digest_deterministic(self):
        d1 = compute_scope_digest({"a": 1, "b": 2})
        d2 = compute_scope_digest({"b": 2, "a": 1})
        self.assertEqual(d1, d2)

    def test_completed_epoch_mismatch_rejects(self):
        gate = EpochRolloverResumeGate()
        gate.handle_tool_call("req1", {"tool": "x"}, executor)
        gate.rollover()
        r = gate.evaluate("req1", {"tool": "x"}, executor)
        self.assertEqual(r.decision, GateDecision.REJECT_STALE)
        self.assertIsNone(r.tool_result)


class TestNegative(unittest.TestCase):
    def test_stale_grant_rejected(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        gate.rollover()
        r = gate.evaluate("req1", {"tool": "x"}, executor)
        self.assertEqual(r.decision, GateDecision.REJECT_STALE)
        self.assertIsNone(r.tool_result)

    def test_scope_mismatch_quarantined(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        r = gate.evaluate("req1", {"tool": "y"}, executor)
        self.assertEqual(r.decision, GateDecision.QUARANTINE)
        self.assertIn("retry", r.retry_hint.lower())

    def test_quarantine_persists_in_evaluate(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        gate.evaluate("req1", {"tool": "y"}, executor)
        r = gate.evaluate("req1", {"tool": "x"}, executor)
        self.assertEqual(r.decision, GateDecision.QUARANTINE)

    def test_resume_scope_mismatch_quarantined(self):
        gate = EpochRolloverResumeGate()
        gate.handle_tool_call("req1", {"tool": "x"}, executor)
        gate.rollover()
        r = gate.resume_after_rollover("req1", {"tool": "y"}, executor)
        self.assertEqual(r.decision, GateDecision.QUARANTINE)

    def test_resume_stale_with_scope_mismatch_quarantined(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        gate.rollover()
        r = gate.resume_after_rollover("req1", {"tool": "y"}, executor)
        self.assertEqual(r.decision, GateDecision.QUARANTINE)

    def test_resume_stale_rejects_not_proceeds(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        gate.rollover()
        r = gate.resume_after_rollover("req1", {"tool": "x"}, executor)
        self.assertEqual(r.decision, GateDecision.REJECT_STALE)
        self.assertIsNone(r.tool_result)

    def test_quarantine_blocks_evaluate_after_rollover(self):
        gate = EpochRolloverResumeGate()
        gate.grant("req1", {"tool": "x"})
        gate.evaluate("req1", {"tool": "y"}, executor)
        gate.rollover()
        r = gate.resume_after_rollover("req1", {"tool": "x"}, executor)
        self.assertEqual(r.decision, GateDecision.QUARANTINE)


if __name__ == "__main__":
    unittest.main()
