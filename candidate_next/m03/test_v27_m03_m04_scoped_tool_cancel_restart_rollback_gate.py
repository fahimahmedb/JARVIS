import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import unittest, time
from v27_m03_m04_scoped_tool_cancel_restart_rollback_gate import (
    ToolExecutionGate, ExecutionState, RollbackReceipt,
    DuplicateExecution, QuarantinedTool, InvalidReceipt, GateError)


class TestMidflightCancelRollback(unittest.TestCase):
    def setUp(self):
        self.gate = ToolExecutionGate()
        self.calls = []
        self.rollbacks = []
        self.gate.register_tool("t", lambda: self.calls.append(1) or "eff",
                                rollback_fn=lambda e: self.rollbacks.append(e))

    def test_cancel_midflight_calls_rollback(self):
        self.gate.start("t")
        self.gate.execute("t")
        self.assertEqual(self.calls, [1])
        self.gate.cancel("t")
        self.assertEqual(self.rollbacks, ["eff"])
        self.assertEqual(self.gate.get_state("t"), ExecutionState.CANCELLED)

    def test_full_journey_cancel_restart_resume(self):
        self.gate.start("t")
        self.gate.execute("t")
        self.gate.cancel("t")
        self.assertEqual(self.rollbacks, ["eff"])
        self.gate.restart("t")
        r = self.gate.invoke("t")
        self.assertEqual(len(self.calls), 2)
        res = self.gate.resume("t", r)
        self.assertEqual(res["status"], "resumed")

    def test_cancel_before_execute_no_rollback(self):
        self.gate.start("t")
        self.gate.cancel("t")
        self.assertEqual(self.rollbacks, [])
        self.assertEqual(self.calls, [])

    def test_start_rejects_already_running(self):
        self.gate.start("t")
        with self.assertRaises(GateError):
            self.gate.start("t")

    def test_restart_resets_started(self):
        self.gate.start("t")
        self.gate.cancel("t")
        self.gate.restart("t")
        # started must be False so a fresh start() works
        self.gate.start("t")
        self.assertEqual(self.gate.get_state("t"), ExecutionState.RUNNING)


class TestDuplicateReplay(unittest.TestCase):
    def test_duplicate_invoke_no_reexecution(self):
        g = ToolExecutionGate()
        calls = []
        g.register_tool("d", lambda: calls.append(1))
        g.invoke("d")
        with self.assertRaises(DuplicateExecution):
            g.invoke("d")
        self.assertEqual(len(calls), 1)

    def test_receipt_preserves_idempotency_key(self):
        g = ToolExecutionGate()
        g.register_tool("k", lambda: 42)
        r = g.invoke("k")
        self.assertEqual(g.resume("k", r)["receipt"].idempotency_key, r.idempotency_key)


class TestQuarantine(unittest.TestCase):
    def test_missing_receipt_quarantines(self):
        g = ToolExecutionGate()
        g.register_tool("m", lambda: "v")
        g.invoke("m")
        with self.assertRaises(InvalidReceipt):
            g.resume("m", None)
        self.assertEqual(g.get_state("m"), ExecutionState.QUARANTINED)

    def test_tool_id_mismatch_quarantines(self):
        g = ToolExecutionGate()
        g.register_tool("a", lambda: "v")
        r = g.invoke("a")
        bad = RollbackReceipt(r.idempotency_key, "wrong", r.effect_hash, r.timestamp)
        with self.assertRaises(InvalidReceipt):
            g.resume("a", bad)
        self.assertEqual(g.get_state("a"), ExecutionState.QUARANTINED)

    def test_quarantined_resume_raises(self):
        g = ToolExecutionGate()
        g.register_tool("q", lambda: "v")
        g.invoke("q")
        with self.assertRaises(InvalidReceipt):
            g.resume("q", None)
        with self.assertRaises(QuarantinedTool):
            g.resume("q", RollbackReceipt("x", "q", "y", time.time()))

    def test_expired_receipt_quarantines(self):
        g = ToolExecutionGate()
        g.register_tool("e", lambda: "v")
        r = g.invoke("e")
        old = RollbackReceipt(r.idempotency_key, "e", r.effect_hash, time.time() - 7200)
        with self.assertRaises(InvalidReceipt):
            g.resume("e", old)

    def test_quarantine_does_not_mutate_committed_effect(self):
        g = ToolExecutionGate()
        g.register_tool("s", lambda: "safe")
        g.invoke("s")
        with self.assertRaises(InvalidReceipt):
            g.resume("s", None)
        # effect should remain the original committed value
        self.assertEqual(g._resolve("s").effect, "safe")


class TestCancelSemantics(unittest.TestCase):
    def test_cancel_committed_returns_false(self):
        g = ToolExecutionGate()
        g.register_tool("c", lambda: 1)
        g.invoke("c")
        self.assertFalse(g.cancel("c"))

    def test_cancel_cancelled_raises(self):
        g = ToolExecutionGate()
        g.register_tool("cc", lambda: 1)
        g.cancel("cc")
        with self.assertRaises(GateError):
            g.cancel("cc")

    def test_restart_non_cancelled_raises(self):
        g = ToolExecutionGate()
        g.register_tool("r", lambda: 1)
        with self.assertRaises(GateError):
            g.restart("r")


if __name__ == "__main__":
    unittest.main()
